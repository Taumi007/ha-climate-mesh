"""Preheat: lead time from the learned warm-up rate."""

from custom_components.climate_mesh.core import preheat as ph

H = 3600.0


def test_default_rate_and_start_time():
    state = ph.new_state()
    kw = dict(at=10 * H, target=21.0, current_target=18.0, temperature=19.0, outdoor=0.0)
    # 2 K at 1 K/h + 15 min margin = 2.25 h ahead
    early = ph.advise(state, now=7 * H, **kw)
    assert not early.start and early.lead == 2.25 and not early.learned
    late = ph.advise(state, now=7.8 * H, **kw)
    assert late.start and "preheating" in late.reason


def test_not_warmer_or_already_warm():
    state = ph.new_state()
    assert not ph.advise(
        state, now=0, at=H, target=18.0, current_target=18.0, temperature=17.0, outdoor=0.0
    ).start
    warm = ph.advise(
        state, now=0.9 * H, at=H, target=21.0, current_target=18.0, temperature=21.5, outdoor=0.0
    )
    assert not warm.start and warm.reason == "already warm enough"


def test_lead_is_capped():
    state = ph.new_state()
    adv = ph.advise(
        state,
        now=0,
        at=10 * H,
        target=22.0,
        current_target=16.0,
        temperature=14.0,
        outdoor=0.0,
        max_lead=2.0,
    )
    assert adv.lead == 2.0


def test_learns_rate_per_band_and_uses_nearest():
    state = ph.new_state()
    kw = dict(target=21.0, outdoor=2.0, window_open=False)
    assert ph.watch(state, now=0, temperature=19.0, **kw) is None
    assert ph.watch(state, now=H, temperature=20.0, **kw) is None
    sample = ph.watch(state, now=2 * H, temperature=20.9, **kw)
    assert sample is not None and abs(sample - 0.95) < 0.01
    assert ph.rate(state, 3.0) == (state["rates"]["0"], True)
    # no sample for -10 °C yet: the nearest band
    assert ph.rate(state, -10.0)[0] == state["rates"]["0"]


def test_open_window_ends_watch():
    state = ph.new_state()
    ph.watch(state, now=0, target=21.0, temperature=19.0, outdoor=0.0, window_open=False)
    ph.watch(state, now=H, target=21.0, temperature=19.5, outdoor=0.0, window_open=True)
    assert state["watch"] is None
    assert (
        ph.watch(state, now=2 * H, target=21.0, temperature=21.0, outdoor=0.0, window_open=False)
        is None
    )
    assert state["rates"] == {}
