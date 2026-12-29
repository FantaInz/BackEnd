from app.models.transfer import Transfer
from app.views.plan import PlanSchema
from app.views.transfer import TransferSchema
from sqlalchemy.orm import Session
from app.models.user import User
from sqlalchemy import select
import requests
import pulp
from app.models.squad import Squad,Player
from fastapi import HTTPException
from app.services.algorithm.utils import (
    encode_squad, create_players_dataframe, decode_decision_array, select_vice_captain,
)
from app.services.algorithm.solver import Solver
from app.views.optimizerConstrains import (
    ChipRecommendation,
    ChipRecommendationRequest,
    ChipRecommendations,
    OptimizerConstrains,
    SensitivityAnalysisRequest,
    SensitivityAnalysisResponse,
)
from app.views.futureSquad import FutureSquadSchema
from app.views.futureTransfer import FutureTransferSchema
from app.views.player import PlayerSchema
from decimal import Decimal
import random
import statistics
import logging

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
from app.services.miniLeagueService import (
    get_mini_league_eo,
    get_mini_league_summary,
)
from app.services.xminsOverrideService import (
    apply_xmins_overrides as apply_xmins_override_predictions,
)

OPTIMIZATION_FAILED_DETAIL = (
    "Nie można znaleźć rozwiązania spełniającego wszystkie ograniczenia "
    "(sprawdź must-have, budżet, limity transferów i maks. 3 graczy z jednego klubu)."
)
logger = logging.getLogger("uvicorn.error")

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
    if status != pulp.LpStatusOptimal:
        raise HTTPException(status_code=400, detail=OPTIMIZATION_FAILED_DETAIL)
    future_squad = decode_future_squad(db,team,captain,subs,playersNum,-1,week)
    # FPL bench order: goalkeeper, then outfield players from strongest.
    future_squad.subs.sort(
        key=lambda player: (
            player.position != "Goalkeeper",
            -player.expectedPoints[week - 1],
        )
    )
    return future_squad

def optimize_squad(constrains:OptimizerConstrains,db:Session,user:User):
    squad_obj, _, players_num, df, current_squad = _prepare_optimization(
        constrains, db, user
    )
    _validate_planned_chips(constrains, squad_obj)
    rival_eo = _get_rival_eo(constrains, squad_obj)
    ml_eo = _get_ml_eo(constrains, squad_obj)

    _, plan = _solve_prepared(
        constrains,
        squad_obj,
        players_num,
        df,
        current_squad,
        constrains.planned_chips,
        db,
        rival_eo=rival_eo,
        ml_eo=ml_eo,
    )
    for future_squad in plan.squads:
        future_squad.active_chip = constrains.planned_chips.get(
            future_squad.gameweek
        )
    return plan


def _validate_planned_chips(constrains, squad_obj):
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


def _get_rival_eo(constrains, squad_obj):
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
    return rival_eo


def _get_ml_eo(constrains, squad_obj):
    if constrains.differential_weight <= 0:
        return None
    if constrains.mini_league_id is None:
        raise HTTPException(
            status_code=400,
            detail="Podaj mini_league_id, aby użyć trybu Differential.",
        )
    return get_mini_league_eo(
        constrains.mini_league_id,
        top_n=constrains.mini_league_top_n,
        exclude_entry_id=squad_obj.id,
    )


