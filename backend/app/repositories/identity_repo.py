"""Identity, organization, session, and notification delivery repository."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import List, Optional
import uuid

from sqlalchemy import desc, select, update
from sqlalchemy.orm import Session, joinedload

from app.models.identity import NotificationDelivery, Organization, User, UserSession
from app.repositories.base import BaseRepository


class IdentityRepository(BaseRepository[User]):
    """Data access layer for organizations, users, sessions, and notification deliveries."""

    model = User

    def __init__(self, db: Session) -> None:
        super().__init__(db)

    # --- Organizations ---
    def get_organization(self, org_id: uuid.UUID | str) -> Optional[Organization]:
        return self.db.get(Organization, org_id)

    def get_organization_by_code(self, short_code: str) -> Optional[Organization]:
        return self.db.execute(
            select(Organization).where(Organization.short_code == short_code.strip().upper())
        ).scalars().first()

    def list_organizations(self, active_only: bool = True) -> List[Organization]:
        stmt = select(Organization).order_by(Organization.name)
        if active_only:
            stmt = stmt.where(Organization.is_active.is_(True))
        return list(self.db.execute(stmt).scalars().all())

    def upsert_organization(
        self,
        name: str,
        short_code: str,
        org_type: str = "other",
        contact_email: Optional[str] = None,
        is_active: bool = True,
    ) -> Organization:
        clean_code = short_code.strip().upper()
        existing = self.get_organization_by_code(clean_code)
        if existing:
            existing.name = name
            existing.org_type = org_type
            existing.contact_email = contact_email
            existing.is_active = is_active
            existing.updated_at = datetime.now(timezone.utc)
            return existing
        org = Organization(
            name=name,
            short_code=clean_code,
            org_type=org_type,
            contact_email=contact_email,
            is_active=is_active,
        )
        self.db.add(org)
        return org

    # --- Users ---
    def get_user(self, user_id: uuid.UUID | str) -> Optional[User]:
        stmt = select(User).options(joinedload(User.organization)).where(User.id == user_id)
        return self.db.execute(stmt).unique().scalar_one_or_none()

    def get_user_by_email(self, email: str) -> Optional[User]:
        norm = email.strip().lower()
        return self.db.execute(select(User).where(User.email == norm)).scalars().first()

    def get_user_by_username(self, username: str) -> Optional[User]:
        return self.db.execute(select(User).where(User.username == username.strip().lower())).scalars().first()

    def list_users(
        self,
        role: Optional[str] = None,
        organization_id: Optional[uuid.UUID] = None,
        active_only: bool = True,
        limit: int = 100,
    ) -> List[User]:
        stmt = select(User).order_by(User.full_name)
        if active_only:
            stmt = stmt.where(User.is_active.is_(True))
        if role:
            stmt = stmt.where(User.role == role)
        if organization_id:
            stmt = stmt.where(User.organization_id == organization_id)
        return list(self.db.execute(stmt.limit(limit)).scalars().all())

    def create_user(
        self,
        email: str,
        username: str,
        full_name: str,
        password_hash: str,
        role: str = "viewer",
        organization_id: Optional[uuid.UUID] = None,
    ) -> User:
        user = User(
            email=email.strip().lower(),
            username=username.strip().lower(),
            full_name=full_name.strip(),
            password_hash=password_hash,
            role=role,
            organization_id=organization_id,
            is_active=True,
        )
        self.db.add(user)
        return user

    # --- Sessions ---
    def create_session(
        self,
        user_id: uuid.UUID,
        token_hash: str,
        expires_at: datetime,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
    ) -> UserSession:
        sess = UserSession(
            user_id=user_id,
            token_hash=token_hash,
            expires_at=expires_at,
            ip_address=ip_address,
            user_agent=user_agent,
        )
        self.db.add(sess)
        return sess

    def get_active_session(self, token_hash: str, now: Optional[datetime] = None) -> Optional[UserSession]:
        ref_now = now or datetime.now(timezone.utc)
        stmt = (
            select(UserSession)
            .options(joinedload(UserSession.user))
            .where(
                UserSession.token_hash == token_hash,
                UserSession.revoked_at.is_(None),
                UserSession.expires_at > ref_now,
            )
        )
        return self.db.execute(stmt).unique().scalar_one_or_none()

    def revoke_session(self, session_id: uuid.UUID) -> bool:
        now = datetime.now(timezone.utc)
        res = self.db.execute(
            update(UserSession)
            .where(UserSession.id == session_id, UserSession.revoked_at.is_(None))
            .values(revoked_at=now)
        )
        return bool(res.rowcount)

    # --- Notification Deliveries ---
    def record_delivery(
        self,
        notification_id: str,
        user_id: Optional[uuid.UUID] = None,
        channel: str = "in_app",
        delivery_status: str = "pending",
        error_message: Optional[str] = None,
    ) -> NotificationDelivery:
        delivery = NotificationDelivery(
            notification_id=notification_id,
            user_id=user_id,
            channel=channel,
            delivery_status=delivery_status,
            error_message=error_message,
        )
        self.db.add(delivery)
        return delivery

    def list_deliveries_for_notification(self, notification_id: str) -> List[NotificationDelivery]:
        stmt = (
            select(NotificationDelivery)
            .where(NotificationDelivery.notification_id == notification_id)
            .order_by(desc(NotificationDelivery.created_at))
        )
        return list(self.db.execute(stmt).scalars().all())
