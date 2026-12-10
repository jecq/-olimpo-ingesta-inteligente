"""Phase 3: merchant ownership (owner_user_id on merchants_master).

Revision ID: 0003_phase3_merchant_ownership
Revises: 0002_phase2_diagnostic_cards_provisioning
Create Date: 2026-12-10
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003_phase3_merchant_ownership"
down_revision: str | None = "0002_phase2_diagnostic_cards_provisioning"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("merchants_master", schema=None) as batch_op:
        batch_op.add_column(sa.Column("owner_user_id", sa.String(length=64), nullable=True))
        batch_op.create_index("ix_merchants_master_owner_user_id", ["owner_user_id"])
        batch_op.create_foreign_key(
            "fk_merchants_master_owner_user_id",
            "users_auth",
            ["owner_user_id"],
            ["id"],
        )


def downgrade() -> None:
    with op.batch_alter_table("merchants_master", schema=None) as batch_op:
        batch_op.drop_constraint("fk_merchants_master_owner_user_id", type_="foreignkey")
        batch_op.drop_index("ix_merchants_master_owner_user_id")
        batch_op.drop_column("owner_user_id")