def run_sensitivity_analysis(
    constrains: SensitivityAnalysisRequest,
    db: Session,
    user: User,
) -> SensitivityAnalysisResponse:
    squad_obj, _, players_num, df, current_squad = _prepare_optimization(
        constrains, db, user
    )
    _validate_planned_chips(constrains, squad_obj)
    rival_eo = _get_rival_eo(constrains, squad_obj)
    ml_eo = _get_ml_eo(constrains, squad_obj)
    start_gw = squad_obj.lastUpdate + 1

    baseline_solver, _ = _solve_prepared(
        constrains,
        squad_obj,
        players_num,
        df,
        current_squad,
        constrains.planned_chips,
        db,
        build_plan=False,
        time_limit=2,
        gap_rel=0.02,
        rival_eo=rival_eo,
        ml_eo=ml_eo,
    )
    if baseline_solver.expected_points is None:
        raise HTTPException(status_code=500, detail="Optimization did not return a score")

    rng = random.Random(constrains.seed)
    names = {
        int(row.id): str(row.name)
        for row in df.itertuples(index=False)
    }
    captain_counts = {}
    transfer_in_counts = {}
    transfer_out_counts = {}
    starting_xi_counts = {}
    points = []

    for _ in range(constrains.n_runs):
        perturbed_df = df.copy(deep=True)
        perturbed_df["expectedPoints"] = [
            [
                float(value)
                * rng.uniform(1 - constrains.noise_pct, 1 + constrains.noise_pct)
                for value in forecasts
            ]
            for forecasts in df["expectedPoints"]
        ]
        solver, _, decisions = _solve_prepared(
            constrains,
            squad_obj,
            players_num,
            perturbed_df,
            current_squad,
            constrains.planned_chips,
            db,
            build_plan=False,
            time_limit=2,
            gap_rel=0.02,
            rival_eo=rival_eo,
            ml_eo=ml_eo,
            return_decisions=True,
        )
        if solver.expected_points is None:
            raise HTTPException(
                status_code=500, detail="Optimization did not return a score"
            )
        points.append(float(solver.expected_points))

        player_ids = solver.player_ids
        captain_ids = decode_decision_array(
            decisions["captain"][0], len(player_ids), player_ids
        )
        transfer_in_ids = decode_decision_array(
            decisions["transfer_in"][0], len(player_ids), player_ids
        )
        transfer_out_ids = decode_decision_array(
            decisions["transfer_out"][0], len(player_ids), player_ids
        )
        starting_xi_ids = decode_decision_array(
            decisions["team"][0], len(player_ids), player_ids
        )
        _increment_counts(captain_counts, captain_ids)
        _increment_counts(transfer_in_counts, transfer_in_ids)
        _increment_counts(transfer_out_counts, transfer_out_ids)
        _increment_counts(starting_xi_counts, starting_xi_ids)

    return SensitivityAnalysisResponse(
        start_gw=start_gw,
        captain_stability=_build_stability(captain_counts, names, constrains.n_runs),
        transfers_in_stability=_build_stability(
            transfer_in_counts, names, constrains.n_runs
        ),
        transfers_out_stability=_build_stability(
            transfer_out_counts, names, constrains.n_runs
        ),
        starting_xi_stability=_build_stability(
            starting_xi_counts, names, constrains.n_runs
        ),
        objective_summary={
            "baseline_points": float(baseline_solver.expected_points),
            "mean_points": statistics.fmean(points),
            "min_points": min(points),
            "max_points": max(points),
            "std_points": statistics.pstdev(points),
        },
        n_runs=constrains.n_runs,
        noise_pct=constrains.noise_pct,
    )


def _increment_counts(counts, player_ids):
    for player_id in player_ids:
        counts[player_id] = counts.get(player_id, 0) + 1


def _build_stability(counts, names, n_runs):
    return [
        {
            "player_id": player_id,
            "name": names[player_id],
            "count": count,
            "frequency": count / n_runs,
        }
        for player_id, count in sorted(
            counts.items(), key=lambda item: (-item[1], item[0])
        )
    ]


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
    use_xmins_overrides = getattr(constrains, "use_xmins_overrides", True)
    overrides = (
        get_overrides_for_gameweek(db, squad_obj.lastUpdate + 1)
        if use_xmins_overrides
        else []
    )
    df = apply_xmins_overrides(
        df,
        db,
        squad_obj.lastUpdate + 1,
        constrains.weeks,
        enabled=use_xmins_overrides,
        overrides=overrides,
    )
    players_num=len(players)
    current_squad=encode_squad(players_num,squad_obj)
    return squad_obj, players, players_num, df, current_squad


