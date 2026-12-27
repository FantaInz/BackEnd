from datetime import datetime, timezone

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Float,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.utils.database import Base


class XMinsOverride(Base):
    __tablename__ = "xmins_overrides"
    __table_args__ = (
        UniqueConstraint("player_id", "gameweek", name="uq_xmins_override_player_gw"),
        CheckConstraint(
            "override_mins >= 0 AND override_mins <= 90",
            name="ck_xmins_override_mins_range",
        ),
        CheckConstraint(
            "scope IN ('next_gw', 'all_gws')", name="ck_xmins_override_scope"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    player_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    gameweek: Mapped[int] = mapped_column(Integer, nullable=False)
    override_mins: Mapped[float] = mapped_column(Float, nullable=False)
    scope: Mapped[str] = mapped_column(
        String(16), nullable=False, default="next_gw", server_default="next_gw"
    )
    note: Mapped[str | None] = mapped_column(String, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )
