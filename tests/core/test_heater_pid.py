"""PID, modulators and relay autotune against a simple simulated room."""

from __future__ import annotations

from custom_components.climate_mesh.core import heater_pid as pid

STEP = 60.0  # s, like the coordinator


class Room:
    """One thermal mass with a heater and a lag (the air around the sensor)."""

    def __init__(self, temp: float = 18.0) -> None:
        self.mass = temp  # walls and furniture
        self.temp = temp  # sensor
        self.capacity = 1.2e6  # J/K
        self.ua = 40.0  # W/K
        self.power = 1500.0  # W
        self.outdoor = 2.0

    def step(self, on: bool, dt: float = STEP) -> None:
        heat = (self.power if on else 0.0) - self.ua * (self.mass - self.outdoor)
        self.mass += heat * dt / self.capacity
        self.temp += (self.mass - self.temp) * dt / 900.0


def run(mode: str, gains: pid.Gains, hours: float, setpoint: float = 21.0) -> tuple[Room, list]:
    room, state = Room(), pid.new_state()
    trace, now = [], 0.0
    for _ in range(int(hours * 3600 / STEP)):
        duty = pid.pid_step(state, now=now, temperature=room.temp, setpoint=setpoint, gains=gains)
        on = pid.modulate(state, mode, now=now, duty=duty)
        trace.append((now, room.temp, on, duty))
        room.step(on)
        now += STEP
    return room, trace


def switchings(trace: list) -> int:
    return sum(1 for a, b in zip(trace, trace[1:], strict=False) if a[2] != b[2])


def test_pid_holds_the_setpoint_with_both_modulators() -> None:
    for mode in (pid.PID_PWM, pid.PID_SIGMA_DELTA):
        _room, trace = run(mode, pid.DEFAULT_GAINS, hours=16)
        late = [t for now, t, _on, _d in trace if now > 8 * 3600]
        assert abs(sum(late) / len(late) - 21.0) < 0.2, mode
        assert max(late) - min(late) < 0.8, mode
        # Never faster than the minimum on/off time.
        last, since = None, None
        for now, _t, on, _d in trace:
            if on != last:
                if since is not None:
                    assert now - since >= pid.DEFAULT_MIN_CYCLE * 60, mode
                last, since = on, now


def test_minimum_cycle_and_duty() -> None:
    mod: dict = {}
    states = [pid.slow_pwm(mod, now=i * STEP, duty=0.4) for i in range(60)]
    # 40 % of 15 min = 6 min on per period
    assert sum(states[:15]) == 6
    mod = {}
    # 10 % would be 1.5 min: below half the minimum time, so nothing.
    assert not any(pid.slow_pwm(mod, now=i * STEP, duty=0.1) for i in range(30))
    mod = {}
    states = [pid.sigma_delta(mod, now=i * STEP, duty=0.2) for i in range(600)]
    assert abs(sum(states) / len(states) - 0.2) < 0.03


def test_integral_does_not_wind_up_without_learning() -> None:
    state = pid.new_state()
    for i in range(500):
        pid.pid_step(
            state, now=i * STEP, temperature=18, setpoint=21, gains=pid.DEFAULT_GAINS, learn=False
        )
    assert state["pid"]["i"] == 0.0
    for i in range(500, 1000):
        pid.pid_step(state, now=i * STEP, temperature=18, setpoint=21, gains=pid.DEFAULT_GAINS)
    assert state["pid"]["i"] <= 1.0


def test_autotune_finds_usable_gains() -> None:
    room, state, now = Room(), pid.new_state(), 0.0
    pid.start_tune(state, now=now, setpoint=21.0)
    step = None
    while now < pid.TUNE_MAX:
        step = pid.tune_step(state, now=now, temperature=room.temp, setpoint=21.0)
        if step.done or step.failed:
            break
        room.step(step.on)
        now += STEP
    assert step is not None and step.done is not None, state.get("last_tune")
    g, learned = pid.gains(state)
    assert learned and g == step.done
    assert state["last_tune"]["ok"]
    # The tuned controller holds the room as well as the default one.
    _room, trace = run(pid.PID_PWM, g, hours=16)
    late = [t for n, t, _on, _d in trace if n > 8 * 3600]
    assert abs(sum(late) / len(late) - 21.0) < 0.2
    assert switchings(trace) < 16 * 4 * 2


def test_autotune_stops_on_setpoint_change() -> None:
    state = pid.new_state()
    pid.start_tune(state, now=0, setpoint=21.0)
    step = pid.tune_step(state, now=60, temperature=20, setpoint=22.0)
    assert step.failed == "setpoint_changed"
    assert state["tune"] is None
    assert state["last_tune"]["reason"] == "setpoint_changed"


def test_pi_below_zero_takes_back_a_feed_forward() -> None:
    """With low=-1 a room above its setpoint lowers a bias instead of keeping it."""
    gains = pid.Gains(0.25, 6 * 3600.0, 0.0)
    state = pid.new_state()
    out = pid.pid_step(state, now=0.0, temperature=22.4, setpoint=21.0, gains=gains, low=-1.0)
    assert out < 0 and pid.clamp(out + 0.35) < 0.35
    # The default keeps 0 … 1 (heaters without a feed-forward).
    assert pid.pid_step(pid.new_state(), now=0.0, temperature=22.4, setpoint=21.0, gains=gains) == 0


def test_negative_integral_closes_a_too_high_feed_forward() -> None:
    """A loss estimated too high is corrected by a negative integral over time."""
    gains = pid.Gains(0.25, 6 * 3600.0, 0.0)
    state = pid.new_state()
    t = 0.0
    for _ in range(600):
        out = pid.pid_step(
            state, now=t, temperature=21.2, setpoint=21.0, gains=gains, low=-1.0, bias=0.4
        )
        t += STEP
    assert state["pid"]["i"] < 0
    assert pid.clamp(out + 0.4) < 0.4 - 0.05
