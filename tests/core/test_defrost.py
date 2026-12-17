"""Defrost detection from the split's electric power."""

from pathlib import Path

import pytest

from custom_components.climate_mesh.core import defrost as df

TRACE = Path(__file__).parent / "data" / "split_defrost_trace.csv"


def _trace():
    rows = [line.split(",") for line in TRACE.read_text().splitlines() if not line.startswith("#")]
    return [(float(t), float(p)) for t, p in rows]


def _run(points, outdoor=1.6, heating=True, start=1_000_000.0):
    m, stats, events = df.new_machine(), df.new_stats(), []
    for t, p in points:
        if (e := df.step(m, stats, start + t, p, heating, outdoor)) is not None:
            events.append(e)
    return m, stats, events


def test_finds_both_defrosts_in_a_measured_night():
    _, stats, events = _run(_trace())
    assert len(events) == 2
    assert [round(e["start"] - 1_000_000) for e in events] == [2428, 6772]
    for e in events:
        assert 300 < e["duration"] < 400  # stop, ~2.5 min reversed, stop
        assert 20 < e["energy_wh"] < 40
    summary = df.summary(stats, 1_000_000 + 3 * 3600)
    assert summary["count_24h"] == 2
    assert summary["bands"][0]["from"] == 0 and summary["bands"][0]["count"] == 2
    assert 5 < summary["time_share"] < 8


def test_nothing_when_warm_or_not_heating():
    assert _run(_trace(), outdoor=10.0)[2] == []
    assert _run(_trace(), heating=False)[2] == []


def _seg(t, seconds, watts, step=6):
    return [(t + i, watts) for i in range(0, int(seconds), step)], t + seconds


def _profile(*parts):
    points, t = [], 0.0
    for seconds, watts in parts:
        seg, t = _seg(t, seconds, watts)
        points += seg
    return points


def test_a_thermostat_stop_is_no_defrost():
    # Runs, stops for good.
    assert _run(_profile((1200, 1000), (1800, 6)))[2] == []
    # Runs, stops for three minutes, heats at full power again, stops for good.
    assert _run(_profile((1200, 1000), (180, 40), (420, 1050), (1800, 7)))[2] == []


def test_a_defrost_pattern():
    _, _, events = _run(_profile((1200, 1300), (70, 80), (150, 600), (60, 6), (900, 1200)))
    assert len(events) == 1
    assert events[0]["duration"] == pytest.approx(280, abs=12)


def test_cop_factor_waits_for_enough_defrosts():
    one = _profile((1200, 1300), (70, 80), (150, 600), (60, 6), (3000, 1200))
    _, stats, _ = _run(one * 1)
    assert df.cop_factor(stats, 1.6) == 1.0
    points, t = [], 0.0
    for _ in range(4):
        points += [(t + s, p) for s, p in one]
        t += one[-1][0] + 6
    _, stats, events = _run(points)
    assert len(events) == 4
    factor = df.cop_factor(stats, 1.6)
    assert 0.85 < factor < 1.0
    assert df.cop_factor(stats, -5.0) == 1.0  # another band
