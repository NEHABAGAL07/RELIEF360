import re
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session

from app.models.incident import new_id
from app.models.operations import KnowledgeChunk, KnowledgeDocument
from app.repositories import CopilotRepository

DEFAULT_GUIDELINES = [
    {
        "id": "kdoc_ndma_flood_2008",
        "title": "NDMA National Guidelines: Management of Floods (India)",
        "category": "flood_sop",
        "source_organization": "National Disaster Management Authority (NDMA)",
        "source_url": "https://ndma.gov.in/",
        "published_year": 2008,
        "chunks": [
            "Search and Rescue Priority: Marooned habitations, char/island settlements, hospitals, and vulnerable populations without road connectivity must be prioritized for watercraft or aerial evacuation.",
            "Bridge & Road Verification: Floodwater overtopping does not automatically confirm structural collapse; field engineering verification is required before reopening damaged bridges to heavy rescue vehicles.",
        ],
    },
    {
        "id": "kdoc_ndma_irs_2010",
        "title": "NDMA Incident Response System (IRS) Operational Standards",
        "category": "incident_command",
        "source_organization": "National Disaster Management Authority (NDMA)",
        "source_url": "https://ndma.gov.in/",
        "published_year": 2010,
        "chunks": [
            "Situation Reports (SITREP): Operational briefings must clearly separate verified field confirmations from preliminary satellite/model estimates and explicitly declare data gaps or unavailable counts.",
            "Resource Staging: NDRF/SDRF boat teams, medical kits, and relief shelters require human incident commander approval before final dispatch commitment.",
        ],
    },
]


def seed_default_knowledge_base(db: Session) -> int:
    added = 0
    for doc in DEFAULT_GUIDELINES:
        if db.get(KnowledgeDocument, doc["id"]):
            continue
        kd = KnowledgeDocument(
            id=doc["id"],
            title=doc["title"],
            category=doc["category"],
            source_organization=doc["source_organization"],
            source_url=doc["source_url"],
            published_year=doc["published_year"],
        )
        db.add(kd)
        db.flush()
        for idx, content in enumerate(doc["chunks"]):
            db.add(
                KnowledgeChunk(
                    id=f"{doc['id']}_c{idx}",
                    document_id=kd.id,
                    chunk_index=idx,
                    content=content,
                    metadata_json={"category": doc["category"], "title": doc["title"]},
                )
            )
        added += 1
    if added:
        db.commit()
    return added


def add_knowledge_document(
    db: Session,
    title: str,
    category: str,
    source_organization: str,
    content: str,
    source_url: Optional[str] = None,
) -> Dict[str, Any]:
    kd = KnowledgeDocument(
        id=new_id("kdoc"),
        title=title,
        category=category,
        source_organization=source_organization,
        source_url=source_url,
    )
    db.add(kd)
    db.flush()
    paragraphs = [p.strip() for p in re.split(r"\n{2,}", content) if p.strip()] or [content.strip()]
    for idx, para in enumerate(paragraphs):
        db.add(
            KnowledgeChunk(
                id=new_id("kchk"),
                document_id=kd.id,
                chunk_index=idx,
                content=para,
                metadata_json={"category": category, "title": title},
            )
        )
    db.commit()
    return {"id": kd.id, "title": kd.title, "chunks_created": len(paragraphs)}


def search_knowledge_chunks(
    db: Session,
    query: str,
    top_k: int = 3,
    seed_fn=None,
) -> List[Dict[str, Any]]:
    (seed_fn or seed_default_knowledge_base)(db)
    return CopilotRepository(db).search_knowledge_chunks(query=query, top_k=top_k)
