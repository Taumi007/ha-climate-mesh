"""Settings tab websocket API: read and change the configuration."""

from __future__ import annotations

from homeassistant.core import HomeAssistant

from .test_room_network import BAD, _setup, _states


async def _call(client, **msg) -> dict:
    await client.send_json_auto_id(msg)
    return await client.receive_json()


async def test_get_lists_rooms_and_connections(hass: HomeAssistant, hass_ws_client) -> None:
    _states(hass)
    entry = await _setup(hass, kind="door")
    client = await hass_ws_client(hass)
    msg = await _call(client, type="climate_mesh/config/get")
    assert msg["success"], msg
    result = msg["result"]
    assert result["entry_id"] == entry.entry_id
    assert result["loaded"] is True
    assert {r["name"] for r in result["rooms"]} == {"Gang EG", "Bad EG"}
    (conn,) = result["connections"]
    assert conn["data"]["kind"] == "door"
    # No module choice saved yet: derived from the rooms' devices.
    assert "radiators" in result["modules"]
    assert "district_heating" not in result["modules"]


async def test_hub_saves_module_choice(hass: HomeAssistant, hass_ws_client) -> None:
    _states(hass)
    entry = await _setup(hass, kind="door")
    client = await hass_ws_client(hass)
    msg = await _call(client, type="climate_mesh/config/get")
    options = {**msg["result"]["options"], "modules": {"enabled": ["district_heating"]}}
    msg = await _call(client, type="climate_mesh/config/hub", options=options)
    assert msg["success"], msg
    await hass.async_block_till_done()
    assert entry.options["modules"] == {"enabled": ["district_heating"]}
    assert msg["result"]["modules"] == ["district_heating"]
    # Older panels send no module section: the options stay valid.
    options.pop("modules")
    msg = await _call(client, type="climate_mesh/config/hub", options=options)
    assert msg["success"], msg
    # Further heating circuits and the warm water fields are kept.
    circuit = {"name": "Fußboden", "heating_circuit_flow_temperature": "sensor.flow2"}
    options["district_heating"] = {
        **options["district_heating"],
        "circuits": [circuit],
        "heating_curve_format": "points",
        "hot_water_active": "binary_sensor.warm_water",
    }
    msg = await _call(client, type="climate_mesh/config/hub", options=options)
    assert msg["success"], msg
    await hass.async_block_till_done()
    assert entry.options["district_heating"]["circuits"] == [circuit]
    assert entry.options["district_heating"]["heating_curve_format"] == "points"


async def test_room_add_rename_and_remove(hass: HomeAssistant, hass_ws_client) -> None:
    _states(hass)
    entry = await _setup(hass, kind="door")
    client = await hass_ws_client(hass)

    msg = await _call(client, type="climate_mesh/config/room", name="Büro", data=BAD)
    assert msg["success"], msg
    new_id = msg["result"]["subentry_id"]
    await hass.async_block_till_done()
    assert entry.subentries[new_id].title == "Büro"
    assert entry.subentries[new_id].data["radiator"]["climate"] == "climate.bad_radiator"

    msg = await _call(
        client, type="climate_mesh/config/room", subentry_id="bad", name="Bad", data=BAD
    )
    assert msg["success"], msg
    await hass.async_block_till_done()
    titles = {sub.title for sub in entry.subentries.values()}
    assert "Gang EG ↔ Bad" in titles

    msg = await _call(client, type="climate_mesh/config/room/remove", subentry_id="bad")
    assert msg["success"], msg
    await hass.async_block_till_done()
    kinds = [sub.subentry_type for sub in entry.subentries.values()]
    assert kinds.count("connection") == 0
    assert "bad" not in entry.subentries


async def test_room_validation_errors(hass: HomeAssistant, hass_ws_client) -> None:
    _states(hass)
    await _setup(hass)
    client = await hass_ws_client(hass)
    msg = await _call(
        client, type="climate_mesh/config/room", name="X", data={**BAD, "sensors": {}}
    )
    assert not msg["success"]
    assert msg["error"]["code"] == "invalid"
    msg = await _call(client, type="climate_mesh/config/room/remove", subentry_id="nope")
    assert msg["error"]["code"] == "unknown_room"


