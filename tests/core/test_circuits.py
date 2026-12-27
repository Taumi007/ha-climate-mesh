"""Heating circuits of the substation (core/circuits.py)."""

from custom_components.climate_mesh.core import circuits as cm


def test_first_circuit_keeps_the_section_keys() -> None:
    dh = {
        "heating_controller": "climate.ecl",
        "circuit_name": "Radiators",
        "circuits": [{"id": "floor", "name": "Floor"}, {"name": "Ceiling"}, "junk"],
    }
    out = cm.circuits(dh)
    assert [c["id"] for c in out] == ["main", "floor", "c3"]
    assert out[0]["heating_controller"] == "climate.ecl" and "circuits" not in out[0]
    assert [cm.label(c, i) for i, c in enumerate(out)] == ["Radiators", "Floor", "Ceiling"]
    assert cm.circuits(None)[0]["id"] == "main"


def test_devices_fall_back_to_the_first_circuit() -> None:
    ids = {"main", "floor"}
    assert cm.circuit_of({"heating_circuit": "floor"}, ids) == "floor"
    assert cm.circuit_of({"heating_circuit": "gone"}, ids) == "main"
    assert cm.circuit_of({}, ids) == "main"
    assert cm.state_key("heat_curve", "main") == "heat_curve"
    assert cm.state_key("heat_curve", "floor") == "heat_curve#floor"
    assert (cm.suffix("main"), cm.suffix("floor")) == ("", "_floor")
