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

// Readings grouped for the sheet: [entity key, icon, digits, unit].
const TEMPERATURE = [
  ["temperature", "thermometer", 1, " °C"],
  ["dew_point", "thermometer-water", 1, " °C"],
];
const HUMIDITY = [
  ["humidity", "water-percent", 0, " %"],
  ["absolute_humidity", "water", 1, " g/m³"],
  ["wall_surface_humidity", "wall", 0, " %"],
  ["max_humidity", "water-alert-outline", 0, " %"],
];
// Raw pollutant sensors from the room's configuration
const POLLUTANTS = [
  ["co2", "molecule-co2", 0],
  ["pm25", "blur", 0],
  ["voc", "chemical-weapon", 1],
  ["radon", "radioactive", 0],
];
// Heat sources: key in the heat supply sensor, device key, icon
const SOURCES = [
  ["heat_pump", "split", "air-conditioner"],
  ["radiator", "radiator", "radiator"],
  ["heater", "heater", "heat-wave"],
  ["fuel_heater", "fuel_heater", "fire"],
  ["ventilation_unit", "ventilation_unit", "hvac"],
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
  if (plan.current_position !== undefined) parts.push(`${plan.current_position} %`);
  if (!parts.length && /^(cover|awning):/.test(key)) parts.push(t.shade_leave);
  if (!parts.length && plan.state === "on") parts.push(t.on_state);
  return parts.join(" · ");
}

const DEFAULT_TRANSFER = { door: 50, passage: 70, stairs: 60 };
const CP_MIN = 12; // samples before a connection counts as learned (core/coupling.py)

// Utilisation of a heat source: a thin bar and the percentage.
// "seit 14:05": when a fault was first seen (Unix seconds).
function sinceText(t, since) {
  const d = new Date(since * 1000);
  return `${t.since} ${d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}`;
}

