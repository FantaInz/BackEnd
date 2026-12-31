from types import SimpleNamespace
from unittest.mock import Mock

import requests

from app.repositories import squadRepository
from app.views.squad import SquadSchema


def test_get_live_points_uses_the_requested_gameweek(monkeypatch):
    response = Mock()
    response.json.return_value = {
        "elements": [
            {"id": 1, "stats": {"total_points": 6}},
            {"id": 2, "stats": {"total_points": 3}},
        ]
    }
    get = Mock(return_value=response)
    monkeypatch.setattr(squadRepository.requests, "get", get)

    assert squadRepository.get_live_points(21) == {1: 6, 2: 3}
    get.assert_called_once_with(
        "https://fantasy.premierleague.com/api/event/21/live/", timeout=8
    )
    response.raise_for_status.assert_called_once_with()


def test_get_live_points_falls_back_when_the_request_times_out(monkeypatch):
    monkeypatch.setattr(
        squadRepository.requests,
        "get",
        Mock(side_effect=requests.Timeout("timed out")),
    )

    assert squadRepository.get_live_points(21) == {}


def test_calculate_actual_points_applies_pick_multipliers():
    picks = [
        {"element": 1, "multiplier": 1},
        {"element": 2, "multiplier": 2},
        {"element": 3, "multiplier": 3},
        {"element": 4, "multiplier": 0},
    ]

    assert squadRepository.calculate_actual_points(
        picks, {1: 4, 2: 6, 3: 5, 4: 9}
    ) == {1: 4, 2: 12, 3: 15, 4: 0}


def test_squad_schema_includes_live_points_and_gameweek_total():
    player = SimpleNamespace(
        id=1,
        name="Test Player",
        web_name="Test",
        position=1,
        price=50,
        points=[0],
        expectedPoints=[],
        availability=100,
        team=SimpleNamespace(id=1, name="Test Team", code=1),
    )
    squad = SimpleNamespace(
        id=42,
        name="Test Squad",
        transferBudget=100,
        freeTransfers=1,
        lastUpdate=21,
        captain_id=1,
        vice_captain_id=None,
        actual_points_by_id={1: 12},
        actual_points_total=69,
        pick_positions={1: 1},
        players=[player],
        transfers=[],
    )

    response = SquadSchema.from_model(squad)

    assert response.players[0].actual_points == 12
    assert response.actual_points_total == 69
