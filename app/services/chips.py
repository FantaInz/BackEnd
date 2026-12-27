from collections import Counter
from typing import Mapping, Sequence, TypedDict

import requests


FPL_API_URL = "https://fantasy.premierleague.com/api/"
CHIP_NAMES = ("wildcard", "freehit", "bboost", "3xc")


class ChipUsage(TypedDict):
    name: str
    event: int


class ChipStatus(TypedDict):
    used_events: list[int]
    available_first_half: bool
    available_second_half: bool
    renews_at_gw: int | None
    expires_at_gw: int


def get_used_chips(team_id: int) -> list[ChipUsage]:
    response = requests.get(f"{FPL_API_URL}entry/{team_id}/history/", timeout=15)
    response.raise_for_status()
    chips = response.json()["chips"]
    return [{"name": chip["name"], "event": int(chip["event"])} for chip in chips]


def get_current_gameweek() -> int:
    response = requests.get(f"{FPL_API_URL}bootstrap-static/", timeout=15)
    response.raise_for_status()
    events = response.json()["events"]

    for event in events:
        if event["is_current"]:
            return int(event["id"])
    for event in events:
        if event["is_next"]:
            return int(event["id"])
    if events:
        return max(int(event["id"]) for event in events)
    raise ValueError("FPL did not return any gameweeks")


def calculate_chip_status(
    current_gw: int, used_chips: Sequence[Mapping[str, object]]
) -> dict[str, ChipStatus]:
    if not 1 <= current_gw <= 38:
        raise ValueError("current_gw must be between 1 and 38")

    used_events: dict[str, list[int]] = {name: [] for name in CHIP_NAMES}
    for chip in used_chips:
        name = chip["name"]
        if name in used_events:
            used_events[name].append(int(chip["event"]))

    statuses: dict[str, ChipStatus] = {}
    for name in CHIP_NAMES:
        events = sorted(used_events[name])
        available_first_half = (
            not any(event <= 19 for event in events) and current_gw <= 19
        )
        available_second_half = not any(event >= 20 for event in events)
        statuses[name] = {
            "used_events": events,
            "available_first_half": available_first_half,
            "available_second_half": available_second_half,
            "renews_at_gw": 20 if current_gw <= 19 else None,
            "expires_at_gw": 19 if available_first_half else 38,
        }
    return statuses


def validate_planned_chips(
    planned_chips: Mapping[int, str],
    used_chips: Sequence[Mapping[str, object]],
) -> None:
    combined: list[tuple[int, str]] = []
    for chip in used_chips:
        name = chip["name"]
        if name in CHIP_NAMES:
            combined.append((int(chip["event"]), str(name)))

    for gameweek, name in planned_chips.items():
        if type(gameweek) is not int or not 1 <= gameweek <= 38:
            raise ValueError("planned gameweeks must be between 1 and 38")
        if name not in CHIP_NAMES:
            raise ValueError(f"unknown chip: {name}")
        combined.append((gameweek, name))

    gameweeks = [gameweek for gameweek, _ in combined]
    if len(gameweeks) != len(set(gameweeks)):
        raise ValueError("only one chip can be used in a gameweek")

    uses_per_half: Counter[tuple[str, int]] = Counter(
        (name, 1 if gameweek <= 19 else 2) for gameweek, name in combined
    )
    if any(count > 1 for count in uses_per_half.values()):
        raise ValueError("a chip can only be used once in each half of the season")

    freehit_gameweeks = {
        gameweek for gameweek, name in combined if name == "freehit"
    }
    if 19 in freehit_gameweeks and 20 in freehit_gameweeks:
        raise ValueError("freehit cannot be used in both GW19 and GW20")
