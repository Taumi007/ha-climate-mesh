// Reading a room's live values from the entity states.
import { num } from "./util.js";

export function state(hass, id) {
  return id ? hass.states[id] : undefined;
}

export function isOn(hass, id) {
  return state(hass, id)?.state === "on";
}

export function roomInfo(hass, room) {
  const e = room.entities || {};
  const thermo = state(hass, e.thermostat);
  const a = thermo?.attributes || {};
  const mode = thermo?.state;
  const temp = num(a.current_temperature) ?? num(state(hass, e.temperature)?.state);
  const humidity = num(a.current_humidity) ?? num(state(hass, e.humidity)?.state);
  const effHeat = num(a.effective_heat_setpoint) ?? num(a.heat_setpoint);
  const effCool = num(a.effective_cool_setpoint) ?? num(a.cool_setpoint);
  const aq = state(hass, e.air_quality);
  const served = state(hass, e.served_by)?.state;
  let feel = "";
  if (temp !== null && mode && mode !== "off") {
    if (mode !== "cool" && effHeat !== null && temp < effHeat - 0.5) feel = "cold";
    else if (mode !== "heat" && effCool !== null && temp > effCool + 0.5) feel = "warm";
    else if (mode === "heat" && effHeat !== null && temp > effHeat + 2) feel = "warm";
  }
  return {
    thermo,
    mode,
    action: a.hvac_action,
    temp,
    humidity,
    heat: num(a.heat_setpoint) ?? num(a.target_temp_low),
    cool: num(a.cool_setpoint) ?? num(a.target_temp_high),
    effHeat,
    effCool,
    preset: a.preset_mode,
    presets: a.preset_modes || [],
    shadow: a.shadow_mode !== false,
    pvBonus: !!a.pv_bonus_active,
    decision: a.decision,
    source: a.source,
    sourceReason: a.source_reason,
    feel,
    window: isOn(hass, e.opening),
    draught: isOn(hass, e.draught),
    mould: isOn(hass, e.mould_risk),
    faults: isOn(hass, e.fault) ? state(hass, e.fault)?.attributes?.faults || [] : [],
    ventilate: isOn(hass, e.ventilation_recommended),
    served: served && !["none", "unknown", "unavailable"].includes(served) ? served : null,
    aq: aq && !["unknown", "unavailable"].includes(aq.state) ? aq.state : null,
    aqWorst: aq?.attributes?.worst || [],
    control: state(hass, e.control_mode),
    supply: num(state(hass, e.heat_supply)?.state),
  };
}

export function formatter(hass) {
  const lang = hass?.locale?.language || hass?.language || "en";
  const cache = {};
  return (v, digits = 1, unit = "") => {
    if (v === null || v === undefined) return "–";
    cache[digits] ??= new Intl.NumberFormat(lang, { minimumFractionDigits: digits, maximumFractionDigits: digits });
    return cache[digits].format(v) + unit;
  };
}

// Same rule as the hub: a contact decides; without one a door is closed.
export function edgeOpen(hass, conn) {
  if (conn.contact) return isOn(hass, conn.contact);
  return conn.kind !== "door";
}

// "780 W" or "1,2 kW": short enough for a tile on a phone.
export function powerText(fmt, w) {
  if (w === null || w === undefined) return "–";
  return Math.abs(w) < 1000 ? fmt(Math.round(w), 0, " W") : fmt(w / 1000, 1, " kW");
}
