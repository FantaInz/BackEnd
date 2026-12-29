from types import SimpleNamespace

import pytest
import pandas as pd
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.controllers.auth.common import get_current_user
from app.controllers import planController, playerController, squadController
from app.controllers.xminsOverrideController import router
from app.models.xminsOverride import XMinsOverride
from app.models.player import Player
from app.models.squad import Squad
from app.models.team import Team
from app.repositories import xminsOverrideRepository
from app.services import chips as chips_service
from app.services.algorithm import algorithmService
from app.services.xminsOverrideService import apply_xmins_overrides
from app.utils.database import get_db
from app.views.xminsOverride import XMinsOverrideUpsert


@pytest.fixture
def db_session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    XMinsOverride.__table__.create(engine)
    with engine.begin() as connection:
        connection.execute(
            text("CREATE TABLE teams (id INTEGER PRIMARY KEY, name TEXT)")
        )
        connection.execute(
            text(
                "CREATE TABLE players (id INTEGER PRIMARY KEY, name TEXT, team_id INTEGER)"
            )
        )
    session_factory = sessionmaker(bind=engine, autoflush=False)
    session = session_factory()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


def test_repository_upsert_read_delete_and_clear(db_session):
    first = xminsOverrideRepository.upsert_override(
        db_session, 10, 5, 30, "next_gw", "injury return"
    )
    first_id = first.id
    updated = xminsOverrideRepository.upsert_override(
        db_session, 10, 5, 60, "all_gws", "fit again"
    )
    xminsOverrideRepository.upsert_override(
        db_session, 11, 5, 0, "next_gw", None
    )
    xminsOverrideRepository.upsert_override(
        db_session, 12, 6, 90, "next_gw", None
    )

    current_week = xminsOverrideRepository.get_overrides_for_gameweek(db_session, 5)
    assert len(current_week) == 2
    assert updated.id == first_id
    assert updated.override_mins == 60
    assert updated.scope == "all_gws"
    assert updated.note == "fit again"

    assert xminsOverrideRepository.delete_override(db_session, 10, 5)
    assert not xminsOverrideRepository.delete_override(db_session, 10, 5)
    assert xminsOverrideRepository.clear_overrides(db_session, 5) == 1
    assert [
        override.player_id
        for override in xminsOverrideRepository.get_overrides_for_gameweek(
            db_session, 6
        )
    ] == [12]


def test_all_gameweeks_override_remains_active_after_its_gameweek(db_session):
    original = xminsOverrideRepository.upsert_override(
        db_session, 10, 5, 90, "all_gws", None
    )

    assert xminsOverrideRepository.get_overrides_for_gameweek(db_session, 5) == [
        original
    ]
    assert xminsOverrideRepository.get_overrides_for_gameweek(db_session, 6) == [
        original
    ]

    later = xminsOverrideRepository.upsert_override(
        db_session, 10, 6, 0, "next_gw", None
    )
    assert xminsOverrideRepository.get_overrides_for_gameweek(db_session, 6) == [
        later
    ]
    assert xminsOverrideRepository.get_overrides_for_gameweek(db_session, 7) == [
        original
    ]


@pytest.mark.parametrize("minutes", [-0.1, 90.1])
def test_override_minutes_validation_rejects_values_outside_range(minutes):
    with pytest.raises(ValidationError):
        XMinsOverrideUpsert(override_mins=minutes)


def test_all_gameweeks_use_unadjusted_predictions_from_index_zero():
    df = pd.DataFrame(
        [
            {
                "id": 10,
                "expectedPoints": [0.0, 0.0, 0.44, 0.43],
                "expectedPointsWithoutXMins": [4.5, 4.1, 3.9, 4.2],
            }
        ]
    )
    override = SimpleNamespace(
        player_id=10, override_mins=90.0, scope="all_gws"
    )

    adjusted = apply_xmins_overrides(df, [override], start_gw=4, weeks=4)

    assert adjusted.iloc[0]["expectedPoints"] == [4.5, 4.1, 3.9, 4.2]


