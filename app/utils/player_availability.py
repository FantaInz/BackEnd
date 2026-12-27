from typing import Any, Mapping


def parse_availability(element: Mapping[str, Any]) -> int:
    chance = element.get("chance_of_playing_next_round")
    if chance is not None:
        return int(chance)
    if element.get("status") == "a":
        return 100
    return 0