def apply_xmins_overrides(
    df, db, start_gw, weeks, enabled=True, overrides=None
):
    if not enabled:
        return df
    active_overrides = (
        overrides
        if overrides is not None
        else get_overrides_for_gameweek(db, start_gw)
    )
    return apply_xmins_override_predictions(
        df, active_overrides, start_gw, weeks, gameweek_offset=start_gw - 1
    )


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
    return_decisions=False,
    ml_eo=None,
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
        excluded_teams=getattr(constrains, "excluded_teams", None),
        differential_weight=getattr(constrains, "differential_weight", 0.0),
        ml_eo=ml_eo,
    )
    status, transfer_in, transfer_out, captain, subs, team, squad, free = (
        solver.solve(constrains.must_have,constrains.cant_have)
    )
    if status != pulp.LpStatusOptimal:
        raise HTTPException(status_code=400, detail=OPTIMIZATION_FAILED_DETAIL)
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
    if return_decisions:
        return solver, plan, {
            "transfer_in": transfer_in,
            "transfer_out": transfer_out,
            "captain": captain,
            "team": team,
        }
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
    future_squad.team = [
        _player_schema_with_expected_points(player, expected_points_by_player)
        for player in f_player_obj
    ]
    fsubs = decode_decision_array(subs, playerNum, player_ids)
    f_subs_obj = db.execute(select(Player).filter(Player.id.in_(fsubs))).scalars().all()
    future_squad.subs = [
        _player_schema_with_expected_points(player, expected_points_by_player)
        for player in f_subs_obj
    ]
    fcaptain = decode_decision_array(captain, playerNum, player_ids)
    f_captain_obj = db.execute(select(Player).filter(Player.id.in_(fcaptain))).scalars().first()
    expected_points_by_player = expected_points_by_player or {}
    future_squad.captain = _player_schema_with_expected_points(
        f_captain_obj, expected_points_by_player
    )
    vice_captain = select_vice_captain(
        f_player_obj, f_captain_obj, future_squad.gameweek,
        expected_points_by_player=expected_points_by_player,
    )
    future_squad.vice_captain = _player_schema_with_expected_points(
        vice_captain, expected_points_by_player
    )
    future_squad.estimated_points += sum(
        [
            Decimal(
                str(
                    expected_points_by_player.get(
                        player.id, player.expectedPoints
                    )[week + currentWeek]
                )
            )
            for player in f_player_obj
        ]
    )
    future_squad.estimated_points += Decimal(
        str(
            expected_points_by_player.get(
                f_captain_obj.id, f_captain_obj.expectedPoints
            )[week + currentWeek]
        )
    )
    return future_squad

def decode_future_transfer(
    db,
    transfer_in,
    transfer_out,
    playerNum,
    week,
    currentWeek,
    player_ids=None,
    expected_points_by_player=None,
):
    future_transfer = FutureTransferSchema()
    future_transfer.gameweek = currentWeek + week + 1
    f_transfer_in = decode_decision_array(transfer_in, playerNum, player_ids)
    f_transfer_out = decode_decision_array(transfer_out, playerNum, player_ids)
    overlap = set(f_transfer_in) & set(f_transfer_out)
    if overlap:
        logger.warning(
            "Removing simultaneous purchases and sales in gameweek %s for players %s",
            future_transfer.gameweek,
            sorted(overlap),
        )
        f_transfer_in = [player_id for player_id in f_transfer_in if player_id not in overlap]
        f_transfer_out = [player_id for player_id in f_transfer_out if player_id not in overlap]
    f_transfer_in_obj = db.execute(select(Player).filter(Player.id.in_(f_transfer_in))).scalars().all()
    future_transfer.transfer_in = [
        _player_schema_with_expected_points(tran_in, expected_points_by_player)
        for tran_in in f_transfer_in_obj
    ]

    f_transfer_out_obj = db.execute(select(Player).filter(Player.id.in_(f_transfer_out))).scalars().all()
    future_transfer.transfer_out = [
        _player_schema_with_expected_points(tran_out, expected_points_by_player)
        for tran_out in f_transfer_out_obj
    ]
    return future_transfer

def _player_schema_with_expected_points(player, expected_points_by_player):
    player_schema = PlayerSchema.from_model(player)
    forecasts = (expected_points_by_player or {}).get(player.id)
    if forecasts is not None:
        player_schema.expectedPoints = [Decimal(str(value)) for value in forecasts]
    return player_schema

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
            expected_points_by_player,
        )

        plan.squads.append(future_squad)
        plan.transfers.append(future_transfer)
    return plan





