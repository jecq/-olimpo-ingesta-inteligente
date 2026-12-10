"""Phase 2 tables: diagnostic_audits, smart_cards, provisioning_events.

Revision ID: 0002_phase2_diagnostic_cards_provisioning
Revises: 0001_phase1_core_tables
Create Date: 2026-12-10
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002_phase2_diagnostic_cards_provisioning"
down_revision: str | None = "0001_phase1_core_tables"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "diagnostic_audits",
        sa.Column("id", sa.String(length=64), primary_key=True, nullable=False),
        sa.Column("job_id", sa.String(length=64), sa.ForeignKey("ingestion_jobs.id"), nullable=False),
        sa.Column(
            "merchant_id",
            sa.String(length=64),
            sa.ForeignKey("merchants_master.id"),
            nullable=False,
        ),
        sa.Column("template_version", sa.String(length=64), nullable=False),
        sa.Column("automation_score", sa.Integer(), nullable=False),
        sa.Column("maturity_level", sa.String(length=64), nullable=False),
        sa.Column("checklist_json", sa.JSON(), nullable=False),
        sa.Column("missing_channels_json", sa.JSON(), nullable=False),
        sa.Column("recommended_services_json", sa.JSON(), nullable=False),
        sa.Column("partial_pen", sa.Numeric(12, 2), nullable=False),
        sa.Column("integral_pen", sa.Numeric(12, 2), nullable=False),
        sa.Column("created_at_utc", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("job_id", name="uq_diagnostic_audits_job_id"),
    )
    op.create_index("ix_diagnostic_audits_merchant_id", "diagnostic_audits", ["merchant_id"])
    op.create_index("ix_diagnostic_audits_maturity_level", "diagnostic_audits", ["maturity_level"])

    op.create_table(
        "smart_cards",
        sa.Column("id", sa.String(length=64), primary_key=True, nullable=False),
        sa.Column("card_id", sa.String(length=64), nullable=False),
        sa.Column("slug", sa.String(length=96), nullable=False),
        sa.Column("job_id", sa.String(length=64), sa.ForeignKey("ingestion_jobs.id"), nullable=False),
        sa.Column(
            "merchant_id",
            sa.String(length=64),
            sa.ForeignKey("merchants_master.id"),
            nullable=False,
        ),
        sa.Column("target_vertical", sa.String(length=64), nullable=False),
        sa.Column("routing_status", sa.String(length=48), nullable=False),
        sa.Column("visibility", sa.String(length=32), nullable=False),
        sa.Column("public_url", sa.String(length=512), nullable=False),
        sa.Column("contract_payload_json", sa.JSON(), nullable=False),
        sa.Column("created_at_utc", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at_utc", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("card_id", name="uq_smart_cards_card_id"),
        sa.UniqueConstraint("slug", name="uq_smart_cards_slug"),
        sa.UniqueConstraint("job_id", name="uq_smart_cards_job_id"),
    )
    op.create_index("ix_smart_cards_merchant_id", "smart_cards", ["merchant_id"])
    op.create_index("ix_smart_cards_target_vertical", "smart_cards", ["target_vertical"])
    op.create_index("ix_smart_cards_visibility", "smart_cards", ["visibility"])

    op.create_table(
        "provisioning_events",
        sa.Column("id", sa.String(length=64), primary_key=True, nullable=False),
        sa.Column("event_id", sa.String(length=64), nullable=False),
        sa.Column("idempotency_key", sa.String(length=128), nullable=False),
        sa.Column("job_id", sa.String(length=64), sa.ForeignKey("ingestion_jobs.id"), nullable=False),
        sa.Column(
            "merchant_id",
            sa.String(length=64),
            sa.ForeignKey("merchants_master.id"),
            nullable=False,
        ),
        sa.Column("target_vertical", sa.String(length=64), nullable=False),
        sa.Column("routing_mode", sa.String(length=32), nullable=False),
        sa.Column("envelope_payload_json", sa.JSON(), nullable=False),
        sa.Column("delivery_status", sa.String(length=32), nullable=False),
        sa.Column("http_status_code", sa.Integer(), nullable=True),
        sa.Column("external_tenant_id", sa.String(length=128), nullable=True),
        sa.Column("scheduled_for_utc", sa.DateTime(timezone=True), nullable=True),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("created_at_utc", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at_utc", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("event_id", name="uq_provisioning_events_event_id"),
        sa.UniqueConstraint("idempotency_key", name="uq_provisioning_events_idempotency_key"),
    )
    op.create_index("ix_provisioning_events_job_id", "provisioning_events", ["job_id"])
    op.create_index("ix_provisioning_events_merchant_id", "provisioning_events", ["merchant_id"])
    op.create_index(
        "ix_provisioning_events_target_vertical", "provisioning_events", ["target_vertical"]
    )
    op.create_index(
        "ix_provisioning_events_delivery_status", "provisioning_events", ["delivery_status"]
    )


def downgrade() -> None:
    op.drop_index("ix_provisioning_events_delivery_status", table_name="provisioning_events")
    op.drop_index("ix_provisioning_events_target_vertical", table_name="provisioning_events")
    op.drop_index("ix_provisioning_events_merchant_id", table_name="provisioning_events")
    op.drop_index("ix_provisioning_events_job_id", table_name="provisioning_events")
    op.drop_table("provisioning_events")

    op.drop_index("ix_smart_cards_visibility", table_name="smart_cards")
    op.drop_index("ix_smart_cards_target_vertical", table_name="smart_cards")
    op.drop_index("ix_smart_cards_merchant_id", table_name="smart_cards")
    op.drop_table("smart_cards")

    op.drop_index("ix_diagnostic_audits_maturity_level", table_name="diagnostic_audits")
    op.drop_index("ix_diagnostic_audits_merchant_id", table_name="diagnostic_audits")
    op.drop_table("diagnostic_audits")
