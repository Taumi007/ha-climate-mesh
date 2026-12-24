"""Room network: connections, a split serving its neighbours, draught."""

from __future__ import annotations

from datetime import timedelta

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant import config_entries
from homeassistant.config_entries import ConfigSubentryData
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed

from custom_components.climate_mesh.const import DOMAIN
from custom_components.climate_mesh.core import cop_model

from .test_integration import HUB_OPTIONS

NOON = "2026-12-13 20:00:00+00:00"

GANG = {
    "sensors": {"temperature": "sensor.gang_temperature"},
    "openings": {"windows": ["binary_sensor.gang_window"]},
    "heat_pump": {"climate": "climate.gang_split", "power": "sensor.gang_split_power"},
    "radiator": {},
    "air": {},
    "schedule": {"quiet_start": "22:00:00", "quiet_end": "07:00:00"},
}
BAD = {
    "sensors": {"temperature": "sensor.bad_temperature"},
    "openings": {"windows": ["binary_sensor.bad_window"]},
    "heat_pump": {},
    "radiator": {"climate": "climate.bad_radiator"},
    "air": {},
    "schedule": {"quiet_start": "22:00:00", "quiet_end": "07:00:00"},
}
SPLIT_ATTRS = {
    "hvac_modes": ["off", "heat", "cool", "dry"],
    "fan_modes": ["quiet", "low", "medium", "high"],
    "min_temp": 16,
    "max_temp": 31,
    "target_temp_step": 1,
}


def _states(hass: HomeAssistant, **overrides: str) -> None:
    states = {
        "sensor.outdoor_temperature": ("-4.7", {"unit_of_measurement": "°C"}),
        "sensor.grid_power": ("300", {"unit_of_measurement": "W"}),
        "sensor.gang_temperature": ("21.0", {"unit_of_measurement": "°C"}),
        "sensor.bad_temperature": ("19.5", {"unit_of_measurement": "°C"}),
        "binary_sensor.gang_window": ("off", {}),
        "binary_sensor.bad_window": ("off", {}),
        "binary_sensor.bad_door": ("on", {}),
        "climate.gang_split": ("off", SPLIT_ATTRS),
        "sensor.gang_split_power": ("5", {"unit_of_measurement": "W"}),
        "climate.bad_radiator": ("heat", {"min_temp": 5, "max_temp": 25, "temperature": 21}),
    }
    for entity_id, value in overrides.items():
        states[entity_id] = (value, states[entity_id][1])
    for entity_id, (state, attrs) in states.items():
        hass.states.async_set(entity_id, state, attrs)


async def _setup(
    hass: HomeAssistant, kind: str = "passage", contact: bool | None = None
) -> MockConfigEntry:
    with_contact = kind == "door" if contact is None else contact
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="ClimateMesh",
        unique_id=DOMAIN,
        options={**HUB_OPTIONS, "district_heating": {}},
        subentries_data=[
            ConfigSubentryData(
                data=GANG, subentry_type="room", title="Gang EG", unique_id=None, subentry_id="gang"
            ),
            ConfigSubentryData(
                data=BAD, subentry_type="room", title="Bad EG", unique_id=None, subentry_id="bad"
            ),
            ConfigSubentryData(
                data={
                    "room_a": "gang",
                    "room_b": "bad",
                    "kind": kind,
                    **({"contact": "binary_sensor.bad_door"} if with_contact else {}),
                },
                subentry_type="connection",
                title="Gang EG ↔ Bad EG",
                unique_id=None,
            ),
        ],
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


def _plan(hass: HomeAssistant, room: str, device: str) -> dict:
    return hass.states.get(f"select.{room}_control").attributes[device]


