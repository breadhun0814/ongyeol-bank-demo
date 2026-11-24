"""Owned local AI workflows; graph checkpoints use a separate SQLite file."""
from alembic import op
import sqlalchemy as sa

revision = "20261124_ai"
down_revision = "78d257c70005"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("ai_workflows",
                    sa.Column("id", sa.String(), primary_key=True),
                    sa.Column("user_id", sa.String(), sa.ForeignKey("users.id"), nullable=False),
                    sa.Column("request_id", sa.String(), nullable=False),
                    sa.Column("status", sa.String(), nullable=False),
                    sa.Column("body", sa.JSON(), nullable=False),
                    sa.UniqueConstraint("user_id", "request_id"))
    op.create_index("ix_ai_workflows_user_id", "ai_workflows", ["user_id"])


def downgrade():
    op.drop_index("ix_ai_workflows_user_id", table_name="ai_workflows")
    op.drop_table("ai_workflows")
