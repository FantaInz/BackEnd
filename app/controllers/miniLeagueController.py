import requests
from fastapi import APIRouter, HTTPException, Query

from app.services.miniLeagueService import get_mini_league_summary


router = APIRouter(prefix="/mini-league", tags=["mini-league"])


@router.get("/{league_id}")
def get_mini_league(
    league_id: int,
    user_entry_id: int | None = None,
    max_rivals: int = Query(default=15, ge=1),
) -> dict:
    try:
        return get_mini_league_summary(
            league_id, user_entry_id=user_entry_id, max_rivals=max_rivals
        )
    except (requests.RequestException, ValueError, KeyError, TypeError) as error:
        raise HTTPException(
            status_code=503, detail="Unable to retrieve Mini-League data"
        ) from error
