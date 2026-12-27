from typing import Annotated, Literal

from pydantic import BaseModel, Field


ChipName = Literal["wildcard", "freehit", "bboost", "3xc"]


class OptimizerConstrains(BaseModel):
    weeks: int
    must_have: list[int]
    cant_have: list[int]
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