from decimal import Decimal
from types import SimpleNamespace

import pandas as pd
import pulp
from fastapi import HTTPException

from app.models.player import Player
from app.models.squad import Squad
from app.models.team import Team
from app.services.algorithm.utils import create_players_dataframe,encode_squad,select_vice_captain
from app.services.algorithm.solver import Solver
from app.models.transfer import Transfer
from app.views.optimizerConstrains import (
    ChipRecommendationRequest,
    OptimizerConstrains,
    SensitivityAnalysisRequest,
)
from app.services import miniLeagueService
from app.services.algorithm import algorithmService
from app.controllers import planController
from app.repositories import planRepository
from app.views.futureSquad import FutureSquadSchema
from app.views.plan import PlanSchema
from app.views.player import PlayerSchema
import pytest


def dummy_data_init():
    players = []
    player = Player(id=1, name="sth", position=1, price=5, points=[1, 2, 3, 4, 5],
                    expectedPoints=[Decimal(1), Decimal(1)],team_id=1, availability=1)
    players.append(player)
    player = Player(id=2, name="sth", position=1, price=5, points=[1, 2, 3, 4, 5],
                    expectedPoints=[Decimal(1), Decimal(1)],team_id=1, availability=1)
    players.append(player)
    player = Player(id=3, name="sth", position=2, price=5, points=[1, 2, 3, 4, 5],
                    expectedPoints=[Decimal(1), Decimal(1)],team_id=1, availability=1)
    players.append(player)
    player = Player(id=4, name="sth", position=2, price=5, points=[1, 2, 3, 4, 5],
                    expectedPoints=[Decimal(1), Decimal(1)],team_id=2, availability=1)
    players.append(player)
    player = Player(id=5, name="sth", position=2, price=5, points=[1, 2, 3, 4, 5],
                    expectedPoints=[Decimal(1), Decimal(1)],team_id=2, availability=1)
    players.append(player)
    player = Player(id=6, name="sth", position=2, price=5, points=[1, 2, 3, 4, 5],
                    expectedPoints=[Decimal(1), Decimal(1)],team_id=2, availability=1)
    players.append(player)
    player = Player(id=7, name="sth", position=2, price=5, points=[1, 2, 3, 4, 5],
                    expectedPoints=[Decimal(1), Decimal(1)],team_id=3, availability=1)
    players.append(player)
    player = Player(id=8, name="sth", position=3, price=5, points=[1, 2, 3, 4, 5],
                    expectedPoints=[Decimal(1), Decimal(1)],team_id=3, availability=1)
    players.append(player)
    player = Player(id=9, name="sth", position=3, price=5, points=[1, 2, 3, 4, 5],
                    expectedPoints=[Decimal(1), Decimal(1)],team_id=3, availability=1)
    players.append(player)
    player = Player(id=10, name="sth", position=3, price=5, points=[1, 2, 3, 4, 5],
                    expectedPoints=[Decimal(1), Decimal(1)],team_id=4, availability=1)
    players.append(player)
    player = Player(id=11, name="sth", position=3, price=5, points=[1, 2, 3, 4, 5],
                    expectedPoints=[Decimal(1), Decimal(1)],team_id=4, availability=1)
    players.append(player)
    player = Player(id=12, name="sth", position=3, price=5, points=[1, 2, 3, 4, 5],
                    expectedPoints=[Decimal(1), Decimal(1)],team_id=4, availability=1)
    players.append(player)
    player = Player(id=13, name="sth", position=4, price=5, points=[1, 2, 3, 4, 5],
                    expectedPoints=[Decimal(1), Decimal(1)],team_id=5, availability=1)
    players.append(player)
    player = Player(id=14, name="sth", position=4, price=5, points=[1, 2, 3, 4, 5],
                    expectedPoints=[Decimal(1), Decimal(1)],team_id=5, availability=1)
    players.append(player)
    player = Player(id=15, name="sth", position=4, price=5, points=[1, 2, 3, 4, 5],
                    expectedPoints=[Decimal(1), Decimal(1)],team_id=5, availability=1)
    players.append(player)
    return players


def test_alg_increase_points():
    squad=Squad()
    squad.players=dummy_data_init()
    players=dummy_data_init()
    strong_player=Player(id=16, name="strong", position=1, price=5, points=[1, 2, 3, 4, 5],
                         expectedPoints=[Decimal(2), Decimal(2)],team_id=6, availability=1)
    players.append(strong_player)
    df=create_players_dataframe(players,squad)
    current_squad=encode_squad(16,squad)

    solver=Solver(df,current_squad,16,100,1,1,0)
    status, transfer_in, transfer_out, captain, subs, team, squad, free= solver.solve()

    assert status==1
    assert transfer_in[0][15].value()==1
    assert squad[0][15].value()==1

def test_alg_decrease_points():
    squad=Squad()
    squad.players=dummy_data_init()
    players=dummy_data_init()
    weak_player=Player(id=16, name="weak", position=1, price=5, points=[1, 2, 3, 4, 5],
                         expectedPoints=[Decimal(0), Decimal(0)],team_id=6, availability=1)
    players.append(weak_player)
    df=create_players_dataframe(players,squad)
    current_squad=encode_squad(16,squad)

    solver=Solver(df,current_squad,16,100,1,1,0)
    status, transfer_in, transfer_out, captain, subs, team, squad, free= solver.solve()

    assert status==1
    assert transfer_in[0][15].value()==0
    assert squad[0][15].value()==0


def test_alg_keep_pentalty():
    squad=Squad()
    squad.players=dummy_data_init()
    players=dummy_data_init()
    player1=Player(id=16, name="pl1", position=1, price=5, points=[1, 2, 3, 4, 5],
                         expectedPoints=[Decimal(3), Decimal(0)],team_id=6, availability=1)

    player2=Player(id=17, name="pl2", position=2, price=5, points=[1, 2, 3, 4, 5],
                         expectedPoints=[Decimal(3), Decimal(0)],team_id=7, availability=1)
    players.append(player1)
    players.append(player2)
    df=create_players_dataframe(players,squad)
    current_squad=encode_squad(17,squad)

    solver=Solver(df,current_squad,17,100,1,1,0)
    status, transfer_in, transfer_out, captain, subs, team, squad, free= solver.solve()

    assert status==1
    assert transfer_in[0][15].value()+transfer_in[0][16].value()==1
    assert squad[0][15].value()+squad[0][16].value()==1


def test_alg_wont_go_over_budget():
    squad = Squad()
    squad.players = dummy_data_init()
    players = dummy_data_init()
    expensive = Player(id=16, name="expensive", position=1, price=12, points=[1, 2, 3, 4, 5],
                     expectedPoints=[Decimal(3), Decimal(0)],team_id=6, availability=1)
    players.append(expensive)
    df = create_players_dataframe(players, squad)
    current_squad = encode_squad(16, squad)

    solver = Solver(df, current_squad, 16, 5, 1, 1,0)
    status, transfer_in, transfer_out, captain, subs, team, squad, free = solver.solve()

    for i,el in enumerate(transfer_out[0]):
        if el.value()!=0:
            print(i,el.value())

    assert status == 1
    assert transfer_in[0][15].value() == 0
    assert squad[0][15].value() == 0

