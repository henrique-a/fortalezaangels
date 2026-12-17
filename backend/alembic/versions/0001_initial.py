"""initial schema

Revision ID: 0001
Revises:
Create Date: 2025-01-01 00:00:00
"""
from alembic import op
import sqlalchemy as sa

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "profile",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("height", sa.String(32), nullable=False),
        sa.Column("location", sa.String(120), nullable=False),
        sa.Column("price", sa.Numeric(10, 2), nullable=True),
        sa.Column("cover_photo_url", sa.String(1024), nullable=False),
        sa.Column("phone", sa.String(32), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index("ix_profile_active", "profile", ["active"])

    op.create_table(
        "profile_photo",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "profile_id", sa.Integer(),
            sa.ForeignKey("profile.id", ondelete="CASCADE"), nullable=False,
        ),
        sa.Column("url", sa.String(1024), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
    )
    op.create_index("ix_profile_photo_profile_id", "profile_photo", ["profile_id"])

    op.create_table(
        "user_account",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("username", sa.String(64), nullable=False),
        sa.Column("password_hash", sa.String(128), nullable=False),
        sa.UniqueConstraint("username", name="uq_user_account_username"),
    )


def downgrade() -> None:
    op.drop_table("user_account")
    op.drop_index("ix_profile_photo_profile_id", table_name="profile_photo")
    op.drop_table("profile_photo")
    op.drop_index("ix_profile_active", table_name="profile")
    op.drop_table("profile")
