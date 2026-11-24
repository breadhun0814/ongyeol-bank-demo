"""Versioned reconciliation rules and linked settlement corrections."""
from alembic import op
import sqlalchemy as sa

revision = "20261124_reconciliation"
down_revision = "20261124_work"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("reconciliation_rules", sa.Column("owner", sa.String(), sa.ForeignKey("organizations.owner"), primary_key=True),
                    sa.Column("revision", sa.Integer(), nullable=False), sa.Column("body", sa.JSON(), nullable=False))
    op.create_table("rule_changes", sa.Column("sequence", sa.Integer(), primary_key=True, autoincrement=True),
                    sa.Column("owner", sa.String(), sa.ForeignKey("organizations.owner"), nullable=False), sa.Column("body", sa.JSON(), nullable=False))
    op.create_index("ix_rule_changes_owner", "rule_changes", ["owner"])
    op.create_table("settlement_corrections", sa.Column("id", sa.String(), primary_key=True),
                    sa.Column("owner", sa.String(), sa.ForeignKey("organizations.owner"), nullable=False),
                    sa.Column("settlement_id", sa.String(), sa.ForeignKey("settlements.id"), nullable=False),
                    sa.Column("amount", sa.Integer(), nullable=False), sa.Column("body", sa.JSON(), nullable=False),
                    sa.UniqueConstraint("settlement_id"), sa.CheckConstraint("amount > 0"))
    op.create_index("ix_settlement_corrections_owner", "settlement_corrections", ["owner"])


def downgrade():
    op.drop_index("ix_settlement_corrections_owner", table_name="settlement_corrections")
    op.drop_table("settlement_corrections")
    op.drop_index("ix_rule_changes_owner", table_name="rule_changes")
    op.drop_table("rule_changes")
    op.drop_table("reconciliation_rules")
