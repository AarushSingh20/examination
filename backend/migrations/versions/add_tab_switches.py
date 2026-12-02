"""Record how often a student left the exam tab."""

from alembic import op
import sqlalchemy as sa


revision = "add_tab_switches"
down_revision = "add_reset_purpose"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("submissions", sa.Column("tab_switches", sa.Integer(), nullable=False, server_default="0"))


def downgrade():
    op.drop_column("submissions", "tab_switches")