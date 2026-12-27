import math

from app.models.transfer import Transfer
from app.views.plan import PlanSchema
from app.views.transfer import TransferSchema
from sqlalchemy.orm import Session
from app.models.user import User
from sqlalchemy import select
import requests
from app.models.squad import Squad,Player
from fastapi import HTTPException
from app.services.algorithm.utils import encode_squad,create_players_dataframe,decode_decision_array
from app.services.algorithm.solver import Solver
from app.views.optimizerConstrains import (
    ChipRecommendation,
    ChipRecommendationRequest,
    ChipRecommendations,
    OptimizerConstrains,
)
from app.views.futureSquad import FutureSquadSchema
from app.views.futureTransfer import FutureTransferSchema
from app.views.player import PlayerSchema
from decimal import Decimal
from app.services.chips import (
    CHIP_NAMES,
    calculate_chip_status,
    get_used_chips,
    validate_planned_chips,
)
from app.repositories.playerRepository import (
    get_wildcard_purchase_prices,
    sync_player_prices,
)
from app.repositories.xminsOverrideRepository import get_overrides_for_gameweek
from app.services.miniLeagueService import get_mini_league_summary

def get_dream_team(db:Session,week):
    result = db.execute(select(Player).order_by(Player.id))
    players = result.scalars().all()
    df = create_players_dataframe(players, Squad())
    playersNum = len(players)
    solver=Solver(df,None,playersNum,1000,None,1,None)
    try:
        status,squad,team,captain,subs=solver.get_best_squad(week)
    except IndexError:
        raise HTTPException(status_code=400,detail="data for this week is not available")
    if status!=1:
        raise HTTPException(status_code=500,detail="Optimization failed")
    return decode_future_squad(db,team,captain,subs,playersNum,-1,week)

def optimize_squad(constrains:OptimizerConstrains,db:Session,user:User):
    squad_obj, _, players_num, df, current_squad = _prepare_optimization(
        constrains, db, user
    )
    first_gameweek = squad_obj.lastUpdate + 1
    last_gameweek = squad_obj.lastUpdate + constrains.weeks
    if any(
        gameweek < first_gameweek or gameweek > last_gameweek
        for gameweek in constrains.planned_chips
    ):
        raise HTTPException(
            status_code=422,
            detail="Planned chips must fall within the optimization horizon",
        )
    if constrains.planned_chips:
        try:
            used_chips = get_used_chips(squad_obj.id)
        except (requests.RequestException, ValueError, KeyError, TypeError) as error:
            raise HTTPException(
                status_code=503, detail="Unable to retrieve FPL chip history"
            ) from error
        try:
            validate_planned_chips(constrains.planned_chips, used_chips)
        except ValueError as error:
            raise HTTPException(status_code=422, detail=str(error)) from error

    rival_eo = constrains.rival_eo
    if (
        constrains.strategy_mode != "balanced"
        and rival_eo is None
        and constrains.league_id is not None
    ):
        try:
            rival_eo = get_mini_league_summary(
                constrains.league_id, user_entry_id=squad_obj.id
            )["rival_eo"]
        except (requests.RequestException, ValueError, KeyError, TypeError) as error:
            raise HTTPException(
                status_code=503, detail="Unable to retrieve Mini-League data"
            ) from error

    _, plan = _solve_prepared(
        constrains,
        squad_obj,
        players_num,
        df,
        current_squad,
        constrains.planned_chips,
        db,
        rival_eo=rival_eo,
    )
    for future_squad in plan.squads:
        future_squad.active_chip = constrains.planned_chips.get(
            future_squad.gameweek
        )
    return plan


def _prepare_optimization(constrains, db, user):
    squad_id=user.squad_id
    if squad_id is None:
        raise HTTPException(status_code=404,detail="User has no squad")

    result = db.execute(select(Squad).filter(Squad.id == squad_id))
    squad_obj = result.scalars().first()
    start_prices = sync_player_prices(db)
    result=db.execute(select(Player).order_by(Player.id))
    players=result.scalars().all()
    current_players = {player.id: player for player in squad_obj.players}
    for player_id, sell_price in constrains.sell_prices.items():
        player = current_players.get(player_id)
        if player is None or sell_price > player.price:
            raise HTTPException(
                status_code=422,
                detail=f"Invalid selling price for current squad player {player_id}",
            )
    wildcard_purchase_prices = get_wildcard_purchase_prices(
        squad_obj, set(constrains.sell_prices)
    )
    df=create_players_dataframe(
        players,
        squad_obj,
        constrains.sell_prices,
        start_prices,
        wildcard_purchase_prices,
    )
    df = apply_xmins_overrides(
        df,
        db,
        squad_obj.lastUpdate + 1,
        constrains.weeks,
        enabled=getattr(constrains, "use_xmins_overrides", True),
    )
    players_num=len(players)
    current_squad=encode_squad(players_num,squad_obj)
    return squad_obj, players, players_num, df, current_squad


