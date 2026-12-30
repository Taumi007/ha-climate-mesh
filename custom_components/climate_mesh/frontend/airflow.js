// Settings → Air & pressure: volume flows of the fans (with an anemometer
// calculator and calibration curves), devices that are only measured (a
// cooker hood), barometers and differential pressure sensors, and the
// pressure balance. Reads and saves `climate_mesh/airflow/*`
// (airflow_store.py, core/airflow.py).
import { h, icon } from "./util.js";

const clone = (v) => JSON.parse(JSON.stringify(v ?? null));
const SOURCES = ["fixed", "sensor", "power", "level"];

export class AirflowPage {
  constructor(st) {
    this.st = st;
    this.data = null;
    this.draft = null;
    this.open = new Set(); // device editors unfolded
    this.calc = {}; // anemometer calculator per device
  }

  get t() {
    return this.st.t;
  }

  get hass() {
    return this.st.hass;
  }

  async load() {
    try {
      this.data = await this.hass.callWS({ type: "climate_mesh/airflow/get" });
      if (!this.st.dirty) this.draft = clone(this.data.config);
    } catch (err) {
      this.st.error = err?.message ?? String(err);
    }
    this.st.rerender();
  }

  startDraft() {
    this.draft = this.data ? clone(this.data.config) : null;
    if (!this.data) this.load();
  }

  async save() {
    try {
      this.data = await this.hass.callWS({ type: "climate_mesh/airflow/save", config: this.draft });
      this.draft = clone(this.data.config);
      this.st.dirty = false;
      this.st.panel.toast(this.t.af_saved);
    } catch (err) {
      this.st.error = err?.message ?? String(err);
    }
    this.st.rerender();
  }

  touch() {
    this.st.touch();
  }

  live(entityId) {
    return (this.data?.live?.devices ?? []).find((d) => d.entity_id === entityId) ?? null;
  }

  num(value, set, attrs = {}) {
    return h("input", {
      class: "text num", type: "number", inputmode: "decimal", step: "any", value: value ?? "", ...attrs,
      onchange: (e) => { set(e.target.value === "" ? undefined : Number(e.target.value)); this.touch(); },
    });
  }

  select(value, options, set) {
    return h("select", { class: "text", onchange: (e) => { set(e.target.value); this.touch(); } },
      options.map(([v, label]) => h("option", { value: v, selected: v === value }, label)));
  }

  rooms() {
    return (this.st.panel.desc?.rooms ?? []).map((r) => [r.id, r.name]);
  }

  page() {
    const t = this.t;
    const out = this.st.head(t.st_cat_air, t.st_cat_air_sub);
    if (!this.data || !this.draft) {
      out.push(h("p", { class: "empty" }, t.loading));
      return out;
    }
    out.push(this.overview(), this.devicesCard(), this.sensorsCard(), this.balanceCard());
    return out;
  }

  overview() {
    const t = this.t;
    const air = this.data.live;
    const fmt = this.st.panel.fmt;
    if (!air) return this.st.card("weather-windy", t.af_overview, [h("div", { class: "hint" }, t.af_none_yet)]);
    const rows = [
      this.st.row(t.af_net, h("b", {}, `${air.net > 0 ? "+" : ""}${fmt(air.net, 0, " m³/h")}`), t.af_net_help),
      this.st.row(t.af_leakage, h("span", {}, `${fmt(air.leakage, 1)} m³/(h·Pa^0,65)`,
        h("span", { class: "muted small" }, ` · ${air.leakage_learned ? t.af_learned : t.af_estimated(air.n50)}`))),
      air.unknown?.length ? h("div", { class: "st-note bad" }, icon("alert-outline"), t.af_unknown(air.unknown.join(", "))) : null,
      air.balance ? this.st.row(t.af_balance, h("span", {}, air.balance.reason), air.balance.control ? "" : t.af_shadow) : null,
      ...Object.entries(air.targets ?? {}).map(([rid, tg]) => this.st.row(this.st.roomName(rid), h("span", {}, tg.reason))),
    ];
    return this.st.card("weather-windy", t.af_overview, rows);
  }

