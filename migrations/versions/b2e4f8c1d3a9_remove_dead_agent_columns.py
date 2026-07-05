"""remove dead agent columns (public_key, derived_key_salt)

These columns were placeholders for a future E2E encryption design that was
never implemented. Neither is read anywhere in the codebase. public_key is
always NULL; derived_key_salt is generated on register but never used for key
derivation.

Revision ID: b2e4f8c1d3a9
Revises: a3c1f9e82b47
Create Date: 2026-07-06 00:20:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "b2e4f8c1d3a9"
down_revision: Union[str, None] = "a3c1f9e82b47"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_column("agents", "public_key")
    op.drop_column("agents", "derived_key_salt")


def downgrade() -> None:
    # Re-add as nullable — exact original constraints not restored since these
    # columns were never used and are being permanently retired.
    op.add_column("agents", sa.Column("derived_key_salt", sa.String(64), nullable=True))
    op.add_column("agents", sa.Column("public_key", sa.Text(), nullable=True))
