import pytest

from app.services.chips import calculate_chip_status, validate_planned_chips


def test_chip_status_before_gw20_keeps_first_half_chip_available():
    statuses = calculate_chip_status(
        18,
        [
            {"name": "wildcard", "event": 8},
        ],
    )

    assert statuses["wildcard"] == {
        "used_events": [8],
        "available_first_half": False,
        "available_second_half": True,
        "renews_at_gw": 20,
        "expires_at_gw": 38,
    }
    assert statuses["freehit"]["available_first_half"] is True
    assert statuses["freehit"]["expires_at_gw"] == 19


def test_chip_status_resets_at_gw20():
    used_chips = [{"name": "bboost", "event": 19}]
    statuses = calculate_chip_status(20, used_chips)

    assert statuses["bboost"]["available_first_half"] is False
    assert statuses["bboost"]["available_second_half"] is True
    assert statuses["bboost"]["renews_at_gw"] is None
    assert statuses["bboost"]["expires_at_gw"] == 38
    validate_planned_chips({20: "bboost"}, used_chips)


def test_freehit_cannot_be_planned_in_gw19_and_gw20():
    with pytest.raises(ValueError, match="GW19 and GW20"):
        validate_planned_chips(
            {20: "freehit"},
            [{"name": "freehit", "event": 19}],
        )


def test_chip_used_in_first_half_cannot_be_planned_again_before_reset():
    with pytest.raises(ValueError, match="once in each half"):
        validate_planned_chips(
            {18: "bboost"},
            [{"name": "bboost", "event": 7}],
        )
