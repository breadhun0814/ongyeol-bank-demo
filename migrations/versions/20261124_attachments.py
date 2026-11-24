"""General inquiries and local, ticket-scoped attachments."""
from alembic import op
import sqlalchemy as sa

revision = "20261124_attachments"
down_revision = "20261124_alerts"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("tickets") as batch:
        batch.alter_column("transfer_id", existing_type=sa.String(), nullable=True)
    op.create_table("ticket_attachments", sa.Column("id", sa.String(), primary_key=True),
                    sa.Column("ticket_id", sa.String(), sa.ForeignKey("tickets.id"), nullable=False),
                    sa.Column("owner", sa.String(), sa.ForeignKey("accounts.owner"), nullable=False),
                    sa.Column("filename", sa.String(), nullable=False), sa.Column("content", sa.LargeBinary(), nullable=False),
                    sa.Column("body", sa.JSON(), nullable=False))
    op.create_index("ix_ticket_attachments_ticket_id", "ticket_attachments", ["ticket_id"])
    op.create_index("ix_ticket_attachments_owner", "ticket_attachments", ["owner"])


def downgrade():
    op.drop_index("ix_ticket_attachments_owner", table_name="ticket_attachments")
    op.drop_index("ix_ticket_attachments_ticket_id", table_name="ticket_attachments")
    op.drop_table("ticket_attachments")
    with op.batch_alter_table("tickets") as batch:
        batch.alter_column("transfer_id", existing_type=sa.String(), nullable=False)
