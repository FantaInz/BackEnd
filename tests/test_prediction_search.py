from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.dialects import postgresql

from app.controllers import playerController
from app.models.player import Player
from app.models.team import Team
from app.repositories import playerRepository
from app.utils.database import get_db
from app.views.player import PlayerSearch


@pytest.fixture
def players():
    team = Team(id=1, name="Team")
    return [
        Player(id=1, name="One", team=team, team_id=1, position=4, price=100,
               expectedPoints=[99, 5, 5], points=[0, 3, 1], availability=100),
        Player(id=2, name="Two", team=team, team_id=1, position=4, price=40,
               expectedPoints=[0, 4, 4], points=[0, 2, 4], availability=100),
        Player(id=3, name="Zero", team=team, team_id=1, position=4, price=0,
               expectedPoints=[0, 3, 3], points=[0, 1, 0], availability=100),
    ]


@pytest.fixture
def client(players, monkeypatch):
    monkeypatch.setattr(playerRepository, "search_players", lambda db, search: (players, len(players)))
    monkeypatch.setattr(playerRepository, "get_all_players", lambda db: players)
    monkeypatch.setattr(playerController, "get_current_gameweek", lambda: 2)
    monkeypatch.setattr(playerController, "get_overrides_for_gameweek", lambda db, gw: [])
    app = FastAPI()
    app.include_router(playerController.router)
    app.dependency_overrides[get_db] = lambda: None
    with TestClient(app) as test_client:
        yield test_client


@pytest.mark.parametrize(
    "metric,order,expected",
    [
        ("total_predicted_points", "desc", [1, 2, 3]),
        ("total_predicted_points", "asc", [3, 2, 1]),
        ("points_per_million", "desc", [2, 1, 3]),
        ("points_per_million", "asc", [3, 1, 2]),
    ],
)
def test_range_sort_paginates_after_sorting(client, metric, order, expected):
    payload = {
        "SortPoints": None, "startGameweek": 2, "rangeGameweek": 2,
        "sort_by": metric, "sort_order": order, "pageSize": 2,
    }
    first = client.post("/player/search", json=payload).json()
    second = client.post("/player/search", json={**payload, "pageNumber": 1}).json()
    results = first["players"] + second["players"]
    assert [player["id"] for player in results] == expected
    assert first["totalPages"] == 2
    by_id = {player["id"]: player for player in results}
    assert (by_id[1]["total_predicted_points"], by_id[1]["points_per_million"]) == (10, 1)
    assert (by_id[2]["total_predicted_points"], by_id[2]["points_per_million"]) == (8, 2)
    assert by_id[3]["points_per_million"] == 0


def test_range_sort_uses_adjusted_forecasts_before_pagination(client, players, monkeypatch):
    override = SimpleNamespace(player_id=1, scope="all_gws", override_mins=0)
    monkeypatch.setattr(playerController, "get_overrides_for_gameweek", lambda db, gw: [override])
    response = client.post("/player/search", json={
        "SortPoints": None, "startGameweek": 2, "rangeGameweek": 2,
        "sort_by": "total_predicted_points", "pageSize": 1,
    })
    assert response.status_code == 200
    assert response.json()["players"][0]["id"] == 2


def test_range_rounding_and_nonpositive_price(client, players):
    players[0].expectedPoints = [100, 1.235, 2.111]
    players[0].price = 70
    players[1].price = -1
    response = client.post("/player/search", json={
        "SortPoints": None, "startGameweek": 2, "rangeGameweek": 2,
        "sort_by": "points_per_million", "pageSize": 3,
    })
    assert response.status_code == 200
    data = response.json()
    by_id = {player["id"]: player for player in data["players"]}
    assert by_id[1]["total_predicted_points"] == 3.35
    assert by_id[1]["points_per_million"] == 0.48
    assert by_id[2]["points_per_million"] == 0.0
    assert data["totalPages"] == 1


@pytest.mark.parametrize("expected,column", [(True, '"expectedPoints"'), (False, "points")])
def test_legacy_single_gameweek_sort_uses_database_array_index(players, expected, column):
    class FakeDB:
        def execute(self, stmt):
            self.sql = str(stmt.compile(dialect=postgresql.dialect(), compile_kwargs={"literal_binds": True}))
            return self

        def scalars(self):
            return self

        def all(self):
            return players

    db = FakeDB()
    search = PlayerSearch(SortPoints={"gameweek": 2, "order": "desc", "expected": expected},
                          pageSize=1, pageNumber=1)
    page, count = playerRepository.search_players(db, search)
    assert f"players.{column}[2] DESC" in db.sql
    assert [player.id for player in page] == [2]
    assert count == 3
