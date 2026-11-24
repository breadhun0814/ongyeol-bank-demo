"""Virtual card controls, payments and audit history."""
from alembic import op
import sqlalchemy as sa

revision = "20261124_cards"
down_revision = "20261124_reconciliation"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("card_profiles", sa.Column("owner", sa.String(), sa.ForeignKey("accounts.owner"), primary_key=True),
                    sa.Column("daily_limit", sa.Integer(), nullable=False), sa.Column("revision", sa.Integer(), nullable=False),
                    sa.Column("body", sa.JSON(), nullable=False), sa.CheckConstraint("daily_limit > 0 AND daily_limit <= 10000000"))
    op.create_table("card_payments", sa.Column("id", sa.String(), primary_key=True),
                    sa.Column("owner", sa.String(), sa.ForeignKey("accounts.owner"), nullable=False),
                    sa.Column("amount", sa.Integer(), nullable=False), sa.Column("body", sa.JSON(), nullable=False), sa.CheckConstraint("amount > 0"))
    op.create_index("ix_card_payments_owner", "card_payments", ["owner"])
    op.create_table("card_events", sa.Column("sequence", sa.Integer(), primary_key=True, autoincrement=True),
                    sa.Column("owner", sa.String(), sa.ForeignKey("accounts.owner"), nullable=False), sa.Column("body", sa.JSON(), nullable=False))
    op.create_index("ix_card_events_owner", "card_events", ["owner"])


def downgrade():
    for table in ("card_events", "card_payments"):
        op.drop_index(f"ix_{table}_owner", table_name=table)
        op.drop_table(table)
    op.drop_table("card_profiles")
