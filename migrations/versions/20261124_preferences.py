"""Personal display/notification preferences and successful demo login history."""
from alembic import op
import sqlalchemy as sa

revision = "20261124_preferences"
down_revision = "20261124_payees"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("account_preferences", sa.Column("owner", sa.String(), sa.ForeignKey("accounts.owner"), primary_key=True), sa.Column("body", sa.JSON(), nullable=False))
    op.create_table("login_events", sa.Column("sequence", sa.Integer(), primary_key=True, autoincrement=True),
                    sa.Column("user_id", sa.String(), sa.ForeignKey("users.id"), nullable=False), sa.Column("body", sa.JSON(), nullable=False))
    op.create_index("ix_login_events_user_id", "login_events", ["user_id"])


def downgrade():
    op.drop_index("ix_login_events_user_id", table_name="login_events")
    op.drop_table("login_events")
    op.drop_table("account_preferences")
