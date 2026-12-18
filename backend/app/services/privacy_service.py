"""
Privacy, PII masking/hashing, and data-retention / anonymization services.

Enforces least-exposure handling for affected-population contacts and expired sessions:
- Phone numbers and emails are masked before persistence
- Contact matching uses keyed HMAC-SHA256 digests (`contact_hash`) instead of plaintext
- Completed/old evacuation records and stale sessions can be anonymized/pruned cleanly
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import re
from typing import Dict, Optional

from sqlalchemy import delete, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.identity import UserSession
from app.models.incident import AppNotification
from app.models.operations import EvacuationRequest
from app.repositories import transactional


def mask_contact(raw_contact: Optional[str]) -> Optional[str]:
    """Redact middle characters of phone numbers or emails before persistence."""
    if not raw_contact:
        return None
    val = raw_contact.strip()
    if not val:
        return None
    if "@" in val:
        local, _, domain = val.partition("@")
        prefix = local[:1] if local else "*"
        return f"{prefix}***@{domain}"[:64]

    digits = re.sub(r"\D", "", val)
    if len(digits) >= 4:
        tail = digits[-4:]
        cc = f"+{digits[:2]}-" if val.startswith("+") and len(digits) > 10 else ""
        return f"{cc}XXXX-XX{tail}"[:64]
    return ("*" * len(val))[:64]


def hash_contact(raw_contact: Optional[str], secret_key: Optional[str] = None) -> Optional[str]:
    """Compute a keyed HMAC-SHA256 digest of a contact string for non-reversible dedup."""
    if not raw_contact:
        return None
    normalized = re.sub(r"\s+", "", raw_contact.strip().lower())
    if not normalized:
        return None
    key = (secret_key if secret_key is not None else get_settings().secret_key).encode("utf-8")
    return hmac.new(key, normalized.encode("utf-8"), hashlib.sha256).hexdigest()


def anonymize_completed_evacuations(db: Session, older_than_days: int = 30) -> int:
    """Scrub masked_contact and contact_hash from finalized evacuation requests past retention."""
    cutoff = datetime.now(timezone.utc) - timedelta(days=max(1, int(older_than_days)))
    with transactional(db):
        res = db.execute(
            update(EvacuationRequest)
            .where(
                EvacuationRequest.status.in_(["evacuated", "cancelled"]),
                EvacuationRequest.updated_at < cutoff,
                (EvacuationRequest.masked_contact.is_not(None))
                | (EvacuationRequest.contact_hash.is_not(None)),
            )
            .values(masked_contact=None, contact_hash=None)
        )
        return int(res.rowcount or 0)


def apply_retention_policies(
    db: Session,
    *,
    session_grace_days: int = 14,
    notification_days: int = 90,
    evacuation_anonymize_days: int = 30,
) -> Dict[str, int]:
    """Execute standard retention cleanup across expired sessions, read alerts, and evac PII."""
    now = datetime.now(timezone.utc)
    sess_cutoff = now - timedelta(days=max(1, int(session_grace_days)))
    ntf_cutoff = now - timedelta(days=max(1, int(notification_days)))
    evac_cutoff = now - timedelta(days=max(1, int(evacuation_anonymize_days)))

    with transactional(db):
        sess_res = db.execute(
            delete(UserSession).where(
                (UserSession.expires_at < sess_cutoff) | (UserSession.revoked_at < sess_cutoff)
            )
        )
        ntf_res = db.execute(
            delete(AppNotification).where(
                AppNotification.is_read.is_(True),
                AppNotification.created_at < ntf_cutoff,
            )
        )
        evac_res = db.execute(
            update(EvacuationRequest)
            .where(
                EvacuationRequest.status.in_(["evacuated", "cancelled"]),
                EvacuationRequest.updated_at < evac_cutoff,
                (EvacuationRequest.masked_contact.is_not(None))
                | (EvacuationRequest.contact_hash.is_not(None)),
            )
            .values(masked_contact=None, contact_hash=None)
        )
    return {
        "expired_sessions_deleted": int(sess_res.rowcount or 0),
        "read_notifications_pruned": int(ntf_res.rowcount or 0),
        "evacuation_records_anonymized": int(evac_res.rowcount or 0),
    }