  // Fans of the rooms and devices that are only measured.
  devicesCard() {
    const t = this.t;
    const devices = this.draft.devices;
    const fans = this.data.fans.map((f) => ({ ...f }));
    for (const [id, dev] of Object.entries(devices)) {
      if (dev.room && !fans.some((f) => f.entity_id === id)) fans.push({ entity_id: id, room: dev.room, direction: dev.direction, controlled: false });
    }
    const list = fans.map((f) => this.deviceRow(f));
    const add = h("button", { class: "chip act", onclick: () => this.st.openPicker({ domain: ["fan", "switch", "light", "binary_sensor", "sensor", "climate", "input_boolean"] }, null, (id) => {
      if (!id || devices[id]) return;
      devices[id] = { source: "fixed", flow: 300, room: this.rooms()[0]?.[0], direction: "exhaust" };
      this.open.add(id);
      this.touch();
    }) }, icon("plus"), t.af_add_device);
    return this.st.card("fan", t.af_devices, [h("div", { class: "hint" }, t.af_devices_hint), ...list, add]);
  }

  deviceRow(f) {
    const t = this.t;
    const fmt = this.st.panel.fmt;
    const id = f.entity_id;
    const dev = this.draft.devices[id];
    const live = this.live(id);
    const name = this.hass.states[id]?.attributes?.friendly_name ?? dev?.name ?? id;
    const opened = this.open.has(id);
    const summary = dev
      ? [t.af_src[dev.source], dev.flow !== undefined ? fmt(dev.flow, 0, " m³/h") : null, dev.points?.length ? t.af_points(dev.points.length) : null].filter(Boolean).join(" · ")
      : t.af_no_flow;
    return h("div", { class: "point" },
      h("button", { class: "st-node", onclick: () => { opened ? this.open.delete(id) : this.open.add(id); this.st.rerender(); } },
        icon(f.direction === "supply" ? "arrow-down-bold-circle-outline" : "arrow-up-bold-circle-outline"),
        h("span", { class: "grow name" }, name,
          h("span", { class: "sub" }, `${this.st.roomName(f.room)} · ${t.af_dir[f.direction]}${f.controlled ? "" : ` · ${t.af_measured_only}`} · ${summary}`)),
        live?.flow !== null && live?.flow !== undefined ? h("b", {}, fmt(live.flow, 0, " m³/h")) : null,
        icon(opened ? "chevron-up" : "chevron-down", "ico chev")),
      opened ? this.deviceEditor(f, dev) : null);
  }

  deviceEditor(f, dev) {
    const t = this.t;
    const id = f.entity_id;
    const devices = this.draft.devices;
    if (!dev) {
      return h("div", { class: "af-ed" },
        h("button", { class: "chip act", onclick: () => { devices[id] = { source: "fixed", flow: 100 }; this.touch(); } }, icon("plus"), t.af_set_flow));
    }
    const pick = (domain, key, dc) => this.st.entityControl({ domain, ...(dc ? { device_class: dc } : {}) }, dev[key] ?? null, (v) => {
      if (v) dev[key] = v;
      else delete dev[key];
      this.touch();
    });
    const rows = [
      this.st.row(t.af_source, h("div", { class: "segment" }, SOURCES.map((s) => h("button", {
        class: dev.source === s ? "active" : "", onclick: () => { dev.source = s; this.touch(); },
      }, t.af_src[s])))),
    ];
    if (dev.source === "sensor") rows.push(this.st.row(t.af_sensor, pick(["sensor"], "sensor"), t.af_sensor_help));
    if (dev.source === "power") rows.push(this.st.row(t.af_power, pick(["sensor"], "power", ["power"])));
    if (dev.source === "power" || dev.source === "level") rows.push(this.curve(id, dev));
    rows.push(this.st.row(dev.source === "fixed" ? t.af_flow : t.af_flow_fallback,
      h("div", { class: "prow" }, this.num(dev.flow, (v) => { if (v === undefined) delete dev.flow; else dev.flow = v; }), h("span", { class: "muted small" }, "m³/h"),
        h("button", { class: `chip act ${this.calc[id] ? "active" : ""}`, onclick: () => { this.calc[id] = this.calc[id] ? null : { shape: "round", d: 100, w: 200, hh: 100, v: [], factor: 1 }; this.st.rerender(); } },
          icon("calculator-variant-outline"), t.af_calc))));
    if (this.calc[id]) rows.push(this.calculator(id, dev));
    if (!f.controlled) {
      rows.push(
        this.st.row(t.af_room, this.select(dev.room, this.rooms(), (v) => { dev.room = v; })),
        this.st.row(t.af_direction, this.select(dev.direction ?? "exhaust", [["exhaust", t.af_dir.exhaust], ["supply", t.af_dir.supply]], (v) => { dev.direction = v; })),
        this.st.row(t.af_on_entity, pick(["binary_sensor", "switch", "fan", "light", "input_boolean", "sensor"], "on_entity"), t.af_on_entity_help));
    }
    rows.push(h("div", { class: "chips" }, h("button", { class: `chip act ${dev.unit ? "active" : ""}`, onclick: () => { dev.unit = !dev.unit; this.touch(); } },
      icon(dev.unit ? "check" : "close"), t.af_unit_part)));
    rows.push(h("div", { class: "hint" }, t.af_unit_hint));
    rows.push(h("button", { class: "chip act danger", onclick: () => { delete devices[id]; this.touch(); } }, icon("delete-outline"), f.controlled ? t.af_clear : t.st_remove));
    return h("div", { class: "af-ed" }, rows);
  }