async def test_connection_add_update_remove(hass: HomeAssistant, hass_ws_client) -> None:
    _states(hass)
    entry = await _setup(hass, kind="door")
    client = await hass_ws_client(hass)
    (conn_id,) = [s for s, sub in entry.subentries.items() if sub.subentry_type == "connection"]

    msg = await _call(
        client,
        type="climate_mesh/config/connection",
        subentry_id=conn_id,
        data={"room_a": "gang", "room_b": "bad", "kind": "door", "transfer": 20},
    )
    assert msg["success"], msg
    await hass.async_block_till_done()
    assert entry.subentries[conn_id].data["transfer"] == 20

    msg = await _call(
        client,
        type="climate_mesh/config/connection",
        data={"room_a": "gang", "room_b": "gang", "kind": "door"},
    )
    assert msg["error"]["code"] == "same_room"

    msg = await _call(client, type="climate_mesh/config/connection/remove", subentry_id=conn_id)
    assert msg["success"], msg
    await hass.async_block_till_done()
    assert conn_id not in entry.subentries


async def test_get_describes_the_forms(hass: HomeAssistant, hass_ws_client) -> None:
    _states(hass)
    await _setup(hass)
    client = await hass_ws_client(hass)
    msg = await _call(client, type="climate_mesh/config/get")
    schema = msg["result"]["schema"]
    sections = {f["name"]: f for f in schema["room"] if f.get("type") == "expandable"}
    assert "heat_pump" in sections and "electric_heater" in sections
    (kind,) = [f for f in schema["connection"] if f["name"] == "kind"]
    assert kind["selector"]["select"]["options"] == ["door", "passage", "stairs"]
    assert {f["name"] for f in schema["hub"]} >= {"outdoor", "energy", "notifications"}


async def test_move_device_between_rooms(hass: HomeAssistant, hass_ws_client) -> None:
    _states(hass)
    entry = await _setup(hass)
    client = await hass_ws_client(hass)
    msg = await _call(
        client,
        type="climate_mesh/config/move_device",
        **{"from": "gang", "to": "bad"},
        device="heat_pump",
    )
    assert msg["success"], msg
    await hass.async_block_till_done()
    assert entry.subentries["bad"].data["heat_pump"]["climate"] == "climate.gang_split"
    assert entry.subentries["bad"].data["heat_pump"]["power"] == "sensor.gang_split_power"
    assert not entry.subentries["gang"].data["heat_pump"].get("climate")
    assert entry.subentries["bad"].data["radiator"]["climate"] == "climate.bad_radiator"

    msg = await _call(
        client,
        type="climate_mesh/config/move_device",
        **{"from": "gang", "to": "bad"},
        device="heat_pump",
    )
    assert msg["error"]["code"] == "nothing_to_move"
    msg = await _call(
        client,
        type="climate_mesh/config/move_device",
        **{"from": "gang", "to": "gang"},
        device="radiator",
    )
    assert msg["error"]["code"] == "same_room"


def test_move_device_refuses_an_occupied_room_and_merges_lists() -> None:
    import pytest

    from custom_components.climate_mesh.ws_config import ConfigError, move_device

    a = {"heat_pump": {"climate": "climate.a"}, "air": {"ventilation": ["fan.a"]}}
    b = {
        "heat_pump": {"climate": "climate.b"},
        "air": {"ventilation": ["fan.b"], "purifier": "fan.p"},
    }
    with pytest.raises(ConfigError, match="target_has_device"):
        move_device(a, b, "heat_pump")
    src, dst = move_device(a, b, "ventilation")
    assert dst["air"] == {"ventilation": ["fan.b", "fan.a"], "purifier": "fan.p"}
    assert "ventilation" not in src["air"]


