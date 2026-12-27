from app.views.player import PlayerSchema
from fastapi import APIRouter,Depends
from  sqlalchemy.orm import Session
from fastapi import HTTPException

from app.utils.database import get_db
from app.repositories import playerRepository
from app.services.algorithm import algorithmService
from app.models.user import User
from app.views.player import PlayerSchema, PlayerSearch,SearchResult
from app.controllers.auth.common import get_current_user
from websockets.http11 import Response
from decimal import Decimal
import pandas as pd

from app.repositories.xminsOverrideRepository import get_overrides_for_gameweek
from app.services.chips import get_current_gameweek
from app.services.xminsOverrideService import apply_xmins_overrides

router = APIRouter(prefix="/player", tags=["player"])

@router.post("/search")
def search_players(
    search: PlayerSearch,
    db: Session = Depends(get_db)
)->SearchResult:
    plyrs,cnt=playerRepository.search_players(db, search)
    current_gameweek = get_current_gameweek()
    overrides = get_overrides_for_gameweek(db, current_gameweek)
    player_df = pd.DataFrame.from_records(
        [{**player.to_dict(), "points": player.points} for player in plyrs]
    )
    fallback_df = None
    page_player_ids = {player.id for player in plyrs}
    if page_player_ids.intersection(
        override.player_id for override in overrides
    ):
        all_players = playerRepository.get_all_players(db)
        fallback_df = pd.DataFrame.from_records(
            [{**player.to_dict(), "points": player.points} for player in all_players]
        )
    prediction_weeks = (
        max(
            (len(forecasts) for forecasts in player_df.get("expectedPoints", [])),
            default=current_gameweek,
        )
        - current_gameweek
        + 1
    )
    adjusted_df = apply_xmins_overrides(
        player_df,
        overrides,
        current_gameweek,
        prediction_weeks,
        fallback_df=fallback_df,
        include_override_flag=True,
    )
    adjusted_players = {
        int(row["id"]): row
        for _, row in adjusted_df.iterrows()
    }
    res=SearchResult()
    res.players = []
    for player in plyrs:
        player_schema = PlayerSchema.from_model(player)
        adjusted_player = adjusted_players.get(player.id)
        if adjusted_player is not None:
            player_schema.expectedPoints = [
                Decimal(str(value))
                for value in adjusted_player["expectedPoints"]
            ]
            player_schema.has_xmins_override = bool(
                adjusted_player.get("has_xmins_override", False)
            )
        res.players.append(player_schema)
    res.totalPages=cnt//search.pageSize+1
    return res
@router.get("/count",response_model=int)
def get_player_count(
    db: Session = Depends(get_db),
    user=Depends(get_current_user)
):
    return len(playerRepository.get_all_players(db))
@router.get(("/maxWeek"),response_model=int)
def get_max_week(
    db: Session = Depends(get_db),
    user=Depends(get_current_user)
):
    return playerRepository.get_max_week(db)