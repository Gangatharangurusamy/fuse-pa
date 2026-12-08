"""change telegram id to bigint

Revision ID: 7f81c77d2aee
Revises: dbf418080b1c
Create Date: 2026-12-08 23:50:28.730425

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '7f81c77d2aee'
down_revision: Union[str, None] = 'dbf418080b1c'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.alter_column(
        'users',
        'telegram_id',
        existing_type=sa.Integer(),
        type_=sa.BigInteger(),
        existing_nullable=False,
    )


def downgrade() -> None:
    op.alter_column(
        'users',
        'telegram_id',
        existing_type=sa.BigInteger(),
        type_=sa.Integer(),
        existing_nullable=False,
    )
