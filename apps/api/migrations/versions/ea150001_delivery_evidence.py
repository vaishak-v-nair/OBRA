"""Persist accepted source and independently observed delivery milestones."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "ea150001"
down_revision = "da140001alpha"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("delivery_attempts", sa.Column("source", postgresql.JSONB(), nullable=True))
    op.add_column("delivery_events", sa.Column("details", postgresql.JSONB(), nullable=True))
    op.drop_constraint("delivery_event_kind", "delivery_events", type_="check")
    op.create_check_constraint(
        "delivery_event_kind",
        "delivery_events",
        "kind IN ('provider_reserved','code_received','qa_running','checks_passed','checks_failed',"
        "'failed','uncertain','generation_requested','files_materialized','execution_started',"
        "'execution_finished','qa_completed','download_verified')",
    )
    op.execute("""CREATE FUNCTION guard_delivery_source() RETURNS trigger LANGUAGE plpgsql AS $$
 BEGIN
 IF OLD.source IS NOT NULL AND OLD.source IS DISTINCT FROM NEW.source THEN
   RAISE EXCEPTION 'Accepted delivery source is immutable';
 END IF;
 IF OLD.source IS NULL AND NEW.source IS NOT NULL AND
    NOT (OLD.state='provider_reserved' AND NEW.state='code_received') THEN
   RAISE EXCEPTION 'Source acceptance requires its exact transition';
 END IF;
 RETURN NEW; END $$""")
    op.execute("""CREATE TRIGGER delivery_source_immutable BEFORE UPDATE ON delivery_attempts
 FOR EACH ROW EXECUTE FUNCTION guard_delivery_source()""")


def downgrade():
    raise RuntimeError("Delivery provenance is retained; no destructive downgrade is provided.")
