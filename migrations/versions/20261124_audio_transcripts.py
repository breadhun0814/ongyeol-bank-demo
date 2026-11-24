"""Owned local audio and transcript job records."""
from alembic import op
import sqlalchemy as sa

revision = "20261124_audio_transcripts"
down_revision = "20261124_foreign_exchange"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "audio_transcripts",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("owner", sa.String(), sa.ForeignKey("accounts.owner"), nullable=False),
        sa.Column("content", sa.LargeBinary(), nullable=False),
        sa.Column("body", sa.JSON(), nullable=False),
    )
    op.create_index("ix_audio_transcripts_owner", "audio_transcripts", ["owner"])


def downgrade():
    op.drop_index("ix_audio_transcripts_owner", table_name="audio_transcripts")
    op.drop_table("audio_transcripts")
