"""Turn on row level security for every table in the public schema.

Supabase exposes the public schema through its REST API using the public "anon" key.
With RLS on and no policies, that key can read nothing. The Flask backend connects as the
database owner, which bypasses RLS, so the app itself is unaffected.
"""

from alembic import op


revision = "enable_rls_all"
down_revision = "add_verify_and_logo"
branch_labels = None
depends_on = None


def upgrade():
    if op.get_bind().dialect.name != "postgresql":
        return
    op.execute("""
        DO $$
        DECLARE t record;
        BEGIN
          FOR t IN SELECT tablename FROM pg_tables WHERE schemaname = 'public' LOOP
            EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY', t.tablename);
          END LOOP;
        END $$;
    """)


def downgrade():
    # Leaving RLS on is the safe state; nothing to undo.
    pass