def test_solver_transfer_spend_never_exceeds_bank_to_one_tenth():
    squad=Squad()
    squad.players=dummy_data_init()
    for player in squad.players:
        player.price=50
    squad.transfers=[
        Transfer(gameWeek=0,inPlayerId=player_id,outPlayerId=1,inPlayerPrice=50,outPlayerPrice=50)
        for player_id in (3,4,5)
    ]
    players=dummy_data_init()
    for player in players:
        player.price=50
        player.expectedPoints=[Decimal(0),Decimal(0)]
    for player_id in range(16,19):
        players.append(Player(id=player_id,name=f"expensive-{player_id}",position=2,price=51,
                              points=[1,2,3,4,5],expectedPoints=[Decimal(10),Decimal(10)],
                              team_id=player_id-9,availability=1))

    df=create_players_dataframe(players,squad)
    current_squad=encode_squad(len(players),squad)
    bank=2
    solver=Solver(df,current_squad,len(players),bank,3,1,0)
    status,transfer_in,transfer_out,*_=solver.solve()

    cost_in=sum(
        round(decision.value())*price
        for decision,price in zip(transfer_in[0],df.buy_price)
    )
    sell_out=sum(
        round(decision.value())*price
        for decision,price in zip(transfer_out[0],df.sell_price)
    )
    assert status==1
    assert cost_in-sell_out<=bank
    assert cost_in-sell_out==2
    assert sum(round(decision.value()) for decision in transfer_in[0][15:18])==2


def test_solver_rejects_three_transfers_over_budget_with_tavernier_sell_price():
    current_ids=list(range(1,16))
    positions={
        2:1,3:1,
        4:2,5:2,6:2,7:2,8:2,
        1:3,9:3,10:3,11:3,12:3,
        13:4,14:4,15:4,
    }
    players=[
        Player(
            id=player_id,
            name="Tavernier" if player_id==1 else f"player-{player_id}",
            position=positions[player_id],
            price=67 if player_id==1 else 91 if player_id==14 else 66 if player_id==15 else 50,
            points=[0],
            expectedPoints=[Decimal(0)],
            team_id=player_id,
            availability=1,
        )
        for player_id in current_ids
    ]
    players.extend([
        Player(id=16,name="Calvert-Lewin",position=4,price=65,points=[0],
               expectedPoints=[Decimal(100)],team_id=20,availability=1),
        Player(id=17,name="B.Fernandes",position=3,price=117,points=[0],
               expectedPoints=[Decimal(100)],team_id=21,availability=1),
        Player(id=18,name="Walle Egeli",position=4,price=43,points=[0],
               expectedPoints=[Decimal(100)],team_id=22,availability=1),
    ])
    squad=Squad()
    squad.players=players[:15]
    squad.transfers=[
        Transfer(gameWeek=9,inPlayerId=14,outPlayerId=13,
                 inPlayerPrice=91,outPlayerPrice=50),
        Transfer(gameWeek=13,inPlayerId=15,outPlayerId=13,
                 inPlayerPrice=67,outPlayerPrice=60),
    ]
    start_prices={player.id:player.price for player in squad.players}
    start_prices[1]=60

    df=create_players_dataframe(
        players,
        squad,
        start_prices=start_prices,
    )
    current_squad=encode_squad(len(players),squad)
    solver=Solver(df,current_squad,len(players),2,3,1,0)
    status,transfer_in,transfer_out,*_=solver.solve()

    expected_sell_prices={1:63,14:91,15:66}
    assert {
        player_id:int(df.loc[df.id==player_id,"sell_price"].iloc[0])
        for player_id in expected_sell_prices
    }==expected_sell_prices
    assert sum((65,117,43))==225
    assert sum(expected_sell_prices.values())==220
    selected_targets=sum(
        round(transfer_in[0][player_id-1].value())
        for player_id in (16,17,18)
    )
    assert status==1
    assert selected_targets==2
    assert round(transfer_in[0][15].value())==0 or \
        round(transfer_in[0][16].value())==0 or \
        round(transfer_in[0][17].value())==0
    assert sum(
        round(decision.value())*price
        for decision,price in zip(transfer_in[0],df.buy_price)
    ) - sum(
        round(decision.value())*price
        for decision,price in zip(transfer_out[0],df.sell_price)
    )<=2

def test_alg_max_over_many_weeks():
    squad = Squad()
    squad.players = dummy_data_init()
    players = dummy_data_init()
    early_best = Player(id=16, name="early_best", position=1, price=5, points=[1, 2, 3, 4, 5],
                       expectedPoints=[Decimal(2), Decimal(1)],team_id=6, availability=1)
    overall_best1=Player(id=17, name="early_best", position=2, price=5, points=[1, 2, 3, 4, 5],
                       expectedPoints=[Decimal(1.5), Decimal(3)],team_id=7, availability=1)
    overall_best2=Player(id=18, name="early_best", position=3, price=5, points=[1, 2, 3, 4, 5],
           expectedPoints=[Decimal(1.5), Decimal(3)],team_id=8, availability=1)
    players.append(early_best)
    players.append(overall_best1)
    players.append(overall_best2)
    df = create_players_dataframe(players, squad)
    current_squad = encode_squad(18, squad)

    solver = Solver(df, current_squad, 18, 10, 1, 2,0)
    status, transfer_in, transfer_out, captain, subs, team, squad, free = solver.solve()

    assert status == 1
    assert transfer_in[0][15].value()+transfer_in[1][15].value() == 0
    assert transfer_in[0][17].value()+transfer_in[1][17].value() >= 1
    assert transfer_in[0][16].value() + transfer_in[1][16].value() >= 1
    assert squad[0][15].value() + squad[1][15].value() == 0
    assert squad[0][17].value()+squad[1][17].value() >= 1
    assert squad[0][16].value() + squad[1][16].value() >= 1


def test_alg_keeps_team_constrain():
    squadD = Squad()
    squadD.players = dummy_data_init()
    players = dummy_data_init()
    tm1 = Player(id=16, name="early_best", position=1, price=5, points=[1, 2, 3, 4, 5],
                       expectedPoints=[Decimal(2), Decimal(2)],team_id=6, availability=1)
    tm2=Player(id=17, name="early_best", position=2, price=5, points=[1, 2, 3, 4, 5],
                       expectedPoints=[Decimal(2), Decimal(2)],team_id=6, availability=1)
    tm3=Player(id=18, name="early_best", position=3, price=5, points=[1, 2, 3, 4, 5],
           expectedPoints=[Decimal(2), Decimal(2)],team_id=6, availability=1)
    tm4 = Player(id=19, name="early_best", position=4, price=5, points=[1, 2, 3, 4, 5],
                  expectedPoints=[Decimal(2), Decimal(2)], team_id=6, availability=1)
    players.append(tm1)
    players.append(tm2)
    players.append(tm3)
    players.append(tm4)
    df = create_players_dataframe(players, squadD)

    current_squad = encode_squad(19, squadD)

    solver = Solver(df, current_squad, 19, 10, 4, 1,0)
    status, transfer_in, transfer_out, captain, subs, team, squad, free = solver.solve()
    teams_ids=df.team_id.tolist()
    positions=df.position.tolist()
    for row in squad:
        res=sum(teammate.value() for teammate, position in zip(row, positions) if position == 4)
        print("RESULT")
        print(res)
    assert status == 1
    assert (transfer_in[0][15].value()+transfer_in[0][16].value()+transfer_in[0][17].value()
            +transfer_in[0][18].value()<= 3)
    assert (squad[0][15].value()+squad[0][16].value()+squad[0][17].value()
            +squad[0][18].value()<= 3)