  // Calibration points: power (W) or speed (%) -> m³/h.
  curve(id, dev) {
    const t = this.t;
    dev.points ??= [];
    const xUnit = dev.source === "power" ? "W" : "%";
    const now = () => {
      if (dev.source === "power") return Number(this.hass.states[dev.power]?.state);
      return Number(this.hass.states[id]?.attributes?.percentage);
    };
    return this.st.row(t.af_curve, h("div", { class: "multi" },
      dev.points.map((p, i) => h("div", { class: "prow" },
        this.num(p[0], (v) => { p[0] = v ?? 0; }), h("span", { class: "muted small" }, xUnit), h("span", { class: "muted" }, "→"),
        this.num(p[1], (v) => { p[1] = v ?? 0; }), h("span", { class: "muted small" }, "m³/h"),
        h("button", { class: "icon-btn", title: t.st_remove, onclick: () => { dev.points.splice(i, 1); this.touch(); } }, icon("delete-outline")))),
      h("button", { class: "chip act", onclick: () => {
        const x = now();
        dev.points.push([Number.isFinite(x) ? Math.round(x * 10) / 10 : 0, dev.flow ?? 0]);
        this.touch();
      } }, icon("plus"), t.af_add_point(xUnit))), t.af_curve_help(xUnit));
  }

