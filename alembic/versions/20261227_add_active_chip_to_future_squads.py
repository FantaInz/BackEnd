"""Add active chip to future squads."""

from alembic import op
import sqlalchemy as sa


revision = "20261227_active_chip"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.execute(
        'ALTER TABLE "futureSquads" ADD COLUMN IF NOT EXISTS active_chip VARCHAR'
    )


def downgrade():
    op.drop_column("futureSquads", "active_chip")
