from typing import Annotated, Literal

from pydantic import BaseModel, Field


ChipName = Literal["wildcard", "freehit", "bboost", "3xc"]


class OptimizerConstrains(BaseModel):
    weeks: int
    must_have: list[int]
    cant_have: list[int]
    excluded_teams: list[int] = Field(
        default_factory=list,
        description=(
            "IDs of teams whose players must not be bought. Players already in "
            "the squad may be kept, but not bought back once sold."
        ),
    )
    max_transfers_per_gw: dict[
        Annotated[int, Field(ge=1, le=38)], Annotated[int, Field(ge=0)]
    ] = Field(default_factory=dict)
    sell_prices: dict[int, Annotated[int, Field(ge=0)]] = Field(
        default_factory=dict,
        description="Optional player selling prices in FPL tenths of a million.",
    )
    planned_chips: dict[int, ChipName] = Field(default_factory=dict)
    strategy_mode: Literal["balanced", "defensive", "offensive"] = "balanced"
    strategy_weight: float = Field(default=0.3, ge=0)
    league_id: int | None = None
    rival_eo: dict[int, float] | None = None
    differential_weight: float = Field(
        default=0.0,
        ge=0.0,
        le=0.5,
        description=(
            "Boosts players with low mini-league effective ownership in the "
            "solver objective. Reported expected points are not changed."
        ),
    )
    mini_league_id: int | None = None
    mini_league_top_n: int = Field(default=5, ge=1, le=20)
    ft_value: float = Field(
        default=1.5,
        ge=0,
        description="Points awarded per free transfer retained after the horizon.",
    )
    use_xmins_overrides: bool = True
    bank_value: float = Field(
        default=0.05,
        ge=0,
        description="Points awarded per 1.0m left in the bank after the horizon.",
    )


class SensitivityAnalysisRequest(OptimizerConstrains):
    n_runs: int = Field(default=12, ge=3, le=30)
    noise_pct: float = Field(default=0.12, ge=0.01, le=0.30)
    seed: int | None = 42


class StabilityEntry(BaseModel):
    player_id: int
    name: str
    count: int
    frequency: float


class ObjectiveSummary(BaseModel):
    baseline_points: float
    mean_points: float
    min_points: float
    max_points: float
    std_points: float


class SensitivityAnalysisResponse(BaseModel):
    start_gw: int
    captain_stability: list[StabilityEntry]
    transfers_in_stability: list[StabilityEntry]
    transfers_out_stability: list[StabilityEntry]
    starting_xi_stability: list[StabilityEntry]
    objective_summary: ObjectiveSummary
    n_runs: int
    noise_pct: float


class ChipRecommendationRequest(BaseModel):
    weeks: int = Field(ge=1, le=38)
    must_have: list[int] = Field(default_factory=list)
    cant_have: list[int] = Field(default_factory=list)
    max_transfers_per_gw: dict[
        Annotated[int, Field(ge=1, le=38)], Annotated[int, Field(ge=0)]
    ] = Field(default_factory=dict)
    sell_prices: dict[int, Annotated[int, Field(ge=0)]] = Field(
        default_factory=dict,
        description="Optional player selling prices in FPL tenths of a million.",
    )
    ft_value: float = Field(
        default=1.5,
        ge=0,
        description="Points awarded per free transfer retained after the horizon.",
    )
    use_xmins_overrides: bool = True
    bank_value: float = Field(
        default=0.05,
        ge=0,
        description="Points awarded per 1.0m left in the bank after the horizon.",
    )


class ChipRecommendation(BaseModel):
    chip: ChipName
    gameweek: int
    expected_points: float
    gain_vs_baseline: float


class ChipRecommendations(BaseModel):
    baseline_expected_points: float
    recommendations: list[ChipRecommendation]
    best_by_chip: dict[str, ChipRecommendation]