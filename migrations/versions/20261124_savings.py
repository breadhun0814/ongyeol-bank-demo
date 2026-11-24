"""Owned synthetic fixed deposits and immutable cash entries."""
from alembic import op
import sqlalchemy as sa

revision = "20261124_savings"
down_revision = "20261124_preferences"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("term_deposits", sa.Column("id", sa.String(), primary_key=True),
                    sa.Column("owner", sa.String(), sa.ForeignKey("accounts.owner"), nullable=False),
                    sa.Column("principal", sa.Integer(), nullable=False), sa.Column("revision", sa.Integer(), nullable=False),
                    sa.Column("body", sa.JSON(), nullable=False), sa.CheckConstraint("principal > 0"))
    op.create_index("ix_term_deposits_owner", "term_deposits", ["owner"])
    op.create_table("savings_entries", sa.Column("id", sa.String(), primary_key=True),
                    sa.Column("owner", sa.String(), sa.ForeignKey("accounts.owner"), nullable=False),
                    sa.Column("amount", sa.Integer(), nullable=False), sa.Column("body", sa.JSON(), nullable=False), sa.CheckConstraint("amount > 0"))
    op.create_index("ix_savings_entries_owner", "savings_entries", ["owner"])


def downgrade():
    op.drop_index("ix_savings_entries_owner", table_name="savings_entries")
    op.drop_table("savings_entries")
    op.drop_index("ix_term_deposits_owner", table_name="term_deposits")
    op.drop_table("term_deposits")
