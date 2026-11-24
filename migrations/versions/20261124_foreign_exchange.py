"""Owned demonstration currency balances and remittance drafts."""
from alembic import op
import sqlalchemy as sa

revision = "20261124_foreign_exchange"
down_revision = "20261124_attachments"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "foreign_accounts",
        sa.Column("owner", sa.String(), sa.ForeignKey("accounts.owner"), primary_key=True),
        sa.Column("currency", sa.String(), primary_key=True),
        sa.Column("balance_minor", sa.Integer(), nullable=False),
        sa.CheckConstraint("balance_minor >= 0"),
    )
    op.create_table(
        "remittance_drafts",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("owner", sa.String(), sa.ForeignKey("accounts.owner"), nullable=False),
        sa.Column("body", sa.JSON(), nullable=False),
    )
    op.create_index("ix_remittance_drafts_owner", "remittance_drafts", ["owner"])


def downgrade():
    op.drop_index("ix_remittance_drafts_owner", table_name="remittance_drafts")
    op.drop_table("remittance_drafts")
    op.drop_table("foreign_accounts")
