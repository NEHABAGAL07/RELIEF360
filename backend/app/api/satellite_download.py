"""API endpoints for Sentinel-1 product download and preprocessing."""

from datetime import datetime, timezone
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, BackgroundTasks
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import UserRole, get_current_role, require_operator
from app.models.geospatial import (
    ProcessingJob,
    SatelliteDownload,
    SatelliteDownloadStatus,
    SatelliteScene,
)
from app.schemas.satellite_download import (
    SatelliteDownloadStartRequest,
    SatelliteDownloadOut,
    SatelliteDownloadResponse,
    SatelliteDownloadListResponse,
    SARPreprocessingRequest,
    SARPreprocessingOut,
    SARPreprocessingResponse,
)
from app.providers.satellite_download import get_download_provider, DownloadResult
from app.providers.sar_preprocessing import get_preprocessing_provider, PreprocessingResult
from app.services.s3_storage_service import S3StorageError, S3StorageService

router = APIRouter(prefix="/api/satellite", tags=["satellite-download"])


def _download_to_schema(download: SatelliteDownload) -> SatelliteDownloadOut:
    """Convert SatelliteDownload model to schema."""
    return SatelliteDownloadOut(
        id=download.id,
        incident_id=download.incident_id,
        scene_id=download.scene_id,
        product_id=download.product_id,
        product_name=download.product_name,
        provider=download.provider,
        status=download.status,
        local_path=download.local_path,
        file_size_bytes=download.file_size_bytes,
        checksum=download.checksum,
        error_message=download.error_message,
        progress_pct=download.progress_pct,
        started_at=download.started_at.isoformat() if download.started_at else None,
        completed_at=download.completed_at.isoformat() if download.completed_at else None,
        created_at=download.created_at.isoformat(),
        updated_at=download.updated_at.isoformat(),
        metadata_json=download.metadata_json,
    )


@router.post("/download/sentinel1", response_model=SatelliteDownloadResponse)
async def start_sentinel1_download(
    request: SatelliteDownloadStartRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    role: UserRole = Depends(get_current_role),
):
    """
    Start downloading a Sentinel-1 product from CDSE.

    Lifecycle: DISCOVERED -> PENDING -> DOWNLOADING -> DOWNLOADED -> PREPROCESSING -> PROCESSED
                                    -> FAILED (at any stage)

    Requires operator role.
    """
    require_operator(role)

    # Check for existing download (duplicate prevention)
    existing = db.execute(
        select(SatelliteDownload).where(
            SatelliteDownload.product_id == request.product_id,
            SatelliteDownload.status.in_([
                SatelliteDownloadStatus.DISCOVERED.value,
                SatelliteDownloadStatus.PENDING.value,
                SatelliteDownloadStatus.DOWNLOADING.value,
                SatelliteDownloadStatus.DOWNLOADED.value,
                SatelliteDownloadStatus.PREPROCESSING.value,
                SatelliteDownloadStatus.PROCESSED.value,
            ]),
        )
    ).scalars().first()

    if existing:
        return SatelliteDownloadResponse(
            status="ok",
            download=_download_to_schema(existing),
            error=f"Download already exists with status: {existing.status}",
        )

    # Create download record
    download = SatelliteDownload(
        incident_id=request.incident_id,
        product_id=request.product_id,
        product_name=request.product_name,
        provider="cdse",
        status=SatelliteDownloadStatus.PENDING.value,
        progress_pct=0,
    )
    db.add(download)
    db.commit()
    db.refresh(download)

    # Start download in background
    background_tasks.add_task(_run_download_task, download.id, request.product_id, request.product_name)

    return SatelliteDownloadResponse(
        status="ok",
        download=_download_to_schema(download),
    )


async def _run_download_task(download_id: str, product_id: str, product_name: Optional[str]):
    """Background task to run the download."""
    from app.core.database import SessionLocal

    db = SessionLocal()
    try:
        download = db.get(SatelliteDownload, download_id)
        if not download:
            return

        download.status = SatelliteDownloadStatus.DOWNLOADING.value
        download.started_at = datetime.now(timezone.utc)
        download.progress_pct = 0
        db.commit()

        provider = get_download_provider()

        def progress_callback(pct: int):
            download.progress_pct = pct
            db.commit()

        result: DownloadResult = await provider.start_download(
            product_id=product_id,
            product_name=product_name,
            progress_callback=progress_callback,
        )

        download.status = result.status
        download.progress_pct = result.progress_pct
        download.local_path = result.local_path
        download.file_size_bytes = result.file_size_bytes
        download.checksum = result.checksum
        download.error_message = result.error
        download.completed_at = datetime.now(timezone.utc)

        if result.status == SatelliteDownloadStatus.DOWNLOADED.value and result.local_path:
            s3 = S3StorageService()
            if s3.enabled:
                try:
                    s3_meta = s3.upload_asset(
                        result.local_path,
                        incident_id=download.incident_id,
                        category="satellite_raw",
                        metadata={"product_id": product_id},
                    )
                    meta = dict(download.metadata_json or {})
                    meta["s3"] = s3_meta
                    download.metadata_json = meta
                except Exception as s3_exc:
                    meta = dict(download.metadata_json or {})
                    meta["s3_upload_error"] = str(s3_exc)
                    download.metadata_json = meta

        db.commit()

    except Exception as exc:
        download = db.get(SatelliteDownload, download_id)
        if download:
            download.status = SatelliteDownloadStatus.FAILED.value
            download.error_message = str(exc)
            download.completed_at = datetime.now(timezone.utc)
            db.commit()
    finally:
        db.close()


