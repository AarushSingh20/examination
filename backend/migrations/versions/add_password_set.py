"""Track whether a user has chosen a password (Google-created accounts have not)."""

from alembic import op
import sqlalchemy as sa


revision = "add_password_set"
down_revision = "add_auth_extras"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("users", sa.Column("password_set", sa.Boolean(), nullable=False, server_default=sa.true()))
    # Accounts that were created through Google already hold a random password.
    op.execute("UPDATE users SET password_set = false WHERE google_sub IS NOT NULL")


def downgrade():
    op.drop_column("users", "password_set")