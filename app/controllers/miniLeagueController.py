import requests
from fastapi import APIRouter, HTTPException, Query

from app.services.miniLeagueService import get_mini_league_summary, get_user_leagues


router = APIRouter(prefix="/mini-league", tags=["mini-league"])


@router.get("/user/{entry_id}/leagues")
def get_user_classic_leagues(
    entry_id: int,
    private_only: bool = True,
) -> list[dict]:
    try:
        leagues = get_user_leagues(entry_id)
        return [
            league
            for league in leagues
            if not private_only or league["league_type"] == "x"
        ]
    except (requests.RequestException, ValueError, KeyError, TypeError) as error:
        raise HTTPException(
            status_code=503, detail="Unable to retrieve Mini-League data"
        ) from error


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
