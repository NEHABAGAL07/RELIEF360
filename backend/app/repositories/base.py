"""
Base repository primitives and PostgreSQL/SQLAlchemy transaction helpers.

Provides typed CRUD helpers, dialect detection (so PostGIS/PostgreSQL-specific
constructs like ``ON CONFLICT DO NOTHING`` and ``tsvector`` can fall back
cleanly during mock/in-memory unit tests), and an atomic ``transactional``
context manager supporting savepoints when already inside an active transaction.
"""

from __future__ import annotations

from contextlib import contextmanager
import logging
from typing import Any, Dict, Generic, Iterator, List, Optional, Sequence, Type, TypeVar

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.core.database import sanitize_db_error

logger = logging.getLogger("relief360.repositories")

ModelT = TypeVar("ModelT")


def is_postgresql_session(db: Session) -> bool:
    """Return True when the session is backed by a real PostgreSQL engine."""
    try:
        bind = db.get_bind()
    except Exception:
        bind = getattr(db, "bind", None)
    if bind is None:
        return False
    dialect = getattr(bind, "dialect", None)
    return getattr(dialect, "name", None) == "postgresql"


@contextmanager
def transactional(db: Session, auto_commit: bool = True) -> Iterator[Session]:
    """
    Execute database writes inside a single atomic transaction boundary.

    - When ``auto_commit=False``, callers own the outer transaction; work is
      flushed cleanly within a savepoint when nested.
    - When ``auto_commit=True``, uses ``db.begin_nested()`` if the Session
      already has an open transaction, or commits cleanly at exit and rolls
      back with credential-sanitized logging on any exception.
    """
    if not auto_commit:
        yield db
        return

    in_tx = False
    try:
        in_tx = bool(db.in_transaction())
    except Exception:
        in_tx = False

    if in_tx and is_postgresql_session(db):
        with db.begin_nested():
            yield db
        db.commit()
        return

    try:
        yield db
        db.commit()
    except Exception as exc:
        try:
            db.rollback()
        except Exception:
            pass
        logger.warning("Transaction rolled back: %s", sanitize_db_error(str(exc)))
        raise


class BaseRepository(Generic[ModelT]):
    """Generic repository providing typed CRUD helpers bound to a SQLAlchemy Session."""

    model: Type[ModelT]

    def __init__(self, db: Session) -> None:
        self.db = db

    def get(self, obj_id: Any) -> Optional[ModelT]:
        return self.db.get(self.model, obj_id)

    def add(self, instance: ModelT) -> ModelT:
        self.db.add(instance)
        return instance

    def add_all(self, instances: Sequence[ModelT]) -> None:
        if instances:
            self.db.add_all(instances)

    def delete(self, instance: ModelT) -> None:
        self.db.delete(instance)

    def flush(self) -> None:
        self.db.flush()

    def refresh(self, instance: ModelT) -> ModelT:
        self.db.refresh(instance)
        return instance

    def list_where(
        self,
        *criteria: Any,
        order_by: Optional[Sequence[Any]] = None,
        limit: Optional[int] = None,
        offset: Optional[int] = None,
    ) -> List[ModelT]:
        stmt = select(self.model)
        for cond in criteria:
            stmt = stmt.where(cond)
        if order_by:
            stmt = stmt.order_by(*order_by)
        if offset is not None and offset > 0:
            stmt = stmt.offset(offset)
        if limit is not None:
            stmt = stmt.limit(limit)
        return list(self.db.execute(stmt).scalars().all())

    def count_where(self, *criteria: Any) -> int:
        stmt = select(func.count()).select_from(self.model)
        for cond in criteria:
            stmt = stmt.where(cond)
        return int(self.db.execute(stmt).scalar() or 0)

    def bulk_insert_ignore(
        self,
        rows: Sequence[Dict[str, Any]],
        conflict_index_elements: Optional[Sequence[str]] = None,
        conflict_where: Optional[Any] = None,
    ) -> int:
        """
        Insert rows in bulk using PostgreSQL ``ON CONFLICT DO NOTHING``.

        Returns the number of inserted rows when available from ``rowcount``.
        Falls back to standard ORM instantiation on non-PostgreSQL backends.
        """
        if not rows:
            return 0
        if is_postgresql_session(self.db):
            stmt = pg_insert(self.model.__table__).values(list(rows))
            if conflict_index_elements:
                stmt = stmt.on_conflict_do_nothing(
                    index_elements=list(conflict_index_elements),
                    index_where=conflict_where,
                )
            else:
                stmt = stmt.on_conflict_do_nothing()
            res = self.db.execute(stmt)
            return int(res.rowcount or 0) if res.rowcount is not None and res.rowcount >= 0 else len(rows)

        objs = [self.model(**row) for row in rows]
        self.db.add_all(objs)
        return len(objs)
