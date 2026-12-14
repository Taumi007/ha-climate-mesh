// The room sheet: targets, control mode, decision, devices, readings, connections.
import { statusInfo } from "./i18n.js";
import { edgeOpen, roomInfo, state } from "./model.js";
import { h, icon, moreInfo, num } from "./util.js";

const DEVICES = [
  ["split", "air-conditioner"],
  ["radiator", "radiator"],
  ["heater", "heat-wave"],
  ["humidifier", "air-humidifier"],
  ["purifier", "air-purifier"],
];

const READINGS = [
  ["temperature", "thermometer", 1, " °C"],
  ["humidity", "water-percent", 0, " %"],
  ["dew_point", "thermometer-water", 1, " °C"],
  ["wall_surface_humidity", "wall", 0, " %"],
  ["max_humidity", "water-alert-outline", 0, " %"],
  ["heat_supply", "fire", 0, " W"],
];

const FLAGS = [
  ["opening", "window-open-variant"],
  ["draught", "weather-windy"],
  ["ventilation_recommended", "window-open"],
  ["mould_risk", "mushroom-outline"],
];

// Same scale as core/radiator.py: * (0) = 7 °C, 1 = 12, 2 = 16, 3 = 20, 4 = 24, 5 = 28.
const HEAD_SCALE = [7, 12, 16, 20, 24, 28];

function headSetpoint(level) {
  const l = Math.min(5, Math.max(0, level));
  const i = Math.min(4, Math.floor(l));
  return HEAD_SCALE[i] + (HEAD_SCALE[i + 1] - HEAD_SCALE[i]) * (l - i);
}

function headLevel(v) {
  if (v <= 0) return "*";
  const whole = Math.floor(v);
  return v - whole >= 0.5 ? `${whole || ""}½` : String(whole);
}

function planText(t, fmt, key, plan) {
  if (!plan) return "";
  const parts = [];
  if (plan.state === "off") return t.off;
  if (plan.state && plan.state !== "on") parts.push(t[plan.state] ?? plan.state);
  if (plan.temperature !== undefined) parts.push(fmt(num(plan.temperature), 1, " °C"));
  if (plan.fan_mode) parts.push(plan.fan_mode);
  if (plan.humidity !== undefined) parts.push(`${plan.humidity} %`);
  if (plan.percentage !== undefined) parts.push(`${plan.percentage} %`);
  if (plan.mode) parts.push(plan.mode);
  if (!parts.length && plan.state === "on") parts.push("on");
  return parts.join(" · ");
}

export class RoomSheet {
  constructor(panel) {
    this.p = panel;
    this.pending = {}; // setpoints typed but not yet confirmed by the entity
    this.sendTimer = null;
  }

  get hass() {
    return this.p.hass;
  }

  header(room) {
    const t = this.p.t;
    const floor = this.p.floorName(room.floor);
    return [
      h("div", { class: "stitle" }, h("b", {}, room.name), h("span", { class: "muted small" }, floor || "")),
      h("button", { class: "icon-btn", title: "Details", onclick: () => moreInfo(this.p, room.entities.thermostat) }, icon("dots-vertical")),
      h("button", { class: "icon-btn", title: t.close, onclick: () => this.p.select(null) }, icon("close")),
    ];
  }

