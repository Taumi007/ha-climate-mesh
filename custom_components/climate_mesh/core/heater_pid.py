"""PID control of an on/off electric heater, with relay autotune.

An electric heater can only be on or off. To hold a room at its setpoint
without the overshoot of a plain thermostat, a PID controller computes a
duty (0 … 1, the share of time the heater should run) and a modulator turns
it into on/off switching:

SlowPWM
    a fixed period (e.g. 15 min); the heater runs ``duty × period`` at the
    start of each period. Predictable, few switchings.
SigmaDelta
    no fixed period: the heater switches whenever the accumulated difference
    between the wanted and the delivered heat crosses a threshold. Shorter
    pulses at low duty, so the room temperature stays smoother.

Both keep a minimum on and off time to spare relays and fan heaters.

Autotune (Åström–Hägglund relay method): the heater switches fully on below
and fully off above the setpoint. The room then swings around it; from the
swing (amplitude ``a``) and its period ``Tu`` follow the ultimate gain
``Ku = 4 d / (π √(a² − h²))`` (relay amplitude ``d`` = 0.5, hysteresis
``h``) and, by the Tyreus–Luyben rules for slow processes with little
overshoot, ``Kp = Ku / 3.2``, ``Ti = 2.2 Tu`` and ``Td = Tu / 6.3``.

Pure Python: no Home Assistant imports. All state lives in plain dicts so it
can be stored as JSON.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

HYSTERESIS = "hysteresis"
PID_PWM = "pid_pwm"
PID_SIGMA_DELTA = "pid_sigma_delta"
MODES = (HYSTERESIS, PID_PWM, PID_SIGMA_DELTA)

# Defaults before an autotune: full power 2 K below the setpoint, the
# integral closes a steady offset within a few hours, no derivative.
DEFAULT_KP = 0.5  # duty per K
DEFAULT_TI = 2.0 * 3600  # s
DEFAULT_TD = 0.0  # s
DEFAULT_PERIOD = 15.0  # min, SlowPWM
DEFAULT_MIN_CYCLE = 5.0  # min, shortest on or off time

MAX_GAP = 900.0  # s; a longer gap (restart) does not count as one step
D_FILTER = 600.0  # s, low-pass on the derivative (sensors step in 0.1 K)

# Autotune
RELAY = 0.5  # relay amplitude in duty (0 ↔ 1 around the mean 0.5)
TUNE_HYSTERESIS = 0.1  # K around the setpoint
TUNE_CYCLES = 3  # full swings counted after the first one
TUNE_MAX = 12 * 3600.0  # s
TUNE_MIN_PERIOD = 10 * 60.0  # s; faster means the sensor sits on the heater
TUNE_MAX_PERIOD = 6 * 3600.0  # s
TUNE_SETPOINT_DRIFT = 0.05  # K
KP_RANGE = (0.05, 5.0)


@dataclass(slots=True, frozen=True)
class Gains:
    kp: float  # duty per K
    ti: float  # s; 0 = no integral
    td: float  # s

    @property
    def ki(self) -> float:
        return self.kp / self.ti if self.ti > 0 else 0.0

    @property
    def kd(self) -> float:
        return self.kp * self.td

    def as_dict(self) -> dict[str, float]:
        return {"kp": round(self.kp, 4), "ti": round(self.ti), "td": round(self.td)}


DEFAULT_GAINS = Gains(DEFAULT_KP, DEFAULT_TI, DEFAULT_TD)


def new_state() -> dict[str, Any]:
    return {
        "gains": None,  # learned by an autotune: {"kp", "ti", "td", "at"}
        "pid": {"i": 0.0, "t": None, "temp": None, "d": 0.0},
        "mod": {"acc": 0.0, "on": False, "since": None, "start": None, "on_s": 0.0, "t": None},
        "tune": None,
        "last_tune": None,  # result or failure of the last autotune
    }


def gains(state: dict[str, Any]) -> tuple[Gains, bool]:
    """The gains in use and whether an autotune found them."""
    g = state.get("gains")
    if g:
        return Gains(float(g["kp"]), float(g["ti"]), float(g["td"])), True
    return DEFAULT_GAINS, False


def clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, value))


# --- PID ----------------------------------------------------------------------


def pid_step(
    state: dict[str, Any],
    *,
    now: float,
    temperature: float,
    setpoint: float,
    gains: Gains,
    learn: bool = True,
    low: float = 0.0,
    bias: float = 0.0,
) -> float:
    """One controller step; returns the duty 0 … 1.

    With a feed-forward ``bias`` added by the caller, pass ``low=-1``: the PI
    part then returns ``low`` … 1 and may take back a share of the bias (a
    room warmer than wanted, or a loss estimated too high). Saturation for
    anti-windup is judged on the sum with the bias.

    The derivative acts on the measurement (no kick on a setpoint change) and
    is low-pass filtered. The integral only grows while the output is not
    saturated in the same direction (anti-windup) and only when ``learn`` is
    set: a room whose heater is not switched (shadow mode) does not respond,
    and its integral would just wind up.
    """
    pid = state["pid"]
    error = setpoint - temperature
    last_t, last_temp = pid.get("t"), pid.get("temp")
    dt = 0.0 if last_t is None else now - last_t
    if dt <= 0 or dt > MAX_GAP or last_temp is None:
        dt = 0.0
        pid["d"] = 0.0
    else:
        slope = (temperature - last_temp) / dt  # K/s
        alpha = dt / (D_FILTER + dt)
        pid["d"] = pid.get("d", 0.0) + alpha * (slope - pid.get("d", 0.0))
    pid["t"], pid["temp"] = now, temperature
    p = gains.kp * error
    d = -gains.kd * pid["d"]
    i = float(pid.get("i", 0.0))
    if learn and dt > 0 and gains.ki > 0:
        candidate = i + gains.ki * error * dt
        unsaturated = p + i + d + bias
        if not ((unsaturated >= 1.0 and error > 0) or (unsaturated <= 0.0 and error < 0)):
            i = min(max(candidate, low), 1.0)
    pid["i"] = i
    return min(max(p + i + d, low), 1.0)


def hold(state: dict[str, Any], *, now: float, temperature: float | None) -> None:
    """The heater is kept off (window open, cooling ...): freeze the integral."""
    pid = state["pid"]
    pid["t"], pid["temp"], pid["d"] = now, temperature, 0.0


def reset_pid(state: dict[str, Any]) -> None:
    state["pid"] = {"i": 0.0, "t": None, "temp": None, "d": 0.0}


# --- Modulators ---------------------------------------------------------------


def _switch(mod: dict[str, Any], on: bool, now: float) -> bool:
    if mod.get("on") != on or mod.get("since") is None:
        mod["on"], mod["since"] = on, now
    return on


def _held(mod: dict[str, Any], now: float, min_s: float) -> bool:
    """Whether the current state has lasted its minimum time."""
    since = mod.get("since")
    return since is None or now - since >= min_s


def slow_pwm(
    mod: dict[str, Any],
    *,
    now: float,
    duty: float,
    period: float = DEFAULT_PERIOD,
    min_cycle: float = DEFAULT_MIN_CYCLE,
) -> bool:
    """On for ``duty × period`` at the start of each period (minutes)."""
    period_s, min_s = period * 60.0, min_cycle * 60.0
    start = mod.get("start")
    on_now = bool(mod.get("on"))
    new_cycle = start is None or now - start >= period_s
    if not new_cycle and mod.get("on_s", 0.0) <= 0 and duty > 0 and _held(mod, now, min_s):
        new_cycle = True  # idle cycle, heat is wanted again: do not wait it out
    if new_cycle:
        on_s = clamp(duty) * period_s
        if on_s < min_s:
            on_s = 0.0 if on_s < min_s / 2 else min_s
        elif period_s - on_s < min_s:
            on_s = period_s
        mod["start"], mod["on_s"] = now, on_s
        start = now
    on = now - start < mod.get("on_s", 0.0)
    if on != on_now and not _held(mod, now, min_s):
        on = on_now  # minimum on/off time
    mod["t"] = now
    return _switch(mod, on, now)


def sigma_delta(
    mod: dict[str, Any],
    *,
    now: float,
    duty: float,
    min_cycle: float = DEFAULT_MIN_CYCLE,
) -> bool:
    """First-order sigma-delta: switch when the heat owed crosses a threshold.

    ``acc`` holds the wanted minus the delivered running time in seconds.
    At duty 0.5 the heater runs about ``min_cycle`` on and off; at low duty
    the pulses get rarer, not shorter (the minimum time is kept and the
    surplus is paid back by a longer pause).
    """
    min_s = min_cycle * 60.0
    threshold = min_s / 4.0
    last = mod.get("t")
    dt = 0.0 if last is None else min(max(now - last, 0.0), MAX_GAP)
    on_now = bool(mod.get("on"))
    acc = float(mod.get("acc", 0.0)) + (clamp(duty) - (1.0 if on_now else 0.0)) * dt
    acc = clamp(acc, -2 * min_s, 2 * min_s)
    on = on_now
    if not on_now and acc >= threshold and duty > 0 and _held(mod, now, min_s):
        on = True
    elif on_now and (acc <= -threshold or duty <= 0) and _held(mod, now, min_s):
        on = False
    mod["acc"], mod["t"] = acc, now
    return _switch(mod, on, now)


def modulate(
    state: dict[str, Any],
    mode: str,
    *,
    now: float,
    duty: float,
    period: float = DEFAULT_PERIOD,
    min_cycle: float = DEFAULT_MIN_CYCLE,
) -> bool:
    mod = state.setdefault("mod", {})
    if mode == PID_SIGMA_DELTA:
        return sigma_delta(mod, now=now, duty=duty, min_cycle=min_cycle)
    return slow_pwm(mod, now=now, duty=duty, period=period, min_cycle=min_cycle)


def force_off(state: dict[str, Any], now: float) -> None:
    """The heater is off for an outside reason; the modulator starts over."""
    mod = state.setdefault("mod", {})
    mod.update({"acc": 0.0, "start": None, "on_s": 0.0, "t": now})
    _switch(mod, False, now)


# --- Autotune -----------------------------------------------------------------


def start_tune(state: dict[str, Any], *, now: float, setpoint: float) -> None:
    state["tune"] = {
        "start": now,
        "setpoint": setpoint,
        "on": False,
        "switches": [],  # times the relay switched on
        "maxima": [],
        "minima": [],
        "extreme": None,
        "temp": None,
    }


def stop_tune(state: dict[str, Any], reason: str, now: float) -> None:
    if state.get("tune") is not None:
        state["tune"] = None
        state["last_tune"] = {"ok": False, "reason": reason, "at": now}


@dataclass(slots=True, frozen=True)
class TuneStep:
    on: bool
    done: Gains | None = None
    failed: str | None = None


def tune_step(
    state: dict[str, Any], *, now: float, temperature: float, setpoint: float
) -> TuneStep:
    """One relay step. Finishes with gains or a reason once it can tell."""
    tune = state["tune"]
    if abs(setpoint - tune["setpoint"]) > TUNE_SETPOINT_DRIFT:
        stop_tune(state, "setpoint_changed", now)
        return TuneStep(False, failed="setpoint_changed")
    if now - tune["start"] > TUNE_MAX:
        stop_tune(state, "too_long", now)
        return TuneStep(False, failed="too_long")
    if tune.get("t") is not None and now - tune["t"] > MAX_GAP:
        stop_tune(state, "interrupted", now)  # a restart breaks the swing timing
        return TuneStep(False, failed="interrupted")
    tune["t"], tune["temp"] = now, temperature
    sp, h = tune["setpoint"], TUNE_HYSTERESIS
    on = tune["on"]
    ext = tune["extreme"]
    if on:
        tune["extreme"] = temperature if ext is None else min(ext, temperature)
        if temperature >= sp + h:
            if tune["extreme"] is not None and tune["switches"]:
                tune["minima"].append(tune["extreme"])
            tune["on"], tune["extreme"] = False, temperature
    else:
        tune["extreme"] = temperature if ext is None else max(ext, temperature)
        if temperature <= sp - h:
            if tune["switches"]:
                tune["maxima"].append(tune["extreme"])
            tune["switches"].append(now)
            tune["on"], tune["extreme"] = True, temperature
    result = _tune_result(tune)
    if result is None:
        return TuneStep(tune["on"])
    if isinstance(result, str):
        stop_tune(state, result, now)
        return TuneStep(False, failed=result)
    result = Gains(**result.as_dict())  # as stored
    state["gains"] = {**result.as_dict(), "at": now}
    state["tune"] = None
    state["last_tune"] = {"ok": True, "at": now, **result.as_dict(), **_tune_stats(tune)}
    reset_pid(state)
    return TuneStep(False, done=result)


def _tune_stats(tune: dict[str, Any]) -> dict[str, float]:
    sw = tune["switches"][-(TUNE_CYCLES):]
    periods = [b - a for a, b in zip(sw, sw[1:], strict=False)]
    maxima, minima = tune["maxima"][-2:], tune["minima"][-2:]
    tu = sum(periods) / len(periods) if periods else 0.0
    a = (sum(maxima) / len(maxima) - sum(minima) / len(minima)) / 2 if maxima and minima else 0.0
    return {"tu": round(tu), "amplitude": round(a, 2)}


def _tune_result(tune: dict[str, Any]) -> Gains | str | None:
    """Gains once enough swings are seen, a reason if they are unusable."""
    # The first swing starts from wherever the room was: skip it.
    if len(tune["switches"]) < TUNE_CYCLES + 1 or len(tune["minima"]) < 2:
        return None
    stats = _tune_stats(tune)
    tu, a = stats["tu"], stats["amplitude"]
    if tu < TUNE_MIN_PERIOD:
        return "too_fast"
    if tu > TUNE_MAX_PERIOD:
        return "too_slow"
    h = TUNE_HYSTERESIS
    if a <= h:
        return "no_swing"
    ku = 4 * RELAY / (math.pi * math.sqrt(a * a - h * h))
    kp = clamp(ku / 3.2, *KP_RANGE)
    return Gains(kp, 2.2 * tu, tu / 6.3)


def tune_summary(state: dict[str, Any], now: float) -> dict[str, Any] | None:
    tune = state.get("tune")
    if tune is None:
        return None
    return {
        "running": True,
        "hours": round((now - tune["start"]) / 3600, 2),
        "cycles": max(len(tune["switches"]) - 1, 0),
        "needed": TUNE_CYCLES,
        "setpoint": tune["setpoint"],
        "on": tune["on"],
    }
