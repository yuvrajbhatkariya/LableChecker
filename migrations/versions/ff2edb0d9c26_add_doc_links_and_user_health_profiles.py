"""add_doc_links_and_user_health_profiles

Revision ID: ff2edb0d9c26
Revises: e32c119ada99
Create Date: 2026-12-11 10:41:07.943188

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = 'ff2edb0d9c26'
down_revision: Union[str, Sequence[str], None] = 'e32c119ada99'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

def upgrade() -> None:
    op.add_column("documents", sa.Column("official_url", sa.Text(), nullable=True))
    op.add_column("documents", sa.Column("mirror_url", sa.Text(), nullable=True))
    op.add_column("documents", sa.Column("local_pdf_path", sa.String(length=512), nullable=True))

    op.add_column("inspections", sa.Column("user_id", sa.String(length=128), nullable=True))
    op.add_column(
        "inspections",
        sa.Column("profile_snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.create_index("ix_inspections_user_id", "inspections", ["user_id"], unique=False)

    op.create_table(
        "user_health_profiles",
        sa.Column("user_id", sa.String(length=128), nullable=False),
        sa.Column(
            "dietary_preference",
            sa.String(length=32),
            nullable=False,
            server_default="any",
        ),
        sa.Column(
            "allergens",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column(
            "health_conditions",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column(
            "custom_avoid_list",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("consent_accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("user_id"),
    )


def downgrade() -> None:
    op.drop_table("user_health_profiles")
    op.drop_index("ix_inspections_user_id", table_name="inspections")
    op.drop_column("inspections", "profile_snapshot")
    op.drop_column("inspections", "user_id")
    op.drop_column("documents", "local_pdf_path")
    op.drop_column("documents", "mirror_url")
    op.drop_column("documents", "official_url")