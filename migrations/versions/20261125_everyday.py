"""Additional owned checking accounts, payments, goals and maturity reminders."""
from alembic import op
import sqlalchemy as sa

revision = "20261125_everyday"
down_revision = "20261124_audio_transcripts"
branch_labels = None
depends_on = None


def upgrade():
    for name, fields, constraints in [
        ("checking_accounts", [sa.Column("balance", sa.Integer(), nullable=False), sa.Column("version", sa.Integer(), nullable=False)], [sa.CheckConstraint("balance >= 0")]),
        ("cash_entries", [sa.Column("amount", sa.Integer(), nullable=False)], [sa.CheckConstraint("amount > 0")]),
        ("bill_invoices", [sa.Column("reference", sa.String(), nullable=False), sa.Column("amount", sa.Integer(), nullable=False), sa.Column("revision", sa.Integer(), nullable=False)], [sa.UniqueConstraint("owner", "reference"), sa.CheckConstraint("amount > 0")]),
        ("savings_goals", [sa.Column("balance", sa.Integer(), nullable=False), sa.Column("target", sa.Integer(), nullable=False), sa.Column("revision", sa.Integer(), nullable=False)], [sa.CheckConstraint("balance >= 0"), sa.CheckConstraint("target > 0")]),
        ("maturity_reminders", [sa.Column("deposit_id", sa.String(), sa.ForeignKey("term_deposits.id"), nullable=False), sa.Column("lead_days", sa.Integer(), nullable=False)], [sa.UniqueConstraint("deposit_id", "lead_days")]),
    ]:
        op.create_table(name, sa.Column("id", sa.String(), primary_key=True), sa.Column("owner", sa.String(), sa.ForeignKey("accounts.owner"), nullable=False), *fields, sa.Column("body", sa.JSON(), nullable=False), *constraints)
        op.create_index("ix_"+name+"_owner", name, ["owner"])
    op.create_index("ix_maturity_reminders_deposit_id", "maturity_reminders", ["deposit_id"])


def downgrade():
    for name in ["maturity_reminders", "savings_goals", "bill_invoices", "cash_entries", "checking_accounts"]:
        op.drop_table(name)
