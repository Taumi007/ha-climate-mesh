"""Recommendations collected from the hub's findings (core/advice.py)."""

from custom_components.climate_mesh.core import advice as adv


def _room(rid: str, **kw):
    return {"id": rid, "faults": [], "mould": None, "air": {}, **kw}


def test_order_urgency_and_since() -> None:
    state = adv.new_state()
    hub = {
        "faults": [{"code": "no_heat_supply", "reason": "flow stays cold"}],
        "heat_curve": {"suggested": 1.2, "current": 1.4, "reason": "rooms warm"},
        "return_index": {"rating": "fair", "reason": "return a bit warm", "return": 44},
        "hydraulics": {"undersized": ["bath"]},
    }
    rooms = [
        _room("bath", faults=[{"code": "cold_radiator", "reason": "radiator stays cold"}]),
        _room("bed", mould="risk", mould_reason="wall corner 80 %"),
    ]
    items = adv.collect(state, 1000.0, hub, rooms)
    codes = [i["code"] for i in items]
    assert codes[:2] == ["fault", "room_fault"]  # urgent first
    assert [i["urgency"] for i in items] == sorted((i["urgency"] for i in items), reverse=True)
    assert {"heat_curve", "undersized", "mould_risk", "return_fair"} <= set(codes)
    assert {i["key"] for i in adv.urgent(items)} == {
        "fault:no_heat_supply",
        "room_fault:bath:cold_radiator",
    }

    # Mould risk becomes urgent once it lasts; since is kept.
    later = adv.collect(state, 1000.0 + adv.MOULD_URGENT_AFTER, hub, rooms)
    mould = next(i for i in later if i["code"] == "mould_risk")
    assert mould["urgency"] == adv.URGENT and mould["since"] == 1000.0

    # Gone items drop their time; back again, they start anew.
    adv.collect(state, 2e4, {}, [_room("bed")])
    assert state["since"] == {}
    again = adv.collect(state, 3e4, {}, rooms)
    assert next(i for i in again if i["code"] == "mould_risk")["urgency"] == adv.ADVICE


def test_air_and_balance() -> None:
    hub = {
        "hydraulics": {
            "verdict": "too_high",
            "flow": 62,
            "required_flow": 51,
            "balance": {"rooms": {"kid": {"share": 55, "flow_rate": 40, "open": False}}},
        }
    }
    rooms = [_room("cellar", air={"radon": 3, "co2": 1}, radon_value=420.4)]
    items = adv.collect(adv.new_state(), 0.0, hub, rooms)
    radon = items[0]
    assert radon["code"] == "radon" and radon["urgency"] == adv.URGENT
    assert "420 Bq" in radon["reason"]
    assert any(i["code"] == "flow_too_high" and "51" in i["reason"] for i in items)
    assert any(i["code"] == "balance" and i["room"] == "kid" for i in items)
    assert not any(i["code"] == "co2" for i in items)


def test_further_circuits_have_their_own_items() -> None:
    hub = {
        "heat_curve": {"suggested": 0.9, "reason": "fits better", "current": 0.8},
        "circuits": [
            {"id": "floor", "tag": "Floor: ", "heat_curve": {"suggested": 0.5, "reason": "low"}}
        ],
    }
    items = adv.collect(adv.new_state(), 0.0, hub, [])
    keys = {i["key"]: i["reason"] for i in items}
    assert keys == {"heat_curve": "fits better", "heat_curve:floor": "Floor: low"}
