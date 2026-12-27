"""Add expected points without xMins to players."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "20261227_expected_points_without_xmins"
down_revision = "20261227_xmins_overrides"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "players",
        sa.Column(
            "expectedPointsWithoutXMins",
            postgresql.ARRAY(sa.Numeric(precision=4, scale=2)),
            nullable=True,
        ),
    )


def downgrade():
    op.drop_column("players", "expectedPointsWithoutXMins")