def test_alg_keeps_position_constrain():
    squadD = Squad()
    squadD.players = dummy_data_init()
    players = dummy_data_init()
    tm1 = Player(id=16, name="early_best", position=1, price=5, points=[1, 2, 3, 4, 5],
                       expectedPoints=[Decimal(2), Decimal(2)],team_id=6, availability=1)
    tm2=Player(id=17, name="early_best", position=1, price=5, points=[1, 2, 3, 4, 5],
                       expectedPoints=[Decimal(2), Decimal(2)],team_id=6, availability=1)
    tm3=Player(id=18, name="early_best", position=1, price=5, points=[1, 2, 3, 4, 5],
           expectedPoints=[Decimal(2), Decimal(2)],team_id=6, availability=1)
    players.append(tm1)
    players.append(tm2)
    players.append(tm3)
    df = create_players_dataframe(players, squadD)
    current_squad = encode_squad(18, squadD)

    solver = Solver(df, current_squad, 18, 10, 3, 1,0)
    status, transfer_in, transfer_out, captain, subs, team, squad, free = solver.solve()

    assert status == 1
    assert (transfer_in[0][15].value()+transfer_in[0][16].value()+transfer_in[0][17].value()<= 2)
    assert (squad[0][15].value()+squad[0][16].value()+squad[0][17].value()<= 2)

def test_alg_must_have_will_join():
    squadD = Squad()
    squadD.players = dummy_data_init()
    players = dummy_data_init()
    tm1 = Player(id=16, name="must", position=1, price=5, points=[1, 2, 3, 4, 5],
                 expectedPoints=[Decimal(0.5), Decimal(0.5)], team_id=6, availability=1)
    players.append(tm1)
    df = create_players_dataframe(players, squadD)
    current_squad = encode_squad(16, squadD)

    solver = Solver(df, current_squad, 16, 10, 1, 1,0)
    status, transfer_in, transfer_out, captain, subs, team, squad, free = solver.solve([15],)

    assert status == 1
    assert transfer_in[0][15].value() ==1
    assert squad[0][15].value() ==1


@pytest.mark.parametrize(
    ("caps", "chips", "first_transfer_week"),
    [
        ({1: 0}, {}, 1),
        ({1: 0, 2: 0}, {}, 2),
        ({1: 0}, {1: "wildcard"}, 0),
        ({1: 0}, {1: "freehit"}, 0),
        ({1: 0, 2: 0}, {2: "wildcard"}, 1),
        ({1: 0, 2: 0}, {2: "freehit"}, 1),
    ],
)
def test_must_have_joins_at_first_allowed_transfer_week(caps, chips, first_transfer_week):
    squad = Squad()
    squad.players = dummy_data_init()
    players = dummy_data_init()
    for player in players:
        player.expectedPoints = [Decimal(1)] * 3
    players.append(
        Player(
            id=16, name="required", position=1, price=5, points=[0],
            expectedPoints=[Decimal(0)] * 3, team_id=6, availability=1,
        )
    )
    solver = Solver(
        create_players_dataframe(players, squad),
        encode_squad(len(players), squad),
        len(players), 100, 1, 3, 0,
        planned_chips=chips,
        max_transfers_per_gw=caps,
    )

    status, transfers, _, _, _, _, squads, _ = solver.solve([0, 15])

    assert status == 1
    assert all(week[0].value() == 1 for week in squads)
    assert all(transfers[week][15].value() == 0 for week in range(first_transfer_week))
    assert transfers[first_transfer_week][15].value() == 1
    assert all(squads[week][15].value() == 1 for week in range(first_transfer_week, 3))


def test_must_have_outside_squad_rejected_when_all_transfers_blocked():
    squad = Squad()
    squad.players = dummy_data_init()
    players = dummy_data_init()
    players.append(
        Player(
            id=16, name="required", position=1, price=5, points=[0],
            expectedPoints=[Decimal(1)] * 2, team_id=6, availability=1,
        )
    )
    solver = Solver(
        create_players_dataframe(players, squad),
        encode_squad(len(players), squad),
        len(players), 100, 1, 2, 0,
        max_transfers_per_gw={1: 0, 2: 0},
    )

    with pytest.raises(HTTPException) as error:
        solver.solve([15])

    assert error.value.status_code == 400
    assert error.value.detail

    status, _, _, _, _, _, squads, _ = solver.solve([0])
    assert status == 1
    assert all(week[0].value() == 1 for week in squads)


def test_infeasible_must_have_constraints_return_http_400():
    squad = Squad()
    squad.players = dummy_data_init()
    players = dummy_data_init()
    players.append(
        Player(
            id=16, name="fourth-from-club", position=2, price=5, points=[0],
            expectedPoints=[Decimal(1)] * 2, team_id=1, availability=1,
        )
    )
    constrains = ChipRecommendationRequest(
        weeks=1, must_have=[0, 1, 2, 15]
    )

    with pytest.raises(HTTPException) as error:
        algorithmService._solve_prepared(
            constrains,
            SimpleNamespace(transferBudget=100, freeTransfers=1, lastUpdate=0),
            len(players),
            create_players_dataframe(players, squad),
            encode_squad(len(players), squad),
            {},
            None,
            build_plan=False,
        )

    assert error.value.status_code == 400
    assert error.value.detail == (
        "Nie można znaleźć rozwiązania spełniającego wszystkie ograniczenia "
        "(sprawdź must-have, budżet, limity transferów i maks. 3 graczy z jednego klubu)."
    )


@pytest.mark.parametrize("status", [-1, 0])
def test_dream_team_nonoptimal_status_returns_http_400(monkeypatch, status):
    result = SimpleNamespace(scalars=lambda: SimpleNamespace(all=dummy_data_init))
    db = SimpleNamespace(execute=lambda query: result)
    monkeypatch.setattr(
        Solver, "get_best_squad", lambda self, week: (status, None, None, None, None)
    )

    with pytest.raises(HTTPException) as error:
        algorithmService.get_dream_team(db, 1)

    assert error.value.status_code == 400
    assert error.value.detail == algorithmService.OPTIMIZATION_FAILED_DETAIL


def _dream_team_pool():
    specs = [(1, 45, 4)] * 2 + [(1, 39, 0)] * 2
    for position in (2, 3, 4):
        specs += [(position, 80, 6)] * 5 + [(position, 65, 4)] * 5
        specs += [(position, 39, 0)] * 3
        specs += [(position, 55, 2.5), (position, 55, 3)]
    return [
        Player(
            id=player_id, name=f"p{player_id}", position=position, price=price,
            points=[0], expectedPoints=[Decimal(str(points))], availability=100,
            team_id=player_id, team=Team(id=player_id, name="team"),
        )
        for player_id, (position, price, points) in enumerate(specs, start=1)
    ]


