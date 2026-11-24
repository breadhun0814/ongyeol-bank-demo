"""User-defined in-app financial alerts and deduplicated event history."""
from alembic import op
import sqlalchemy as sa

revision = "20261124_alerts"
down_revision = "20261124_annotations"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("notification_rules", sa.Column("id", sa.String(), primary_key=True),
                    sa.Column("owner", sa.String(), sa.ForeignKey("accounts.owner"), nullable=False),
                    sa.Column("revision", sa.Integer(), nullable=False), sa.Column("body", sa.JSON(), nullable=False))
    op.create_index("ix_notification_rules_owner", "notification_rules", ["owner"])
    op.create_table("notification_events", sa.Column("sequence", sa.Integer(), primary_key=True, autoincrement=True),
                    sa.Column("owner", sa.String(), sa.ForeignKey("accounts.owner"), nullable=False),
                    sa.Column("rule_id", sa.String(), sa.ForeignKey("notification_rules.id"), nullable=False),
                    sa.Column("source_key", sa.String(), nullable=False), sa.Column("body", sa.JSON(), nullable=False),
                    sa.UniqueConstraint("rule_id", "source_key"))
    op.create_index("ix_notification_events_owner", "notification_events", ["owner"])


def downgrade():
    op.drop_index("ix_notification_events_owner", table_name="notification_events")
    op.drop_table("notification_events")
    op.drop_index("ix_notification_rules_owner", table_name="notification_rules")
    op.drop_table("notification_rules")
