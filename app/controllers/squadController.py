import requests

from app.views.futureSquad import FutureSquadSchema
from app.views.plan import PlanSchema
from app.views.player import PlayerSchema
from fastapi import APIRouter,Depends
from  sqlalchemy.orm import Session
from fastapi import HTTPException

from app.utils.database import get_db
from app.repositories import playerRepository,teamRepository,squadRepository
from app.views.squad import SquadSchema
from app.services.algorithm import algorithmService
from app.views.optimizerConstrains import (
    ChipRecommendationRequest,
    ChipRecommendations,
    OptimizerConstrains,
)
from app.models.user import User
from app.controllers.auth.common import get_current_user
from app.services import chips as chips_service

router = APIRouter(prefix="/squad", tags=["squad"])


@router.get("/update/{squad_id}")
def update_squad(squad_id: int, db: Session = Depends(get_db),user=Depends(get_current_user))->SquadSchema:
    squad= squadRepository.update_or_create_squad(squad_id,user, db)
    return SquadSchema.from_model(squad)

@router.post("/optimize")
def optimize_squad(constrains:OptimizerConstrains,db: Session = Depends(get_db),user=Depends(get_current_user))->PlanSchema:
    return algorithmService.optimize_squad(constrains,db,user)

@router.get("/dream_team/{week}")
def get_dream_team(week:int,db: Session = Depends(get_db))->FutureSquadSchema:
    return algorithmService.get_dream_team(db,week)

@router.get("/{team_id}/chips")
def get_chip_status(
    team_id: int, user=Depends(get_current_user)
) -> dict[str, chips_service.ChipStatus]:
    if user.squad_id is not None and user.squad_id != team_id:
        raise HTTPException(
            status_code=403, detail="User does not have access to this squad"
        )
    try:
        current_gw = chips_service.get_current_gameweek()
        used_chips = chips_service.get_used_chips(team_id)
    except (requests.RequestException, ValueError, KeyError, TypeError) as error:
        raise HTTPException(
            status_code=503, detail="Unable to retrieve FPL chip status"
        ) from error
    return chips_service.calculate_chip_status(current_gw, used_chips)


@router.post("/{team_id}/chip-recommendations")
def recommend_chips(
    team_id: int,
    constrains: ChipRecommendationRequest,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
) -> ChipRecommendations:
    if user.squad_id is not None and user.squad_id != team_id:
        raise HTTPException(
            status_code=403, detail="User does not have access to this squad"
        )
    try:
        current_gw = chips_service.get_current_gameweek()
        used_chips = chips_service.get_used_chips(team_id)
    except (requests.RequestException, ValueError, KeyError, TypeError) as error:
        raise HTTPException(
            status_code=503, detail="Unable to retrieve FPL chip status"
        ) from error
    return algorithmService.recommend_chips(
        constrains, db, user, current_gw, used_chips
    )

