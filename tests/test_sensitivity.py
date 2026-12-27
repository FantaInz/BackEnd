from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
from pydantic import ValidationError

from app.services.algorithm import algorithmService
from app.views.optimizerConstrains import SensitivityAnalysisRequest


def make_request(**overrides):
    values = {
        "weeks": 1,
        "must_have": [],
        "cant_have": [],
    }
    values.update(overrides)
    return SensitivityAnalysisRequest(**values)


def run_analysis(monkeypatch, expected_points, **request_overrides):
    positions = [1, 1] + [2] * 5 + [3] * 5 + [4] * 3
    df = pd.DataFrame(
        [
            {
                "id": player_id,
                "name": f"player-{player_id}",
                "position": positions[player_id - 1],
                "team_id": player_id,
                "buy_price": 50,
                "sell_price": 50,
                "expectedPoints": [points],
            }
            for player_id, points in enumerate(expected_points, start=1)
        ]
    )
    squad = SimpleNamespace(
        lastUpdate=0, id=1, transferBudget=1000, freeTransfers=1
    )
    monkeypatch.setattr(
        algorithmService,
        "_prepare_optimization",
        lambda *_args: (
            squad,
            [],
            len(df),
            df.copy(),
            np.ones(len(df)),
        ),
    )
    return algorithmService.run_sensitivity_analysis(
        make_request(**request_overrides), db=None, user=object()
    )


def test_sensitivity_is_deterministic_for_same_seed(monkeypatch):
    expected_points = [5, 4, 6, 5, 4, 3, 2, 8, 7.5, 6, 5, 4, 3, 2, 1]

    first = run_analysis(
        monkeypatch, expected_points, n_runs=8, noise_pct=0.15, seed=42
    )
    second = run_analysis(
        monkeypatch, expected_points, n_runs=8, noise_pct=0.15, seed=42
    )

    assert first.model_dump() == second.model_dump()


def test_dominant_player_has_stable_captaincy(monkeypatch):
    result = run_analysis(
        monkeypatch,
        [5, 4, 6, 5, 4, 3, 2, 20, 8, 6, 5, 4, 3, 2, 1],
        n_runs=12,
        noise_pct=0.12,
    )

    assert result.captain_stability[0].player_id == 8
    assert result.captain_stability[0].frequency == 1.0


def test_near_equal_players_share_captaincy(monkeypatch):
    result = run_analysis(
        monkeypatch,
        [5, 4, 6, 5, 4, 3, 2, 10, 9.99, 6, 5, 4, 3, 2, 1],
        n_runs=12,
        noise_pct=0.15,
    )

    captain_ids = {entry.player_id for entry in result.captain_stability}
    assert captain_ids == {8, 9}
    assert all(entry.frequency < 1.0 for entry in result.captain_stability)


@pytest.mark.parametrize(
    "overrides",
    [
        {"n_runs": 31},
        {"noise_pct": 0.31},
    ],
)
def test_sensitivity_request_rejects_values_above_limits(overrides):
    with pytest.raises(ValidationError):
        make_request(**overrides)
