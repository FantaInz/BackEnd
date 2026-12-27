from datetime import datetime, timezone

from sqlalchemy import and_, delete, or_, select
from sqlalchemy.orm import Session

from app.models.player import Player
from app.models.team import Team
from app.models.xminsOverride import XMinsOverride


def upsert_override(
    db: Session,
    player_id: int,
    gameweek: int,
    override_mins: float,
    scope: str,
    note: str | None,
) -> XMinsOverride:
    if not 0.0 <= override_mins <= 90.0:
        raise ValueError("override_mins must be between 0 and 90")

    override = db.execute(
        select(XMinsOverride).where(
            XMinsOverride.player_id == player_id,
            XMinsOverride.gameweek == gameweek,
        )
    ).scalar_one_or_none()
    if override is None:
        override = XMinsOverride(
            player_id=player_id,
            gameweek=gameweek,
            override_mins=override_mins,
            scope=scope,
            note=note,
        )
        db.add(override)
    else:
        override.override_mins = override_mins
        override.scope = scope
        override.note = note
        override.updated_at = datetime.now(timezone.utc)

    db.commit()
    db.refresh(override)
    return override


def get_overrides_for_gameweek(db: Session, gameweek: int) -> list[XMinsOverride]:
    """Return the newest override per player effective for this gameweek."""
    overrides = db.execute(
        select(XMinsOverride)
        .where(
            or_(
                XMinsOverride.gameweek == gameweek,
                and_(
                    XMinsOverride.gameweek < gameweek,
                    XMinsOverride.scope == "all_gws",
                ),
            )
        )
        .order_by(
            XMinsOverride.gameweek.desc(),
            XMinsOverride.player_id,
        )
    ).scalars().all()
    latest_by_player = {}
    for override in overrides:
        latest_by_player.setdefault(override.player_id, override)
    return sorted(latest_by_player.values(), key=lambda override: override.player_id)


def list_overrides_with_players(db: Session, gameweek: int) -> list[dict]:
    rows = db.execute(
        select(
            XMinsOverride,
            Player.name,
            Player.team_id,
            Team.name,
        )
        .outerjoin(Player, Player.id == XMinsOverride.player_id)
        .outerjoin(Team, Team.id == Player.team_id)
        .where(XMinsOverride.gameweek == gameweek)
        .order_by(XMinsOverride.player_id)
    ).all()
    return [
        {
            "id": override.id,
            "player_id": override.player_id,
            "gameweek": override.gameweek,
            "override_mins": override.override_mins,
            "scope": override.scope,
            "note": override.note,
            "updated_at": override.updated_at,
            "player_name": player_name,
            "team_id": team_id,
            "team_name": team_name,
        }
        for override, player_name, team_id, team_name in rows
    ]


def delete_override(db: Session, player_id: int, gameweek: int) -> bool:
    override = db.execute(
        select(XMinsOverride).where(
            XMinsOverride.player_id == player_id,
            XMinsOverride.gameweek == gameweek,
        )
    ).scalar_one_or_none()
    if override is None:
        return False
    db.delete(override)
    db.commit()
    return True


def clear_overrides(db: Session, gameweek: int) -> int:
    result = db.execute(
        delete(XMinsOverride).where(XMinsOverride.gameweek == gameweek)
    )
    db.commit()
    return result.rowcount or 0