  body(room) {
    const t = this.p.t;
    const fmt = this.p.fmt;
    const info = roomInfo(this.hass, room);
    const out = [];

    // Current state
    const act = info.action === "heating" ? t.heating : info.action === "cooling" ? t.cooling : info.action === "idle" ? t.idle : "";
    out.push(
      h("div", { class: "hero" },
        h("div", { class: `big ${info.feel}` }, fmt(info.temp, 1, "°")),
        h("div", { class: "meta" },
          h("span", {}, `${t.humidity} ${fmt(info.humidity, 0, " %")}`),
          act ? h("span", {}, act) : null,
          info.served ? h("span", {}, `${t.via} ${info.served}`) : null)),
    );

    // Targets
    if (info.thermo) out.push(this.targets(room, info));

    // Control mode
    if (info.control) {
      const current = info.control.state;
      out.push(
        h("div", { class: "section" },
          h("h3", {}, t.control),
          h("div", { class: "segment" },
            ["shadow", "active"].map((opt) =>
              h("button", {
                class: current === opt ? "active" : "",
                onclick: () => this.call("select", "select_option", { entity_id: info.control.entity_id, option: opt }),
              }, t[opt]))),
          h("div", { class: "hint" }, current === "active" ? t.active_hint : t.shadow_hint)),
      );
    }

    // Decision
    const reasons = [info.decision, info.sourceReason].filter((r, i, a) => r && a.indexOf(r) === i);
    const options = state(this.hass, room.entities.recommended_source)?.attributes?.options || [];
    if (reasons.length || options.length) {
      out.push(
        h("div", { class: "section" },
          h("h3", {}, t.decision),
          reasons.length ? h("div", { class: "reason" }, reasons.join(" · ")) : null,
          options.length
            ? h("div", { class: "list" },
                options.map((o) =>
                  h("div", { class: "item" },
                    h("div", { class: "txt" },
                      h("span", {}, t.sources[o.source] ?? o.source),
                      o.note ? h("span", { class: "sub" }, o.note) : null),
                    o.source === info.source ? h("span", { class: "pill best" }, t.source) : null,
                    h("span", { class: `val ${o.available ? "" : "muted"}` }, o.available ? `${fmt(o.cost, 3, " €")}${t.per_kwh}` : t.unavailable))))
            : null),
      );
    }

    // Devices, with the plan from the control select
    const attrs = info.control?.attributes || {};
    const devices = DEVICES.filter(([key]) => attrs[key]);
    if (devices.length) {
      out.push(
        h("div", { class: "section" },
          h("h3", {}, t.devices),
          h("div", { class: "list" },
            devices.map(([key, ico]) => {
              const d = attrs[key];
              const st = statusInfo(t, d.status);
              return h("button", { class: "item", onclick: () => moreInfo(this.p, d.entity_id) },
                icon(ico),
                h("div", { class: "txt" },
                  h("span", {}, `${t[key]}: ${planText(t, fmt, key, d.plan)}`),
                  h("span", { class: "sub" }, d.reason || "")),
                h("span", { class: `pill ${st.cls}`, title: st.detail }, st.label));
            }))),
      );
    }

    // Hand-operated radiator valve
    if (room.entities.radiator_valve || room.entities.thermostat_head) out.push(this.manual(room, info));

    // Readings and flags
    const e = room.entities;
    const rows = [];
    for (const [key, ico, digits, unit] of READINGS) {
      const s = state(this.hass, e[key]);
      if (!s) continue;
      rows.push(this.row(ico, t[key], fmt(num(s.state), digits, unit), e[key]));
    }
    const aq = state(this.hass, e.air_quality);
    if (aq) {
      const worst = (aq.attributes.worst || []).join(", ");
      rows.push(this.row("air-filter", t.air_quality,
        h("span", { class: "row" }, h("span", { class: `dot lvl-${aq.state}` }), t.levels[aq.state] ?? aq.state),
        e.air_quality, worst));
    }
    for (const [key, ico] of FLAGS) {
      const s = state(this.hass, e[key]);
      if (!s) continue;
      rows.push(this.row(ico, t[key], s.state === "on" ? t.yes : t.no, e[key]));
    }
    if (rows.length) out.push(h("div", { class: "section" }, h("h3", {}, t.values), h("div", { class: "list" }, rows)));

    // Connections
    const conns = (this.p.desc.connections || []).filter((c) => c.a === room.id || c.b === room.id);
    if (conns.length) {
      out.push(
        h("div", { class: "section" },
          h("h3", {}, t.connections),
          h("div", { class: "list" },
            conns.map((c) => {
              const other = c.a === room.id ? c.b : c.a;
              const otherRoom = this.p.room(other);
              const open = edgeOpen(this.hass, c);
              return h("button", {
                class: "item",
                onclick: () => (otherRoom ? this.p.select(other) : moreInfo(this.p, c.contact)),
              },
                icon(c.kind === "stairs" ? "stairs" : c.kind === "passage" ? "door-sliding-open" : open ? "door-open" : "door-closed"),
                h("div", { class: "txt" }, h("span", {}, otherRoom?.name ?? t.outside), h("span", { class: "sub" }, t.kinds[c.kind] ?? c.kind)),
                h("span", { class: `pill ${open ? "busy" : ""}` }, open ? t.open : t.closed));
            }))),
      );
    }
    return out;
  }