async def test_split_serves_neighbour_through_passage(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    freezer.move_to(NOON)
    _states(hass)
    await _setup(hass)

    source = hass.states.get("sensor.bad_eg_recommended_source")
    assert source.state == "neighbour_split"
    assert "Gang EG, 70 % reach" in source.attributes["reason"]
    assert hass.states.get("sensor.bad_eg_served_by").state == "Gang EG"
    assert hass.states.get("sensor.bad_eg_served_by").attributes["reach"] == {"Gang EG": 0.7}

    split = _plan(hass, "gang_eg", "split")
    assert split["plan"]["state"] == "heat"
    assert split["plan"]["temperature"] == 22.0  # own setpoint + 1 K to push heat out
    assert "Bad EG" in split["reason"]
    # The bathroom radiator stands by as a backup
    assert _plan(hass, "bad_eg", "radiator")["plan"]["temperature"] == 19.0

    network = hass.states.get("sensor.climatemesh_room_network")
    assert network.state == "1"
    assert network.attributes["edges"][0]["kind"] == "passage"


async def test_radiator_helps_when_the_neighbour_is_not_enough(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    """An hour behind the setpoint despite the split next door: full setpoint."""
    freezer.move_to(NOON)
    _states(hass)
    await _setup(hass)
    assert _plan(hass, "bad_eg", "radiator")["plan"]["temperature"] == 19.0
    supply = hass.states.get("climate.bad_eg").attributes["neighbour_supply"]
    assert supply["short"] is False

    for _ in range(62):
        freezer.tick(timedelta(seconds=61))
        async_fire_time_changed(hass)
        await hass.async_block_till_done()
    radiator = _plan(hass, "bad_eg", "radiator")
    assert radiator["plan"]["temperature"] == 21.0
    assert "despite Gang EG" in radiator["reason"]
    assert hass.states.get("climate.bad_eg").attributes["neighbour_supply"]["short"] is True

    # Warm again: back to the backup setpoint.
    hass.states.async_set("sensor.bad_temperature", "21.0", {"unit_of_measurement": "°C"})
    await hass.async_block_till_done()
    freezer.tick(timedelta(seconds=61))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert _plan(hass, "bad_eg", "radiator")["plan"]["temperature"] == 19.0


async def test_closed_door_falls_back_to_radiator(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    freezer.move_to(NOON)
    _states(hass, **{"sensor.grid_power": "-2000"})  # PV export: the split is cheap
    await _setup(hass, kind="door")
    assert hass.states.get("sensor.bad_eg_recommended_source").state == "neighbour_split"

    hass.states.async_set("binary_sensor.bad_door", "off")
    await hass.async_block_till_done()
    assert hass.states.get("sensor.bad_eg_recommended_source").state == "radiator"
    assert hass.states.get("sensor.bad_eg_served_by").state == "none"
    assert _plan(hass, "bad_eg", "radiator")["plan"]["temperature"] == 21.0


async def test_window_blocks_split_and_draught(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    freezer.move_to(NOON)
    _states(hass, **{"sensor.gang_temperature": "20.0"})
    await _setup(hass)
    assert _plan(hass, "gang_eg", "split")["plan"]["state"] == "heat"

    hass.states.async_set("binary_sensor.bad_window", "on")
    await hass.async_block_till_done()
    split = _plan(hass, "gang_eg", "split")
    assert split["plan"]["state"] == "off" and split["reason"] == "window open in Bad EG"
    assert hass.states.get("binary_sensor.gang_eg_draught").state == "off"

    hass.states.async_set("binary_sensor.gang_window", "on")
    await hass.async_block_till_done()
    assert hass.states.get("binary_sensor.gang_eg_draught").state == "on"
    assert hass.states.get("binary_sensor.bad_eg_draught").state == "on"


async def test_connection_flow(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    freezer.move_to(NOON)
    _states(hass)
    entry = await _setup(hass)
    result = await hass.config_entries.subentries.async_init(
        (entry.entry_id, "connection"), context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], {"room_a": "bad", "room_b": "bad", "kind": "door"}
    )
    assert result["errors"] == {"base": "same_room"}
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], {"room_a": "bad", "room_b": "outside", "kind": "door"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Bad EG ↔ Outside"


async def test_stairs_door_contact_is_honoured(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    """A door at the top of the stairs closes the stairwell too."""
    freezer.move_to(NOON)
    _states(hass, **{"sensor.grid_power": "-2000", "binary_sensor.bad_door": "off"})
    await _setup(hass, kind="stairs", contact=True)
    assert hass.states.get("sensor.bad_eg_served_by").state == "none"
    assert hass.states.get("sensor.climatemesh_room_network").state == "0"

    hass.states.async_set("binary_sensor.bad_door", "on")
    await hass.async_block_till_done()
    assert hass.states.get("sensor.climatemesh_room_network").state == "1"
    assert hass.states.get("sensor.bad_eg_recommended_source").state == "neighbour_split"


async def test_websocket_describes_the_house(hass: HomeAssistant, hass_ws_client) -> None:
    # No frozen clock here: the websocket login checks token lifetimes.
    _states(hass)
    entry = await _setup(hass, kind="door")
    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": "climate_mesh/get"})
    msg = await client.receive_json()
    assert msg["success"], msg
    result = msg["result"]
    assert result["entry_id"] == entry.entry_id
    rooms = {r["name"]: r for r in result["rooms"]}
    assert set(rooms) == {"Gang EG", "Bad EG"}
    gang = rooms["Gang EG"]
    assert gang["entities"]["thermostat"] == "climate.gang_eg"
    assert gang["entities"]["control_mode"] == "select.gang_eg_control"
    assert gang["entities"]["temperature"] == "sensor.gang_eg_temperature"
    assert gang["controls"] == ["split"]
    assert result["hub"]["room_network"] == "sensor.climatemesh_room_network"
    (conn,) = result["connections"]
    assert conn["a"] == "gang" and conn["b"] == "bad"
    assert conn["kind"] == "door" and conn["contact"] == "binary_sensor.bad_door"


async def test_running_split_reports_heat_flow(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    freezer.move_to(NOON)
    _states(hass, **{"climate.gang_split": "heat", "sensor.gang_split_power": "800"})
    await _setup(hass)
    flows = hass.states.get("sensor.climatemesh_room_network").attributes["flows"]
    assert flows == [{"source": "gang", "from": "gang", "to": "bad", "share": 0.7, "mode": "heat"}]


async def test_idle_split_reports_no_flow(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    freezer.move_to(NOON)
    _states(hass, **{"climate.gang_split": "heat", "sensor.gang_split_power": "20"})
    await _setup(hass)
    assert hass.states.get("sensor.climatemesh_room_network").attributes["flows"] == []


async def test_heat_sources_and_neighbour_heat(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    freezer.move_to(NOON)
    GANG["heat_pump"].update(capacity=5000, scop=4.0)
    try:
        _states(hass, **{"climate.gang_split": "heat", "sensor.gang_split_power": "800"})
        await _setup(hass)
    finally:
        del GANG["heat_pump"]["capacity"], GANG["heat_pump"]["scop"]
    # The data-sheet SCOP sets the COP until the efficiency is learned.
    cop = next(
        s
        for s in hass.states.async_all("sensor")
        if s.attributes.get("source") in ("datasheet", "estimated", "learned")
    )
    assert cop.attributes["source"] == "datasheet"
    gang = hass.states.get("sensor.gang_eg_heat_supply")
    split = gang.attributes["sources"]["heat_pump"]
    assert split["power"] > 800  # thermal = electric x COP
    assert split["share"] == 100
    assert split["load"] == round(split["power"] / 50)
    bad = hass.states.get("sensor.bad_eg_heat_supply").attributes
    assert bad["neighbour"] == {"Gang EG": round(split["power"] * 0.7)}
    # The estimate is not part of the room's own supply.
    assert "heat_pump" not in bad["sources"]


async def test_websocket_names_the_outdoor_entities(hass: HomeAssistant, hass_ws_client) -> None:
    _states(hass)
    await _setup(hass)
    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": "climate_mesh/get"})
    msg = await client.receive_json()
    assert msg["result"]["outdoor"]["temperature"] == HUB_OPTIONS["outdoor"]["outdoor_temperature"]


async def test_heat_load_editor_saves_without_reload(hass: HomeAssistant, hass_ws_client) -> None:
    _states(hass)
    entry = await _setup(hass)
    client = await hass_ws_client(hass)
    house = {
        "design_outdoor": -12,
        "constructions": [
            {
                "id": "wall",
                "name": "Außenwand",
                "kind": "wall",
                "layers": [
                    {"material": "brick_hollow_old", "d": 300},
                    {"material": "wood_wool_board", "d": 50},
                ],
            },
            {"id": "win", "name": "Holzfenster", "kind": "window", "u": 2.8},
        ],
    }
    await client.send_json_auto_id({"type": "climate_mesh/heat_load/house", "house": house})
    msg = await client.receive_json()
    assert msg["success"], msg
    assert msg["result"]["u"]["win"]["exterior"] == 2.8

    room = {
        "area": 12,
        "height": 2.6,
        "elements": [
            {"id": "e1", "construction": "wall", "area": 10},
            {"id": "e2", "construction": "win", "width": 1.2, "height": 1.4, "within": "e1"},
        ],
    }
    await client.send_json_auto_id(
        {"type": "climate_mesh/heat_load/preview", "room_id": "gang", "data": room}
    )
    msg = await client.receive_json()
    assert msg["success"], msg
    assert msg["result"]["design"]["outdoor"] == -12
    assert msg["result"]["now"]["outdoor"] == -4.7

    await client.send_json_auto_id(
        {"type": "climate_mesh/heat_load/room", "room_id": "gang", "data": room}
    )
    msg = await client.receive_json()
    assert msg["success"], msg
    await hass.async_block_till_done()
    assert entry.state.name == "LOADED"
    state = hass.states.get("sensor.gang_eg_heat_loss")
    assert state is not None
    assert float(state.state) > 0
    assert state.attributes["design"]["total"] > float(state.state)  # colder at design

    # Heat shared through the passage: only the hall has an envelope yet.
    share = {"type": "climate_mesh/heat_load/share", "supply": {"gang": 3000, "bad": None}}
    await client.send_json_auto_id(share)
    msg = await client.receive_json()
    assert msg["success"], msg
    assert msg["result"]["zones"] == [
        {
            "rooms": ["bad", "gang"],
            "supply": 3000.0,
            "demand": None,
            "balance": None,
            "missing": ["bad"],
        }
    ]
    assert msg["result"]["rooms"]["gang"]["given"] == 0
    await client.send_json_auto_id(
        {"type": "climate_mesh/heat_load/room", "room_id": "bad", "data": room}
    )
    assert (await client.receive_json())["success"]
    await hass.async_block_till_done()
    await client.send_json_auto_id(share)
    result = (await client.receive_json())["result"]
    bad = result["rooms"]["bad"]
    assert bad["received"] == bad["demand"] > 0  # the hall's surplus covers it
    assert result["rooms"]["gang"]["given"] == bad["received"]
    assert result["zones"][0]["balance"] == 3000 - bad["demand"] - result["rooms"]["gang"]["demand"]

    # The learned model can be reset (unknown rooms are refused).
    await client.send_json_auto_id({"type": "climate_mesh/learning/reset", "room_id": "gang"})
    msg = await client.receive_json()
    assert msg["success"], msg
    assert msg["result"]["learning"]["gang"]["samples"] == 0
    assert msg["result"]["learning"]["gang"]["prior_ua"] > 0
    # The split's efficiency: default until learned, reset on its own.
    cop = msg["result"]["cop"]["gang"]
    assert cop["status"] == "learning" and cop["samples"] == 0
    assert cop["default_efficiency"] == pytest.approx(0.45)
    assert "bad" not in msg["result"]["cop"]
    await client.send_json_auto_id(
        {"type": "climate_mesh/learning/reset", "room_id": "gang", "what": "cop"}
    )
    msg = await client.receive_json()
    assert msg["success"], msg
    assert msg["result"]["learning"]["gang"]["prior_ua"] > 0
    await client.send_json_auto_id({"type": "climate_mesh/learning/reset", "room_id": "nope"})
    assert (await client.receive_json())["error"]["code"] == "unknown_room"

    # A construction still in use cannot go.
    await client.send_json_auto_id(
        {
            "type": "climate_mesh/heat_load/house",
            "house": {**house, "constructions": house["constructions"][:1]},
        }
    )
    msg = await client.receive_json()
    assert msg["error"]["code"] == "unknown_construction"


async def test_plan_editor_saves_layouts_together(hass: HomeAssistant, hass_ws_client) -> None:
    _states(hass)
    await _setup(hass)
    client = await hass_ws_client(hass)

    async def ws(msg: dict) -> dict:
        await client.send_json_auto_id(msg)
        return await client.receive_json()

    house = {
        "constructions": [
            {"id": "wall", "name": "Wand", "kind": "wall", "u": 1.0},
            {"id": "door", "name": "Tür", "kind": "door", "u": 2.0},
        ],
        "floors": [{"id": "EG", "spaces": [{"name": "Store", "rects": [[5, 0, 1, 1]]}]}],
    }
    assert (await ws({"type": "climate_mesh/heat_load/house", "house": house}))["success"]
    room = {
        "area": 12,
        "height": 2.5,
        "layout": {"floor": "EG", "rects": [[0, 0, 4, 3]]},
        "elements": [
            {"id": "w", "construction": "wall", "area": 10, "side": "E"},
            {"id": "d", "construction": "door", "width": 0.8, "height": 2, "within": "w", "at": 1},
        ],
    }
    for rid in ("gang", "bad"):
        assert (await ws({"type": "climate_mesh/heat_load/room", "room_id": rid, "data": room}))[
            "success"
        ]
    msg = await ws(
        {
            "type": "climate_mesh/heat_load/layout",
            "rooms": {
                "gang": {
                    "layout": {"floor": "EG", "rects": [[0, 0, 4.2, 3]], "fixed": ["0w", "0W"]},
                    "elements": {"d": {"at": 1.2, "ref": "start", "fixed": True}},
                    "area": 12.6,
                },
                "bad": {"layout": {"floor": "EG", "rects": [[4.35, 0, 3, 3]]}},
            },
            "floors": [
                {
                    "id": "EG",
                    "spaces": [{"name": "Store", "rects": [[8, 0, 1, 1]], "fixed": ["0N"]}],
                }
            ],
        }
    )
    assert msg["success"], msg
    gang = msg["result"]["rooms"]["gang"]
    assert gang["layout"]["fixed"] == ["0W", "0w"]
    assert gang["area"] == 12.6
    door = next(e for e in gang["elements"] if e["id"] == "d")
    assert door == {**door, "at": 1.2, "ref": "start", "fixed": True}
    assert msg["result"]["rooms"]["bad"]["layout"]["rects"] == [[4.35, 0.0, 3.0, 3.0]]
    assert msg["result"]["house"]["floors"][0]["spaces"][0]["fixed"] == ["0N"]
    # All or nothing: a bad layout keeps everything as it was.
    msg = await ws(
        {
            "type": "climate_mesh/heat_load/layout",
            "rooms": {
                "gang": {"layout": {"floor": "EG", "rects": [[0, 0, 5, 3]]}},
                "bad": {"layout": {"floor": "EG", "rects": [[0, 0, 3, 3]], "fixed": ["4w"]}},
            },
        }
    )
    assert not msg["success"]
    msg = await ws({"type": "climate_mesh/heat_load/get"})
    assert msg["result"]["rooms"]["gang"]["layout"]["rects"] == [[0.0, 0.0, 4.2, 3.0]]
    # Unknown rooms are refused.
    msg = await ws({"type": "climate_mesh/heat_load/layout", "rooms": {"nope": {}}})
    assert msg["error"]["code"] == "unknown_room"


async def test_plan_editor_adds_and_removes_openings(hass: HomeAssistant, hass_ws_client) -> None:
    _states(hass)
    await _setup(hass)
    client = await hass_ws_client(hass)

    async def ws(msg: dict) -> dict:
        await client.send_json_auto_id(msg)
        return await client.receive_json()

    house = {
        "constructions": [
            {"id": "wall", "name": "Wand", "kind": "wall", "u": 1.0},
            {"id": "win", "name": "Fenster", "kind": "window", "u": 1.3},
        ],
        "floors": [{"id": "EG"}],
    }
    assert (await ws({"type": "climate_mesh/heat_load/house", "house": house}))["success"]
    # A room without heat-load data is placed: it starts from its plan area.
    msg = await ws(
        {
            "type": "climate_mesh/heat_load/layout",
            "rooms": {"bad": {"layout": {"floor": "EG", "rects": [[0, 0, 3, 2]]}}},
            "north": 25,
        }
    )
    assert msg["success"], msg
    assert msg["result"]["rooms"]["bad"]["area"] == 6
    assert msg["result"]["house"]["north"] == 25
    # A window clicked into the wall, then resized, then removed.
    add = {"id": "w1", "construction": "win", "width": 1.2, "height": 1.4, "side": "S", "at": 1}
    msg = await ws(
        {
            "type": "climate_mesh/heat_load/layout",
            "rooms": {
                "bad": {
                    "add": [
                        {"id": "s", "construction": "wall", "side": "S", "width": 3},
                        {**add, "within": "s"},
                    ]
                }
            },
        }
    )
    assert msg["success"], msg
    msg = await ws(
        {
            "type": "climate_mesh/heat_load/layout",
            "rooms": {"bad": {"elements": {"w1": {"width": 1.5, "height": 1.2}}}},
        }
    )
    w1 = next(e for e in msg["result"]["rooms"]["bad"]["elements"] if e["id"] == "w1")
    assert w1["width"] == 1.5 and w1["height"] == 1.2
    msg = await ws({"type": "climate_mesh/heat_load/layout", "rooms": {"bad": {"remove": ["w1"]}}})
    assert [e["id"] for e in msg["result"]["rooms"]["bad"]["elements"]] == ["s"]
    # Unknown constructions are refused, nothing changes.
    msg = await ws(
        {
            "type": "climate_mesh/heat_load/layout",
            "rooms": {"bad": {"add": [{**add, "construction": "nope"}]}},
        }
    )
    assert msg["error"]["code"] == "unknown_construction"


async def test_measurement_needs_a_heater(hass: HomeAssistant, hass_ws_client) -> None:
    _states(hass)
    await _setup(hass)
    client = await hass_ws_client(hass)
    await client.send_json_auto_id(
        {"type": "climate_mesh/measurement/start", "room_id": "gang", "target": 21}
    )
    msg = await client.receive_json()
    assert msg["error"]["code"] == "needs_heater"
    await client.send_json_auto_id({"type": "climate_mesh/heat_load/get"})
    msg = await client.receive_json()
    ready = msg["result"]["measurements"]["gang"]["ready"]
    assert ready["heater"] is False
    assert ready["active"] is False


async def test_room_model_learns_at_night(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    # No sun entity in tests: every moment counts as night.
    _states(hass, **{"climate.bad_radiator": "off"})
    entry = await _setup(hass)
    house = {
        "design_outdoor": -12,
        "constructions": [{"id": "wall", "name": "Wand", "kind": "wall", "u": 1.2}],
    }
    entry.runtime_data.heat_load.set_house(house)
    room = {
        "area": 10,
        "height": 2.5,
        "elements": [{"id": "w", "construction": "wall", "area": 20}],
    }
    entry.runtime_data.heat_load.set_room("bad", room)

    temp = 19.5
    for _ in range(70):  # cooling down for 70 minutes
        temp -= 0.01
        hass.states.async_set(
            "sensor.bad_temperature", f"{temp:.2f}", {"unit_of_measurement": "°C"}
        )
        freezer.tick(timedelta(seconds=61))
        async_fire_time_changed(hass)
        await hass.async_block_till_done()
    learned = hass.states.get("sensor.bad_eg_heat_loss").attributes["learned"]
    assert learned["samples"] >= 1, learned["skip"]
    assert learned["status"] == "learning"
    assert learned["prior_ua"] > 0
    assert learned["skip"] is None

    hass.states.async_set("binary_sensor.bad_window", "on")
    freezer.tick(timedelta(seconds=61))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert hass.states.get("sensor.bad_eg_heat_loss").attributes["learned"]["skip"] == "window"

    hub = entry.runtime_data
    hub.reset_learning(hub.rooms["bad"])
    assert hub.rooms["bad"].snapshot.learned["samples"] == 0


async def test_learned_split_efficiency_replaces_the_default(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    _states(hass, **{"climate.gang_split": "heat", "sensor.gang_split_power": "600"})
    entry = await _setup(hass)
    hub = entry.runtime_data
    cop_sensor = "sensor.gang_eg_split_unit_cop"
    before = hass.states.get(cop_sensor)
    assert before.attributes["source"] == "estimated"
    assert before.attributes["learned"]["status"] == "learning"

    # A split that turns out worse than the default.
    state = cop_model.new(0.0)
    for i in range(20):
        ideal = 600.0 * hub.heat_pump_model.carnot_heating(21.0, -4.7)
        sample = {
            "heat": ideal * (0.3 + 0.01 * (i % 3 - 1)),
            "electric": 600.0,
            "ideal": ideal,
            "hours": 0.5,
            "outdoor": -4.7,
        }
        assert cop_model.add(state, sample)
    hub.learning.cop["gang"] = state
    freezer.tick(timedelta(seconds=61))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    after = hass.states.get(cop_sensor)
    assert after.attributes["source"] == "learned"
    assert after.attributes["learned"]["efficiency"] == pytest.approx(0.3, rel=0.05)
    assert float(after.state) == pytest.approx(float(before.state) * 0.3 / 0.45, rel=0.02)

    hub.reset_cop(hub.rooms["gang"])
    assert "gang" not in hub.learning.cop
    assert hub.rooms["gang"].snapshot.cop_learned["samples"] == 0


async def test_heat_demand_forecast(hass: HomeAssistant) -> None:
    from homeassistant.core import ServiceCall, SupportsResponse
    from homeassistant.util import dt as dt_util

    start = dt_util.utcnow().replace(minute=0, second=0, microsecond=0)
    calls = []

    async def forecasts(call: ServiceCall):
        calls.append(call)
        hours = [
            {"datetime": (start + timedelta(hours=i)).isoformat(), "temperature": -5.0 + i * 0.5}
            for i in range(48)
        ]
        ids = call.data["entity_id"]
        return {eid: {"forecast": hours} for eid in ([ids] if isinstance(ids, str) else ids)}

    hass.services.async_register(
        "weather", "get_forecasts", forecasts, supports_response=SupportsResponse.ONLY
    )
    _states(hass)
    entry = await _setup(hass)
    hub = entry.runtime_data
    hub.heat_load.set_house(
        {
            "design_outdoor": -12,
            "constructions": [{"id": "wall", "name": "Wand", "kind": "wall", "u": 1.2}],
        }
    )
    hub.heat_load.set_room(
        "bad",
        {"area": 10, "height": 2.5, "elements": [{"id": "w", "construction": "wall", "area": 20}]},
    )
    hub.outdoor = {**hub.outdoor, "weather": "weather.home"}
    await hub._async_refresh_forecast()
    await hass.async_block_till_done()
    assert calls and calls[0].data["type"] == "hourly"
    out = hub.snapshot.forecast
    assert len(out["hours"]) == 24
    assert out["rooms"]["bad"] > 0 and "gang" not in out["rooms"]  # gang: no envelope
    assert out["sources"]["bad"] == "calculated"
    assert out["hours"][0]["power"] > out["hours"][-1]["power"]  # warming up


async def test_plan_image_under_a_floor(hass: HomeAssistant, hass_ws_client) -> None:
    _states(hass)
    await _setup(hass)
    client = await hass_ws_client(hass)

    async def ws(msg: dict) -> dict:
        await client.send_json_auto_id(msg)
        return await client.receive_json()

    msg = await ws({"type": "climate_mesh/plan_image/get", "floor": "EG"})
    assert msg["success"] and msg["result"] == {"image": None}
    image = "data:image/jpeg;base64,/9j/4AAQSkZJRg=="
    assert (await ws({"type": "climate_mesh/plan_image/set", "floor": "EG", "image": image}))[
        "success"
    ]
    msg = await ws({"type": "climate_mesh/plan_image/get", "floor": "EG"})
    assert msg["result"]["image"] == image
    # Only images.
    bad = await ws({"type": "climate_mesh/plan_image/set", "floor": "EG", "image": "<svg/>"})
    assert not bad["success"]
    # Its place and scale go with the floor.
    house = {
        "constructions": [{"id": "wall", "name": "Wand", "kind": "wall", "u": 1.0}],
        "floors": [{"id": "EG", "underlay": {"x": -0.4, "y": -0.4, "w": 8.8, "opacity": 0.5}}],
    }
    msg = await ws({"type": "climate_mesh/heat_load/house", "house": house})
    assert msg["result"]["house"]["floors"][0]["underlay"]["w"] == 8.8
    assert (await ws({"type": "climate_mesh/plan_image/set", "floor": "EG", "image": None}))[
        "success"
    ]
    msg = await ws({"type": "climate_mesh/plan_image/get", "floor": "EG"})
    assert msg["result"]["image"] is None
