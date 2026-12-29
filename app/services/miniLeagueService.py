import logging
import threading
import time
from dataclasses import dataclass, field

import requests
from fastapi import HTTPException


FPL_API_URL = "https://fantasy.premierleague.com/api/"
CACHE_TTL_SECONDS = 600
EO_CACHE_TTL_SECONDS = 900
MAX_RIVALS_LIMIT = 20

logger = logging.getLogger(__name__)


@dataclass
class _ManagerData:
    chips: list[dict]
    event_transfers_cost: int
    last_captain: int | None
    picks: list[dict]


@dataclass
class _LeagueCache:
    expires_at: float
    has_next: bool
    results: list[dict]
    managers: dict[int, _ManagerData | None] = field(default_factory=dict)


_CACHE: dict[tuple[int, int], _LeagueCache] = {}
_LATEST_GW_CACHE: dict[int, tuple[float, int]] = {}
_USER_LEAGUES_CACHE: dict[int, tuple[float, list[dict]]] = {}
_EO_CACHE: dict[tuple[int, int, int | None], tuple[float, dict[int, float]]] = {}
_CACHE_LOCK = threading.RLock()


def _get_json(url: str) -> dict:
    response = requests.get(url, timeout=8)
    response.raise_for_status()
    return response.json()


def _get_latest_gameweek(league_id: int) -> int:
    cached = _LATEST_GW_CACHE.get(league_id)
    if cached is not None and cached[0] > time.monotonic():
        return cached[1]

    events = _get_json(f"{FPL_API_URL}bootstrap-static/")["events"]
    current_events = [event for event in events if event.get("is_current")]
    finished_events = [event for event in events if event.get("finished")]
    next_events = [event for event in events if event.get("is_next")]
    if current_events:
        latest_gw = int(current_events[0]["id"])
    elif finished_events:
        latest_gw = max(int(event["id"]) for event in finished_events)
    elif next_events:
        latest_gw = int(next_events[0]["id"])
    elif events:
        latest_gw = max(int(event["id"]) for event in events)
    else:
        raise ValueError("FPL did not return any gameweeks")

    _LATEST_GW_CACHE[league_id] = (
        time.monotonic() + CACHE_TTL_SECONDS,
        latest_gw,
    )
    return latest_gw


def get_user_leagues(entry_id: int) -> list[dict]:
    with _CACHE_LOCK:
        cached = _USER_LEAGUES_CACHE.get(entry_id)
        if cached is not None and cached[0] > time.monotonic():
            return cached[1]

        payload = _get_json(f"{FPL_API_URL}entry/{entry_id}/")
        leagues = [
            {
                "id": int(league["id"]),
                "name": league["name"],
                "league_type": league["league_type"],
                "entry_rank": league["entry_rank"],
                "entry_last_rank": league["entry_last_rank"],
            }
            for league in payload["leagues"]["classic"]
        ]
        leagues.sort(key=lambda league: league["league_type"] != "x")
        _USER_LEAGUES_CACHE[entry_id] = (
            time.monotonic() + CACHE_TTL_SECONDS,
            leagues,
        )
        return leagues


def _load_manager_data(entry_id: int, latest_gw: int) -> _ManagerData:
    picks = _get_json(
        f"{FPL_API_URL}entry/{entry_id}/event/{latest_gw}/picks/"
    )["picks"]
    history = _get_json(f"{FPL_API_URL}entry/{entry_id}/history/")
    chips = [
        {"name": str(chip["name"]), "event": int(chip["event"])}
        for chip in history["chips"]
    ]
    event_transfers_cost = sum(
        int(event.get("event_transfers_cost", 0))
        for event in history["current"]
    )
    last_captain = next(
        (
            int(pick["element"])
            for pick in picks
            if int(pick.get("multiplier", 0)) >= 2
        ),
        None,
    )
    return _ManagerData(
        chips=chips,
        event_transfers_cost=event_transfers_cost,
        last_captain=last_captain,
        picks=picks,
    )


