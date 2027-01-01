import decimal
from app.views.team import TeamSchema
from pydantic import BaseModel,Field
from decimal import Decimal
from typing import Literal
from app.models.player import Player
position_dict={
    1:"Goalkeeper",
    2:"Defender",
    3:"Midfielder",
    4:"Forward"
}
class PlayerSchema(BaseModel):
    id: int|None =None
    name: str|None =None
    webName: str|None =None
    position: str|None =None
    pickPosition: int|None =None
    price : int|None =None
    team :TeamSchema|None =None
    points: list[int]|None =None
    expectedPoints: list[Decimal]|None =None
    actual_points: int|None =None
    availability: int|None =None
    has_xmins_override: bool = False
    total_predicted_points: float | None = None
    points_per_million: float | None = None
    @classmethod
    def from_model(cls,model:Player)->"PlayerSchema":
        return PlayerSchema(
            id=model.id,
            name=model.name,
            webName=(model.web_name or "").strip() or model.name,
            position=position_dict[model.position],
            price=model.price,
            points=model.points,
            expectedPoints=model.expectedPoints,
            availability=model.availability,
            team=TeamSchema.from_model(model.team)
        )

class SortPoints(BaseModel):
    gameweek:int
    order:str
    expected:bool
class PlayerSearch(BaseModel):
    teams: list[int]|None =None
    positions: list[int]|None =None
    name: str|None =None
    minPrice: int|None =None
    maxPrice: int|None =None
    SortPoints: SortPoints|None
    sortPosition: str|None=None
    sortTeam: str|None =None
    sortName:str|None=None
    pageSize: int=Field(10,ge=1)
    pageNumber: int=Field(0,ge=0)
    startGameweek: int = Field(1, ge=1, le=38, description="First gameweek of the prediction range")
    rangeGameweek: int = Field(5, ge=1, le=38, description="Number of gameweeks in the prediction range")
    sort_by: Literal["total_predicted_points", "points_per_million"] | None = None
    sort_order: Literal["asc", "desc"] = "desc"
class SearchResult(BaseModel):
    players: list[PlayerSchema]=[]
    totalPages: int|None=None