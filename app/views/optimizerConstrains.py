from typing import Annotated

from pydantic import BaseModel, Field

class OptimizerConstrains(BaseModel):
    weeks: int
    must_have: list[int]
    cant_have: list[int]
    sell_prices: dict[int, Annotated[int, Field(ge=0)]] = Field(
        default_factory=dict,
        description="Optional player selling prices in FPL tenths of a million.",
    )