def get_mini_league_eo(
    league_id: int,
    top_n: int = 5,
    exclude_entry_id: int | None = None,
) -> dict[int, float]:
    cache_key = (league_id, top_n, exclude_entry_id)
    with _CACHE_LOCK:
        cached = _EO_CACHE.get(cache_key)
        if cached is not None and cached[0] > time.monotonic():
            return cached[1]

        try:
            latest_gw = _get_latest_gameweek(league_id)
            standings = _get_json(
                f"{FPL_API_URL}leagues-classic/{league_id}/standings/"
            )["standings"]["results"]
            rival_ids = [
                int(row["entry"])
                for row in standings
                if int(row["entry"]) != exclude_entry_id
            ][:top_n]
            totals: dict[int, int] = {}
            for entry_id in rival_ids:
                picks = _get_json(
                    f"{FPL_API_URL}entry/{entry_id}/event/{latest_gw}/picks/"
                )["picks"]
                for pick in picks:
                    player_id = int(pick["element"])
                    totals[player_id] = (
                        totals.get(player_id, 0) + int(pick["multiplier"])
                    )
        except (requests.RequestException, ValueError, KeyError, TypeError) as error:
            raise HTTPException(
                status_code=502,
                detail="Nie udało się pobrać danych mini-ligi z FPL API.",
            ) from error

        # Without rivals every player would get the same boost.
        if not rival_ids:
            raise HTTPException(
                status_code=400, detail="Brak rywali w wybranej mini-lidze."
            )

        ml_eo = {
            player_id: total / len(rival_ids)
            for player_id, total in totals.items()
        }
        _EO_CACHE[cache_key] = (time.monotonic() + EO_CACHE_TTL_SECONDS, ml_eo)
        return ml_eo


def get_mini_league_summary(
    league_id: int,
    user_entry_id: int | None = None,
    max_rivals: int = 15,
) -> dict:
    if max_rivals < 1:
        raise ValueError("max_rivals must be at least 1")
    max_rivals = min(max_rivals, MAX_RIVALS_LIMIT)

    with _CACHE_LOCK:
        latest_gw = _get_latest_gameweek(league_id)
        cache_key = (league_id, latest_gw)
        cache = _CACHE.get(cache_key)
        if cache is None or cache.expires_at <= time.monotonic():
            standings = _get_json(
                f"{FPL_API_URL}leagues-classic/{league_id}/standings/"
            )["standings"]
            cache = _LeagueCache(
                expires_at=time.monotonic() + CACHE_TTL_SECONDS,
                has_next=bool(standings.get("has_next")),
                results=standings["results"],
            )
            _CACHE[cache_key] = cache

        rivals = [
            row for row in cache.results if int(row["entry"]) != user_entry_id
        ][:max_rivals]
        for rival in rivals:
            entry_id = int(rival["entry"])
            if entry_id in cache.managers:
                continue
            try:
                cache.managers[entry_id] = _load_manager_data(entry_id, latest_gw)
            except (
                requests.RequestException,
                ValueError,
                KeyError,
                TypeError,
            ) as error:
                logger.warning(
                    "Skipping Mini-League entry %s after FPL API error: %s",
                    entry_id,
                    error,
                )
                cache.managers[entry_id] = None

        user_total = next(
            (
                int(row["total"])
                for row in cache.results
                if int(row["entry"]) == user_entry_id
            ),
            None,
        )
        rival_eo_totals: dict[int, int] = {}
        analyzed_rivals_count = 0
        for rival in rivals:
            manager = cache.managers[int(rival["entry"])]
            if manager is None:
                continue
            analyzed_rivals_count += 1
            for pick in manager.picks:
                player_id = int(pick["element"])
                rival_eo_totals[player_id] = (
                    rival_eo_totals.get(player_id, 0)
                    + int(pick.get("multiplier", 0))
                )
        rival_eo = {
            player_id: total / analyzed_rivals_count
            for player_id, total in rival_eo_totals.items()
        } if analyzed_rivals_count else {}

        standings_summary = []
        for row in cache.results:
            entry_id = int(row["entry"])
            manager = cache.managers.get(entry_id)
            total_points = int(row["total"])
            standings_summary.append(
                {
                    "position": int(row["rank"]),
                    "entry_id": entry_id,
                    "team_name": row["entry_name"],
                    "manager_name": row.get("player_name"),
                    "points": total_points,
                    "points_delta_to_user": (
                        total_points - user_total if user_total is not None else None
                    ),
                    "chips": manager.chips if manager is not None else None,
                    "event_transfers_cost": (
                        manager.event_transfers_cost
                        if manager is not None
                        else None
                    ),
                    "last_captain": manager.last_captain if manager is not None else None,
                }
            )

        return {
            "league_id": league_id,
            "latest_gw": latest_gw,
            "is_truncated": cache.has_next or len(cache.results) > max_rivals,
            "analyzed_rivals_count": analyzed_rivals_count,
            "standings": standings_summary,
            "rival_eo": rival_eo,
        }
