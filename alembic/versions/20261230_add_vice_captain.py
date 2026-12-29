"""Add an optional vice-captain to future squads."""

from alembic import op


revision = "20261230_vice_captain"
down_revision = "20261227_pts_no_xmins"
branch_labels = None
depends_on = None


def upgrade():
    op.execute(
        'ALTER TABLE "futureSquads" ADD COLUMN IF NOT EXISTS '
        "vice_captain_id INTEGER REFERENCES players(id)"
    )


def downgrade():
    op.drop_column("futureSquads", "vice_captain_id")