def _fake_player_db(players):
    def execute(query):
        clause = query.whereclause
        selected = players if clause is None else [
            player for player in players if player.id in clause.right.value
        ]
        return SimpleNamespace(scalars=lambda: SimpleNamespace(
            all=lambda: selected, first=lambda: selected[0]
        ))

    return SimpleNamespace(execute=execute)


def _vice_player(player_id, team_id, points, availability=100, without_mins=None):
    return Player(
        id=player_id, team_id=team_id, availability=availability,
        expectedPoints=[Decimal(str(points))],
        expectedPointsWithoutXMins=(
            [Decimal(str(without_mins))] if without_mins is not None else None
        ),
    )


def test_vice_captain_excludes_captains_fixture_including_opponent():
    captain = _vice_player(1, 1, 9)
    teammate = _vice_player(2, 1, 8.9)
    opponent = _vice_player(3, 2, 8.8)
    other = _vice_player(4, 3, 8.7)
    assert select_vice_captain(
        [captain, teammate, opponent, other], captain, 1,
        fixture_map={1: {10}, 2: {10}, 3: {11}},
    ) is other


def test_vice_captain_prefers_reliable_minutes_and_availability():
    captain = _vice_player(1, 1, 10)
    doubtful = _vice_player(2, 2, 9, availability=75, without_mins=10)
    rotation = _vice_player(3, 3, 8, without_mins=12)
    starter = _vice_player(4, 4, 7, without_mins=8)
    assert select_vice_captain([captain, doubtful, rotation, starter], captain, 1) is starter


def test_vice_captain_relaxes_reliability_before_fixture():
    captain = _vice_player(1, 1, 10)
    teammate = _vice_player(2, 1, 9)
    doubtful = _vice_player(3, 2, 5, availability=25)
    assert select_vice_captain([captain, teammate, doubtful], captain, 1) is doubtful
    assert select_vice_captain([captain, teammate], captain, 1) is teammate


def test_vice_captain_uses_adjusted_forecasts_for_selected_gameweek():
    captain = _vice_player(1, 1, 10)
    first = _vice_player(2, 2, 7, without_mins=8)
    second = _vice_player(3, 3, 6, without_mins=8)
    assert select_vice_captain(
        [captain, first, second], captain, 1,
        expected_points_by_player={2: [2], 3: [8]},
    ) is second


def test_vice_captain_uses_75_percent_availability_when_no_fully_available_starter():
    captain = _vice_player(1, 1, 10)
    doubtful = _vice_player(2, 2, 9, availability=50)
    likely = _vice_player(3, 3, 7, availability=75)
    assert select_vice_captain([captain, doubtful, likely], captain, 1) is likely


def test_optimization_decoding_uses_week_and_adjusted_forecasts_for_vice():
    players = _dream_team_pool()[:3]
    for player in players:
        player.expectedPoints = [Decimal(1), Decimal(8)]
        player.expectedPointsWithoutXMins = [Decimal(10), Decimal(10)]
    decisions = lambda *values: [
        SimpleNamespace(value=lambda value=value: value) for value in values
    ]
    squad = algorithmService.decode_future_squad(
        _fake_player_db(players), decisions(1, 1, 1), decisions(1, 0, 0),
        decisions(0, 0, 0), 3, 0, 1,
        expected_points_by_player={2: [1, 6], 3: [1, 9]},
    )
    assert squad.gameweek == 2
    assert squad.vice_captain.id == 3
    assert squad.vice_captain.expectedPoints[1] == 9


@pytest.mark.parametrize("with_vice", [True, False])
def test_saved_plan_round_trips_optional_vice_captain(with_vice):
    captain, vice = _dream_team_pool()[:2]
    squad = FutureSquadSchema(
        gameweek=1, estimated_points=10,
        team=[PlayerSchema.from_model(captain), PlayerSchema.from_model(vice)],
        subs=[], captain=PlayerSchema.from_model(captain),
        vice_captain=PlayerSchema.from_model(vice) if with_vice else None,
    )
    plan = PlanSchema(name="test", start_gameweek=1, end_gameweek=1,
                      squads=[squad], transfers=[])

    class FakeSession:
        def execute(self, query):
            player_id = query.whereclause.right.value
            player = {captain.id: captain, vice.id: vice}[player_id]
            return SimpleNamespace(scalars=lambda: SimpleNamespace(first=lambda: player))

        def add(self, model):
            self.model = model

        def commit(self):
            pass

        def refresh(self, model):
            pass

    saved = planRepository.save_plan(
        FakeSession(), plan, SimpleNamespace(id=1, squad_id=1)
    )
    restored = PlanSchema.from_model(saved).squads[0]
    assert (restored.vice_captain.id if restored.vice_captain else None) == (
        vice.id if with_vice else None
    )


def test_saved_vice_captain_receives_xmins_overrides(monkeypatch):
    captain, vice = _dream_team_pool()[:2]
    vice.expectedPoints = [Decimal("1")]
    vice.expectedPointsWithoutXMins = [Decimal("8")]
    squad = SimpleNamespace(
        id=1, plan_id=1, gameweek=1, estimatedPoints=10, active_chip=None,
        team=[captain, vice], subs=[], captain=captain, vice_captain=vice,
    )
    plan = SimpleNamespace(
        id=1, user_id=1, squad_id=1, name="test", start_gameweek=1,
        end_gameweek=1, futureSquads=[squad], futureTransfers=[],
    )
    monkeypatch.setattr(
        planController, "get_overrides_for_gameweek",
        lambda *_: [SimpleNamespace(player_id=vice.id, override_mins=90, scope="next_gw")],
    )
    result = planController._plan_response_with_xmins(plan, None).squads[0]
    assert result.vice_captain.expectedPoints[0] == 8
    assert result.vice_captain.has_xmins_override is True


@pytest.mark.parametrize("has_predictions", [True, False])
def test_dream_team_bench_has_playing_outfield_players(has_predictions):
    players = _dream_team_pool()
    if not has_predictions:
        for player in players:
            player.expectedPoints = [Decimal(0)]

    squad = algorithmService.get_dream_team(_fake_player_db(players), 1)

    assert squad.vice_captain.id in {player.id for player in squad.team}
    assert squad.vice_captain.id != squad.captain.id
    assert sum(player.price for player in squad.team + squad.subs) <= 1000
    assert squad.subs[0].position == "Goalkeeper"
    bench_points = [player.expectedPoints[0] for player in squad.subs[1:]]
    assert bench_points == sorted(bench_points, reverse=True)
    # Without eligible players the constraint is relaxed instead of failing.
    playing = sum(points >= 2 for points in bench_points)
    assert playing >= 2 if has_predictions else playing == 0


def test_alg_cat_have_wont_join():
    squadD = Squad()
    squadD.players = dummy_data_init()
    players = dummy_data_init()
    tm1 = Player(id=16, name="must", position=1, price=5, points=[1, 2, 3, 4, 5],
                 expectedPoints=[Decimal(5), Decimal(5)], team_id=6, availability=1)
    players.append(tm1)
    df = create_players_dataframe(players, squadD)
    current_squad = encode_squad(16, squadD)

    solver = Solver(df, current_squad, 16, 10, 1, 1,0)
    status, transfer_in, transfer_out, captain, subs, team, squad, free = solver.solve([],[15])

    assert status == 1
    assert transfer_in[0][15].value() == 0
    assert squad[0][15].value() == 0