  // Anemometer: air speed readings over the duct's cross-section.
  calculator(id, dev) {
    const t = this.t;
    const c = this.calc[id];
    const fmt = this.st.panel.fmt;
    const area = c.shape === "round" ? Math.PI * (c.d / 2000) ** 2 : (c.w / 1000) * (c.hh / 1000);
    const vals = c.v.filter((v) => Number.isFinite(v) && v >= 0);
    const mean = vals.length ? vals.reduce((a, b) => a + b, 0) / vals.length : null;
    const flow = mean !== null && area > 0 ? mean * area * 3600 * (c.factor || 1) : null;
    const redraw = () => this.st.rerender();
    const n = (v, set) => h("input", { class: "text num", type: "number", inputmode: "decimal", step: "any", value: v ?? "", onchange: (e) => { set(Number(e.target.value)); redraw(); } });
    return h("div", { class: "af-calc" },
      h("div", { class: "hint" }, t.af_calc_hint),
      this.st.row(t.af_shape, h("div", { class: "segment" }, [["round", t.af_round], ["rect", t.af_rect]].map(([k, l]) =>
        h("button", { class: c.shape === k ? "active" : "", onclick: () => { c.shape = k; redraw(); } }, l)))),
      c.shape === "round"
        ? this.st.row(t.af_diameter, h("div", { class: "prow" }, n(c.d, (v) => { c.d = v; }), h("span", { class: "muted small" }, "mm")))
        : this.st.row(t.af_size, h("div", { class: "prow" }, n(c.w, (v) => { c.w = v; }), h("span", { class: "muted" }, "×"), n(c.hh, (v) => { c.hh = v; }), h("span", { class: "muted small" }, "mm"))),
      this.st.row(t.af_speeds, h("div", { class: "multi" },
        c.v.map((v, i) => h("div", { class: "prow" }, n(v, (x) => { c.v[i] = x; }), h("span", { class: "muted small" }, "m/s"),
          h("button", { class: "icon-btn", title: t.st_remove, onclick: () => { c.v.splice(i, 1); redraw(); } }, icon("delete-outline")))),
        h("button", { class: "chip act", onclick: () => { c.v.push(NaN); redraw(); } }, icon("plus"), t.af_add_speed)), t.af_speeds_help),
      this.st.row(t.af_factor, n(c.factor, (v) => { c.factor = v; }), t.af_factor_help),
      h("div", { class: "prow" },
        h("span", { class: "grow" }, flow !== null ? t.af_calc_result(fmt(mean, 2, " m/s"), fmt(area * 10000, 0, " cm²"), fmt(flow, 0, " m³/h")) : t.af_calc_empty),
        h("button", { class: "chip act primary", disabled: flow === null, onclick: () => {
          if (dev.source === "power" || dev.source === "level") {
            const x = dev.source === "power" ? Number(this.hass.states[dev.power]?.state) : Number(this.hass.states[id]?.attributes?.percentage);
            dev.points ??= [];
            dev.points.push([Number.isFinite(x) ? Math.round(x * 10) / 10 : 0, Math.round(flow)]);
          } else dev.flow = Math.round(flow);
          this.touch();
        } }, icon("check"), dev.source === "power" || dev.source === "level" ? t.af_calc_point : t.af_calc_take)));
  }

  sensorsCard() {
    const t = this.t;
    const cfg = this.draft;
    const live = this.data.live?.rooms ?? {};
    const fmt = this.st.panel.fmt;
    const pa = (v) => (v === null || v === undefined ? "–" : `${v > 0 ? "+" : ""}${fmt(v, 1, " Pa")}`);
    const baro = (rid) => this.st.entityControl({ domain: ["sensor"], device_class: ["atmospheric_pressure", "pressure"] }, cfg.rooms[rid]?.barometer ?? null, (v) => {
      if (v) cfg.rooms[rid] = { barometer: v };
      else delete cfg.rooms[rid];
      this.touch();
    });
    const roomRows = this.rooms().map(([rid, name]) => this.st.row(name, h("div", { class: "prow" }, baro(rid),
      h("span", { class: "muted small" }, `${t.af_model} ${pa(live[rid]?.pressure)}${live[rid]?.measured !== null && live[rid]?.measured !== undefined ? ` · ${t.af_meas} ${pa(live[rid].measured)}` : ""}`))));
    const sides = [["outside", t.af_outside], ...this.rooms()];
    const diffs = cfg.diffs.map((d, i) => h("div", { class: "point" },
      this.st.row(t.af_diff_sensor, this.st.entityControl({ domain: ["sensor"], device_class: ["pressure"] }, d.sensor ?? null, (v) => { d.sensor = v; this.touch(); })),
      this.st.row(t.af_diff_room, this.select(d.room, this.rooms(), (v) => { d.room = v; })),
      this.st.row(t.af_diff_other, this.select(d.other ?? "outside", sides, (v) => { d.other = v; })),
      h("button", { class: "chip act danger", onclick: () => { cfg.diffs.splice(i, 1); this.touch(); } }, icon("delete-outline"), t.st_remove)));
    const zeroed = Object.keys(this.data.offsets ?? {}).length;
    return this.st.card("gauge", t.af_sensors, [
      h("div", { class: "hint" }, t.af_sensors_hint),
      this.st.row(t.af_n50, h("div", { class: "prow" }, this.num(cfg.house.n50, (v) => { if (v === undefined) delete cfg.house.n50; else cfg.house.n50 = v; }, { placeholder: "3" }), h("span", { class: "muted small" }, "1/h")), t.af_n50_help),
      this.st.row(t.af_outdoor_baro, this.st.entityControl({ domain: ["sensor"], device_class: ["atmospheric_pressure", "pressure"] }, cfg.house.outdoor_pressure ?? null, (v) => {
        if (v) cfg.house.outdoor_pressure = v;
        else delete cfg.house.outdoor_pressure;
        this.touch();
      }), t.af_outdoor_help),
      h("h4", {}, t.af_barometers),
      ...roomRows,
      h("h4", {}, t.af_diffs),
      ...diffs,
      h("button", { class: "chip act", onclick: () => { cfg.diffs.push({ sensor: null, room: this.rooms()[0]?.[0], other: "outside" }); this.touch(); } }, icon("plus"), t.af_add_diff),
      h("div", { class: "prow" },
        h("span", { class: "grow muted small" }, zeroed ? t.af_zeroed(zeroed) : t.af_not_zeroed),
        h("button", { class: "chip act", onclick: async () => {
          this.data = await this.hass.callWS({ type: "climate_mesh/airflow/reset" });
          this.st.rerender();
        } }, icon("restore"), t.af_reset)),
    ]);
  }

