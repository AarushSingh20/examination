"""Multi-college support: organizations, org-scoped users/courses/exams, student roll numbers."""

from alembic import op
import sqlalchemy as sa


revision = "create_organizations"
down_revision = "create_source_chunks"
branch_labels = None
depends_on = None

DEFAULT_CODE = "DEFAULT-0001"


def upgrade():
    postgres = op.get_context().dialect.name == "postgresql"
    op.create_table(
        "organizations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("code", sa.String(24), nullable=False, unique=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_organizations_code", "organizations", ["code"])

    # Existing data moves into one default college (rename it later if you wish).
    op.execute(f"INSERT INTO organizations (name, code) VALUES ('Default College', '{DEFAULT_CODE}')")

    for table in ("users", "courses", "exams"):
        op.add_column(table, sa.Column("organization_id", sa.Integer(), nullable=True))
        op.execute(f"UPDATE {table} SET organization_id = (SELECT id FROM organizations WHERE code = '{DEFAULT_CODE}')")
    op.add_column("users", sa.Column("roll_no", sa.String(40), nullable=True))

    if postgres:
        # The old global uniqueness rules become per-college rules.
        op.execute("ALTER TABLE users DROP CONSTRAINT IF EXISTS users_email_key")
        op.execute("DROP INDEX IF EXISTS ix_users_email")
        op.execute("ALTER TABLE courses DROP CONSTRAINT IF EXISTS courses_code_key")

    for table in ("users", "courses", "exams"):
        with op.batch_alter_table(table) as batch:
            batch.alter_column("organization_id", existing_type=sa.Integer(), nullable=False)
            batch.create_foreign_key(f"fk_{table}_organization", "organizations", ["organization_id"], ["id"])
        op.create_index(f"ix_{table}_organization_id", table, ["organization_id"])

    op.create_index("ix_users_email", "users", ["email"])
    op.create_unique_constraint("uq_user_org_email", "users", ["organization_id", "email"])
    op.create_unique_constraint("uq_course_org_code", "courses", ["organization_id", "code"])
    op.create_index(
        "uq_user_org_roll_no", "users", ["organization_id", "roll_no"], unique=True,
        postgresql_where=sa.text("roll_no IS NOT NULL"), sqlite_where=sa.text("roll_no IS NOT NULL"),
    )
    if postgres:
        op.execute("ALTER TABLE organizations ENABLE ROW LEVEL SECURITY")


def downgrade():
    raise NotImplementedError("Merging colleges back into one is not supported.")
