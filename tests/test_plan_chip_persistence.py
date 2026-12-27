from types import SimpleNamespace

from app.services.algorithm import algorithmService
from app.views.futureSquad import FutureSquadSchema
from app.views.optimizerConstrains import OptimizerConstrains


def test_optimization_response_includes_planned_chip(monkeypatch):
    squad = SimpleNamespace(id=42, lastUpdate=20)
    plan = SimpleNamespace(
        squads=[
            FutureSquadSchema(gameweek=21),
            FutureSquadSchema(gameweek=22),
        ]
    )
    constraints = OptimizerConstrains(
        weeks=2,
        must_have=[],
        cant_have=[],
        planned_chips={22: "bboost"},
    )

    monkeypatch.setattr(
        algorithmService,
        "_prepare_optimization",
        lambda *_: (squad, [], 0, None, None),
    )
    monkeypatch.setattr(algorithmService, "get_used_chips", lambda _: [])
    monkeypatch.setattr(
        algorithmService,
        "_solve_prepared",
        lambda *_: (None, plan),
    )

    result = algorithmService.optimize_squad(constraints, None, None)

    assert [item.active_chip for item in result.squads] == [None, "bboost"]