def test_solver_xmins_override_uses_padded_forecast_index_for_gw18():
    base_points = [0.0] * 17 + [0.44, 0.43, 0.44, 0.45, 0.44]
    points_without_xmins = [0.0] * 17 + [4.22, 4.29, 4.23, 4.49, 4.19]
    df = pd.DataFrame(
        [
            {
                "id": 10,
                "expectedPoints": base_points,
                "expectedPointsWithoutXMins": points_without_xmins,
            }
        ]
    )
    override = SimpleNamespace(
        player_id=10, override_mins=90.0, scope="all_gws"
    )

    solver_df = algorithmService.apply_xmins_overrides(
        df, db=None, start_gw=18, weeks=5, overrides=[override]
    )

    assert solver_df.iloc[0]["expectedPoints"][17] == 4.22
    assert solver_df.iloc[0]["expectedPoints"][17:22] == [
        4.22,
        4.29,
        4.23,
        4.49,
        4.19,
    ]


def test_next_gameweek_scales_unadjusted_prediction_without_shifting():
    df = pd.DataFrame(
        [
            {
                "id": 10,
                "expectedPoints": [0.0, 0.0, 0.44, 0.43],
                "expectedPointsWithoutXMins": [4.5, 4.1, 3.9, 4.2],
            }
        ]
    )
    override = SimpleNamespace(
        player_id=10, override_mins=60.0, scope="next_gw"
    )

    adjusted = apply_xmins_overrides(df, [override], start_gw=4, weeks=4)

    assert adjusted.iloc[0]["expectedPoints"] == [3.0, 0.0, 0.44, 0.43]


def test_zero_minutes_sets_next_gameweek_prediction_to_zero():
    df = pd.DataFrame(
        [
            {
                "id": 10,
                "expectedPoints": [0.0, 0.0, 0.44, 0.43],
                "expectedPointsWithoutXMins": [4.5, 4.1, 3.9, 4.2],
            }
        ]
    )
    override = SimpleNamespace(
        player_id=10, override_mins=0.0, scope="next_gw"
    )

    adjusted = apply_xmins_overrides(df, [override], start_gw=4, weeks=4)

    assert adjusted.iloc[0]["expectedPoints"] == [0.0, 0.0, 0.44, 0.43]


def test_repository_rejects_minutes_outside_range(db_session):
    with pytest.raises(ValueError, match="between 0 and 90"):
        xminsOverrideRepository.upsert_override(
            db_session, 10, 5, 91, "next_gw", None
        )


def test_admin_override_endpoints_support_upsert_list_delete_and_clear(
    db_session, monkeypatch
):
    monkeypatch.setattr(chips_service, "get_current_gameweek", lambda: 7)
    with db_session.begin():
        db_session.execute(text("INSERT INTO teams (id, name) VALUES (3, 'Team 3')"))
        db_session.execute(
            text("INSERT INTO players (id, name, team_id) VALUES (10, 'Player 10', 3)")
        )

    application = FastAPI()
    application.include_router(router, prefix="/api")

    def override_db():
        yield db_session

    application.dependency_overrides[get_db] = override_db
    application.dependency_overrides[get_current_user] = lambda: object()

    with TestClient(application) as client:
        created = client.put(
            "/api/admin/xmins-overrides/10",
            json={"override_mins": 25, "note": "returning"},
        )
        assert created.status_code == 200
        assert created.json()["gameweek"] == 7
        assert created.json()["scope"] == "next_gw"
        assert created.json()["player_name"] == "Player 10"
        assert created.json()["team_name"] == "Team 3"

        updated = client.put(
            "/api/admin/xmins-overrides/10",
            json={"override_mins": 90, "scope": "all_gws", "gameweek": 7},
        )
        assert updated.status_code == 200
        assert updated.json()["override_mins"] == 90
        assert updated.json()["scope"] == "all_gws"

        invalid = client.put(
            "/api/admin/xmins-overrides/10", json={"override_mins": 91}
        )
        assert invalid.status_code == 422
        assert len(client.get("/api/admin/xmins-overrides").json()) == 1
        assert client.delete("/api/admin/xmins-overrides/10").json() == {
            "deleted": True
        }

        for player_id in (10, 11):
            assert client.put(
                f"/api/admin/xmins-overrides/{player_id}",
                json={"override_mins": 0, "gameweek": 7},
            ).status_code == 200
        assert client.delete("/api/admin/xmins-overrides").json() == {"deleted": 2}


