"""Owned recipient favorites."""
from alembic import op
import sqlalchemy as sa

revision = "20261124_payees"
down_revision = "20261124_cards"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("payees", sa.Column("id", sa.String(), primary_key=True),
                    sa.Column("owner", sa.String(), sa.ForeignKey("accounts.owner"), nullable=False),
                    sa.Column("name", sa.String(), nullable=False), sa.Column("body", sa.JSON(), nullable=False),
                    sa.UniqueConstraint("owner", "name"))
    op.create_index("ix_payees_owner", "payees", ["owner"])


def downgrade():
    op.drop_index("ix_payees_owner", table_name="payees")
    op.drop_table("payees")