function loadBar(t, load) {
  return h("span", { class: "load" }, h("span", { class: "lbar" }, h("i", { style: { width: `${Math.min(100, load)}%` } })),
    `${t.load} ${load} %`);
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
    if (info.thermo && this.p.desc.presets?.names?.length) out.push(this.plans(room, info));
    const hygro = this.hygrostat(room);
    if (hygro) out.push(hygro);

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

    const mobile = this.mobileHeaters(room);
    if (mobile) out.push(mobile);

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

    out.push(h("button", { class: "chip lg-open", onclick: () => this.p.openLog(room.id) }, icon("text-box-search-outline"), t.lg_open));

    // Faults the hub found (core/faults.py)
    if (info.faults.length) {
      out.push(h("div", { class: "section" }, h("h3", {}, t.fault),
        h("div", { class: "list" }, info.faults.map((f) =>
          this.row("alert-circle-outline", t.fault_codes[f.code] ?? f.code,
            h("span", { class: "pill bad" }, sinceText(t, f.since)), room.entities.fault, f.reason)))));
    }

    // Heat supply by source
    const supply = this.heatSupply(room);
    if (supply) out.push(supply);

    // Devices, with the plan from the control select and their utilisation
    const sources = state(this.hass, room.entities.heat_supply)?.attributes?.sources || {};
    const loads = Object.fromEntries(SOURCES.map(([src, dev]) => [dev, sources[src]?.load]));
    const attrs = info.control?.attributes || {};
    // Fans have one entry per entity ("fan:<id>", "supply:<id>") and the radon suction.
    const fans = Object.keys(attrs).filter((k) => /^(fan|supply):/.test(k))
      .map((k) => [k, k.startsWith("supply:") ? "fan-plus" : "fan"]);
    const covers = Object.keys(attrs).filter((k) => /^(cover|awning):/.test(k))
      .map((k) => [k, k.startsWith("awning:") ? "awning-outline" : "blinds"]);
    const shadeReason = this.hass.states[room.entities.thermostat]?.attributes?.shading?.reason;
    const devices = [...DEVICES.filter(([key]) => attrs[key]), ...fans, ...(attrs.radon_fan ? [["radon_fan", "fan-alert"]] : []), ...covers];
    const devName = (key, d) => {
      if (t[key]) return t[key];
      const name = this.hass.states[d.entity_id]?.attributes?.friendly_name ?? d.entity_id;
      return key.startsWith("supply:") ? `${t.vent_supply} ${name}` : name;
    };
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
                  h("span", {}, `${devName(key, d)}: ${planText(t, fmt, key, d.plan)}`),
                  h("span", { class: "sub" }, d.reason || (/^(cover|awning):/.test(key) ? shadeReason : "") || ""),
                  loads[key] !== undefined && loads[key] !== null ? loadBar(t, loads[key]) : null),
                h("span", { class: `pill ${st.cls}`, title: st.detail }, st.label));
            })),
          fans.length ? this.fanTimer(attrs, fans[0][0].slice(fans[0][0].indexOf(":") + 1)) : null),
      );
    }

    // Hand-operated radiator valve
    if (room.entities.radiator_valve || room.entities.thermostat_head) out.push(this.manual(room, info));

    // Readings by topic
    const e = room.entities;
    const cfg = room.config || {};
    const reading = ([key, ico, digits, unit]) => {
      const st = state(this.hass, e[key]);
      return st ? this.row(ico, t[key], fmt(num(st.state), digits, unit), e[key]) : null;
    };
    const flag = (key, ico, warnCls = "warn") => {
      const st = state(this.hass, e[key]);
      if (!st) return null;
      const on = st.state === "on";
      return this.row(ico, t[key], h("span", { class: `pill ${on ? warnCls : "ok"}` }, on ? t.yes : t.no), e[key]);
    };
    const group = (title, rows) => {
      rows = rows.filter(Boolean);
      return rows.length ? h("div", { class: "section" }, h("h3", {}, title), h("div", { class: "list" }, rows)) : null;
    };
    out.push(group(t.g_temperature, TEMPERATURE.map(reading)));
    out.push(group(t.g_humidity, [...HUMIDITY.map(reading), flag("mould_risk", "mushroom-outline", "bad")]));

    const aq = state(this.hass, e.air_quality);
    const pollutants = aq?.attributes?.pollutants || {};
    const aqRows = [];
    if (aq) {
      const worst = (aq.attributes.worst || []).map((p) => t.pollutants[p] ?? p).join(", ");
      aqRows.push(this.row("air-filter", t.air_quality,
        h("span", { class: "row" }, h("span", { class: `dot lvl-${aq.state}` }), t.levels[aq.state] ?? aq.state),
        e.air_quality, worst));
    }
    for (const [key, ico, digits] of POLLUTANTS) {
      const id = cfg.sensors?.[key];
      const st = state(this.hass, id);
      if (!st) continue;
      const unit = st.attributes.unit_of_measurement ? ` ${st.attributes.unit_of_measurement}` : "";
      const lvl = pollutants[key];
      aqRows.push(this.row(ico, t.pollutants[key] ?? key,
        h("span", { class: "row" }, lvl ? h("span", { class: `dot lvl-${lvl}` }) : null, fmt(num(st.state), digits, unit)), id));
    }
    aqRows.push(flag("ventilation_recommended", "window-open"));
    out.push(group(t.g_air, aqRows));

    const energy = [];
    const hp = state(this.hass, e.heat_pump_thermal_power);
    if (hp) {
      const el = num(hp.attributes.electric_power);
      energy.push(this.row("air-conditioner", t.split_output, fmt(num(hp.state), 0, " W"), e.heat_pump_thermal_power,
        el !== null ? `${t.electric} ${fmt(el, 0, " W")}` : null));
    }
    energy.push(reading(["heat_pump_cop", "gauge", 2, ""]));
    energy.push(reading(["heat_pump_heat_cost", "currency-eur", 3, ` €${t.per_kwh}`]));
    energy.push(reading(["radiator_power", "radiator", 0, " W"]));
    const heaterId = cfg.electric_heater?.power;
    const heater = state(this.hass, heaterId);
    if (heater) energy.push(this.row("heat-wave", t.heater, fmt(num(heater.state), 0, " W"), heaterId));
    const floor = state(this.hass, e.floor_power);
    if (floor) {
      const duty = num(floor.attributes.duty);
      energy.push(this.row("heating-coil", t.floor_heating, fmt(num(floor.state), 0, " W"), e.floor_power,
        [duty !== null ? `${t.floor_duty} ${fmt(duty, 0)} %` : null, floor.attributes.blocked].filter(Boolean).join(" · ") || null));
      // Floor and ceiling in one room: one line each.
      for (const c of floor.attributes.circuits ?? []) {
        const d = c.duty === null || c.duty === undefined ? null : c.duty * 100;
        energy.push(this.row(c.kind === "ceiling" ? "border-top-variant" : "border-bottom-variant",
          c.kind === "ceiling" ? t.surface_ceiling : t.surface_floor, fmt(num(c.power), 0, " W"), e.floor_power,
          d !== null ? `${t.floor_duty} ${fmt(d, 0)} %` : null));
      }
    }
    const sun = state(this.hass, e.solar_gain);
    if (sun && num(sun.state) !== null) {
      const a = sun.attributes;
      const how = a.source === "light_sensor" ? t.sun_from_light(fmt(a.illuminance, 0))
        : a.source === "windows" ? t.sun_from_windows : null;
      energy.push(this.row("weather-sunny", t.sun_gain, fmt(num(sun.state), 0, " W"), e.solar_gain,
        [how, a.insulated && (a.windows || []).some((w) => w.skip === "insulated") ? t.sun_insulated : null].filter(Boolean).join(" · ") || null));
    }
    out.push(group(t.g_energy, energy));

    // Connections: open windows and draught first, then the neighbours
    const conns = (this.p.desc.connections || []).filter((c) => c.a === room.id || c.b === room.id);
    const openings = [flag("opening", "window-open-variant"), flag("draught", "weather-windy")].filter(Boolean);
    const netEdges = this.hass.states[this.p.desc.hub?.room_network]?.attributes?.edges || [];
    const learnedOf = (id) => netEdges.find((e) => e.id === id)?.learned;
    const learnedText = (l) => {
      if (!l || !l.samples) return "";
      if (l.status === "learned") return ` · ${t.cp_learned} ${l.h} W/K`;
      return ` · ${t.cp_learning} ${l.samples}/${CP_MIN}`;
    };
    if (conns.length || openings.length) {
      out.push(
        h("div", { class: "section" },
          h("h3", {}, t.connections),
          h("div", { class: "list" },
            openings,
            conns.map((c) => {
              const other = c.a === room.id ? c.b : c.a;
              const otherRoom = this.p.room(other);
              const open = edgeOpen(this.hass, c);
              const pct = c.transfer ?? DEFAULT_TRANSFER[c.kind];
              return h("button", {
                class: "item",
                onclick: () => (otherRoom ? this.p.select(other) : moreInfo(this.p, c.contact)),
              },
                icon(c.kind === "stairs" ? "stairs" : c.kind === "passage" ? "door-sliding-open" : open ? "door-open" : "door-closed"),
                h("div", { class: "txt" }, h("span", {}, otherRoom?.name ?? t.outside),
                  h("span", { class: "sub" }, `${t.kinds[c.kind] ?? c.kind} · ${t.st_transfer} ${pct} %${learnedText(learnedOf(c.id))}`)),
                h("span", { class: `pill ${open ? "busy" : ""}` }, open ? t.open : t.closed));
            }))),
      );
    }
    return out.filter(Boolean);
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
      this.planLine(room),
      this.preheatLine(room),
      this.sunHoldLine(room),
      this.assistLine(room),
      this.p.hass.states[room.entities.thermostat]?.attributes?.away
        ? h("div", { class: "hint" }, icon("home-export-outline"), ` ${this.p.t.away_hint}`)
        : null,
      this.p.hass.states[room.entities.thermostat]?.attributes?.free_cooling
        ? h("div", { class: "hint" }, icon("snowflake-melt"), ` ${this.p.t.free_cooling}`)
        : null);
  }

  // "Heizt vor für 06:30" / "Vorheizen etwa 45 min vorher" (core/preheat.py)
  preheatLine(room) {
    const t = this.p.t;
    const a = this.p.hass.states[room.entities.thermostat]?.attributes;
    const pre = a?.preheat;
    if (!pre?.enabled || !a.next_switch) return null;
    const at = new Date(a.next_switch).toLocaleTimeString(this.p.hass.locale?.language, { hour: "2-digit", minute: "2-digit" });
    if (pre.active) return h("div", { class: "hint" }, icon("radiator"), ` ${t.preheat_active(at)}`);
    if (!pre.lead) return null;
    return h("div", { class: "hint" }, icon("clock-fast"), ` ${t.preheat_lead(Math.round(pre.lead * 60), pre.learned)}`);
  }

  // Electric heaters that move between rooms: fetch one here with one tap
  // (climate_mesh/config/move_device, with all its settings).
  mobileHeaters(room) {
    const t = this.p.t;
    const rooms = this.p.desc.rooms;
    const here = room.config?.electric_heater?.heater;
    const elsewhere = rooms.filter((r) => r.id !== room.id && r.config?.electric_heater?.heater && r.config.electric_heater.mobile);
    if (here || !elsewhere.length || !this.hass.user?.is_admin) return null;
    return h("div", { class: "section" },
      h("h3", {}, t.mobile_heater),
      elsewhere.map((r) => {
        const id = r.config.electric_heater.heater;
        const name = this.hass.states[id]?.attributes?.friendly_name ?? id;
        return h("div", { class: "item" },
          icon("heat-wave"),
          h("div", { class: "txt" }, h("span", {}, name), h("span", { class: "sub" }, t.mobile_heater_in(r.name))),
          h("button", { class: "chip act", disabled: this._moving, onclick: (e) => {
            e.stopPropagation();
            this.fetchHeater(r, room);
          } }, icon("swap-horizontal"), t.mobile_heater_fetch));
      }));
  }

  async fetchHeater(from, to) {
    const t = this.p.t;
    this._moving = true;
    this.p.renderSheet();
    try {
      await this.hass.callWS({ type: "climate_mesh/config/move_device", from: from.id, to: to.id, device: "electric_heater" });
      this.p.toast(t.mobile_heater_moved(to.name));
      // ClimateMesh reloads; read the rooms again once it answers.
      for (let i = 0; i < 30; i++) {
        await new Promise((r) => setTimeout(r, 1500));
        try {
          const cfg = await this.hass.callWS({ type: "climate_mesh/config/get" });
          if (cfg.loaded) break;
        } catch {
          // still reloading
        }
      }
      await this.p.load();
    } catch (err) {
      this.p.toast(String(err?.message ?? err));
    } finally {
      this._moving = false;
      this.p.renderSheet();
    }
  }

  // "Wartet auf die Sonne: in etwa 40 min warm" (core/sun_control.py)
  // "Gang EG bringt etwa 130 W von 830 W – der Heizkörper hilft mit" (core/assist.py)
  assistLine(room) {
    const a = this.p.hass.states[room.entities.thermostat]?.attributes;
    const ns = a?.neighbour_supply;
    if (!ns?.short) return null;
    return h("div", { class: "hint" }, icon("radiator"), ` ${this.p.t.assist_short(ns.arriving, ns.need)}`);
  }

  sunHoldLine(room) {
    const sc = this.p.hass.states[room.entities.thermostat]?.attributes?.sun_control;
    if (!sc?.hold) return null;
    return h("div", { class: "hint" }, icon("weather-sunny"), ` ${this.p.t.sun_hold(sc.minutes)}`);
  }

  // The room's schedule and its preset setpoints, changed right here.
  plans(room, info) {
    const t = this.p.t;
    const fmt = this.p.fmt;
    const sched = this.p.schedules;
    const presets = this.p.presets;
    const plans = sched.plans;
    // A room can follow several plans; per track the most specific one wins.
    const toggle = (plan) => {
      const rooms = plan.rooms.includes(room.id) ? plan.rooms.filter((r) => r !== room.id) : [...plan.rooms, room.id];
      sched.ws({ type: "climate_mesh/schedule/save", plan: { ...plan, rooms } });
    };
    const { tracks, from } = sched.roomTracks(room.id);
    const chips = h("div", { class: "chips" },
      plans.map((p) => {
        const on = p.rooms.includes(room.id);
        return h("button", { class: `chip act ${on ? "active" : ""}`, onclick: () => toggle(p) },
          on ? icon("check") : null, p.name, p.enabled ? null : h("span", { class: "muted small" }, ` (${t.schedule_paused})`));
      }),
      h("button", { class: "chip act", onclick: () => this.p.openOverlay(sched.editor({ id: null, name: room.name, enabled: true, rooms: [room.id], points: [] })) },
        icon("plus"), t.sch_own_plan));
    const used = Object.entries(from).map(([k, name]) => `${t.sch_track[k]}: ${name}`);
    const rows = this.p.desc.presets.names.map((n) => {
      const v = presets.values(room, n);
      const active = info.preset === n;
      return h("button", { class: "item", onclick: () => this.p.openOverlay(presets.cellEditor(room, n)) },
        icon(active ? "radiobox-marked" : "radiobox-blank"),
        h("span", { class: "txt" }, presets.label(n), v.own ? null : h("span", { class: "sub" }, t.preset_derived)),
        h("span", { class: "val" },
          h("span", { class: "heatv" }, fmt(num(v.heat), 1, "°")), " / ", h("span", { class: "coolv" }, fmt(num(v.cool), 1, "°"))));
    });
    return h("div", { class: "section" },
      h("h3", {}, t.plans_room),
      chips,
      used.length ? h("div", { class: "muted small" }, used.join(" · ")) : h("div", { class: "muted small" }, t.plan_none),
      Object.keys(tracks).length ? sched.chart(tracks) : null,
      h("div", { class: "list" }, rows),
      h("button", { class: "hint linkish", onclick: () => this.p.openPlans("presets") }, icon("table"), ` ${t.plans_all}`));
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
    return h("button", { class: "hint linkish", onclick: () => this.p.openPlans("schedules") },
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

  // Target humidity: the room's hygrostat (a set point, also in shadow mode).
  hygrostat(room) {
    const t = this.p.t;
    const fmt = this.p.fmt;
    const s = state(this.hass, room.entities.hygrostat);
    if (!s) return null;
    const a = s.attributes;
    const on = s.state === "on";
    const key = `${room.id}:hygro`;
    const target = this.pending[key] ?? num(a.humidity);
    const min = num(a.min_humidity) ?? 30;
    const max = num(a.max_humidity) ?? 70;
    const walls = num(a.max_humidity_for_walls);
    const change = (delta) => {
      const base = this.pending[key] ?? num(a.humidity) ?? 45;
      this.pending[key] = Math.min(max, Math.max(min, base + delta));
      this.p.renderSheet();
      clearTimeout(this.hygroTimer);
      this.hygroTimer = setTimeout(async () => {
        await this.call("humidifier", "set_humidity", { entity_id: s.entity_id, humidity: this.pending[key] });
        delete this.pending[key];
        this.p.renderSheet();
      }, 700);
    };
    const tooHigh = on && walls !== null && target !== null && target > walls;
    const action = a.action && a.action !== "off" ? t.hygro_actions[a.action] ?? a.action : null;
    return h("div", { class: "section" },
      h("h3", {}, t.hygro),
      h("div", { class: "segment" },
        [["off", false], ["on", true]].map(([k, v]) => h("button", {
          class: on === v ? "active" : "",
          onclick: () => this.call("humidifier", v ? "turn_on" : "turn_off", { entity_id: s.entity_id }),
        }, t[`hygro_${k}`]))),
      on ? h("div", { class: "stepper hum" },
        h("span", { class: "lbl" }, t.hygro_target),
        h("button", { class: "icon-btn", onclick: () => change(-1) }, icon("minus")),
        h("span", { class: `val ${this.pending[key] !== undefined ? "pending" : ""}` }, fmt(target, 0, " %")),
        h("button", { class: "icon-btn", onclick: () => change(1) }, icon("plus"))) : null,
      h("div", { class: `hint ${tooHigh ? "warnline" : ""}` },
        `${t.hygro_now} ${fmt(num(a.current_humidity), 0, " %")}`,
        walls !== null ? ` · ${t.hygro_walls} ${fmt(walls, 0, " %")}` : "",
        action ? ` · ${action}` : "",
        tooHigh ? ` – ${t.hygro_too_high}` : ""));
  }

  // Heat arriving in the room, by source: share of the total and how it is known.
  heatSupply(room) {
    const t = this.p.t;
    const fmt = this.p.fmt;
    const s = state(this.hass, room.entities.heat_supply);
    if (!s) return null;
    const a = s.attributes;
    const sources = a.sources || {};
    const neighbour = Object.entries(a.neighbour || {});
    const total = num(s.state);
    const present = SOURCES.filter(([key]) => sources[key]);
    const loss = [this.heatLoss(room, total), this.measurement(room)].filter(Boolean);
    if (!present.length && !neighbour.length && !loss.length) return null;
    const hp = state(this.hass, room.entities.heat_pump_thermal_power);
    const cop = num(state(this.hass, room.entities.heat_pump_cop)?.state);
    const how = {
      heat_pump: [cop !== null ? `COP ${fmt(cop, 1)}` : null,
        num(hp?.attributes?.electric_power) !== null ? `${fmt(num(hp.attributes.electric_power), 0, " W")} ${t.electric}` : null].filter(Boolean).join(" · "),
      radiator: t.rad_methods[a.radiator_method] ?? "",
      heater: t.measured,
      fuel_heater: t.fuel_from_rate,
      ventilation_unit: a.ventilation_unit ? [
        a.ventilation_unit.airflow !== null ? fmt(a.ventilation_unit.airflow, 0, " m³/h") : null,
        a.ventilation_unit.supply !== null ? t.vu_supply(fmt(a.ventilation_unit.supply, 1, " °C")) : null,
        a.ventilation_unit.electric ? `${fmt(a.ventilation_unit.electric, 0, " W")} ${t.electric}` : null,
      ].filter(Boolean).join(" · ") : "",
    };
    const active = present.filter(([key]) => sources[key].power);
    const cooling = total !== null && total < 0;
    const bar = active.length ? h("div", { class: "sbar" }, active.map(([key]) =>
      h("i", { class: `src-${key}`, style: { width: `${sources[key].share}%` }, title: t[SOURCES.find((x) => x[0] === key)[1]] }))) : null;
    return h("div", { class: "section" },
      h("div", { class: "row" }, h("h3", { class: "grow" }, t.heat_supply_title),
        h("b", { class: cooling ? "cool" : "" }, total ? fmt(total, 0, " W") : t.no_supply)),
      bar,
      h("div", { class: "list" },
        present.map(([key, dev, ico]) => {
          const src = sources[key];
          return h("div", { class: "item" },
            h("span", { class: `swatch src-${key}` }),
            icon(ico),
            h("div", { class: "txt" }, h("span", {}, t[dev]), how[key] ? h("span", { class: "sub" }, how[key]) : null),
            h("span", { class: "val" }, fmt(src.power, 0, " W"), h("span", { class: "share" }, src.power ? `${src.share} %` : "")));
        }),
        neighbour.map(([name, w]) => h("div", { class: "item" },
          h("span", { class: "swatch" }),
          icon("transit-connection-variant"),
          h("div", { class: "txt" }, h("span", {}, `${t.from_neighbour} ${name}`), h("span", { class: "sub" }, t.neighbour_estimate)),
          h("span", { class: "val muted" }, `≈ ${fmt(w, 0, " W")}`))),
        loss));
  }

  // A running heat-loss measurement: status and a stop (tap twice).
  measurement(room) {
    const t = this.p.t;
    const fmt = this.p.fmt;
    const m = state(this.hass, room.entities.heat_loss)?.attributes?.measurement;
    if (!m || !["heat_up", "settle", "measure", "cool_down"].includes(m.phase)) return null;
    const sub = [t.ms_phase[m.phase],
      m.phase === "measure" ? `${fmt(m.hours, 1)} / ${fmt(m.measure_h, 0)} h` : null,
      m.phase === "cool_down" && m.cool ? `${fmt(m.cool.hours, 1)} / ${fmt(m.cool_h, 0)} h · −${fmt(m.cool.drop, 1, " K")}` : null,
      m.pause ? `${t.ms_paused}: ${t.ms_pause[m.pause] ?? m.pause}` : null].filter(Boolean).join(" · ");
    const armed = this._stopArmed === room.id;
    return h("div", { class: "item" },
      h("span", { class: "swatch" }),
      icon("chart-bell-curve-cumulative"),
      h("div", { class: "txt" }, h("span", {}, t.ms_running_short), h("span", { class: "sub" }, sub)),
      h("button", { class: `chip act ${armed ? "danger" : ""}`, onclick: (e) => {
        e.stopPropagation();
        if (!armed) { this._stopArmed = room.id; this.p.renderSheet(); return; }
        this._stopArmed = null;
        this.hass.callWS({ type: "climate_mesh/measurement/stop", room_id: room.id })
          .catch((err) => this.p.toast(t.ms_err[err?.code] ?? String(err?.message ?? err)));
      } }, icon("stop"), armed ? t.st_confirm_delete : t.ms_stop));
  }

  // Calculated heat loss (heat-load editor) next to the supply.
  heatLoss(room, supply) {
    const t = this.p.t;
    const fmt = this.p.fmt;
    const s = state(this.hass, room.entities.heat_loss);
    const now = num(s?.state);
    const design = s?.attributes?.design;
    if (!s || (now === null && !design)) return null;
    const cov = s.attributes.coverage;
    const sub = [design ? `${t.hl_at} ${fmt(design.outdoor, 0, " °C")}: ${fmt(design.total, 0, " W")}` : null,
      cov !== null && cov !== undefined && supply ? `${t.hl_coverage} ${cov} %` : null].filter(Boolean).join(" · ");
    return h("button", { class: "item", onclick: () => moreInfo(this.p, room.entities.heat_loss) },
      h("span", { class: "swatch" }),
      icon("home-export-outline"),
      h("div", { class: "txt" }, h("span", {}, t.hl_loss_calc), sub ? h("span", { class: "sub" }, sub) : null),
      h("span", { class: "val muted" }, now === null ? "–" : `≈ ${fmt(now, 0, " W")}`));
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

  // Fan timer: run the room's fans for a while (climate_mesh.fan_timer).
  fanTimer(attrs, fanId) {
    const t = this.p.t;
    const until = attrs.fan_timer_until ? new Date(attrs.fan_timer_until) : null;
    const left = until ? Math.max(1, Math.round((until - Date.now()) / 60000)) : null;
    const run = (minutes) => this.call("climate_mesh", "fan_timer", { entity_id: fanId, duration: minutes });
    return h("div", { class: "chips fan-timer" },
      h("span", { class: "sub" }, left ? t.fan_timer_left(left) : t.fan_timer),
      [15, 30, 60].map((m) => h("button", { class: "chip", onclick: () => run(m) }, `${m} min`)),
      left ? h("button", { class: "chip", onclick: () => run(0) }, t.fan_timer_stop) : null);
  }

  async call(domain, service, data) {
    try {
      await this.hass.callService(domain, service, data);
    } catch (err) {
      this.p.toast(err?.message ?? String(err));
    }
  }
}
