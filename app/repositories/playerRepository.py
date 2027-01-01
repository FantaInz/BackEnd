from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
import logging
from app.views.user import UserSchemaCreate
from app.models.player import Player
from app.models.squad import Squad
from app.utils.passwords import get_password_hash
from app.utils.player_availability import parse_availability
from sqlalchemy.orm import Session
from fastapi import HTTPException
import requests

logger = logging.getLogger('uvicorn.error')
FPL_BOOTSTRAP_URL = "https://fantasy.premierleague.com/api/bootstrap-static/"
FPL_API_URL = "https://fantasy.premierleague.com/api/"


def sync_player_prices(db: Session):
    try:
        response = requests.get(FPL_BOOTSTRAP_URL, timeout=15)
        response.raise_for_status()
    except requests.RequestException as error:
        logger.warning(
            "Unable to retrieve current FPL player prices; using cached prices: %s",
            error,
        )
        return {}

    try:
        elements = response.json()["elements"]
    except (ValueError, KeyError, TypeError) as error:
        logger.warning(
            "Unable to read FPL player prices; using cached prices: %s", error
        )
        return {}
    prices = {int(element["id"]): int(element["now_cost"]) for element in elements}
    web_names = {
        int(element["id"]): element.get("web_name") or None for element in elements
    }
    availabilities = {
        int(element["id"]): parse_availability(element) for element in elements
    }
    start_prices = {}
    for element in elements:
        try:
            player_id = int(element["id"])
            start_prices[player_id] = (
                int(element["now_cost"]) - int(element["cost_change_start"])
            )
        except (KeyError, TypeError, ValueError):
            logger.warning(
                "FPL starting price is unavailable for player %s",
                element.get("id", "unknown"),
            )

    players = db.execute(select(Player)).scalars().all()
    missing_ids = {player.id for player in players} - prices.keys()
    if missing_ids:
        raise HTTPException(
            status_code=503, detail="Player database is out of sync with FPL"
        )

    for player in players:
        player.price = prices[player.id]
        player.web_name = web_names[player.id]
        player.availability = availabilities[player.id]
    db.commit()
    return start_prices


def get_wildcard_purchase_prices(
    squad: Squad, manually_priced_player_ids: set[int] | None = None
) -> dict[int, int]:
    transferred_player_ids = {transfer.inPlayerId for transfer in squad.transfers}
    player_ids = {
        player.id for player in squad.players
    } - transferred_player_ids - (manually_priced_player_ids or set())
    if not player_ids:
        return {}

    try:
        response = requests.get(
            f"{FPL_API_URL}entry/{squad.id}/history/", timeout=15
        )
        response.raise_for_status()
        history = response.json()
        wildcard_weeks = sorted(
            {
                int(chip["event"])
                for chip in history.get("chips", [])
                if chip.get("name") == "wildcard"
                and int(chip["event"]) <= squad.lastUpdate
            },
            reverse=True,
        )
    except (requests.RequestException, ValueError, KeyError, TypeError) as error:
        logger.warning(
            "Unable to retrieve wildcard history for squad %s: %s", squad.id, error
        )
        return {}

    wildcard_prices = {}
    unresolved_player_ids = player_ids.copy()
    for gameweek in wildcard_weeks:
        if gameweek <= 1 or not unresolved_player_ids:
            continue
        try:
            previous_response = requests.get(
                f"{FPL_API_URL}entry/{squad.id}/event/{gameweek - 1}/picks/",
                timeout=15,
            )
            previous_response.raise_for_status()
            current_response = requests.get(
                f"{FPL_API_URL}entry/{squad.id}/event/{gameweek}/picks/",
                timeout=15,
            )
            current_response.raise_for_status()
            previous_ids = {
                int(pick["element"]) for pick in previous_response.json()["picks"]
            }
            current_ids = {
                int(pick["element"]) for pick in current_response.json()["picks"]
            }
        except (requests.RequestException, ValueError, KeyError, TypeError) as error:
            logger.warning(
                "Unable to retrieve squad picks around wildcard GW%s for squad %s: %s",
                gameweek,
                squad.id,
                error,
            )
            continue

        added_player_ids = unresolved_player_ids & (current_ids - previous_ids)
        for player_id in added_player_ids:
            try:
                response = requests.get(
                    f"{FPL_API_URL}element-summary/{player_id}/", timeout=15
                )
                response.raise_for_status()
                player_history = response.json()["history"]
                wildcard_history = next(
                    entry
                    for entry in player_history
                    if int(entry["round"]) == gameweek
                )
                wildcard_prices[player_id] = int(wildcard_history["value"])
            except (
                requests.RequestException,
                ValueError,
                KeyError,
                TypeError,
                StopIteration,
            ) as error:
                logger.warning(
                    "Unable to retrieve wildcard purchase price for player %s in GW%s: %s",
                    player_id,
                    gameweek,
                    error,
                )
        unresolved_player_ids -= added_player_ids

    return wildcard_prices


def get_player_by_id(player_id: int, db: Session):
    result =db.execute(select(Player).filter(Player.id == player_id))
    player=result.scalars().first()
    return player

def search_players(db: Session, search):
    stmt=select(Player)
    if search.teams:
        stmt=stmt.filter(Player.team_id.in_(search.teams))
    if search.positions:
        stmt=stmt.filter(Player.position.in_(search.positions))
    if search.name:
        stmt=stmt.filter(Player.name.ilike(f"%{search.name}%"))
    if search.minPrice:
        stmt=stmt.filter(Player.price>=search.minPrice)
    if search.maxPrice:
        stmt=stmt.filter(Player.price<=search.maxPrice)

    if search.SortPoints:
        if search.SortPoints.expected:
            stmt=stmt.order_by(Player.expectedPoints[search.SortPoints.gameweek].desc() if search.SortPoints.order=="desc" else Player.expectedPoints[search.SortPoints.gameweek].asc())
        else:
            stmt=stmt.order_by(Player.points[search.SortPoints.gameweek].desc() if search.SortPoints.order=="desc" else Player.points[search.SortPoints.gameweek].asc())
    if search.sortTeam:
        stmt=stmt.order_by(Player.team_id.desc() if search.sortTeam=="desc" else Player.team_id.asc())

    if search.sortPosition:
        stmt=stmt.order_by(Player.position.desc() if search.sortPosition=="desc" else Player.position.asc())

    if search.sortName:
        stmt=stmt.order_by(Player.name.desc() if search.sortName=="desc" else Player.name.asc())
    result = db.execute(stmt)
    players=result.scalars().all()
    cnt=len(players)
    if search.sort_by:
        return players, cnt
    return players[search.pageNumber*search.pageSize:(search.pageNumber+1)*search.pageSize],cnt

def get_all_players( db: Session):
    result = db.execute(select(Player))
    return result.scalars().all()
def get_max_week(db:Session):
    result=db.execute(select(Player))
    return len(result.scalars().first().expectedPoints)