  row(ico, label, value, entityId, sub) {
    return h("button", { class: "item", onclick: () => moreInfo(this.p, entityId) },
      icon(ico),
      h("div", { class: "txt" }, h("span", {}, label), sub ? h("span", { class: "sub" }, sub) : null),
      h("span", { class: "val" }, value));
  }

  targets(room, info) {
    const t = this.p.t;
    const id = info.thermo.entity_id;
    const modes = ["off", "heat", "cool", "heat_cool"].filter((m) => (info.thermo.attributes.hvac_modes || []).includes(m));
    const pend = this.pending[room.id] || {};
    const heat = pend.heat ?? info.heat;
    const cool = pend.cool ?? info.cool;
    const steppers = [];
    if (info.mode === "heat" || info.mode === "heat_cool") steppers.push(this.stepper(room, info, "heat", heat, pend.heat !== undefined));
    if (info.mode === "cool" || info.mode === "heat_cool") steppers.push(this.stepper(room, info, "cool", cool, pend.cool !== undefined));
    return h("div", { class: "section" },
      h("h3", {}, t.target),
      h("div", { class: "segment" },
        modes.map((m) => h("button", {
          class: info.mode === m ? "active" : "",
          onclick: () => this.call("climate", "set_hvac_mode", { entity_id: id, hvac_mode: m }),
        }, t[m]))),
      steppers,
      info.presets.length
        ? h("div", { class: "chips" },
            info.presets.map((p) => h("button", {
              class: `chip ${info.preset === p ? "active" : ""}`,
              onclick: () => this.call("climate", "set_preset_mode", { entity_id: id, preset_mode: p }),
            }, t.presets[p] ?? p)))
        : null,
      this.planLine(room));
  }

  // "Plan Werktage · next 22:00 → Sleep" from the thermostat's attributes
  planLine(room) {
    const t = this.p.t;
    const a = this.p.hass.states[room.entities.thermostat]?.attributes;
    if (!a?.plan) return null;
    const next = a.next_switch ? new Date(a.next_switch) : null;
    const when = next
      ? `${t.days[(next.getDay() + 6) % 7]} ${next.toLocaleTimeString(this.p.hass.locale?.language, { hour: "2-digit", minute: "2-digit" })}`
      : null;
    return h("button", { class: "hint linkish", onclick: () => this.p.setView("schedules") },
      icon("calendar-clock"), ` ${t.schedule_one}: ${a.plan}`,
      when ? ` · ${when} → ${t.presets[a.next_preset] ?? a.next_preset}` : "");
  }

  stepper(room, info, which, value, pending) {
    const t = this.p.t;
    const step = num(info.thermo.attributes.target_temp_step) ?? 0.5;
    const min = num(info.thermo.attributes.min_temp) ?? 5;
    const max = num(info.thermo.attributes.max_temp) ?? 30;
    const change = (delta) => {
      const base = this.pending[room.id]?.[which] ?? value ?? (which === "heat" ? 21 : 25);
      const next = Math.min(max, Math.max(min, Math.round((base + delta) / step) * step));
      this.pending[room.id] = { ...this.pending[room.id], [which]: next };
      this.p.renderSheet();
      clearTimeout(this.sendTimer);
      this.sendTimer = setTimeout(() => this.sendTargets(room, info), 700);
    };
    return h("div", { class: `stepper ${which}` },
      h("span", { class: "lbl" }, t[which]),
      h("button", { class: "icon-btn", onclick: () => change(-step) }, icon("minus")),
      h("span", { class: `val ${pending ? "pending" : ""}` }, this.p.fmt(value, 1, "°")),
      h("button", { class: "icon-btn", onclick: () => change(step) }, icon("plus")));
  }

