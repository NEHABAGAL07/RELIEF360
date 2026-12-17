"""Add Copilot 2.0 conversation, message, and controlled action approval tables

Revision ID: 0004_copilot2_conversations_and_actions
Revises: 0003_satellite_downloads
Create Date: 2026-12-17 22:45:00.000000
"""

from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


revision: str = "0004_copilot2"
down_revision: Union[str, None] = "0003_satellite_downloads"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "copilot_conversations",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("owner_key", sa.String(length=128), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("incident_id", sa.String(length=64), nullable=True),
        sa.Column("active_settlement_id", sa.String(length=64), nullable=True),
        sa.Column("context_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["incident_id"], ["disaster_incidents.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_copilot_conversations_owner_key", "copilot_conversations", ["owner_key"])
    op.create_index("ix_copilot_conversations_incident_id", "copilot_conversations", ["incident_id"])

    op.create_table(
        "copilot_messages",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("conversation_id", sa.String(length=64), nullable=False),
        sa.Column("role", sa.String(length=32), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("tool_calls_json", sa.JSON(), nullable=True),
        sa.Column("metadata_json", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["conversation_id"], ["copilot_conversations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_copilot_messages_conversation_id", "copilot_messages", ["conversation_id"])
    op.create_index("ix_copilot_messages_created_at", "copilot_messages", ["created_at"])

    op.create_table(
        "copilot_action_proposals",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("conversation_id", sa.String(length=64), nullable=True),
        sa.Column("incident_id", sa.String(length=64), nullable=False),
        sa.Column("owner_key", sa.String(length=128), nullable=False),
        sa.Column("risk_tier", sa.String(length=32), nullable=False),
        sa.Column("action_type", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("target_location", sa.String(length=255), nullable=True),
        sa.Column("resources_involved", sa.JSON(), nullable=True),
        sa.Column("expected_impact", sa.Text(), nullable=False),
        sa.Column("warnings", sa.JSON(), nullable=True),
        sa.Column("payload_json", sa.JSON(), nullable=False),
        sa.Column("requires_approval", sa.Boolean(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("execution_result_json", sa.JSON(), nullable=True),
        sa.Column("decided_by", sa.String(length=128), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["conversation_id"], ["copilot_conversations.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["incident_id"], ["disaster_incidents.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_copilot_action_proposals_conversation_id", "copilot_action_proposals", ["conversation_id"])
    op.create_index("ix_copilot_action_proposals_incident_id", "copilot_action_proposals", ["incident_id"])
    op.create_index("ix_copilot_action_proposals_owner_key", "copilot_action_proposals", ["owner_key"])
    op.create_index("ix_copilot_action_proposals_status", "copilot_action_proposals", ["status"])


def downgrade() -> None:
    op.drop_table("copilot_action_proposals")
    op.drop_table("copilot_messages")
    op.drop_table("copilot_conversations")
