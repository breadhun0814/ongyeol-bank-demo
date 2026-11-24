"""Owner-scoped transaction labels, independent from original ledger amounts."""
from alembic import op
import sqlalchemy as sa

revision = "20261124_annotations"
down_revision = "20261124_savings"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("transaction_annotations", sa.Column("owner", sa.String(), sa.ForeignKey("accounts.owner"), primary_key=True),
                    sa.Column("source_key", sa.String(), primary_key=True), sa.Column("revision", sa.Integer(), nullable=False),
                    sa.Column("body", sa.JSON(), nullable=False))


def downgrade():
    op.drop_table("transaction_annotations")