def _forecast_value(values, index):
    try:
        value = float(values[index])
    except (IndexError, KeyError, TypeError, ValueError):
        try:
            value = float(values)
        except (TypeError, ValueError):
            return None
    return value if math.isfinite(value) else None


def apply_xmins_override_predictions(df, overrides, start_gw, weeks):
    if not overrides or "expectedPoints" not in df.columns:
        return df

    adjusted_df = df.copy()
    player_rows = {
        int(player_id): row for row, player_id in enumerate(adjusted_df.id)
    }
    for override in overrides:
        row = player_rows.get(override.player_id)
        if row is None:
            continue

        forecasts = list(adjusted_df.iloc[row]["expectedPoints"])
        last_offset = weeks if override.scope == "all_gws" else min(1, weeks)
        for offset in range(last_offset):
            prediction_index = start_gw - 1 + offset
            if prediction_index >= len(forecasts):
                continue

            if override.override_mins == 0:
                forecasts[prediction_index] = 0.0
                continue

            points_if_90 = None
            for column in ("pts_if_90", "without_xmins"):
                if column in adjusted_df.columns:
                    points_if_90 = _forecast_value(
                        adjusted_df.iloc[row][column], prediction_index
                    )
                    if points_if_90 is not None:
                        break
            if points_if_90 is not None:
                forecasts[prediction_index] = (
                    points_if_90 * override.override_mins / 90.0
                )
                continue

            base_points = float(forecasts[prediction_index])
            if "xMins" in adjusted_df.columns:
                base_mins = _forecast_value(
                    adjusted_df.iloc[row]["xMins"], prediction_index
                )
            elif "availability" in adjusted_df.columns:
                # Availability is a 0-100 chance, used as a fallback minutes estimate.
                base_mins = float(adjusted_df.iloc[row]["availability"]) * 0.9
            else:
                base_mins = 90.0
            safe_base_mins = max(base_mins or 0.0, 15.0)
            forecasts[prediction_index] = base_points * min(
                override.override_mins / safe_base_mins, 6.0
            )
        adjusted_df.at[adjusted_df.index[row], "expectedPoints"] = forecasts

    return adjusted_df


def apply_xmins_overrides(df, db, start_gw, weeks, enabled=True):
    if not enabled:
        return df
    overrides = get_overrides_for_gameweek(db, start_gw)
    return apply_xmins_override_predictions(df, overrides, start_gw, weeks)


def _solve_prepared(
    constrains,
    squad_obj,
    players_num,
    df,
    current_squad,
    planned_chips,
    db,
    build_plan=True,
    time_limit=5,
    gap_rel=0.01,
    rival_eo=None,
):
    solver=Solver(
        df,
        current_squad,
        players_num,
        squad_obj.transferBudget,
        squad_obj.freeTransfers,
        constrains.weeks,
        squad_obj.lastUpdate,
        planned_chips,
        time_limit=time_limit,
        gap_rel=gap_rel,
        ft_value=constrains.ft_value,
        bank_value=constrains.bank_value,
        max_transfers_per_gw=constrains.max_transfers_per_gw,
        strategy_mode=getattr(constrains, "strategy_mode", "balanced"),
        strategy_weight=getattr(constrains, "strategy_weight", 0.3),
        rival_eo=rival_eo if rival_eo is not None else getattr(
            constrains, "rival_eo", None
        ),
    )
    status, transfer_in, transfer_out, captain, subs, team, squad, free = (
        solver.solve(constrains.must_have,constrains.cant_have)
    )
    if status!=1:
        raise HTTPException(status_code=500,detail="Optimization failed, probably due to unfeasible constraints")
    plan = None
    if build_plan:
        plan = get_planSchema(
            db,
            squad_obj,
            team,
            transfer_in,
            transfer_out,
            captain,
            subs,
            constrains.weeks,
            solver.playerNum,
            squad_obj.lastUpdate,
            solver.player_ids,
            expected_points_by_player=dict(
                zip(solver.player_ids, solver.df.expectedPoints)
            ),
        )
    return solver, plan