def test_predictions_endpoint_returns_adjusted_points_and_override_flag(
    db_session, monkeypatch
):
    base_points = [0.0] * 17 + [0.44, 0.43, 0.44, 0.45, 0.44]
    points_without_xmins = [0.0] * 17 + [4.22, 4.29, 4.23, 4.49, 4.19]
    player = Player(
        id=165,
        name="Returning Player",
        web_name="Returning",
        team_id=3,
        position=4,
        price=100,
        expectedPoints=base_points,
        expectedPointsWithoutXMins=points_without_xmins,
        points=[2, 4, 1],
        availability=0,
        team=Team(id=3, name="Team 3"),
    )
    peer = Player(
        id=166,
        name="Peer Player",
        web_name="Peer",
        team_id=3,
        position=4,
        price=101,
        expectedPoints=[0.0] * 17 + [0.0, 4.0, 0.0, 0.0, 0.0],
        points=[1, 2, 3],
        availability=100,
        team=Team(id=3, name="Team 3"),
    )
    xminsOverrideRepository.upsert_override(
        db_session, 165, 17, 90, "all_gws", None
    )
    monkeypatch.setattr(
        playerController.playerRepository,
        "search_players",
        lambda *_args: ([player], 1),
    )
    monkeypatch.setattr(
        playerController.playerRepository,
        "get_all_players",
        lambda _db: [player, peer],
    )
    monkeypatch.setattr(
        playerController, "get_current_gameweek", lambda: 18
    )

    application = FastAPI()
    application.include_router(playerController.router, prefix="/api")

    def override_db():
        yield db_session

    application.dependency_overrides[get_db] = override_db
    with TestClient(application) as client:
        response = client.post(
            "/api/player/search",
            json={"SortPoints": None, "pageSize": 10, "pageNumber": 0},
        )

    assert response.status_code == 200
    result = response.json()["players"][0]
    assert float(result["expectedPoints"][17]) == 4.22
    assert result["has_xmins_override"] is True


def test_plan_details_return_xmins_adjusted_padded_forecasts(db_session, monkeypatch):
    base_points = [0.0] * 17 + [0.44, 0.43, 0.44, 0.45, 0.44]
    points_without_xmins = [0.0] * 17 + [4.22, 4.29, 4.23, 4.49, 4.19]
    player = Player(
        id=165,
        name="Returning Player",
        web_name="Returning",
        team_id=3,
        position=4,
        price=100,
        expectedPoints=base_points,
        expectedPointsWithoutXMins=points_without_xmins,
        points=[2, 4, 1],
        availability=0,
        team=Team(id=3, name="Team 3"),
    )
    plan_model = SimpleNamespace(
        id=1,
        user_id=1,
        squad_id=1,
        name="Plan",
        start_gameweek=18,
        end_gameweek=22,
        futureSquads=[
            SimpleNamespace(
                id=1,
                plan_id=1,
                gameweek=18,
                estimatedPoints=0,
                active_chip=None,
                team=[player],
                subs=[],
                captain=player,
                vice_captain=None,
            )
        ],
        futureTransfers=[],
    )
    xminsOverrideRepository.upsert_override(
        db_session, 165, 17, 90, "all_gws", None
    )
    monkeypatch.setattr(
        planController.planRepository,
        "get_plan_by_id",
        lambda *_args: plan_model,
    )

    application = FastAPI()
    application.include_router(planController.router, prefix="/api")

    def override_db():
        yield db_session

    application.dependency_overrides[get_db] = override_db
    application.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
        id=1
    )
    with TestClient(application) as client:
        response = client.get("/api/plan/get/1")

    assert response.status_code == 200
    result = response.json()["squads"][0]
    assert float(result["team"][0]["expectedPoints"][17]) == 4.22
    assert result["team"][0]["has_xmins_override"] is True


