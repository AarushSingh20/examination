"""Exam join link: unguessable token created after publish + slot."""

from alembic import op
import sqlalchemy as sa


revision = "add_exam_join_token"
down_revision = "create_organizations"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("exams", sa.Column("join_token", sa.String(64), nullable=True))
    op.create_index("ix_exams_join_token", "exams", ["join_token"], unique=True)


def downgrade():
    op.drop_index("ix_exams_join_token", table_name="exams")
    op.drop_column("exams", "join_token")
