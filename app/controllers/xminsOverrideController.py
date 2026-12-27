import requests
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.controllers.auth.common import get_current_user
from app.repositories import xminsOverrideRepository
from app.services import chips as chips_service
from app.utils.database import get_db
from app.views.xminsOverride import XMinsOverrideRead, XMinsOverrideUpsert


router = APIRouter(prefix="/admin/xmins-overrides", tags=["xmins-overrides"])


def _resolve_gameweek(gameweek: int | None) -> int:
    if gameweek is not None:
        return gameweek
    try:
        return chips_service.get_current_gameweek()
    except (requests.RequestException, ValueError, KeyError, TypeError) as error:
        raise HTTPException(
            status_code=503, detail="Unable to determine the current gameweek"
        ) from error


@router.get(
    "", response_model=list[XMinsOverrideRead], dependencies=[Depends(get_current_user)]
)
def get_xmins_overrides(
    gameweek: int | None = Query(default=None, ge=1, le=38),
    db: Session = Depends(get_db),
) -> list[dict]:
    return xminsOverrideRepository.list_overrides_with_players(
        db, _resolve_gameweek(gameweek)
    )


@router.put(
    "/{player_id}",
    response_model=XMinsOverrideRead,
    dependencies=[Depends(get_current_user)],
)
def put_xmins_override(
    player_id: int,
    payload: XMinsOverrideUpsert,
    db: Session = Depends(get_db),
) -> dict:
    override = xminsOverrideRepository.upsert_override(
        db,
        player_id,
        _resolve_gameweek(payload.gameweek),
        payload.override_mins,
        payload.scope,
        payload.note,
    )
    player_row = xminsOverrideRepository.list_overrides_with_players(
        db, override.gameweek
    )
    return next(row for row in player_row if row["player_id"] == player_id)


@router.delete("/{player_id}", dependencies=[Depends(get_current_user)])
def delete_xmins_override(
    player_id: int,
    gameweek: int | None = Query(default=None, ge=1, le=38),
    db: Session = Depends(get_db),
) -> dict[str, bool]:
    resolved_gameweek = _resolve_gameweek(gameweek)
    if not xminsOverrideRepository.delete_override(db, player_id, resolved_gameweek):
        raise HTTPException(status_code=404, detail="xMins override not found")
    return {"deleted": True}


@router.delete("", dependencies=[Depends(get_current_user)])
def clear_xmins_overrides(
    gameweek: int | None = Query(default=None, ge=1, le=38),
    db: Session = Depends(get_db),
) -> dict[str, int]:
    return {
        "deleted": xminsOverrideRepository.clear_overrides(
            db, _resolve_gameweek(gameweek)
        )
    }