def test_squad_optimize_uses_previous_all_gameweeks_override_when_omitted(
    db_session, monkeypatch
):
    base_points = [0.0] * 17 + [0.44, 0.43, 0.44, 0.45, 0.44]
    points_without_xmins = [0.0] * 17 + [4.22, 4.29, 4.23, 4.49, 4.19]
    player = Player(
        id=165,
        name="Returning Player",
        web_name="Returning",
        team_id=3,
        position=4,
        price=100,
        expectedPoints=base_points,
        expectedPointsWithoutXMins=points_without_xmins,
        points=[2, 4, 1],
        availability=0,
        team=Team(id=3, name="Team 3"),
    )
    peer = Player(
        id=166, name="Peer", team_id=4, position=3, price=50,
        expectedPoints=[1.0] * 22, points=[], availability=100,
        team=Team(id=4, name="Team 4"),
    )
    squad = SimpleNamespace(
        id=1,
        lastUpdate=17,
        transferBudget=100,
        freeTransfers=1,
        players=[player, peer],
        transfers=[],
    )
    xminsOverrideRepository.upsert_override(
        db_session, 165, 17, 90, "all_gws", None
    )
    requested_gameweeks = []

    class FakeResult:
        def __init__(self, values):
            self.values = values

        def scalars(self):
            return self

        def first(self):
            return self.values[0] if self.values else None

        def all(self):
            return self.values

    class FakeOptimizationDb:
        def execute(self, statement):
            model = statement.column_descriptions[0]["entity"]
            if model is Squad:
                return FakeResult([squad])
            if model is Player:
                ids = next(iter(statement.compile().params.values()), None)
                return FakeResult([
                    item for item in (player, peer)
                    if ids is None or item.id in ids
                ])
            raise AssertionError(f"Unexpected query for {model}")

    fake_db = FakeOptimizationDb()
    monkeypatch.setattr(
        algorithmService,
        "sync_player_prices",
        lambda _db: {165: 100},
    )
    monkeypatch.setattr(
        algorithmService,
        "get_wildcard_purchase_prices",
        lambda *_args: {},
    )
    monkeypatch.setattr(algorithmService, "encode_squad", lambda *_args: [1, 1])

    def get_active_overrides(_db, gameweek):
        requested_gameweeks.append(gameweek)
        return xminsOverrideRepository.get_overrides_for_gameweek(
            db_session, gameweek
        )

    monkeypatch.setattr(
        algorithmService, "get_overrides_for_gameweek", get_active_overrides
    )

    def solve_prepared(
        constrains,
        squad_obj,
        players_num,
        df,
        _current_squad,
        _planned_chips,
        db,
        **_kwargs,
    ):
        def decisions(*values):
            return [
                [SimpleNamespace(value=lambda value=value: value) for value in values]
                for _ in range(constrains.weeks)
            ]

        plan = algorithmService.get_planSchema(
            db,
            squad_obj,
            decisions(1, 1),
            decisions(0, 0),
            decisions(0, 0),
            decisions(1, 0),
            decisions(0, 0),
            constrains.weeks,
            players_num,
            squad_obj.lastUpdate,
            [player.id, peer.id],
            expected_points_by_player=dict(zip(df.id, df.expectedPoints)),
        )
        return SimpleNamespace(expected_points=0), plan

    monkeypatch.setattr(
        algorithmService, "_solve_prepared", solve_prepared
    )
    application = FastAPI()
    application.include_router(squadController.router, prefix="/api")
    application.dependency_overrides[get_db] = lambda: fake_db
    application.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
        squad_id=1
    )

    with TestClient(application) as client:
        response = client.post(
            "/api/squad/optimize",
            json={"weeks": 5, "must_have": [], "cant_have": []},
        )

    assert response.status_code == 200
    assert requested_gameweeks == [18]
    assert (
        float(response.json()["squads"][0]["team"][0]["expectedPoints"][17])
        == 4.22
    )
