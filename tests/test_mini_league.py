from app.controllers import miniLeagueController
from app.services import miniLeagueService


class _Response:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        pass

    def json(self):
        return self.payload


def _reset_cache():
    miniLeagueService._CACHE.clear()
    miniLeagueService._LATEST_GW_CACHE.clear()
    miniLeagueService._USER_LEAGUES_CACHE.clear()


def test_get_user_classic_leagues_returns_private_leagues_first(monkeypatch):
    _reset_cache()
    entry_id = 123
    requested_urls = []
    payload = {
        "leagues": {
            "classic": [
                {
                    "id": 2,
                    "name": "Overall",
                    "league_type": "s",
                    "entry_rank": 20,
                    "entry_last_rank": 18,
                },
                {
                    "id": 1,
                    "name": "Private league",
                    "league_type": "x",
                    "entry_rank": 3,
                    "entry_last_rank": 4,
                },
            ]
        }
    }

    def fake_get(url, timeout):
        assert timeout == 8
        requested_urls.append(url)
        return _Response(payload)

    monkeypatch.setattr(miniLeagueService.requests, "get", fake_get)

    leagues = miniLeagueService.get_user_leagues(entry_id)

    assert requested_urls == [
        f"https://fantasy.premierleague.com/api/entry/{entry_id}/"
    ]
    assert leagues == [
        {
            "id": 1,
            "name": "Private league",
            "league_type": "x",
            "entry_rank": 3,
            "entry_last_rank": 4,
        },
        {
            "id": 2,
            "name": "Overall",
            "league_type": "s",
            "entry_rank": 20,
            "entry_last_rank": 18,
        },
    ]
    assert miniLeagueService.get_user_leagues(entry_id) == leagues
    assert len(requested_urls) == 1


def test_user_classic_leagues_endpoint_filters_private_by_default(monkeypatch):
    leagues = [
        {"id": 1, "league_type": "x"},
        {"id": 2, "league_type": "s"},
    ]
    monkeypatch.setattr(
        miniLeagueController, "get_user_leagues", lambda entry_id: leagues
    )

    assert miniLeagueController.get_user_classic_leagues(123) == [leagues[0]]
    assert miniLeagueController.get_user_classic_leagues(
        123, private_only=False
    ) == leagues


def test_large_league_only_analyzes_max_rivals(monkeypatch):
    _reset_cache()
    entries = [
        {
            "entry": entry_id,
            "entry_name": f"Team {entry_id}",
            "player_name": f"Manager {entry_id}",
            "rank": entry_id,
            "total": 1000 - entry_id,
        }
        for entry_id in range(1, 51)
    ]
    requested_urls = []

    def fake_get(url, timeout):
        assert timeout == 8
        requested_urls.append(url)
        if url.endswith("bootstrap-static/"):
            return _Response({"events": [{"id": 18, "finished": True}]})
        if url.endswith("standings/"):
            return _Response(
                {"standings": {"results": entries, "has_next": True}}
            )
        if url.endswith("/picks/"):
            return _Response({"picks": []})
        if url.endswith("/history/"):
            return _Response({"chips": [], "current": []})
        raise AssertionError(f"Unexpected FPL API URL: {url}")

    monkeypatch.setattr(miniLeagueService.requests, "get", fake_get)

    summary = miniLeagueService.get_mini_league_summary(12345, max_rivals=7)

    assert summary["is_truncated"] is True
    assert summary["analyzed_rivals_count"] == 7
    assert len([url for url in requested_urls if "/picks/" in url]) == 7
    assert len([url for url in requested_urls if url.endswith("/history/")]) == 7
    analyzed_entry_ids = {
        int(url.split("/entry/")[1].split("/")[0])
        for url in requested_urls
        if "/entry/" in url
    }
    assert analyzed_entry_ids == set(range(1, 8))


def test_mini_league_calculates_eo_chips_hit_cost_and_last_captain(monkeypatch):
    _reset_cache()
    entries = [
        {
            "entry": entry_id,
            "entry_name": f"Team {entry_id}",
            "player_name": f"Manager {entry_id}",
            "rank": rank,
            "total": total,
        }
        for entry_id, rank, total in [(100, 1, 1000), (200, 2, 950), (300, 3, 900)]
    ]
    manager_payloads = {
        200: {
            "picks": [
                {"element": 10, "multiplier": 2},
                {"element": 11, "multiplier": 1},
            ],
            "history": {
                "chips": [{"name": "wildcard", "event": 8}],
                "current": [
                    {"event_transfers_cost": 8},
                    {"event_transfers_cost": 4},
                ],
            },
        },
        300: {
            "picks": [
                {"element": 10, "multiplier": 1},
                {"element": 12, "multiplier": 3},
            ],
            "history": {
                "chips": [{"name": "freehit", "event": 10}],
                "current": [{"event_transfers_cost": 0}],
            },
        },
    }

    def fake_get(url, timeout):
        assert timeout == 8
        if url.endswith("bootstrap-static/"):
            return _Response({"events": [{"id": 18, "finished": True}]})
        if url.endswith("standings/"):
            return _Response(
                {"standings": {"results": entries, "has_next": False}}
            )
        for entry_id, payload in manager_payloads.items():
            if f"/entry/{entry_id}/event/18/picks/" in url:
                return _Response({"picks": payload["picks"]})
            if f"/entry/{entry_id}/history/" in url:
                return _Response(payload["history"])
        raise AssertionError(f"Unexpected FPL API URL: {url}")

    monkeypatch.setattr(miniLeagueService.requests, "get", fake_get)

    summary = miniLeagueService.get_mini_league_summary(
        12346, user_entry_id=100
    )

    assert summary["rival_eo"] == {10: 1.5, 11: 0.5, 12: 1.5}
    rival_rows = {row["entry_id"]: row for row in summary["standings"]}
    assert rival_rows[200]["points_delta_to_user"] == -50
    assert rival_rows[200]["chips"] == [{"name": "wildcard", "event": 8}]
    assert rival_rows[200]["event_transfers_cost"] == 12
    assert rival_rows[200]["last_captain"] == 10
    assert rival_rows[300]["chips"] == [{"name": "freehit", "event": 10}]
    assert rival_rows[300]["event_transfers_cost"] == 0
    assert rival_rows[300]["last_captain"] == 12
