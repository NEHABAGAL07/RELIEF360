"""
Thin orchestrator & backward-compatible barrel for Satellite SAR & flood pipeline services.
Delegates implementation to `app.services.satellite.*`.
"""
from app.services.satellite.flood_pipeline import run_flood_analysis_pipeline
from app.services.satellite.sar_detector import (
    FloodDetector,
    SarBackscatterThresholdDetector,
    lee_box_smooth as _lee_box_smooth,
    otsu_threshold as _otsu_threshold,
    to_db as _to_db,
)
from app.services.satellite.scene_discovery import (
    discover_and_save_scenes,
    download_incident_scene,
    incident_bbox as _incident_bbox,
    list_incident_scenes,
    parse_iso_dt as _parse_iso_dt,
)
from app.services.satellite.validation import (
    list_validation_runs,
    run_validation_comparison,
)

__all__ = [
    "FloodDetector",
    "SarBackscatterThresholdDetector",
    "_incident_bbox",
    "_lee_box_smooth",
    "_otsu_threshold",
    "_parse_iso_dt",
    "_to_db",
    "discover_and_save_scenes",
    "download_incident_scene",
    "list_incident_scenes",
    "list_validation_runs",
    "run_flood_analysis_pipeline",
    "run_validation_comparison",
]
