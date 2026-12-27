from typing import Annotated, Literal

from pydantic import BaseModel, Field


ChipName = Literal["wildcard", "freehit", "bboost", "3xc"]


class OptimizerConstrains(BaseModel):
    weeks: int
    must_have: list[int]
    cant_have: list[int]
    sell_prices: dict[int, Annotated[int, Field(ge=0)]] = Field(
        default_factory=dict,
        description="Optional player selling prices in FPL tenths of a million.",
    )
    planned_chips: dict[int, ChipName] = Field(default_factory=dict)


class ChipRecommendationRequest(BaseModel):
    weeks: int = Field(ge=1, le=38)
    must_have: list[int] = Field(default_factory=list)
    cant_have: list[int] = Field(default_factory=list)
    sell_prices: dict[int, Annotated[int, Field(ge=0)]] = Field(
        default_factory=dict,
        description="Optional player selling prices in FPL tenths of a million.",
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