def test_alg_unobtainable_constrain_will_break_solution():
    squadD = Squad()
    squadD.players = dummy_data_init()
    players = dummy_data_init()
    tm1 = Player(id=16, name="must", position=1, price=20, points=[1, 2, 3, 4, 5],
                 expectedPoints=[Decimal(5), Decimal(5)], team_id=6, availability=1)
    players.append(tm1)
    df = create_players_dataframe(players, squadD)
    current_squad = encode_squad(16, squadD)

    solver = Solver(df, current_squad, 16, 10, 1, 1,0)
    status, transfer_in, transfer_out, captain, subs, team, squad, free = solver.solve([15],[])

    assert status == -1


def test_bboost_counts_points_from_the_bench():
    squad = Squad()
    squad.players = dummy_data_init()
    players = dummy_data_init()
    df = create_players_dataframe(players, squad)
    current_squad = encode_squad(len(players), squad)
    solver = Solver(
        df, current_squad, len(players), 100, 1, 1, 0, {1: "bboost"}
    )

    status, _, _, captains, _, team, squads, _ = solver.solve()

    expected_points = solver.extract_expected_points(0)
    starters_points = sum(
        team[0][i].value() * expected_points[i] for i in range(15)
    )
    squad_points = sum(
        squads[0][i].value() * expected_points[i] for i in range(15)
    )
    captain_points = sum(
        captains[0][i].value() * expected_points[i] for i in range(15)
    )
    assert status == 1
    assert sum(squads[0][i].value() - team[0][i].value() for i in range(15)) == 4
    assert solver.expected_points == squad_points + captain_points
    assert solver.expected_points > starters_points + 1


def test_triple_captain_uses_three_times_captain_points():
    squad = Squad()
    squad.players = dummy_data_init()
    players = dummy_data_init()
    players[0].expectedPoints = [Decimal(10), Decimal(10)]
    df = create_players_dataframe(players, squad)
    current_squad = encode_squad(len(players), squad)
    solver = Solver(
        df, current_squad, len(players), 100, 1, 1, 0, {1: "3xc"}
    )

    status, _, _, captains, _, teams, _, _ = solver.solve()

    expected_points = solver.extract_expected_points(0)
    team_points = sum(teams[0][i].value() * expected_points[i] for i in range(15))
    captain_points = sum(
        captains[0][i].value() * expected_points[i] for i in range(15)
    )
    assert status == 1
    assert captain_points == 10
    assert solver.expected_points == team_points + 2 * captain_points


def test_wildcard_waives_hits_for_five_transfers():
    squad = Squad()
    squad.players = dummy_data_init()
    players = dummy_data_init()
    replacements = [
        (1, 1),
        (2, 2),
        (2, 2),
        (3, 3),
        (4, 4),
    ]
    for player_id, (position, team_id) in enumerate(replacements, start=16):
        players.append(
            Player(
                id=player_id,
                name=f"replacement-{player_id}",
                position=position,
                price=5,
                points=[0],
                expectedPoints=[Decimal(1), Decimal(1)],
                team_id=team_id + 5,
                availability=1,
            )
        )
    df = create_players_dataframe(players, squad)
    current_squad = encode_squad(len(players), squad)
    solver = Solver(
        df, current_squad, len(players), 100, 1, 1, 0, {1: "wildcard"}
    )

    status, transfers_in, _, captains, _, teams, _, free_in = solver.solve(
        must_have=[15, 16, 17, 18, 19],
        cant_have=[0, 2, 3, 7, 12],
    )

    assert status == 1
    assert sum(variable.value() for variable in transfers_in[0]) == 5
    assert sum(variable.value() for variable in free_in[0]) == 0
    assert solver.expected_points == (
        sum(
            teams[0][i].value() * solver.extract_expected_points(0)[i]
            for i in range(len(players))
        )
        + sum(
            captains[0][i].value() * solver.extract_expected_points(0)[i]
            for i in range(len(players))
        )
    )


@pytest.mark.parametrize("chip", ["wildcard", "freehit"])
@pytest.mark.parametrize("chip_week", [1, 2])
def test_transfer_chip_never_buys_and_sells_same_player(chip, chip_week):
    squad = Squad()
    squad.players = dummy_data_init()
    players = dummy_data_init()
    players.append(
        Player(
            id=16, name="target", position=1, price=5, points=[0],
            expectedPoints=[Decimal(20), Decimal(20)], team_id=6, availability=1,
        )
    )
    df = create_players_dataframe(players, squad)
    df.loc[:14, "sell_price"] = 4
    # A negative bank value makes fictitious transfers strictly advantageous.
    solver = Solver(
        df, encode_squad(len(players), squad), len(players), 100, 1, 2, 0,
        {chip_week: chip}, bank_value=-1,
    )

    status, transfers_in, transfers_out, *_ = solver.solve()

    assert status == 1
    assert transfers_in[chip_week - 1][15].value() == 1 or (
        chip_week == 2 and transfers_in[0][15].value() == 1
    )
    for week in range(2):
        bought = {
            player_id for player_id, decision in zip(solver.player_ids, transfers_in[week])
            if decision.value() == 1
        }
        sold = {
            player_id for player_id, decision in zip(solver.player_ids, transfers_out[week])
            if decision.value() == 1
        }
        assert bought.isdisjoint(sold)


@pytest.mark.parametrize("chip", ["wildcard", "freehit", None])
@pytest.mark.parametrize("week", [0, 1])
def test_solver_rejects_forced_simultaneous_buy_and_sell(monkeypatch, chip, week):
    squad = Squad()
    squad.players = dummy_data_init()
    players = dummy_data_init()
    solver = Solver(
        create_players_dataframe(players, squad),
        encode_squad(len(players), squad),
        len(players), 100, 1, 2, 0,
        {week + 1: chip} if chip else {},
    )
    original_solve = pulp.LpProblem.solve

    def solve_with_conflicting_transfers(model, *args, **kwargs):
        variables = model.variablesDict()
        model += variables[f"paid_in_0_{week}"] == 1
        model += variables[f"transfer_out_0_{week}"] == 1
        return original_solve(model, *args, **kwargs)

    monkeypatch.setattr(pulp.LpProblem, "solve", solve_with_conflicting_transfers)

    status, *_ = solver.solve()

    assert status == pulp.LpStatusInfeasible


def test_decode_future_transfer_removes_overlapping_players(monkeypatch):
    monkeypatch.setattr(
        algorithmService, "decode_decision_array",
        lambda decisions, player_num, player_ids: decisions,
    )
    monkeypatch.setattr(
        algorithmService, "_player_schema_with_expected_points",
        lambda player, expected_points: algorithmService.PlayerSchema(id=player.id),
    )

    def execute(query):
        ids = next(iter(query.compile().params.values()))
        return SimpleNamespace(
            scalars=lambda: SimpleNamespace(
                all=lambda: [SimpleNamespace(id=player_id) for player_id in ids]
            )
        )

    transfer = algorithmService.decode_future_transfer(
        SimpleNamespace(execute=execute), [1, 2], [2, 3], 3, 0, 0
    )

    assert [player.id for player in transfer.transfer_in] == [1]
    assert [player.id for player in transfer.transfer_out] == [3]