@router.get("/download/sentinel1/{download_id}", response_model=SatelliteDownloadResponse)
async def get_download_status(
    download_id: str,
    db: Session = Depends(get_db),
    role: UserRole = Depends(get_current_role),
):
    """Get status of a Sentinel-1 product download."""
    require_operator(role)

    download = db.get(SatelliteDownload, download_id)
    if not download:
        raise HTTPException(status_code=404, detail="Download not found")

    return SatelliteDownloadResponse(
        status="ok",
        download=_download_to_schema(download),
    )


@router.get("/download/sentinel1", response_model=SatelliteDownloadListResponse)
async def list_downloads(
    incident_id: Optional[str] = Query(default=None, description="Filter by incident"),
    status: Optional[str] = Query(default=None, description="Filter by status"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    role: UserRole = Depends(get_current_role),
):
    """List Sentinel-1 downloads with optional filters."""
    require_operator(role)

    stmt = select(SatelliteDownload)
    if incident_id:
        stmt = stmt.where(SatelliteDownload.incident_id == incident_id)
    if status:
        stmt = stmt.where(SatelliteDownload.status == status)

    downloads = db.execute(
        stmt.order_by(desc(SatelliteDownload.created_at)).offset(offset).limit(limit)
    ).scalars().all()

    return SatelliteDownloadListResponse(
        status="ok",
        downloads=[_download_to_schema(d) for d in downloads],
    )


@router.post("/preprocess/sentinel1", response_model=SARPreprocessingResponse)
async def start_sentinel1_preprocessing(
    request: SARPreprocessingRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    role: UserRole = Depends(get_current_role),
):
    """
    Start SAR preprocessing (calibration, speckle filtering, terrain correction) on a downloaded product.

    Uses ESA SNAP GPT for processing.

    Requires operator role.
    """
    require_operator(role)

    # Get the download record
    download = db.get(SatelliteDownload, request.download_id)
    if not download:
        raise HTTPException(status_code=404, detail="Download not found")

    if download.status != SatelliteDownloadStatus.DOWNLOADED.value:
        raise HTTPException(
            status_code=400,
            detail=f"Cannot preprocess: download status is {download.status}, expected 'downloaded'",
        )

    if not download.local_path or not download.local_path:
        raise HTTPException(status_code=400, detail="Download has no local file path")

    # Check if already processed (uses JSONB key extraction & valid SatelliteScene/ProcessingJob timestamps)
    existing_scene = db.execute(
        select(SatelliteScene).where(
            SatelliteScene.metadata_json["download_id"].astext == request.download_id
        )
    ).scalars().first()

    if existing_scene and existing_scene.metadata_json and existing_scene.metadata_json.get("preprocessing_status") == "processed":
        completed_dt = getattr(existing_scene, "acquisition_time", None) or existing_scene.created_at
        return SARPreprocessingResponse(
            status="ok",
            preprocessing=SARPreprocessingOut(
                id=existing_scene.id,
                download_id=request.download_id,
                status="processed",
                output_path=existing_scene.asset_url,
                progress_pct=100,
                metadata_json=existing_scene.metadata_json,
                created_at=existing_scene.created_at.isoformat(),
                completed_at=completed_dt.isoformat() if completed_dt else None,
            ),
            error="Already preprocessed",
        )

    # Create a processing job record for tracking
    job = ProcessingJob(
        incident_id=download.incident_id,
        job_type="sar_preprocessing",
        status="processing",
        progress_pct=0,
        stage="calibration",
        parameters={
            "download_id": request.download_id,
            "polarization": request.polarization,
            "filter_type": request.filter_type,
            "filter_size": request.filter_size,
            "pixel_spacing_m": request.pixel_spacing_m,
        },
        started_at=datetime.now(timezone.utc),
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    # Start preprocessing in background
    background_tasks.add_task(_run_preprocessing_task, job.id, download.local_path, request)

    return SARPreprocessingResponse(
        status="ok",
        preprocessing=SARPreprocessingOut(
            id=job.id,
            download_id=request.download_id,
            status="preprocessing",
            progress_pct=0,
            metadata_json=job.parameters,
            created_at=job.created_at.isoformat(),
        ),
    )


async def _run_preprocessing_task(job_id: str, input_path: str, request: SARPreprocessingRequest):
    """Background task to run SAR preprocessing."""
    from app.core.database import SessionLocal
    from app.models.geospatial import ProcessingJob, SatelliteScene

    db = SessionLocal()
    try:
        job = db.get(ProcessingJob, job_id)
        if not job:
            return

        def progress_callback(pct: int):
            job.progress_pct = pct
            if pct < 30:
                job.stage = "calibration"
            elif pct < 60:
                job.stage = "speckle_filtering"
            elif pct < 90:
                job.stage = "terrain_correction"
            else:
                job.stage = "finalizing"
            db.commit()

        provider = get_preprocessing_provider()
        result: PreprocessingResult = provider.preprocess(
            input_path=input_path,
            polarization=request.polarization,
            filter_type=request.filter_type,
            filter_size=request.filter_size,
            pixel_spacing_m=request.pixel_spacing_m,
            progress_callback=progress_callback,
        )

        job.progress_pct = result.progress_pct
        job.completed_at = datetime.now(timezone.utc)

        if result.status == "processed":
            job.status = "completed"
            s3_meta = None
            if result.output_path:
                s3 = S3StorageService()
                if s3.enabled:
                    try:
                        s3_meta = s3.upload_asset(
                            result.output_path,
                            incident_id=job.incident_id,
                            category="sar_processed",
                            metadata={"job_id": job.id},
                        )
                    except Exception:
                        s3_meta = None
            job.result_summary = {
                "output_path": result.output_path,
                "s3": s3_meta,
                "metadata": result.metadata,
            }
            # Also create a SatelliteScene record for the processed product
            scene = SatelliteScene(
                incident_id=job.incident_id,
                provider="cdse",
                scene_id=job.parameters.get("download_id", "") if job.parameters else "",
                sensor="Sentinel-1",
                role="post_event",
                acquisition_time=datetime.now(timezone.utc),
                asset_url=(s3_meta["s3_uri"] if s3_meta else result.output_path),
                local_path=result.output_path,
                metadata_json={
                    "download_id": job.parameters.get("download_id") if job.parameters else None,
                    "preprocessing_status": "processed",
                    "preprocessing_metadata": result.metadata,
                    **({"s3": s3_meta} if s3_meta else {}),
                },
            )
            db.add(scene)
        else:
            job.status = "failed"
            job.error_message = result.error

        db.commit()

    except Exception as exc:
        job = db.get(ProcessingJob, job_id)
        if job:
            job.status = "failed"
            job.error_message = str(exc)
            job.completed_at = datetime.now(timezone.utc)
            db.commit()
    finally:
        db.close()


@router.get("/preprocess/sentinel1/{job_id}", response_model=SARPreprocessingResponse)
async def get_preprocessing_status(
    job_id: str,
    db: Session = Depends(get_db),
    role: UserRole = Depends(get_current_role),
):
    """Get status of a SAR preprocessing job."""
    require_operator(role)

    from app.models.geospatial import ProcessingJob
    job = db.get(ProcessingJob, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Preprocessing job not found")

    if job.job_type != "sar_preprocessing":
        raise HTTPException(status_code=400, detail="Not a SAR preprocessing job")

    download_id = job.parameters.get("download_id") if job.parameters else None

    return SARPreprocessingResponse(
        status="ok",
        preprocessing=SARPreprocessingOut(
            id=job.id,
            download_id=download_id or "",
            status=job.status,
            output_path=job.result_summary.get("output_path") if job.result_summary else None,
            error_message=job.error_message,
            progress_pct=job.progress_pct,
            metadata_json=job.parameters,
            created_at=job.created_at.isoformat(),
            completed_at=job.completed_at.isoformat() if job.completed_at else None,
        ),
    )


@router.get("/download/sentinel1/{download_id}/presigned-url")
async def get_download_presigned_url(
    download_id: str,
    expires_in: Optional[int] = Query(default=None, ge=60, le=86400),
    db: Session = Depends(get_db),
    role: UserRole = Depends(get_current_role),
):
    """Generate a time-limited S3 presigned URL for an uploaded Sentinel-1 download."""
    require_operator(role)

    download = db.get(SatelliteDownload, download_id)
    if not download:
        raise HTTPException(status_code=404, detail="Download not found")

    s3_meta = (download.metadata_json or {}).get("s3")
    if not isinstance(s3_meta, dict) or not s3_meta.get("key"):
        raise HTTPException(
            status_code=404,
            detail="Download has not been uploaded to Amazon S3.",
        )

    s3 = S3StorageService()
    try:
        url = s3.generate_presigned_get_url(
            s3_meta["key"],
            bucket=s3_meta.get("bucket"),
            expires_in=expires_in,
        )
    except S3StorageError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    return {
        "status": "ok",
        "download_id": download.id,
        "s3_uri": s3_meta.get("s3_uri"),
        "presigned_url": url,
    }