  // A radiator set by hand: a plain valve (%) or a thermostatic head (level).
  manual(room, info) {
    const t = this.p.t;
    const fmt = this.p.fmt;
    const head = !!room.entities.thermostat_head;
    const id = head ? room.entities.thermostat_head : room.entities.radiator_valve;
    const s = state(this.hass, id);
    const key = `${room.id}:manual`;
    const pending = this.pending[key];
    const value = pending ?? num(s?.state);
    const step = head ? 0.5 : 10;
    const max = head ? 5 : 100;
    const show = (v) => (v === null || v === undefined ? "–" : head ? headLevel(v) : fmt(v, 0, " %"));
    const set = (v) => {
      this.pending[key] = v;
      this.p.renderSheet();
      clearTimeout(this.manualTimer);
      this.manualTimer = setTimeout(async () => {
        await this.call("number", "set_value", { entity_id: id, value: this.pending[key] });
        delete this.pending[key];
        this.p.renderSheet();
      }, 700);
    };
    const change = (delta) => {
      const base = this.pending[key] ?? num(s?.state) ?? (head ? 3 : 50);
      set(Math.min(max, Math.max(0, Math.round((base + delta) / step) * step)));
    };
    const power = state(this.hass, room.entities.radiator_power);
    const holds = head && value !== null && value !== undefined ? headSetpoint(value) : null;

    const a = s?.attributes || {};
    let advice = null;
    if (a.recommended !== null && a.recommended !== undefined && a.recommendation) {
      const words = t.advice_text[a.recommendation];
      const text = words ? words({ target: fmt(a.recommended_for, 1, " °C"), room: fmt(info.temp, 1, " °C") }) : a.reason;
      const same = num(s?.state) === a.recommended;
      advice = h("div", { class: "list" },
        h("div", { class: "item" },
          icon("lightbulb-on-outline"),
          h("div", { class: "txt" },
            h("span", {}, `${t.advice}: ${show(a.recommended)}`),
            h("span", { class: "sub" }, text)),
          same ? h("span", { class: "pill ok" }, "✓")
            : h("button", { class: "chip act", onclick: () => set(a.recommended) }, t.advice_apply)));
    }

    return h("div", { class: "section" },
      h("h3", {}, head ? t.head : t.valve),
      h("div", { class: "stepper" },
        h("span", { class: "lbl" }, head ? t.head_level : t.valve_open,
          holds !== null ? h("span", { class: "sub" }, " · " + t.head_holds(fmt(holds, 0, " °C"))) : null),
        h("button", { class: "icon-btn", title: `−${step}`, onclick: () => change(-step) }, icon("minus")),
        h("span", { class: `val ${pending !== undefined ? "pending" : ""}` }, show(value)),
        h("button", { class: "icon-btn", title: `+${step}`, onclick: () => change(step) }, icon("plus"))),
      advice,
      power ? h("div", { class: "list" }, this.row("radiator", t.valve_output, fmt(num(power.state), 0, " W"), room.entities.radiator_power)) : null,
      h("div", { class: "hint" }, head ? t.head_hint : t.valve_hint));
  }

  async sendTargets(room, info) {
    const pend = this.pending[room.id];
    if (!pend) return;
    const data = { entity_id: info.thermo.entity_id };
    if (info.mode === "heat_cool") {
      data.target_temp_low = pend.heat ?? info.heat;
      data.target_temp_high = pend.cool ?? info.cool;
    } else {
      data.temperature = info.mode === "cool" ? pend.cool ?? info.cool : pend.heat ?? info.heat;
    }
    await this.call("climate", "set_temperature", data);
    delete this.pending[room.id];
    this.p.renderSheet();
  }

  async call(domain, service, data) {
    try {
      await this.hass.callService(domain, service, data);
    } catch (err) {
      this.p.toast(err?.message ?? String(err));
    }
  }
}