@pytest.mark.parametrize("chip", ["wildcard", "freehit"])
def test_max_transfers_per_gameweek_is_waived_by_transfer_chip(chip):
    squad = Squad()
    squad.players = dummy_data_init()
    players = dummy_data_init()
    players.append(
        Player(
            id=16,
            name="high-scoring-goalkeeper",
            position=1,
            price=5,
            points=[0],
            expectedPoints=[Decimal(100), Decimal(100)],
            team_id=6,
            availability=1,
        )
    )
    df = create_players_dataframe(players, squad)
    current_squad = encode_squad(len(players), squad)
    constrained_solver = Solver(
        df,
        current_squad,
        len(players),
        100,
        1,
        1,
        0,
        max_transfers_per_gw={1: 0},
    )
    wildcard_solver = Solver(
        df,
        current_squad,
        len(players),
        100,
        1,
        1,
        0,
        {1: chip},
        max_transfers_per_gw={1: 0},
    )

    constrained_status, constrained_transfers, *_ = constrained_solver.solve()
    wildcard_status, wildcard_transfers, *_ = wildcard_solver.solve()

    assert constrained_status == wildcard_status == 1
    assert constrained_transfers[0][15].value() == 0
    assert wildcard_transfers[0][15].value() == 1


@pytest.mark.parametrize(
    ("strategy_mode", "expected_goalkeeper_index"),
    [("defensive", 0), ("offensive", 1)],
)
def test_strategy_modes_change_selection_without_changing_expected_points(
    strategy_mode, expected_goalkeeper_index
):
    squad = Squad()
    squad.players = dummy_data_init()
    players = dummy_data_init()
    df = create_players_dataframe(players, squad)
    solver = Solver(
        df,
        encode_squad(len(players), squad),
        len(players),
        100,
        1,
        1,
        0,
        strategy_mode=strategy_mode,
        strategy_weight=0.3,
        rival_eo={1: 1.0, 2: 0.0},
    )

    status, _, _, captains, _, teams, *_ = solver.solve()

    assert status == 1
    assert teams[0][expected_goalkeeper_index].value() == 1
    assert solver.expected_points == 12
    assert solver.objective_value > solver.expected_points


def test_freehit_restores_the_previous_squad_next_week():
    squad = Squad()
    squad.players = dummy_data_init()
    players = dummy_data_init()
    for player in players:
        player.expectedPoints = [Decimal(1), Decimal(100)]
    players.append(
        Player(
            id=16,
            name="freehit-target",
            position=4,
            price=5,
            points=[0],
            expectedPoints=[Decimal(20), Decimal(0)],
            team_id=6,
            availability=1,
        )
    )
    df = create_players_dataframe(players, squad)
    current_squad = encode_squad(len(players), squad)
    solver = Solver(
        df, current_squad, len(players), 100, 0, 2, 0, {1: "freehit"}
    )

    status, transfers_in, _, captains, _, teams, squads, _ = solver.solve()

    assert status == 1
    assert squads[0][15].value() == 1
    assert all(squads[1][player_id - 1].value() == 1 for player_id in range(1, 16))
    assert squads[1][15].value() == 0
    assert sum(variable.value() for variable in transfers_in[0]) >= 1
    no_hit_score = sum(
        sum(
            teams[week][i].value() * solver.extract_expected_points(week)[i]
            for i in range(len(players))
        )
        + sum(
            captains[week][i].value() * solver.extract_expected_points(week)[i]
            for i in range(len(players))
        )
        for week in range(2)
    )
    assert solver.expected_points == no_hit_score


@pytest.mark.parametrize("chip", ["wildcard", "freehit"])
def test_transfer_chips_preserve_free_transfers_up_to_the_five_transfer_cap(chip):
    squad = Squad()
    squad.players = dummy_data_init()
    players = dummy_data_init()
    for player in players:
        player.expectedPoints = [Decimal(0), Decimal(0)]
    df = create_players_dataframe(players, squad)
    solver = Solver(
        df,
        encode_squad(len(players), squad),
        len(players),
        100,
        4,
        2,
        0,
        {1: chip},
        ft_value=1.0,
        bank_value=0.0,
    )

    status, *_ = solver.solve()

    assert status == 1
    assert solver.expected_points == 0
    assert solver.objective_value == 5


def test_solver_can_trade_last_week_points_for_a_retained_free_transfer():
    squad = Squad()
    squad.players = dummy_data_init()
    players = dummy_data_init()
    for player in players:
        player.expectedPoints = [Decimal(0)]
    players[2].expectedPoints = [Decimal(10)]
    players.append(
        Player(
            id=16,
            name="slightly-better-goalkeeper",
            position=1,
            price=5,
            points=[0],
            expectedPoints=[Decimal("0.3")],
            team_id=6,
            availability=1,
        )
    )
    df = create_players_dataframe(players, squad)
    current_squad = encode_squad(len(players), squad)

    no_ft_value_solver = Solver(
        df, current_squad, len(players), 100, 1, 1, 0, ft_value=0.0
    )
    no_ft_value_status, no_ft_value_transfers, *_ = no_ft_value_solver.solve()
    ft_value_solver = Solver(
        df, current_squad, len(players), 100, 1, 1, 0, ft_value=1.5
    )
    ft_value_status, ft_value_transfers, *_ = ft_value_solver.solve()

    assert no_ft_value_status == ft_value_status == 1
    assert no_ft_value_transfers[0][15].value() == 1
    assert ft_value_transfers[0][15].value() == 0
    assert no_ft_value_solver.expected_points == pytest.approx(20.3)
    assert ft_value_solver.expected_points == 20
    assert ft_value_solver.objective_value == 23.5


def test_solver_prefers_a_cheaper_player_when_budget_has_value():
    squad = Squad()
    squad.players = dummy_data_init()
    players = dummy_data_init()
    for player in players:
        player.expectedPoints = [Decimal(0)]
    players.extend(
        [
            Player(
                id=16,
                name="cheaper-goalkeeper",
                position=1,
                price=51,
                points=[0],
                expectedPoints=[Decimal(0)],
                team_id=6,
                availability=1,
            ),
            Player(
                id=17,
                name="more-expensive-goalkeeper",
                position=1,
                price=80,
                points=[0],
                expectedPoints=[Decimal(0)],
                team_id=7,
                availability=1,
            ),
        ]
    )
    df = create_players_dataframe(players, squad)
    current_squad = encode_squad(len(players), squad)
    solver = Solver(
        df,
        current_squad,
        len(players),
        100,
        1,
        1,
        0,
        bank_value=0.05,
    )

    status, transfer_in, *_ = solver.solve(cant_have=[0])

    assert status == 1
    assert transfer_in[0][15].value() == 1
    assert transfer_in[0][16].value() == 0
    assert solver.expected_points == 0
    assert solver.objective_value == pytest.approx(1.5 + 0.05 * (100 + 5 - 51) / 10)


