from decimal import Decimal

import pandas as pd
from app.views.plan import PlanSchema, PlanSchemaList
from app.views.player import PlayerSchema
from fastapi import APIRouter,Depends
from  sqlalchemy.orm import Session
from fastapi import HTTPException

from app.utils.database import get_db
from app.repositories import planRepository
from app.repositories.xminsOverrideRepository import get_overrides_for_gameweek
from app.models.user import User
from app.controllers.auth.common import get_current_user
from app.services.xminsOverrideService import apply_xmins_overrides

router = APIRouter(prefix="/plan", tags=["plan"])

def _plan_response_with_xmins(plan_model, db: Session) -> PlanSchema:
    plan = PlanSchema.from_model(plan_model)
    if (
        plan.start_gameweek is None
        or plan.end_gameweek is None
        or plan.end_gameweek < plan.start_gameweek
    ):
        return plan

    overrides = get_overrides_for_gameweek(db, plan.start_gameweek)
    if not overrides:
        return plan

    player_models = {}
    for future_squad in plan_model.futureSquads:
        for player in [*future_squad.team, *future_squad.subs, future_squad.captain]:
            if player is not None:
                player_models[player.id] = player
    for future_transfer in plan_model.futureTransfers:
        for player in [*future_transfer.players_in, *future_transfer.players_out]:
            player_models[player.id] = player

    if not player_models:
        return plan

    player_df = pd.DataFrame.from_records(
        [player.to_dict() for player in player_models.values()]
    )
    adjusted_df = apply_xmins_overrides(
        player_df,
        overrides,
        plan.start_gameweek,
        plan.end_gameweek - plan.start_gameweek + 1,
        include_override_flag=True,
        gameweek_offset=plan.start_gameweek - 1,
    )
    adjusted_players = {
        int(row["id"]): (
            [Decimal(str(value)) for value in row["expectedPoints"]],
            bool(row["has_xmins_override"]),
        )
        for _, row in adjusted_df.iterrows()
    }

    for future_squad in plan.squads or []:
        players = [*(future_squad.team or []), *(future_squad.subs or [])]
        if future_squad.captain is not None:
            players.append(future_squad.captain)
        if future_squad.vice_captain is not None:
            players.append(future_squad.vice_captain)
        for player in players:
            if player.id in adjusted_players:
                player.expectedPoints, player.has_xmins_override = adjusted_players[
                    player.id
                ]
    for future_transfer in plan.transfers or []:
        for player in [
            *(future_transfer.transfer_in or []),
            *(future_transfer.transfer_out or []),
        ]:
            if player.id in adjusted_players:
                player.expectedPoints, player.has_xmins_override = adjusted_players[
                    player.id
                ]
    return plan

@router.get("/my_plans")
def get_user_plans(db: Session = Depends(get_db),user=Depends(get_current_user))->list[PlanSchemaList]:
    return planRepository.get_my_plans(db,user)
@router.post("/save")
def save_plan(plan:PlanSchema,db: Session = Depends(get_db),user=Depends(get_current_user))->PlanSchema:
    plan_mod=planRepository.save_plan(db,plan,user)
    return _plan_response_with_xmins(plan_mod, db)
@router.delete("/delete/{plan_id}")
def delete_plan(plan_id: int, db: Session = Depends(get_db),user=Depends(get_current_user))->None:
    planRepository.delete_plan(db,plan_id,user)
    return
@router.get("/get/{plan_id}")
def get_plan(plan_id: int, db: Session = Depends(get_db),user=Depends(get_current_user))->PlanSchema:
    plan_mod=planRepository.get_plan_by_id(db,plan_id,user)
    return _plan_response_with_xmins(plan_mod, db)