  balanceCard() {
    const t = this.t;
    const b = (this.draft.balance ??= {});
    b.fans ??= [];
    const supply = this.data.fans.filter((f) => f.direction === "supply" && f.controlled);
    const toggle = (key, label) => h("button", { class: `chip act ${b[key] ? "active" : ""}`, onclick: () => { b[key] = !b[key]; this.touch(); } },
      icon(b[key] ? "check" : "close"), label);
    return this.st.card("scale-balance", t.af_balance_title, [
      h("div", { class: "hint" }, t.af_balance_hint),
      h("div", { class: "chips" }, toggle("enabled", t.af_bal_enabled), toggle("active", t.af_bal_active)),
      this.st.row(t.af_threshold, h("div", { class: "prow" }, this.num(b.threshold ?? 50, (v) => { b.threshold = v; }), h("span", { class: "muted small" }, "m³/h"))),
      this.st.row(t.af_bal_fans, supply.length
        ? h("div", { class: "chips" }, supply.map((f) => {
            const on = b.fans.includes(f.entity_id);
            return h("button", { class: `chip act ${on ? "active" : ""}`, onclick: () => {
              b.fans = on ? b.fans.filter((x) => x !== f.entity_id) : [...b.fans, f.entity_id];
              this.touch();
            } }, on ? icon("check") : null, this.hass.states[f.entity_id]?.attributes?.friendly_name ?? f.entity_id);
          }))
        : h("span", { class: "muted small" }, t.af_no_supply), t.af_bal_fans_help),
      this.st.row(t.af_unit_entity, this.st.entityControl({ domain: ["number", "input_number"] }, b.unit_entity ?? null, (v) => {
        if (v) b.unit_entity = v;
        else delete b.unit_entity;
        this.touch();
      }), t.af_unit_entity_help),
      b.unit_entity
        ? this.st.row(t.af_unit_range, h("div", { class: "prow" },
            this.num(b.unit_base, (v) => { b.unit_base = v; }, { placeholder: t.af_base }),
            this.num(b.unit_min, (v) => { b.unit_min = v; }, { placeholder: "min" }),
            this.num(b.unit_max, (v) => { b.unit_max = v; }, { placeholder: "max" }),
            h("span", { class: "muted small" }, "m³/h")), t.af_unit_range_help)
        : null,
      this.st.row(t.af_preset_entity, this.st.entityControl({ domain: ["climate", "fan", "select"] }, b.preset_entity ?? null, (v) => {
        if (v) b.preset_entity = v;
        else delete b.preset_entity;
        this.touch();
      }), t.af_preset_help),
      b.preset_entity
        ? this.st.row(t.af_preset, this.presetChoice(b))
        : null,
      h("div", { class: "hint" }, t.af_safety),
    ]);
  }

  presetChoice(b) {
    const st = this.hass.states[b.preset_entity];
    const opts = st?.attributes?.preset_modes ?? st?.attributes?.options ?? [];
    if (!opts.length) {
      return h("input", { class: "text grow", type: "text", value: b.preset ?? "", onchange: (e) => { b.preset = e.target.value.trim(); this.touch(); } });
    }
    return this.select(b.preset ?? "", [["", "–"], ...opts.map((o) => [o, o])], (v) => { b.preset = v || undefined; });
  }
}
