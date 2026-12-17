from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import UserRole, get_current_role, require_operator
from app.models.operations import KnowledgeDocument
from app.providers.llm import get_llm_status
from app.services import copilot_service

router = APIRouter(prefix="/api/copilot", tags=["copilot"])


class CopilotQueryRequest(BaseModel):
    question: str = Field(..., min_length=2, max_length=2000)
    incident_id: Optional[str] = None


class KnowledgeCreateRequest(BaseModel):
    title: str = Field(..., min_length=3, max_length=255)
    category: str = Field(default="sop", max_length=64)
    source_organization: str = Field(..., min_length=2, max_length=255)
    source_url: Optional[str] = None
    content: str = Field(..., min_length=10, max_length=50000)


@router.get("/status")
def copilot_status():
    return get_llm_status()


@router.post("/query")
async def query_copilot(
    payload: CopilotQueryRequest,
    db: Session = Depends(get_db),
):
    return await copilot_service.ask_copilot(
        db=db, question=payload.question, incident_id=payload.incident_id
    )


@router.get("/knowledge")
def list_knowledge_documents(
    q: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
):
    copilot_service.seed_default_knowledge_base(db)
    docs = db.execute(select(KnowledgeDocument)).scalars().all()
    if q:
        chunks = copilot_service.search_knowledge_chunks(db, q, top_k=6)
        return {"documents": len(docs), "matched_chunks": chunks}
    return {
        "documents": [
            {
                "id": d.id,
                "title": d.title,
                "category": d.category,
                "source_organization": d.source_organization,
                "source_url": d.source_url,
                "published_year": d.published_year,
            }
            for d in docs
        ]
    }


@router.post("/knowledge")
def add_knowledge(
    payload: KnowledgeCreateRequest,
    db: Session = Depends(get_db),
    role: UserRole = Depends(get_current_role),
):
    require_operator(role)
    return copilot_service.add_knowledge_document(
        db=db,
        title=payload.title,
        category=payload.category,
        source_organization=payload.source_organization,
        content=payload.content,
        source_url=payload.source_url,
    )
