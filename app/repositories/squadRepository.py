import logging

from app.models.transfer import Transfer
from sqlalchemy.orm import Session
from sqlalchemy import select
import requests
from app.models.squad import Squad,Player
from fastapi import HTTPException
from app.utils.squadUpdate import get_transfers_info,calculate_free_transfers, update_transfers
from app.models.user import User
baseUrl="https://fantasy.premierleague.com/api/"
logger = logging.getLogger("uvicorn.error")


def get_live_points(gameweek: int) -> dict[int, int]:
    try:
        response = requests.get(
            f"{baseUrl}event/{gameweek}/live/", timeout=8
        )
        response.raise_for_status()
        payload = response.json()
        if not isinstance(payload, dict) or not isinstance(
            payload.get("elements"), list
        ):
            raise ValueError("Unexpected FPL live points response.")

        points_by_player = {}
        for element in payload["elements"]:
            if not isinstance(element, dict) or not isinstance(
                element.get("stats"), dict
            ):
                raise ValueError("Unexpected FPL live points element.")
            points_by_player[int(element["id"])] = int(
                element["stats"]["total_points"]
            )
        return points_by_player
    except (requests.RequestException, ValueError, KeyError, TypeError) as error:
        logger.warning(
            "Unable to retrieve live points for gameweek %s: %s",
            gameweek,
            error,
        )
        return {}


def calculate_actual_points(picks, live_points):
    return {
        pick["element"]: (
            live_points[pick["element"]] * max(pick.get("multiplier", 1), 1)
            if pick["element"] in live_points
            else None
        )
        for pick in picks
    }


def get_pick_captain_ids(picks):
    captain_id = next(
        (pick["element"] for pick in picks if pick.get("is_captain")), None
    )
    vice_captain_id = next(
        (pick["element"] for pick in picks if pick.get("is_vice_captain")), None
    )
    return captain_id, vice_captain_id


def update_or_create_squad(squad_id,user:User, db: Session):
    if user.squad_id is not None and user.squad_id!=squad_id:
        raise HTTPException(status_code=403, detail="User does not have access to this squad")
    result = db.execute(select(Squad).filter(Squad.id == squad_id))
    squad = result.scalars().first()
    if squad is None:
        doesnt_exist=True
        squad=Squad()
        squad.id = squad_id
        squad.transfers=[]
    else:
        doesnt_exist=False
    try:
        managerResponse = requests.get(baseUrl + "entry/" + str(squad_id) + "/").json()
        squad.name = managerResponse["name"]
    except:
        raise HTTPException(status_code=404, detail="Manager not found")
    gameweek = int(managerResponse["current_event"])
    squadResponse = requests.get(baseUrl + "entry/" + str(squad_id) + "/event/" + str(gameweek) + "/picks/").json()
    squad.transferBudget = squadResponse["entry_history"]["bank"]


    members = squadResponse["picks"]
    live_points = get_live_points(gameweek)
    squad.actual_points_by_id = calculate_actual_points(members, live_points)
    squad.actual_points_total = squadResponse["entry_history"].get("points")
    captain_id, vice_captain_id = get_pick_captain_ids(members)
    squad.players = []
    pick_positions = {}
    for member in members:
        if member["position"]!= 16:
            player = db.execute(select(Player).filter(Player.id == member["element"]))
            player = player.scalars().first()
            squad.players.append(player)
            pick_positions[player.id] = member["position"]


    transfersResponse = requests.get(baseUrl + "entry/" + str(squad_id) + "/transfers/").json()
    if doesnt_exist:
        last_update=0
    else:
        last_update = squad.lastUpdate
    transfers=update_transfers(transfersResponse,last_update)
    squad.transfers+=transfers
    squad.lastUpdate = gameweek

    infoList=get_transfers_info(squad_id,gameweek)
    squad.freeTransfers=calculate_free_transfers(infoList)
    user.squad_id=squad.id
    if doesnt_exist:
        db.add(squad)
    db.commit()
    db.refresh(user)
    db.refresh(squad)
    squad.pick_positions = pick_positions
    squad.captain_id = captain_id
    squad.vice_captain_id = vice_captain_id
    return squad




