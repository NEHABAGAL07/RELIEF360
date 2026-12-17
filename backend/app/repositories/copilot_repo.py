"""Copilot knowledge-base (PostgreSQL FTS GIN search), conversations, and proposals repository."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.models.operations import (
    CopilotActionProposal,
    CopilotConversation,
    CopilotMessage,
    KnowledgeChunk,
    KnowledgeDocument,
)
from app.repositories.base import BaseRepository, is_postgresql_session


class CopilotRepository(BaseRepository[CopilotConversation]):
    """Data access layer for AI Copilot RAG chunks, conversations, and proposals."""

    model = CopilotConversation

    def __init__(self, db: Session) -> None:
        super().__init__(db)

    def search_knowledge_chunks(self, query: str, top_k: int = 3) -> List[Dict[str, Any]]:
        """
        Full-text search against KnowledgeChunk.search_vector (GIN-indexed tsvector)
        on PostgreSQL, with token-overlap fallback for non-PostgreSQL mock/unit sessions.
        """
        clean_q = (query or "").strip()
        if is_postgresql_session(self.db) and clean_q:
            ts_query = func.websearch_to_tsquery("english", clean_q)
            rank_expr = func.ts_rank_cd(KnowledgeChunk.search_vector, ts_query).label("score")
            stmt = (
                select(KnowledgeChunk, KnowledgeDocument, rank_expr)
                .join(KnowledgeDocument, KnowledgeChunk.document_id == KnowledgeDocument.id)
                .where(KnowledgeChunk.search_vector.op("@@")(ts_query))
                .order_by(desc(rank_expr))
                .limit(top_k)
            )
            rows = self.db.execute(stmt).all()
            if rows:
                return [
                    {
                        "chunk_id": chk.id,
                        "document_title": doc.title,
                        "source_organization": doc.source_organization,
                        "content": chk.content,
                        "score": round(float(score or 0.0), 4),
                    }
                    for chk, doc, score in rows
                ]

        # Non-PostgreSQL fallback or empty FTS hit -> lightweight token overlap
        tokens = set(re.findall(r"[a-z0-9]{3,}", clean_q.lower()))
        chunks = self.db.execute(select(KnowledgeChunk, KnowledgeDocument).join(KnowledgeDocument)).all()
        scored: List[Dict[str, Any]] = []
        for chk, doc in chunks:
            text_tokens = set(re.findall(r"[a-z0-9]{3,}", f"{doc.title} {chk.content}".lower()))
            overlap = len(tokens & text_tokens)
            if overlap > 0 or not tokens:
                scored.append(
                    {
                        "chunk_id": chk.id,
                        "document_title": doc.title,
                        "source_organization": doc.source_organization,
                        "content": chk.content,
                        "score": overlap,
                    }
                )
        scored.sort(key=lambda x: x["score"], reverse=True)
        return scored[:top_k]

    def list_conversations_by_owner(self, owner_key: str, limit: int = 30) -> List[CopilotConversation]:
        stmt = (
            select(CopilotConversation)
            .where(CopilotConversation.owner_key == owner_key)
            .order_by(desc(CopilotConversation.updated_at))
            .limit(limit)
        )
        return list(self.db.execute(stmt).scalars().all())

    def get_conversation_with_history(
        self, conversation_id: str, owner_key: str
    ) -> Optional[Dict[str, Any]]:
        conv = self.db.get(CopilotConversation, conversation_id)
        if not conv or conv.owner_key != owner_key:
            return None
        messages = list(
            self.db.execute(
                select(CopilotMessage)
                .where(CopilotMessage.conversation_id == conversation_id)
                .order_by(CopilotMessage.created_at)
            )
            .scalars()
            .all()
        )
        proposals = list(
            self.db.execute(
                select(CopilotActionProposal)
                .where(CopilotActionProposal.conversation_id == conversation_id)
                .order_by(desc(CopilotActionProposal.created_at))
            )
            .scalars()
            .all()
        )
        return {"conversation": conv, "messages": messages, "proposals": proposals}
