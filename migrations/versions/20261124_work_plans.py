"""Personal work plans and reusable template definitions."""
from alembic import op
import sqlalchemy as sa

revision = "20261124_work"
down_revision = "20261124_recurring"
branch_labels = None
depends_on = None


def upgrade():
    for table in ("work_plans", "work_templates"):
        op.create_table(table, sa.Column("id", sa.String(), primary_key=True),
                        sa.Column("user_id", sa.String(), sa.ForeignKey("users.id"), nullable=False),
                        sa.Column("revision", sa.Integer(), nullable=False), sa.Column("body", sa.JSON(), nullable=False))
        op.create_index(f"ix_{table}_user_id", table, ["user_id"])


def downgrade():
    for table in ("work_templates", "work_plans"):
        op.drop_index(f"ix_{table}_user_id", table_name=table)
        op.drop_table(table)
