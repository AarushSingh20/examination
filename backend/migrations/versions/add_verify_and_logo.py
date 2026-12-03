"""College admin email verification and college logo."""

from alembic import op
import sqlalchemy as sa


revision = "add_verify_and_logo"
down_revision = "add_tab_switches"
branch_labels = None
depends_on = None


def upgrade():
    # Existing users count as verified; only new college registrations start unverified.
    op.add_column("users", sa.Column("email_verified", sa.Boolean(), nullable=False, server_default=sa.true()))
    op.add_column("password_resets", sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("organizations", sa.Column("logo_data", sa.LargeBinary(), nullable=True))
    op.add_column("organizations", sa.Column("logo_type", sa.String(30), nullable=True))
    op.add_column("organizations", sa.Column("logo_updated_at", sa.DateTime(), nullable=True))


def downgrade():
    op.drop_column("organizations", "logo_updated_at")
    op.drop_column("organizations", "logo_type")
    op.drop_column("organizations", "logo_data")
    op.drop_column("password_resets", "attempts")
    op.drop_column("users", "email_verified")