"""Attempts for individual (self-study) exams."""

from alembic import op
import sqlalchemy as sa


revision = "create_self_attempts"
down_revision = "add_exam_join_token"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "self_attempts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("exam_id", sa.Integer(), sa.ForeignKey("exams.id"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("started_at", sa.DateTime(), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("submitted_at", sa.DateTime()),
        sa.Column("answers", sa.JSON()),
        sa.Column("score", sa.Integer()),
        sa.Column("max_score", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(12), nullable=False, server_default="IN_PROGRESS"),
    )
    op.create_index("ix_self_attempts_exam_id", "self_attempts", ["exam_id"])
    op.create_index("ix_self_attempts_user_id", "self_attempts", ["user_id"])


def downgrade():
    op.drop_index("ix_self_attempts_user_id", table_name="self_attempts")
    op.drop_index("ix_self_attempts_exam_id", table_name="self_attempts")
    op.drop_table("self_attempts")
