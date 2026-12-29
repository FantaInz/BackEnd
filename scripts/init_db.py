#!/usr/bin/env python3
"""Create the backend schema and seed current FPL teams and players."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any

import requests
from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.engine import URL
from sqlalchemy.dialects.postgresql import insert

BACKEND_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_ROOT))
load_dotenv(BACKEND_ROOT / ".env")

# Import all models so create_all sees the complete application schema.
from app.models import (
    futureSquad,
    futureTransfer,
    plan,
    player,
    squad,
    team,
    transfer,
    user,
    xminsOverride,
)
from app.models.player import Player
from app.models.team import Team
from app.utils.database import Base
from app.utils.player_availability import parse_availability

FPL_BOOTSTRAP_URL = "https://fantasy.premierleague.com/api/bootstrap-static/"
GAMEWEEK_COUNT = 38


def database_url() -> URL:
    required = ("DB_NAME", "DB_USER", "DB_PASSWORD", "DB_HOST")
    missing = [name for name in required if not os.environ.get(name)]
    if missing:
        raise ValueError(
            "Missing database environment variables: " + ", ".join(missing)
        )

    return URL.create(
        "postgresql+psycopg2",
        username=os.environ["DB_USER"],
        password=os.environ["DB_PASSWORD"],
        host=os.environ["DB_HOST"],
        port=5432,
        database=os.environ["DB_NAME"],
    )


def load_fpl_data() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    response = requests.get(FPL_BOOTSTRAP_URL, timeout=30)
    response.raise_for_status()
    data = response.json()

    teams = [
        {"id": int(team_data["id"]), "name": team_data["name"]}
        for team_data in data["teams"]
    ]
    gameweek_count = max(GAMEWEEK_COUNT, len(data.get("events", [])))
    players = []
    for element in data["elements"]:
        players.append(
            {
                "id": int(element["id"]),
                "name": f"{element['first_name']} {element['second_name']}",
                "web_name": element.get("web_name") or None,
                "team_id": int(element["team"]),
                "position": int(element["element_type"]),
                "price": int(element["now_cost"]),
                "expectedPoints": [0] * gameweek_count,
                "points": [],
                "availability": parse_availability(element),
            }
        )

    if not teams or not players:
        raise ValueError("FPL bootstrap-static returned no teams or players.")
    return teams, players


def main() -> None:
    teams, players = load_fpl_data()
    engine = create_engine(database_url())
    try:
        Base.metadata.create_all(engine)
        with engine.begin() as connection:
            connection.exec_driver_sql(
                "ALTER TABLE players ADD COLUMN IF NOT EXISTS web_name VARCHAR"
            )
            connection.exec_driver_sql(
                'ALTER TABLE players ADD COLUMN IF NOT EXISTS '
                '"expectedPointsWithoutXMins" NUMERIC(4, 2)[]'
            )
            connection.exec_driver_sql(
                'ALTER TABLE "futureSquads" '
                "ADD COLUMN IF NOT EXISTS active_chip VARCHAR"
            )
            connection.exec_driver_sql(
                'ALTER TABLE "futureSquads" '
                "ADD COLUMN IF NOT EXISTS vice_captain_id INTEGER REFERENCES players(id)"
            )
            team_insert = insert(Team).values(teams)
            connection.execute(
                team_insert.on_conflict_do_update(
                    index_elements=[Team.id],
                    set_={"name": team_insert.excluded.name},
                )
            )

            player_insert = insert(Player).values(players)
            connection.execute(
                player_insert.on_conflict_do_update(
                    index_elements=[Player.id],
                    set_={
                        "name": player_insert.excluded.name,
                        "web_name": player_insert.excluded.web_name,
                        "team_id": player_insert.excluded.team_id,
                        "position": player_insert.excluded.position,
                        "price": player_insert.excluded.price,
                        "availability": player_insert.excluded.availability,
                    },
                )
            )
    finally:
        engine.dispose()

    print(f"Created tables and upserted {len(teams)} teams and {len(players)} players.")


if __name__ == "__main__":
    main()
