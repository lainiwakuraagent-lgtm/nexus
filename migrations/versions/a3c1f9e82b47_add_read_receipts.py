"""add read receipts

Revision ID: a3c1f9e82b47
Revises: df98986045a8
Create Date: 2026-07-05 23:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "a3c1f9e82b47"
down_revision: Union[str, None] = "df98986045a8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "conversation_members",
        sa.Column("last_read_message_id", sa.String(36), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("conversation_members", "last_read_message_id")
