"""Add persistent xMins overrides."""

from alembic import op
import sqlalchemy as sa


revision = "20261227_xmins_overrides"
down_revision = "20261227_active_chip"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "xmins_overrides",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("player_id", sa.Integer(), nullable=False),
        sa.Column("gameweek", sa.Integer(), nullable=False),
        sa.Column("override_mins", sa.Float(), nullable=False),
        sa.Column(
            "scope",
            sa.String(length=16),
            server_default="next_gw",
            nullable=False,
        ),
        sa.Column("note", sa.String(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "override_mins >= 0 AND override_mins <= 90",
            name="ck_xmins_override_mins_range",
        ),
        sa.CheckConstraint(
            "scope IN ('next_gw', 'all_gws')", name="ck_xmins_override_scope"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "player_id", "gameweek", name="uq_xmins_override_player_gw"
        ),
    )
    op.create_index(
        op.f("ix_xmins_overrides_player_id"),
        "xmins_overrides",
        ["player_id"],
        unique=False,
    )


def downgrade():
    op.drop_index(op.f("ix_xmins_overrides_player_id"), table_name="xmins_overrides")
    op.drop_table("xmins_overrides")
