"""Phase 1 core tables: users_auth, vertical_registry, merchants_master, ingestion_jobs, payment_verifications.

Revision ID: 0001_phase1_core_tables
Revises:
Create Date: 2026-12-10
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from geoalchemy2 import Geography

revision: str = "0001_phase1_core_tables"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    is_pg = bind.dialect.name == "postgresql"
    if is_pg:
        op.execute("CREATE EXTENSION IF NOT EXISTS postgis")

    op.create_table(
        "users_auth",
        sa.Column("id", sa.String(length=64), primary_key=True, nullable=False),
        sa.Column("google_sub", sa.String(length=128), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("role", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("zone_id", sa.String(length=64), nullable=True),
        sa.Column("linked_whatsapp", sa.String(length=24), nullable=True),
        sa.Column("merchant_id", sa.String(length=64), nullable=True),
        sa.Column("created_at_utc", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("google_sub", name="uq_users_auth_google_sub"),
        sa.UniqueConstraint("email", name="uq_users_auth_email"),
        sa.UniqueConstraint("linked_whatsapp", name="uq_users_auth_linked_whatsapp"),
    )
    op.create_index("ix_users_auth_zone_id", "users_auth", ["zone_id"])
    op.create_index("ix_users_auth_merchant_id", "users_auth", ["merchant_id"])

    op.create_table(
        "vertical_registry",
        sa.Column("vertical_code", sa.String(length=64), primary_key=True, nullable=False),
        sa.Column("webhook_url", sa.String(length=512), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("routing_mode", sa.String(length=32), nullable=False),
    )

    geo_col = (
        Geography(geometry_type="POINT", srid=4326)
        if is_pg
        else sa.Text()
    )
    op.create_table(
        "merchants_master",
        sa.Column("id", sa.String(length=64), primary_key=True, nullable=False),
        sa.Column("business_name", sa.String(length=255), nullable=False),
        sa.Column("normalized_name", sa.String(length=255), nullable=False),
        sa.Column("whatsapp_e164", sa.String(length=24), nullable=True),
        sa.Column("ruc", sa.String(length=16), nullable=True),
        sa.Column("zone_id", sa.String(length=64), nullable=True),
        sa.Column("geo", geo_col, nullable=True),
        sa.Column("lat", sa.Float(), nullable=True),
        sa.Column("lng", sa.Float(), nullable=True),
        sa.Column("target_vertical", sa.String(length=64), nullable=False),
        sa.Column("automation_score", sa.Integer(), nullable=False),
        sa.Column("created_at_utc", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at_utc", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("whatsapp_e164", name="uq_merchants_master_whatsapp_e164"),
    )
    op.create_index("ix_merchants_master_normalized_name", "merchants_master", ["normalized_name"])
    op.create_index("ix_merchants_master_ruc", "merchants_master", ["ruc"])
    op.create_index("ix_merchants_master_zone_id", "merchants_master", ["zone_id"])
    if is_pg:
        op.execute(
            "CREATE INDEX IF NOT EXISTS ix_merchants_master_geo_gist "
            "ON merchants_master USING GIST (geo)"
        )

    op.create_table(
        "ingestion_jobs",
        sa.Column("id", sa.String(length=64), primary_key=True, nullable=False),
        sa.Column("user_id", sa.String(length=64), sa.ForeignKey("users_auth.id"), nullable=False),
        sa.Column("idempotency_key", sa.String(length=128), nullable=False),
        sa.Column("asset_type", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=48), nullable=False),
        sa.Column("r2_raw_key", sa.String(length=512), nullable=False),
        sa.Column("zone_id", sa.String(length=64), nullable=True),
        sa.Column(
            "merchant_id",
            sa.String(length=64),
            sa.ForeignKey("merchants_master.id"),
            nullable=True,
        ),
        sa.Column("rejection_reason", sa.Text(), nullable=True),
        sa.Column("result_payload", sa.JSON(), nullable=True),
        sa.Column("created_at_utc", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at_utc", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("idempotency_key", name="uq_ingestion_jobs_idempotency_key"),
    )
    op.create_index("ix_ingestion_jobs_user_id", "ingestion_jobs", ["user_id"])
    op.create_index("ix_ingestion_jobs_status", "ingestion_jobs", ["status"])
    op.create_index("ix_ingestion_jobs_zone_id", "ingestion_jobs", ["zone_id"])
    op.create_index("ix_ingestion_jobs_merchant_id", "ingestion_jobs", ["merchant_id"])

    op.create_table(
        "payment_verifications",
        sa.Column("id", sa.String(length=64), primary_key=True, nullable=False),
        sa.Column("idempotency_key", sa.String(length=128), nullable=False),
        sa.Column("merchant_id", sa.String(length=64), nullable=False),
        sa.Column("method", sa.String(length=16), nullable=False),
        sa.Column("amount_pen", sa.Numeric(12, 2), nullable=False),
        sa.Column("currency", sa.String(length=8), nullable=False),
        sa.Column("status", sa.String(length=48), nullable=False),
        sa.Column("culqi_event_id", sa.String(length=128), nullable=True),
        sa.Column("operation_hash", sa.String(length=64), nullable=True),
        sa.Column("voucher_object_key", sa.String(length=512), nullable=True),
        sa.Column(
            "approved_by_user_id",
            sa.String(length=64),
            sa.ForeignKey("users_auth.id"),
            nullable=True,
        ),
        sa.Column("approved_at_utc", sa.DateTime(timezone=True), nullable=True),
        sa.Column("audit_notes", sa.Text(), nullable=True),
        sa.Column("created_at_utc", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("idempotency_key", name="uq_payment_verifications_idempotency_key"),
        sa.UniqueConstraint("culqi_event_id", name="uq_payment_verifications_culqi_event_id"),
        sa.UniqueConstraint("operation_hash", name="uq_payment_verifications_operation_hash"),
    )
    op.create_index("ix_payment_verifications_merchant_id", "payment_verifications", ["merchant_id"])
    op.create_index("ix_payment_verifications_status", "payment_verifications", ["status"])

    vertical_table = sa.table(
        "vertical_registry",
        sa.column("vertical_code", sa.String),
        sa.column("webhook_url", sa.String),
        sa.column("is_active", sa.Boolean),
        sa.column("routing_mode", sa.String),
    )
    op.bulk_insert(
        vertical_table,
        [
            {"vertical_code": "OptiAbarrotes", "webhook_url": "https://api.olimpoenterprise.space/hooks/optiabarrotes", "is_active": True, "routing_mode": "IMMEDIATE"},
            {"vertical_code": "OptiClean", "webhook_url": "https://api.olimpoenterprise.space/hooks/opticlean", "is_active": True, "routing_mode": "IMMEDIATE"},
            {"vertical_code": "OptiHuevos", "webhook_url": "https://api.olimpoenterprise.space/hooks/optihuevos", "is_active": True, "routing_mode": "IMMEDIATE"},
            {"vertical_code": "OptiZapatos", "webhook_url": "https://api.olimpoenterprise.space/hooks/optizapatos", "is_active": True, "routing_mode": "IMMEDIATE"},
            {"vertical_code": "OptiGastro", "webhook_url": "https://api.olimpoenterprise.space/hooks/optigastro", "is_active": True, "routing_mode": "IMMEDIATE"},
            {"vertical_code": "OptiSalud", "webhook_url": "https://api.olimpoenterprise.space/hooks/optisalud", "is_active": True, "routing_mode": "IMMEDIATE"},
            {"vertical_code": "OptiBelleza", "webhook_url": "https://api.olimpoenterprise.space/hooks/optibelleza", "is_active": True, "routing_mode": "IMMEDIATE"},
            {"vertical_code": "OptiModa", "webhook_url": "https://api.olimpoenterprise.space/hooks/optimoda", "is_active": True, "routing_mode": "IMMEDIATE"},
            {"vertical_code": "OptiTech", "webhook_url": "https://api.olimpoenterprise.space/hooks/optitech", "is_active": True, "routing_mode": "IMMEDIATE"},
            {"vertical_code": "PENDING_LABS", "webhook_url": "https://labs.olimpoenterprise.space/hooks/new-vertical", "is_active": True, "routing_mode": "DEFERRED_LABS"},
        ],
    )


def downgrade() -> None:
    op.drop_index("ix_payment_verifications_status", table_name="payment_verifications")
    op.drop_index("ix_payment_verifications_merchant_id", table_name="payment_verifications")
    op.drop_table("payment_verifications")

    op.drop_index("ix_ingestion_jobs_merchant_id", table_name="ingestion_jobs")
    op.drop_index("ix_ingestion_jobs_zone_id", table_name="ingestion_jobs")
    op.drop_index("ix_ingestion_jobs_status", table_name="ingestion_jobs")
    op.drop_index("ix_ingestion_jobs_user_id", table_name="ingestion_jobs")
    op.drop_table("ingestion_jobs")

    op.drop_index("ix_merchants_master_zone_id", table_name="merchants_master")
    op.drop_index("ix_merchants_master_ruc", table_name="merchants_master")
    op.drop_index("ix_merchants_master_normalized_name", table_name="merchants_master")
    op.drop_table("merchants_master")

    op.drop_table("vertical_registry")

    op.drop_index("ix_users_auth_merchant_id", table_name="users_auth")
    op.drop_index("ix_users_auth_zone_id", table_name="users_auth")
    op.drop_table("users_auth")
