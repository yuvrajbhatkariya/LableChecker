"""add_other_notes_to_health_profiles

Revision ID: e520a256e632
Revises: ff2edb0d9c26
Create Date: 2026-12-11 11:07:31.430778

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e520a256e632'
down_revision: Union[str, Sequence[str], None] = 'ff2edb0d9c26'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("user_health_profiles", sa.Column("other_allergies", sa.Text(), nullable=True))
    op.add_column("user_health_profiles", sa.Column("other_health_notes", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("user_health_profiles", "other_health_notes")
    op.drop_column("user_health_profiles", "other_allergies")