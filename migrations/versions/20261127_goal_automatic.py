"""Monthly goal saving approvals and immutable event history."""
from alembic import op
import sqlalchemy as sa

revision = "20261127_goal_automatic"
down_revision = "20261125_everyday"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("goal_auto_plans",
        sa.Column("goal_id", sa.String(), sa.ForeignKey("savings_goals.id"), primary_key=True),
        sa.Column("owner", sa.String(), sa.ForeignKey("accounts.owner"), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False), sa.Column("body", sa.JSON(), nullable=False))
    op.create_index("ix_goal_auto_plans_owner", "goal_auto_plans", ["owner"])
    op.create_table("goal_auto_events",
        sa.Column("sequence", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("goal_id", sa.String(), sa.ForeignKey("savings_goals.id"), nullable=False),
        sa.Column("owner", sa.String(), sa.ForeignKey("accounts.owner"), nullable=False),
        sa.Column("event_key", sa.String(), nullable=False), sa.Column("body", sa.JSON(), nullable=False),
        sa.UniqueConstraint("goal_id", "event_key"))
    op.create_index("ix_goal_auto_events_owner", "goal_auto_events", ["owner"])
    op.create_index("ix_goal_auto_events_goal_id", "goal_auto_events", ["goal_id"])


def downgrade():
    op.drop_table("goal_auto_events")
    op.drop_table("goal_auto_plans")