def test_solver_prefilters_players_and_keeps_required_players():
    positions = [1] * 20 + [2] * 45 + [3] * 55 + [4] * 40
    players = [
        Player(
            id=player_id,
            name=f"player-{player_id}",
            position=position,
            price=50,
            points=[0],
            expectedPoints=[Decimal(player_id), Decimal(player_id)],
            team_id=(player_id - 1) % 20 + 1,
            availability=1,
        )
        for player_id, position in enumerate(positions, start=1)
    ]
    current_ids = [1, 2, 21, 22, 23, 24, 25, 66, 67, 68, 69, 70, 121, 122, 123]
    squad = Squad()
    squad.players = [players[player_id - 1] for player_id in current_ids]
    df = create_players_dataframe(players, squad)
    solver = Solver(df, encode_squad(len(players), squad), len(players), 100, 1, 2, 0)

    solver._filter_player_pool(must_have=[15], cant_have=[17])

    assert len(solver.df) == 15 + 1 + sum(Solver.PLAYER_LIMITS.values())
    assert set(current_ids).issubset(solver.player_ids)
    assert solver.player_ids[solver._original_to_pool_index[15]] == 16
    assert 18 not in solver.player_ids
    assert {20, 65, 120, 160}.issubset(solver.player_ids)
    assert {3, 26, 71, 124}.isdisjoint(solver.player_ids)
    assert solver.player_ids == sorted(solver.player_ids)


def test_chip_recommendations_prepare_players_once_and_skip_plan_building(monkeypatch):
    squad = SimpleNamespace(lastUpdate=0)
    prepare_calls = []
    solve_calls = []

    def prepare(*args):
        prepare_calls.append(args)
        return squad, [], 15, None, None

    def solve(*args, **kwargs):
        solve_calls.append(kwargs)
        return SimpleNamespace(expected_points=100 + len(solve_calls)), None

    monkeypatch.setattr(algorithmService, "_prepare_optimization", prepare)
    monkeypatch.setattr(algorithmService, "_solve_prepared", solve)

    algorithmService.recommend_chips(
        ChipRecommendationRequest(weeks=5), None, None, 1, []
    )

    assert len(prepare_calls) == 1
    assert len(solve_calls) == 1 + 5 * 4
    assert all(call["build_plan"] is False for call in solve_calls)
    assert all(call["time_limit"] == 3 for call in solve_calls)
    assert all(call["gap_rel"] == 0.02 for call in solve_calls)


def test_xmins_override_zero_only_changes_next_gameweek():
    df = pd.DataFrame(
        [{"id": 4, "expectedPoints": [8.0, 6.0, 5.0], "xMins": [45, 45, 45]}]
    )
    override = SimpleNamespace(
        player_id=4, override_mins=0.0, scope="next_gw"
    )

    adjusted = algorithmService.apply_xmins_override_predictions(
        df, [override], start_gw=2, weeks=2, gameweek_offset=1
    )

    assert adjusted.iloc[0]["expectedPoints"] == [8.0, 0.0, 5.0]
    assert df.iloc[0]["expectedPoints"] == [8.0, 6.0, 5.0]


def test_xmins_override_zero_with_all_gameweeks_clears_horizon():
    df = pd.DataFrame(
        [{"id": 4, "expectedPoints": [8.0, 6.0, 5.0], "xMins": [45, 45, 45]}]
    )
    override = SimpleNamespace(player_id=4, override_mins=0.0, scope="all_gws")

    adjusted = algorithmService.apply_xmins_override_predictions(
        df, [override], start_gw=2, weeks=2, gameweek_offset=1
    )

    assert adjusted.iloc[0]["expectedPoints"] == [8.0, 0.0, 0.0]


def test_xmins_override_ninety_minutes_increases_low_minutes_forecast():
    df = pd.DataFrame(
        [{"id": 4, "expectedPoints": [2.0, 2.0], "xMins": [10, 10]}]
    )
    override = SimpleNamespace(
        player_id=4, override_mins=90.0, scope="next_gw"
    )

    adjusted = algorithmService.apply_xmins_override_predictions(
        df, [override], start_gw=1, weeks=2
    )

    assert adjusted.iloc[0]["expectedPoints"] == [12.0, 2.0]


def test_xmins_override_ninety_minutes_uses_fallback_for_zero_baseline():
    df = pd.DataFrame(
        [{"id": 4, "expectedPoints": [3.0, 0.0], "xMins": [90, 0]}]
    )
    override = SimpleNamespace(
        player_id=4, override_mins=90.0, scope="next_gw"
    )

    adjusted = algorithmService.apply_xmins_override_predictions(
        df, [override], start_gw=2, weeks=1, gameweek_offset=1
    )

    assert adjusted.iloc[0]["expectedPoints"] == [3.0, 3.0]


def test_xmins_overrides_can_be_disabled_without_loading(monkeypatch):
    df = pd.DataFrame(
        [{"id": 4, "expectedPoints": [2.0], "xMins": [10]}]
    )
    monkeypatch.setattr(
        algorithmService,
        "get_overrides_for_gameweek",
        lambda *args: pytest.fail("disabled overrides must not query the database"),
    )

    adjusted = algorithmService.apply_xmins_overrides(
        df, db=None, start_gw=1, weeks=1, enabled=False
    )

    assert adjusted is df


def test_previous_gameweek_xmins_override_is_not_loaded(monkeypatch):
    df = pd.DataFrame(
        [{"id": 4, "expectedPoints": [8.0, 6.0], "xMins": [45, 45]}]
    )
    previous_gameweek_override = SimpleNamespace(
        player_id=4, override_mins=0.0, scope="all_gws"
    )
    requested_gameweeks = []

    def get_overrides(_db, gameweek):
        requested_gameweeks.append(gameweek)
        return [previous_gameweek_override] if gameweek == 1 else []

    monkeypatch.setattr(
        algorithmService, "get_overrides_for_gameweek", get_overrides
    )

    adjusted = algorithmService.apply_xmins_overrides(
        df, db=object(), start_gw=2, weeks=2
    )

    assert requested_gameweeks == [2]
    assert adjusted.iloc[0]["expectedPoints"] == [8.0, 6.0]


def excluded_teams_solver(extra_players, base_points=None, **solver_options):
    squad = Squad()
    squad.players = dummy_data_init()
    players = dummy_data_init()
    for index, points in (base_points or {}).items():
        players[index].expectedPoints = [Decimal(value) for value in points]
    for player_id, points in enumerate(extra_players, start=16):
        players.append(
            Player(
                id=player_id, name=f"extra-{player_id}", position=1, price=5,
                points=[0], expectedPoints=[Decimal(value) for value in points],
                team_id=6, availability=1,
            )
        )
    return Solver(
        create_players_dataframe(players, squad),
        encode_squad(len(players), squad),
        len(players), 100, solver_options.pop("free_transfers", 1), 2, 0,
        excluded_teams=[solver_options.pop("excluded_team", 6)],
        **solver_options,
    )


@pytest.mark.parametrize("chips", [{}, {1: "wildcard"}, {1: "freehit"}])
def test_excluded_team_player_outside_squad_is_never_bought(chips):
    solver = excluded_teams_solver([[100, 100]], planned_chips=chips)

    status, transfers, _, _, _, _, squads, _ = solver.solve()

    assert status == 1
    assert all(week[15].value() == 0 for week in transfers)
    assert all(week[15].value() == 0 for week in squads)


