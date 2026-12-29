from types import SimpleNamespace

from app.repositories.squadRepository import get_pick_captain_ids
from app.views.squad import SquadSchema


def test_get_pick_captain_ids_returns_captain_and_vice_captain():
    picks = [
        {"element": 12, "is_captain": True, "is_vice_captain": False},
        {"element": 34, "is_captain": False, "is_vice_captain": True},
    ]

    assert get_pick_captain_ids(picks) == (12, 34)


def test_get_pick_captain_ids_allows_missing_roles():
    assert get_pick_captain_ids([{"element": 12}]) == (None, None)


def test_squad_schema_includes_captain_ids():
    squad = SimpleNamespace(
        id=1,
        name="Test Squad",
        transferBudget=100,
        freeTransfers=1,
        lastUpdate=10,
        captain_id=12,
        vice_captain_id=34,
        players=[],
        transfers=[],
    )

    response = SquadSchema.from_model(squad)

    assert response.captainId == 12
    assert response.viceCaptainId == 34