def recommend_chips(
    constrains: ChipRecommendationRequest,
    db: Session,
    user: User,
    current_gw: int,
    used_chips,
) -> ChipRecommendations:
    squad_obj, _, players_num, df, current_squad = _prepare_optimization(
        constrains, db, user
    )
    first_gameweek = squad_obj.lastUpdate + 1
    if first_gameweek + constrains.weeks - 1 > 38:
        raise HTTPException(
            status_code=422,
            detail="Recommendation horizon must end by gameweek 38",
        )
    baseline_solver, _ = _solve_prepared(
        constrains,
        squad_obj,
        players_num,
        df,
        current_squad,
        {},
        db,
        build_plan=False,
        time_limit=3,
        gap_rel=0.02,
    )
    if baseline_solver.expected_points is None:
        raise HTTPException(status_code=500, detail="Optimization did not return a score")

    chip_status = calculate_chip_status(current_gw, used_chips)
    baseline_points = float(baseline_solver.expected_points)
    recommendations = []

    for week_offset in range(constrains.weeks):
        gameweek = first_gameweek + week_offset
        if not 1 <= gameweek <= 38:
            continue
        for chip in CHIP_NAMES:
            available_key = (
                "available_first_half" if gameweek <= 19 else "available_second_half"
            )
            if not chip_status[chip][available_key]:
                continue
            try:
                validate_planned_chips({gameweek: chip}, used_chips)
            except ValueError:
                continue

            solver, _ = _solve_prepared(
                constrains,
                squad_obj,
                players_num,
                df,
                current_squad,
                {gameweek: chip},
                db,
                build_plan=False,
                time_limit=3,
                gap_rel=0.02,
            )
            if solver.expected_points is None:
                raise HTTPException(
                    status_code=500, detail="Optimization did not return a score"
                )
            points = float(solver.expected_points)
            recommendations.append(
                ChipRecommendation(
                    chip=chip,
                    gameweek=gameweek,
                    expected_points=points,
                    gain_vs_baseline=points - baseline_points,
                )
            )

    recommendations.sort(
        key=lambda recommendation: (
            -recommendation.gain_vs_baseline,
            recommendation.gameweek,
            recommendation.chip,
        )
    )
    best_by_chip = {}
    for recommendation in recommendations:
        best_by_chip.setdefault(recommendation.chip, recommendation)
    return ChipRecommendations(
        baseline_expected_points=baseline_points,
        recommendations=recommendations,
        best_by_chip=best_by_chip,
    )


def decode_future_squad(
    db,
    team,
    captain,
    subs,
    playerNum,
    week,
    currentWeek,
    player_ids=None,
    expected_points_by_player=None,
):
    future_squad = FutureSquadSchema()
    future_squad.estimated_points = Decimal(0)
    future_squad.gameweek = currentWeek + week + 1
    fteam = decode_decision_array(team, playerNum, player_ids)
    f_player_obj = db.execute(select(Player).filter(Player.id.in_(fteam))).scalars().all()
    future_squad.team = [PlayerSchema.from_model(player) for player in f_player_obj]
    fsubs = decode_decision_array(subs, playerNum, player_ids)
    f_subs_obj = db.execute(select(Player).filter(Player.id.in_(fsubs))).scalars().all()
    future_squad.subs = [PlayerSchema.from_model(player) for player in f_subs_obj]
    fcaptain = decode_decision_array(captain, playerNum, player_ids)
    f_captain_obj = db.execute(select(Player).filter(Player.id.in_(fcaptain))).scalars().first()
    future_squad.captain = PlayerSchema.from_model(f_captain_obj)
    expected_points_by_player = expected_points_by_player or {}
    future_squad.estimated_points += sum(
        [
            expected_points_by_player.get(player.id, player.expectedPoints)[
                week + currentWeek
            ]
            for player in f_player_obj
        ]
    )
    future_squad.estimated_points += expected_points_by_player.get(
        f_captain_obj.id, f_captain_obj.expectedPoints
    )[week + currentWeek]
    return future_squad

def decode_future_transfer(
    db, transfer_in, transfer_out, playerNum, week, currentWeek, player_ids=None
):
    future_transfer = FutureTransferSchema()
    future_transfer.gameweek = currentWeek + week + 1
    f_transfer_in = decode_decision_array(transfer_in, playerNum, player_ids)
    f_transfer_in_obj = db.execute(select(Player).filter(Player.id.in_(f_transfer_in))).scalars().all()
    future_transfer.transfer_in = [PlayerSchema.from_model(tran_in) for tran_in in f_transfer_in_obj]

    f_transfer_out = decode_decision_array(transfer_out, playerNum, player_ids)
    f_transfer_out_obj = db.execute(select(Player).filter(Player.id.in_(f_transfer_out))).scalars().all()
    future_transfer.transfer_out = [PlayerSchema.from_model(tran_out) for tran_out in f_transfer_out_obj]
    return future_transfer

def get_planSchema(
    db,
    squad_obj,
    team,
    transfer_in,
    transfer_out,
    captain,
    subs,
    weeks,
    playerNum,
    currentWeek,
    player_ids=None,
    expected_points_by_player=None,
):
    plan=PlanSchema()
    plan.start_gameweek=squad_obj.lastUpdate+1
    plan.end_gameweek=squad_obj.lastUpdate+weeks
    plan.squads=[]
    plan.transfers=[]
    for week in range(weeks):

        future_squad = decode_future_squad(
            db,
            team[week],
            captain[week],
            subs[week],
            playerNum,
            week,
            currentWeek,
            player_ids,
            expected_points_by_player,
        )

        future_transfer = decode_future_transfer(
            db,
            transfer_in[week],
            transfer_out[week],
            playerNum,
            week,
            currentWeek,
            player_ids,
        )

        plan.squads.append(future_squad)
        plan.transfers.append(future_transfer)
    return plan