def test_owned_excluded_team_players_can_be_kept_with_zero_transfers():
    solver = excluded_teams_solver(
        [], excluded_team=1, max_transfers_per_gw={1: 0, 2: 0}
    )

    status, _, _, _, _, _, squads, _ = solver.solve()

    assert status == 1
    assert all(week[index].value() == 1 for week in squads for index in range(3))


def test_sold_excluded_team_player_is_not_bought_back():
    # Bench boost makes selling both goalkeepers worthwhile in the first week.
    solver = excluded_teams_solver(
        [[300, 0], [300, 0]],
        base_points={0: [0, 100]},
        excluded_team=1,
        free_transfers=2,
        planned_chips={1: "bboost"},
    )

    status, transfers, sales, *_ = solver.solve()

    assert status == 1
    assert sales[0][0].value() == 1
    assert transfers[1][0].value() == 0


@pytest.mark.parametrize(
    ("endpoint", "request_model"),
    [
        (algorithmService.optimize_squad, OptimizerConstrains),
        (algorithmService.run_sensitivity_analysis, SensitivityAnalysisRequest),
    ],
)
def test_must_have_from_excluded_team_returns_http_400(
    monkeypatch, endpoint, request_model
):
    squad = Squad()
    squad.players = dummy_data_init()
    players = dummy_data_init()
    players.append(
        Player(
            id=16, name="required", position=1, price=5, points=[0],
            expectedPoints=[Decimal(1)], team_id=6, availability=1,
        )
    )
    monkeypatch.setattr(
        algorithmService,
        "_prepare_optimization",
        lambda *_args: (
            SimpleNamespace(
                id=1, lastUpdate=0, transferBudget=100, freeTransfers=1
            ),
            players,
            len(players),
            create_players_dataframe(players, squad),
            encode_squad(len(players), squad),
        ),
    )
    constrains = request_model(
        weeks=1, must_have=[15], cant_have=[], excluded_teams=[6]
    )

    with pytest.raises(HTTPException) as error:
        endpoint(constrains, None, None)

    assert error.value.status_code == 400
    assert "required" in error.value.detail


def prepare_differential_choice(monkeypatch):
    """Player A (id 16, 5.0 xPts) and B (id 17, 4.7 xPts) compete for one transfer."""
    squad = Squad()
    squad.players = dummy_data_init()
    players = dummy_data_init()
    for player_id, points, team_id in ((16, "5.0", 6), (17, "4.7", 7)):
        players.append(
            Player(
                id=player_id, name=f"player-{player_id}", position=1, price=5,
                points=[0], expectedPoints=[Decimal(points)],
                team_id=team_id, availability=1,
            )
        )
    monkeypatch.setattr(
        algorithmService,
        "_prepare_optimization",
        lambda *_args: (
            SimpleNamespace(
                id=99, lastUpdate=0, transferBudget=100, freeTransfers=1
            ),
            players,
            len(players),
            create_players_dataframe(players, squad),
            encode_squad(len(players), squad),
        ),
    )
    eo_calls = []

    def fake_get_mini_league_eo(league_id, top_n=5, exclude_entry_id=None):
        eo_calls.append((league_id, top_n, exclude_entry_id))
        return {16: 1.0, 17: 0.0}

    monkeypatch.setattr(
        algorithmService, "get_mini_league_eo", fake_get_mini_league_eo
    )
    return eo_calls


@pytest.mark.parametrize(("weight", "chosen_id"), [(0.0, 16), (0.2, 17)])
def test_differential_weight_changes_optimized_transfer(
    monkeypatch, weight, chosen_id
):
    eo_calls = prepare_differential_choice(monkeypatch)
    captured = {}

    def fake_get_plan_schema(
        _db, _squad, _team, transfer_in, _out, _captain, _subs, _weeks,
        player_num, _current_week, player_ids, expected_points_by_player,
    ):
        captured["transfer_in"] = algorithmService.decode_decision_array(
            transfer_in[0], player_num, player_ids
        )
        captured["expected_points"] = expected_points_by_player
        return SimpleNamespace(squads=[])

    monkeypatch.setattr(algorithmService, "get_planSchema", fake_get_plan_schema)
    constrains = OptimizerConstrains(
        weeks=1, must_have=[], cant_have=[],
        differential_weight=weight, mini_league_id=123,
    )

    algorithmService.optimize_squad(constrains, None, None)

    assert captured["transfer_in"] == [chosen_id]
    assert captured["expected_points"][17] == [Decimal("4.7")]
    assert eo_calls == ([(123, 5, 99)] if weight else [])


def test_differential_sensitivity_keeps_reported_points_raw(monkeypatch):
    prepare_differential_choice(monkeypatch)
    constrains = SensitivityAnalysisRequest(
        weeks=1, must_have=[], cant_have=[], n_runs=3, noise_pct=0.01,
        differential_weight=0.2, mini_league_id=123,
    )

    result = algorithmService.run_sensitivity_analysis(constrains, None, None)

    assert [
        (entry.player_id, entry.frequency)
        for entry in result.transfers_in_stability
    ] == [(17, 1.0)]
    # 10 outfield players at 1.0, plus B and his captaincy at 4.7 each.
    assert result.objective_summary.baseline_points == pytest.approx(19.4)


@pytest.mark.parametrize(
    ("endpoint", "request_model"),
    [
        (algorithmService.optimize_squad, OptimizerConstrains),
        (algorithmService.run_sensitivity_analysis, SensitivityAnalysisRequest),
    ],
)
def test_differential_without_mini_league_id_returns_http_400(
    monkeypatch, endpoint, request_model
):
    prepare_differential_choice(monkeypatch)
    constrains = request_model(
        weeks=1, must_have=[], cant_have=[], differential_weight=0.2
    )

    with pytest.raises(HTTPException) as error:
        endpoint(constrains, None, None)

    assert error.value.status_code == 400
    assert error.value.detail == (
        "Podaj mini_league_id, aby użyć trybu Differential."
    )


def test_mini_league_eo_sums_rival_multipliers(monkeypatch):
    miniLeagueService._EO_CACHE.clear()
    requested = []
    picks = {
        2: [{"element": 7, "multiplier": 3}, {"element": 8, "multiplier": 0}],
        3: [{"element": 7, "multiplier": 1}, {"element": 8, "multiplier": 1}],
    }

    def fake_get_json(url):
        requested.append(url)
        if url.endswith("standings/"):
            return {
                "standings": {"results": [{"entry": i} for i in (1, 2, 3, 4)]}
            }
        return {"picks": picks[int(url.split("/entry/")[1].split("/")[0])]}

    monkeypatch.setattr(miniLeagueService, "_get_latest_gameweek", lambda _id: 18)
    monkeypatch.setattr(miniLeagueService, "_get_json", fake_get_json)

    first = miniLeagueService.get_mini_league_eo(55, top_n=2, exclude_entry_id=1)
    second = miniLeagueService.get_mini_league_eo(55, top_n=2, exclude_entry_id=1)

    assert first == second == {7: 2.0, 8: 0.5}
    assert len(requested) == 3

    def unavailable(_url):
        raise miniLeagueService.requests.ConnectionError("offline")

    monkeypatch.setattr(miniLeagueService, "_get_json", unavailable)
    with pytest.raises(HTTPException) as error:
        miniLeagueService.get_mini_league_eo(56)

    assert error.value.status_code == 502


