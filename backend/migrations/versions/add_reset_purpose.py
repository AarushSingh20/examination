"""Let one-time email tokens serve password reset and account deletion."""

from alembic import op
import sqlalchemy as sa


revision = "add_reset_purpose"
down_revision = "add_password_set"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("password_resets", sa.Column("purpose", sa.String(16), nullable=False, server_default="reset"))


def downgrade():
    op.drop_column("password_resets", "purpose")