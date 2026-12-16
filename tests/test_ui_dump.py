"""Dump real websocket answers and states for the UI harness in tests/ui/.

Skipped unless CLIMATE_MESH_UI_DUMP is set:

    CLIMATE_MESH_UI_DUMP=1 pytest tests/test_ui_dump.py

writes tests/ui/data.json (not committed), which tests/ui/index.html serves
to the panel as a mock ``hass``.
"""

import json
import os
from pathlib import Path

import pytest
from homeassistant.config_entries import ConfigSubentryData
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.climate_mesh.const import DOMAIN

from .test_integration import HUB_OPTIONS
from .test_room_network import BAD, GANG, _states

OUT = Path(__file__).parent / "ui" / "data.json"

pytestmark = pytest.mark.skipif(
    not os.environ.get("CLIMATE_MESH_UI_DUMP"), reason="UI harness data on demand"
)


def _plain(name):
    return {
        "sensors": {"temperature": f"sensor.{name}_temperature"},
        "openings": {},
        "heat_pump": {},
        "radiator": {},
        "air": {},
        "schedule": {"quiet_start": "22:00:00", "quiet_end": "07:00:00"},
    }


def room(title, sid, data):
    return ConfigSubentryData(
        data=data, subentry_type="room", title=title, unique_id=None, subentry_id=sid
    )


def conn(a, b, kind, title, **kw):
    return ConfigSubentryData(
        data={"room_a": a, "room_b": b, "kind": kind, **kw},
        subentry_type="connection",
        title=title,
        unique_id=None,
    )


async def test_dump(hass, hass_ws_client):
    _states(hass, **{"climate.gang_split": "heat", "sensor.gang_split_power": "900"})
    for n, t in (("wohnen", "20.4"), ("og", "19.8")):
        hass.states.async_set(f"sensor.{n}_temperature", t, {"unit_of_measurement": "°C"})
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="ClimateMesh",
        unique_id=DOMAIN,
        options={**HUB_OPTIONS, "district_heating": {}},
        subentries_data=[
            room("Gang EG", "gang", GANG),
            room("Bad EG", "bad", BAD),
            room("Wohnzimmer", "wohnen", _plain("wohnen")),
            room("Gang OG", "og", _plain("og")),
            conn("gang", "bad", "door", "Gang EG ↔ Bad EG", contact="binary_sensor.bad_door"),
            conn("gang", "wohnen", "passage", "Gang EG ↔ Wohnzimmer"),
            conn("gang", "og", "stairs", "Treppe"),
        ],
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    client = await hass_ws_client(hass)

    async def ws(msg):
        await client.send_json_auto_id(msg)
        res = await client.receive_json()
        assert res["success"], res
        return res["result"]

    house = {
        "design_outdoor": -12,
        "constructions": [
            {
                "id": "wall",
                "name": "Außenwand",
                "kind": "wall",
                "layers": [{"material": "brick_hollow_old", "d": 300}],
            },
            {"id": "win", "name": "Holzfenster", "kind": "window", "u": 2.8},
        ],
    }
    await ws({"type": "climate_mesh/heat_load/house", "house": house})
    for rid, area, wall in (("gang", 8, 8), ("bad", 6, 9), ("wohnen", 24, 22), ("og", 10, 12)):
        data = {
            "area": area,
            "height": 2.6,
            "elements": [
                {"id": "e1", "construction": "wall", "area": wall},
                {"id": "e2", "construction": "win", "width": 1.2, "height": 1.4, "within": "e1"},
            ],
        }
        await ws({"type": "climate_mesh/heat_load/room", "room_id": rid, "data": data})
    await hass.async_block_till_done()
    out = {
        "get": await ws({"type": "climate_mesh/get"}),
        "config": await ws({"type": "climate_mesh/config/get"}),
        "heat_load": await ws({"type": "climate_mesh/heat_load/get"}),
        "areas": [],
        "floors": [],
        "states": {
            s.entity_id: {
                "entity_id": s.entity_id,
                "state": s.state,
                "attributes": dict(s.attributes),
            }
            for s in hass.states.async_all()
        },
    }
    supply = {}
    for r in out["get"]["rooms"]:
        st = hass.states.get(r["entities"].get("heat_supply", ""))
        supply[r["id"]] = (
            float(st.state) if st and st.state not in ("unknown", "unavailable") else None
        )
    out["supply"] = supply
    out["share"] = await ws({"type": "climate_mesh/heat_load/share", "supply": supply})
    OUT.write_text(json.dumps(out, default=str, ensure_ascii=False))