def test_moving_a_heater_takes_its_control_settings() -> None:
    from custom_components.climate_mesh.ws_config import move_device

    heater = {
        "heater": "switch.h",
        "control": "pid_pwm",
        "pwm_period": 20,
        "min_cycle": 5,
        "mobile": True,
    }
    src, dst = move_device({"electric_heater": dict(heater)}, {}, "electric_heater")
    assert dst["electric_heater"] == heater
    assert src["electric_heater"] == {}


async def test_radiator_table_saves_all_rooms_or_none(hass: HomeAssistant, hass_ws_client) -> None:
    _states(hass)
    entry = await _setup(hass)
    client = await hass_ws_client(hass)
    before = dict(entry.subentries["bad"].data["radiator"])
    msg = await _call(
        client,
        type="climate_mesh/config/radiators",
        rooms={
            "bad": {"type": "22", "length": 800, "height": 600, "nominal_power": 1410},
            "gang": {"nominal_power": 900, "exponent": 1.28, "type": None},
        },
    )
    assert msg["success"], msg
    await hass.async_block_till_done()
    bad = entry.subentries["bad"].data["radiator"]
    assert (bad["type"], bad["length"], bad["height"], bad["nominal_power"]) == (
        "22",
        800,
        600,
        1410,
    )
    # Fields the table does not edit stay.
    assert bad["climate"] == before["climate"]
    gang = entry.subentries["gang"].data["radiator"]
    assert gang["nominal_power"] == 900
    assert gang["exponent"] == 1.28
    assert "type" not in gang

    # One bad row saves nothing.
    msg = await _call(
        client,
        type="climate_mesh/config/radiators",
        rooms={"bad": {"nominal_power": 1500}, "gang": {"exponent": 9}},
    )
    assert msg["error"]["code"] == "invalid"
    assert msg["error"]["message"].startswith("Gang EG: ")
    await hass.async_block_till_done()
    assert entry.subentries["bad"].data["radiator"]["nominal_power"] == 1410

    msg = await _call(
        client, type="climate_mesh/config/radiators", rooms={"bad": {"climate": "climate.x"}}
    )
    assert msg["error"]["code"] == "invalid"
    msg = await _call(client, type="climate_mesh/config/radiators", rooms={"nope": {"type": "22"}})
    assert msg["error"]["code"] == "unknown_room"


async def test_further_radiators_add_up(hass: HomeAssistant, hass_ws_client) -> None:
    """A second radiator on the same valve: saved by the table, kept by forms."""
    _states(hass)
    entry = await _setup(hass)
    client = await hass_ws_client(hass)
    more = [{"nominal_power": 600, "exponent": 1.3, "type": "11"}]
    msg = await _call(
        client,
        type="climate_mesh/config/radiators",
        rooms={"bad": {"nominal_power": 1000, "exponent": 1.3, "more": more}},
    )
    assert msg["success"], msg
    await hass.async_block_till_done()
    assert entry.subentries["bad"].data["radiator"]["more"] == more
    room = entry.runtime_data.rooms["bad"]
    assert room.radiator.nominal_power == 1600
    assert len(room.radiators) == 2

    # Saving the room from the settings form (without the list) keeps it.
    data = {
        k: dict(v) if isinstance(v, dict) else v for k, v in entry.subentries["bad"].data.items()
    }
    data["radiator"].pop("more")
    msg = await _call(
        client, type="climate_mesh/config/room", subentry_id="bad", name="Bad EG", data=data
    )
    assert msg["success"], msg
    await hass.async_block_till_done()
    assert entry.subentries["bad"].data["radiator"]["more"] == more

    # Nonsense is refused; an empty list removes them.
    msg = await _call(
        client,
        type="climate_mesh/config/radiators",
        rooms={"bad": {"more": [{"nominal_power": -5}]}},
    )
    assert msg["error"]["code"] == "invalid_radiators"
    msg = await _call(client, type="climate_mesh/config/radiators", rooms={"bad": {"more": []}})
    assert msg["success"], msg
    await hass.async_block_till_done()
    assert "more" not in entry.subentries["bad"].data["radiator"]
