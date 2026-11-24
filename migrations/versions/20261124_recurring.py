"""Owned recurring plans and immutable occurrence/change records."""
from alembic import op
import sqlalchemy as sa

revision = "20261124_recurring"
down_revision = "20261124_ai"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("recurring_plans", sa.Column("id", sa.String(), primary_key=True),
                    sa.Column("owner", sa.String(), sa.ForeignKey("accounts.owner"), nullable=False),
                    sa.Column("revision", sa.Integer(), nullable=False), sa.Column("body", sa.JSON(), nullable=False))
    op.create_index("ix_recurring_plans_owner", "recurring_plans", ["owner"])
    op.create_table("recurring_executions", sa.Column("id", sa.String(), primary_key=True),
                    sa.Column("plan_id", sa.String(), sa.ForeignKey("recurring_plans.id"), nullable=False),
                    sa.Column("occurrence", sa.Integer(), nullable=False), sa.Column("body", sa.JSON(), nullable=False),
                    sa.UniqueConstraint("plan_id", "occurrence"), sa.CheckConstraint("occurrence > 0"))
    op.create_index("ix_recurring_executions_plan_id", "recurring_executions", ["plan_id"])
    op.create_table("recurring_changes", sa.Column("sequence", sa.Integer(), primary_key=True, autoincrement=True),
                    sa.Column("plan_id", sa.String(), sa.ForeignKey("recurring_plans.id"), nullable=False),
                    sa.Column("body", sa.JSON(), nullable=False))
    op.create_index("ix_recurring_changes_plan_id", "recurring_changes", ["plan_id"])


def downgrade():
    for table, index in [("recurring_changes", "plan_id"), ("recurring_executions", "plan_id"), ("recurring_plans", "owner")]:
        op.drop_index(f"ix_{table}_{index}", table_name=table)
        op.drop_table(table)
