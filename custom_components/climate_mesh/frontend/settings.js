// Settings view: everything the config flow offers, in the panel.
//
// Field lists come from the backend (`climate_mesh/config/get` → schema, the
// same voluptuous schemas as the config flow) and labels from the
// integration's translations, so the two never drift apart. Saving writes the
// config entry; ClimateMesh then reloads, which the view waits for.
import { AirflowPage } from "./airflow.js";
import { HistoryChart } from "./chart.js";
import { HeatLoadView } from "./heat-load.js";
import { openRadiatorAssistant } from "./radiator-assistant.js";
import { h, icon, keepScroll, moreInfo, sortable } from "./util.js";

// Settings hold what belongs to the building. Devices are edited in their
// room; "Energy and systems" holds the house-wide parts of each system and an
// overview of its devices. Presets and schedules live in their own main tab
// and in the room sheet.
const CATS = [
  { key: "general", icon: "tune-variant", section: "outdoor" },
  { key: "systems", icon: "transmission-tower" },
  { key: "rooms", icon: "floor-plan" },
  { key: "heat_load", icon: "home-thermometer-outline", desktop: true },
  { key: "air", icon: "weather-windy" },
  { key: "presence", icon: "home-account", section: "presence" },
  { key: "notify", icon: "bell-outline", section: "notifications" },
];
// Energy and systems: its pages by group, each shown while its module is on
// (core/modules.py). The modules page itself comes first.
const SYS = [
  { key: "grid", icon: "transmission-tower", group: "power" },
  { key: "pv", icon: "solar-power", group: "power", module: "pv" },
  { key: "district", icon: "heating-coil", group: "generation", module: "district_heating" },
  { key: "splits", icon: "air-conditioner", group: "generation", module: "split_ac", part: "heat_pump" },
  { key: "heaters", icon: "heat-wave", group: "generation", module: "electric_heaters", part: "electric_heater" },
  { key: "fuel", icon: "fire", group: "generation", module: "fuel_heaters", part: "fuel_heater" },
  { key: "central_hp", icon: "heat-pump-outline", group: "generation", module: "central_heat_pump", section: "central_heat_pump", sensor: "central_heat_pump_cop" },
  { key: "buffer", icon: "storage-tank-outline", group: "generation", module: "buffer_tank", section: "buffer", sensor: "buffer_charge" },
  { key: "solar_thermal", icon: "solar-panel", group: "generation", module: "solar_thermal", section: "solar_thermal", sensor: "solar_thermal_power" },
  { key: "radiators", icon: "radiator", group: "distribution", module: "radiators", part: "radiator" },
  { key: "floor", icon: "border-bottom-variant", group: "distribution", module: "floor_heating", part: "floor_heating" },
  { key: "ceiling", icon: "border-top-variant", group: "distribution", module: "ceiling_heating", part: "ceiling_heating" },
  { key: "airing", icon: "window-open-variant", group: "ventilation" },
  { key: "fans", icon: "fan", group: "ventilation", module: "fans", part: "ventilation" },
  { key: "radon", icon: "radioactive", group: "ventilation", module: "radon" },
];
const SYS_GROUPS = ["power", "generation", "distribution", "ventilation"];
const MODULES = ["pv", "district_heating", "central_heat_pump", "buffer_tank", "solar_thermal", "split_ac", "electric_heaters", "fuel_heaters", "radiators", "floor_heating", "ceiling_heating", "fans", "radon"];
const MODULE_ICON = {
  pv: "solar-power", district_heating: "heating-coil", central_heat_pump: "heat-pump-outline", buffer_tank: "storage-tank-outline", solar_thermal: "solar-panel", split_ac: "air-conditioner", electric_heaters: "heat-wave", fuel_heaters: "fire",
  radiators: "radiator", floor_heating: "border-bottom-variant", ceiling_heating: "border-top-variant", fans: "fan", radon: "radioactive",
};
// Room parts that belong to a module: offered in the room only while it is on.
const PART_MODULE = { radiator: "radiators", heat_pump: "split_ac", electric_heater: "electric_heaters", fuel_heater: "fuel_heaters", ventilation_unit: "fans", floor_heating: "floor_heating", ceiling_heating: "ceiling_heating", ventilation: "fans", radon_fan: "radon", shading: "shading" };
// Hub fields shown on a system page instead of their own category.
const MOVED = { notifications: new Set(["reminder_level", "reminder_interval"]) };

const LAYOUTS = ["auto", "side", "tabs"];
// Phones: portrait up to the drill-down breakpoint, or a touch screen in
// landscape. Not Home Assistant's `narrow` (below ~870 px), which is also
// set for a desktop browser snapped to half the screen.
const COMPACT = "(max-width: 760px), (pointer: coarse) and (max-height: 500px)";
const LAYOUT_ICON = { auto: "view-dashboard-variant-outline", side: "page-layout-sidebar-left", tabs: "tab" };

// Devices of a room: which fields of which section belong to them.
const PARTS = [
  { key: "sensors", icon: "thermometer", sec: "sensors", fixed: true,
    fields: ["temperature", "humidity"],
    extras: ["temperature_fallbacks", "humidity_fallbacks", "co2", "pm25", "voc", "radon", "presence"] },
  { key: "openings", icon: "window-closed-variant", sec: "openings", fields: ["windows", "exterior_doors", "doors"] },
  { key: "radiator", icon: "radiator", sec: "radiator", fields: ["climate", "valve", "offset_entity", "position_entity", "manual_mode_entity", "position_kp", "position_ti", "pump_off", "wireless_thermostat", "nominal_power", "exponent", "manual_valve", "heating_circuit"],
    present: (d) => !!(d.climate || d.valve || d.nominal_power) },
  { key: "heat_pump", icon: "air-conditioner", sec: "heat_pump", fields: ["climate", "kind", "power", "capacity", "scop", "min_outdoor_temperature"],
    present: (d) => !!d.climate },
  { key: "electric_heater", icon: "heat-wave", sec: "electric_heater", fields: ["heater", "plug", "power", "rated_power", "start_below", "mobile"],
    present: (d) => !!d.heater },
  // Underfloor and ceiling heating: two systems, each with its own settings.
  { key: "floor_heating", icon: "border-bottom-variant", sec: "floor_heating",
    fields: ["heating_circuit", "surface", "covering", "screed", "actuator", "duty_entity", "duty_state", "flow_temperature", "return_temperature", "cooling", "max_surface", "pwm_period", "min_cycle", "kp", "integral_time"],
    present: (d) => !!d.surface },
  { key: "ceiling_heating", icon: "border-top-variant", sec: "ceiling_heating",
    fields: ["heating_circuit", "surface", "actuator", "duty_entity", "duty_state", "flow_temperature", "return_temperature", "cooling", "max_surface", "pwm_period", "min_cycle", "kp", "integral_time"],
    present: (d) => !!d.surface },
  { key: "humidifier", icon: "air-humidifier", sec: "air", fields: ["humidifier", "humidifier_water_low"],
    present: (d) => !!d.humidifier },
  { key: "purifier", icon: "air-purifier", sec: "air", fields: ["purifier"], present: (d) => !!d.purifier },
  { key: "fuel_heater", icon: "fire", sec: "fuel_heater", fields: ["climate", "fuel_rate", "rated_power"],
    present: (d) => !!(d.climate || d.fuel_rate) },
  { key: "ventilation_unit", icon: "hvac", sec: "ventilation_unit", fields: ["climate", "supply_temperature", "airflow", "heating_power", "running", "idle"],
    present: (d) => !!(d.climate || d.airflow) },
  { key: "ventilation", icon: "fan", sec: "air",
    fields: ["ventilation", "ventilation_supply", "ventilation_purpose", "ventilation_humidity", "ventilation_abs_start", "ventilation_after_run", "ventilation_interval", "ventilation_interval_run"],
    present: (d) => !!d.ventilation?.length },
  { key: "radon_fan", icon: "fan-alert", sec: "air", fields: ["radon_fan"], present: (d) => !!d.radon_fan },
  { key: "shading", icon: "blinds", sec: "shading", fields: ["covers", "awnings", "shade_position", "curtain", "curtain_drawn"],
    present: (d) => !!(d.covers?.length || d.awnings?.length || (d.curtain && d.curtain !== "none")) },
];
// Parts that can move to another room as a whole (climate_mesh/config/move_device).
const RAD_TYPES = ["10", "11", "20", "21", "22", "33", "sections", "towel"];
const RAD_FIELDS = ["type", "length", "height", "nominal_power", "exponent", "manual_valve", "more"];
const MORE_FIELDS = ["type", "length", "height", "nominal_power", "exponent"];
// A further radiator as saved: only filled fields.
const cleanMore = (list) => (list ?? []).map((m) => Object.fromEntries(MORE_FIELDS.filter((k) => m[k] !== undefined && m[k] !== null && m[k] !== "").map((k) => [k, m[k]])));
const MOVABLE = new Set(["radiator", "heat_pump", "electric_heater", "fuel_heater", "humidifier", "purifier", "ventilation", "radon_fan", "shading"]);
// Fields whose entity should sit in the room's own HA area (fallbacks and
// interior doors may belong to a neighbour on purpose).
const AREA_SKIP = new Set(["temperature_fallbacks", "humidity_fallbacks", "doors"]);
const KIND_ICON = { door: "door", passage: "door-open", stairs: "stairs" };
const KIND_DEFAULT = { door: 50, passage: 70, stairs: 60 };
const PRICES = [
  { key: "electricity_price", entity: "electricity_price_entity", tou: true },
  { key: "feed_in_tariff", entity: "feed_in_tariff_entity" },
  { key: "district_heat_price", entity: "district_heat_price_entity" },
];
const TOU = ["low_tariff_price", "low_tariff_start", "low_tariff_end", "low_tariff_months"];
const DOMAIN_ICON = {
  sensor: "eye-outline", binary_sensor: "checkbox-blank-circle-outline", climate: "thermostat", switch: "toggle-switch-outline",
  fan: "fan", humidifier: "air-humidifier", weather: "weather-partly-cloudy", schedule: "calendar-clock",
  input_boolean: "toggle-switch-outline", input_number: "ray-vertex", number: "ray-vertex",
};

const clone = (v) => JSON.parse(JSON.stringify(v ?? {}));
// Options without empty values, keys sorted: to see whether anything changed.
const trimmed = (v) => {
  if (Array.isArray(v)) return v.map(trimmed);
  if (v && typeof v === "object") {
    const out = {};
    for (const k of Object.keys(v).sort()) {
      const x = trimmed(v[k]);
      if (x === null || x === undefined || x === "" || (typeof x === "object" && !Array.isArray(x) && !Object.keys(x).length)) continue;
      out[k] = x;
    }
    return out;
  }
  return v;
};
const empty = (v) => v === undefined || v === null || v === "" || (Array.isArray(v) && !v.length);
const fields = (schema, name) => schema.find((f) => f.name === name)?.schema ?? [];

export class SettingsView {
  constructor(panel) {
    this.panel = panel;
    this.mq = window.matchMedia(COMPACT);
    this.mq.addEventListener?.("change", () => { if (this.root?.isConnected) this.rerender(); });
    this.cfg = null;
    this.res = {};
    this.cat = "general";
    this.sel = null; // {kind: "room"|"conn", id?: string, preset?: {...}}
    this.level = 1; // phones: 1 categories, 2 room tree, 3 detail
    this.draft = null;
    this.dirty = false;
    this.busy = null;
    this.error = null;
    this.armed = null; // delete button waiting for the second tap
    this.shown = new Set(); // optional fields opened with "+"
    this.added = new Set(); // device parts added but not yet filled
    this.openParts = new Set(); // device cards unfolded on the room page
    this.root = null;
    this.hl = new HeatLoadView(this);
    this.charts = new HistoryChart(this);
    this.air = new AirflowPage(this);
  }

  // Presets and schedules apply at once and follow the live states.
  get live() {
    if (this.root?.contains(this.root.getRootNode().activeElement)) return false;
    // Heat load: only when a measurement's status changed.
    if (this.cat === "heat_load") return this.hl.liveChanged();
    // Radiators: the list follows valves and outputs, unless editing.
    if (this.cat === "systems" && this.sel?.id === "radiators") {
      const key = JSON.stringify((this.panel.desc?.rooms ?? []).map((r) => {
        const st = this.hass.states[r.entities?.radiator_power];
        return st ? [st.state, st.attributes.valve] : null;
      }));
      const changed = !this.dirty && this._radKey !== undefined && key !== this._radKey;
      this._radKey = key;
      return changed;
    }
    return false;
  }

  // The category edits rooms (its tree holds the rooms).
  get roomCat() {
    return this.cat === "rooms";
  }

  // The category has a tree of its own (rooms, or the system pages).
  get treeCat() {
    return this.roomCat || this.cat === "systems";
  }

  // Systems the house has: the choice being edited, else the saved (or
  // derived) one.
  get modules() {
    const chosen = this.cat === "systems" ? this.draft?.modules?.enabled : null;
    return new Set(chosen?.length ? chosen : this.cfg?.modules ?? []);
  }

  // The data tab (data.js) shows other categories in the same layout.
  get cats() {
    return CATS;
  }

  get title() {
    return this.t.settings;
  }

  catLabel(key) {
    return this.t[`st_cat_${key}`];
  }

  catSub(key) {
    return this.t[`st_cat_${key}_sub`];
  }

  // Tab of the room page (settings or heat load), kept when the room changes.
  get roomTab() {
    return localStorage.getItem("climate_mesh_room_tab") === "heat" ? "heat" : "settings";
  }

  set roomTab(v) {
    localStorage.setItem("climate_mesh_room_tab", v);
  }

  // The floor plan editor (heat-load.js → plan-editor.js) under the rooms.
  get planPage() {
    return this.cat === "rooms" && this.sel?.kind === "plan";
  }

  get t() {
    return this.panel.t;
  }

  get hass() {
    return this.panel.hass;
  }

  // ── Data ────────────────────────────────────────────────────────────────
  async load() {
    const hass = this.hass;
    const lang = hass.language || "en";
    const tr = (category) =>
      hass.callWS({ type: "frontend/get_translations", language: lang, category, integration: ["climate_mesh"] })
        .then((r) => r.resources).catch(() => ({}));
    const [cfg, areas, floors, ...res] = await Promise.all([
      hass.callWS({ type: "climate_mesh/config/get" }),
      hass.callWS({ type: "config/area_registry/list" }).catch(() => Object.values(hass.areas || {})),
      hass.callWS({ type: "config/floor_registry/list" }).catch(() => Object.values(hass.floors || {})),
      tr("options"), tr("config_subentries"), tr("selector"),
    ]);
    this.cfg = cfg;
    this.areas = areas;
    this.floors = [...floors].sort((a, b) => (b.level ?? -99) - (a.level ?? -99));
    this.res = Object.assign({}, ...res);
    if (!this.draft) this.startDraft();
  }

  async refresh() {
    try {
      await this.load();
    } catch (err) {
      this.error = String(err?.message ?? err);
    }
    this.rerender();
  }

  // Translation lookup with a readable fallback.
  L(key, fallback) {
    return this.res[`component.climate_mesh.${key}`] ?? fallback ?? key.split(".").pop().replace(/_/g, " ");
  }

  label(scope, sec, name) {
    if (scope === "hub") return this.L(`options.step.init.sections.${sec}.data.${name}`, name);
    if (scope === "conn") return this.L(`config_subentries.connection.step.user.data.${name}`, name);
    return this.L(`config_subentries.room.step.user.sections.${sec}.data.${name}`, name);
  }

  help(scope, sec, name) {
    const key = scope === "hub" ? `options.step.init.sections.${sec}.data_description.${name}`
      : scope === "conn" ? `config_subentries.connection.step.user.data_description.${name}`
        : `config_subentries.room.step.user.sections.${sec}.data_description.${name}`;
    return this.res[`component.climate_mesh.${key}`] ?? "";
  }

  option(tk, value) {
    return tk ? this.L(`selector.${tk}.options.${value}`, value) : value;
  }

  room(id) {
    return this.cfg?.rooms.find((r) => r.id === id);
  }

  conn(id) {
    return this.cfg?.connections.find((c) => c.id === id);
  }

  roomName(id) {
    if (id === "outside") return this.t.outside;
    return this.room(id)?.name ?? "?";
  }

  // ── Draft (what the open page edits) ───────────────────────────────────
  startDraft() {
    this.dirty = false;
    this.radDraft = null;
    this.error = null;
    this.armed = null;
    this.shown = new Set();
    this.added = new Set();
    this._mode = null;
    this.sysRooms = new Map(); // rooms whose devices are edited on a system page
    if (this.cat === "heat_load" || this.planPage) {
      this.draft = null;
      this.hl.startDraft();
      return;
    }
    if (this.cat === "air") {
      this.draft = null;
      this.air.startDraft();
      return;
    }
    if (!this.roomCat) {
      this.draft = clone(this.cfg?.options);
      return;
    }
    if (this.sel?.kind === "room") {
      const room = this.sel.id ? this.room(this.sel.id) : null;
      const data = clone(room?.data);
      for (const f of this.cfg.schema.room) if (f.type === "expandable") data[f.name] ??= {};
      // A new room gets its own area (on the floor it was added to) by default.
      this.draft = { name: room?.name ?? "", data, newArea: room ? null : { floor: this.sel.floor ?? null }, floorChange: null };
    } else if (this.sel?.kind === "conn") {
      const conn = this.sel.id ? this.conn(this.sel.id) : null;
      this.draft = { data: clone(conn?.data ?? { kind: "door", ...this.sel.preset }) };
    } else this.draft = null;
  }

  touch() {
    this.dirty = true;
    this.error = null;
    this.rerender();
  }

  // Leaving a page with unsaved changes needs a decision first.
  leave() {
    if (!this.dirty) return true;
    this.panel.toast(this.t.st_unsaved_first);
    return false;
  }

  go(cat, sel = null, level = null) {
    if (!this.leave()) return;
    this.hl.flush();
    if (sel?.tab) this.roomTab = sel.tab;
    if (sel?.id !== this.sel?.id || cat !== this.cat) this.openParts = new Set();
    if (sel?.part) this.openParts.add(sel.part);
    // Fresh heat-load results when the editor or the plan opens.
    if ((cat === "heat_load" && this.cat !== "heat_load") || (cat === "rooms" && this.cat !== "rooms") || (sel?.kind === "plan" && !this.planPage)) this.hl.data = null;
    this.cat = cat;
    this.sel = sel;
    this.level = level ?? (this.treeCat ? (sel ? 3 : 2) : 3);
    this.startDraft();
    this.rerender();
  }

  // ── Rendering ───────────────────────────────────────────────────────────
  // Rebuilt only by its own actions, not on every state change, so typing
  // and open pickers are never interrupted.
  render() {
    this.root = h("div", { class: "st", dataset: { level: String(this.level) } });
    if (!this.cfg) {
      this.root.append(h("p", { class: "empty" }, this.error ?? this.t.loading));
      this.refresh();
      return this.root;
    }
    this.fill();
    return this.root;
  }

  rerender() {
    if (!this.root?.isConnected) return;
    const scrolls = [...this.root.querySelectorAll(".st-col")].map((el) => el.scrollTop);
    const restore = keepScroll(this.root);
    // Inputs with a data-k keep the focus across a redraw (live previews).
    const active = this.root.getRootNode().activeElement;
    const focusKey = this.root.contains(active) ? active.dataset?.k : null;
    this.root.dataset.level = String(this.level);
    this.root.replaceChildren();
    this.fill();
    [...this.root.querySelectorAll(".st-col")].forEach((el, i) => (el.scrollTop = scrolls[i] ?? 0));
    restore();
    if (focusKey) this.root.querySelector(`[data-k="${focusKey}"]`)?.focus({ preventScroll: true });
  }

  // Phone layout: categories drill down, desktop-only parts are hidden.
  get compact() {
    return this.mq.matches;
  }

  fill() {
    const heat = this.cat === "heat_load" && !this.compact;
    const flat = !this.treeCat && !heat;
    this.root.classList.toggle("flat", flat);
    this.root.classList.toggle("hl", heat || (this.planPage && !this.compact));
    for (const m of LAYOUTS) this.root.classList.toggle(`lay-${m}`, !this.compact && this.layout === m && m !== "side");
    this.root.append(this.categories());
    if (heat) this.root.append(this.hl.tree());
    else if (this.cat === "systems") this.root.append(this.sysTree());
    else if (!flat) this.root.append(this.tree());
    this.root.append(this.detail());
  }

  categories() {
    const t = this.t;
    return h("nav", { class: "st-col st-cats" },
      h("div", { class: "st-title" }, this.title),
      this.cats.filter((c) => !c.desktop || !this.compact).flatMap((c, i, all) => [
        c.group && all[i - 1]?.group !== c.group ? h("div", { class: "st-group" }, t[`st_group_${c.group}`]) : null,
        h("button", { class: `st-cat ${c.group ? "in-group" : ""} ${this.cat === c.key ? "active" : ""}`, onclick: () => this.go(c.key) },
          icon(c.icon),
          h("span", { class: "grow" }, this.catLabel(c.key), h("span", { class: "sub" }, this.catSub(c.key))),
          icon("chevron-right", "ico chev"))]),
      this.compact ? null : this.layoutButton());
  }

  // Sidebar or tab bar for the categories; kept per device in localStorage.
  get layout() {
    const v = localStorage.getItem("climate_mesh_settings_layout");
    return LAYOUTS.includes(v) ? v : "auto";
  }

  layoutButton() {
    const t = this.t;
    const mode = this.layout;
    const next = LAYOUTS[(LAYOUTS.indexOf(mode) + 1) % LAYOUTS.length];
    return h("button", { class: "st-layout", title: `${t.st_layout}: ${t.st_layout_modes[mode]} – ${t.st_layout_help}`,
      onclick: () => { localStorage.setItem("climate_mesh_settings_layout", next); this.rerender(); } },
    icon(LAYOUT_ICON[mode]), h("span", { class: "lbl" }, `${t.st_layout}: ${t.st_layout_modes[mode]}`));
  }

  back(level) {
    return h("button", { class: "st-back", onclick: () => { if (this.leave()) { this.level = level; this.rerender(); } } },
      icon("chevron-left"), level === 1 ? this.title : this.catLabel(this.cat));
  }

  // Rooms grouped by floor, each with the connections it starts.
  tree() {
    const t = this.t;
    const areaFloor = new Map(this.areas.map((a) => [a.area_id, a.floor_id]));
    const groups = [...this.floors.map((f) => ({ id: f.floor_id, name: f.name })), { id: null, name: t.no_floor }];
    const out = [this.back(1)];
    const active = (kind, id) => this.sel?.kind === kind && this.sel.id === id;
    // The floor plan editor needs room: tablets and desktops only.
    if (!this.compact) {
      out.push(h("button", { class: `st-node ${this.planPage ? "active" : ""}`, onclick: () => this.go("rooms", { kind: "plan" }) },
        icon("pencil-ruler"), h("span", { class: "grow name" }, t.le_open)));
    }
    for (const g of groups) {
      const rooms = this.cfg.rooms.filter((r) => (areaFloor.get(r.data.area) ?? null) === g.id)
        .sort((a, b) => a.name.localeCompare(b.name));
      if (!rooms.length && g.id === null) continue;
      out.push(h("h4", {}, g.name, h("span", { class: "grow" }),
        h("button", { class: "mini", title: t.st_add_room, onclick: () => this.go("rooms", { kind: "room", floor: g.id }) }, icon("plus"))));
      if (!rooms.length) out.push(h("div", { class: "st-none" }, t.st_floor_empty));
      for (const r of rooms) {
        out.push(h("button", { class: `st-node ${active("room", r.id) ? "active" : ""}`, onclick: () => this.go("rooms", { kind: "room", id: r.id }) },
          h("span", { class: "grow name" }, r.name),
          this.roomMisplaced(r) ? h("span", { class: "warnmark", title: t.st_area_mismatch_short }, icon("map-marker-alert-outline")) : null,
          h("span", { class: "devs" }, PARTS.filter((p) => !p.fixed && p.present?.(r.data[p.sec] ?? {})).map((p) => icon(p.icon)))));
        for (const c of this.cfg.connections.filter((c) => c.data.room_a === r.id || (c.data.room_b === r.id && !this.room(c.data.room_a)))) {
          const other = c.data.room_a === r.id ? c.data.room_b : c.data.room_a;
          const pct = c.data.transfer ?? KIND_DEFAULT[c.data.kind];
          out.push(h("button", { class: `st-node child ${active("conn", c.id) ? "active" : ""}`, onclick: () => this.go("rooms", { kind: "conn", id: c.id }) },
            icon(KIND_ICON[c.data.kind] ?? "door"), h("span", { class: "grow name" }, this.roomName(other)),
            h("span", { class: `pct ${c.data.transfer ? "own" : ""}` }, `${pct} %`)));
        }
      }
    }
    out.push(h("div", { class: "st-addrow" },
      h("button", { class: "chip act", onclick: () => this.addFloor() }, icon("plus"), t.st_add_floor),
      h("button", { class: "chip act", onclick: () => this.go("rooms", { kind: "room" }) }, icon("plus"), t.st_add_room),
      h("button", { class: "chip act", disabled: !this.cfg.rooms.length,
        onclick: () => this.go("rooms", { kind: "conn", preset: this.sel?.kind === "room" && this.sel.id ? { room_a: this.sel.id } : {} }) },
      icon("plus"), t.st_add_conn)));
    return h("div", { class: "st-col st-tree" }, out);
  }

  detail() {
    // Tables and the building elements use the full width.
    const wide = this.cat === "heat_load" || this.cat === "systems" || (this.cat === "rooms" && this.roomTab === "heat");
    const body = h("div", { class: `st-inner ${wide ? "wide" : ""}` });
    if (this.treeCat) body.append(this.back(2));
    else body.append(this.back(1));
    if (this.busy) body.append(h("div", { class: "st-note busy" }, h("ha-circular-progress", { indeterminate: true, size: "small" }), this.busy));
    let page;
    if (this.planPage) page = this.compact ? [h("p", { class: "empty" }, this.t.le_tablet_only)] : this.hl.planPage();
    else if (this.cat === "rooms" && this.sel?.kind === "room") page = this.roomPage();
    else if (this.cat === "rooms" && this.sel?.kind === "conn") page = this.connPage();
    else if (this.cat === "rooms") page = [h("p", { class: "empty" }, this.t.st_pick_room)];
    else if (this.cat === "systems") page = this.sysPage();
    else if (this.cat === "air") page = this.air.page();
    else if (this.cat === "heat_load") {
      page = this.compact ? [h("p", { class: "empty" }, this.t.hl_desktop_only)] : this.hl.page();
    }
    else page = this.hubPage();
    body.append(...page.filter(Boolean));
    return h("div", { class: "st-col st-detail" }, body);
  }

  // Header with name and the save bar (the reload warning lives here).
  head(title, sub, extra = []) {
    const t = this.t;
    return [
      h("div", { class: "st-head" },
        h("div", { class: "grow" }, h("h2", {}, title), sub ? h("div", { class: "muted small" }, sub) : null),
        ...extra),
      this.error ? h("div", { class: "st-note bad" }, icon("alert-circle-outline"), this.error) : null,
      this.dirty ? h("div", { class: "st-note save" },
        icon("information-outline"), h("span", { class: "grow" }, t.st_reload_warning),
        h("button", { class: "chip act", onclick: () => { this.startDraft(); this.rerender(); } }, t.st_discard),
        h("button", { class: "chip act primary", disabled: !!this.busy, onclick: () => this.save() }, icon("content-save-outline"), t.st_save)) : null,
    ];
  }

  // ── House-wide pages ───────────────────────────────────────────────────
  hubPage() {
    const t = this.t;
    const cat = this.cats.find((c) => c.key === this.cat);
    const sec = cat.section;
    const schema = fields(this.cfg.schema.hub, sec);
    const data = (this.draft[sec] ??= {});
    const out = this.head(t[`st_cat_${cat.key}`], t[`st_cat_${cat.key}_sub`]);
    out.push(this.card(cat.icon, this.L(`options.step.init.sections.${sec}.name`, t[`st_cat_${cat.key}`]),
      schema.filter((f) => !MOVED[sec]?.has(f.name)).map((f) => this.field("hub", sec, f, data))));
    return out;
  }

  // All radiators with their size, valve and output now (district heating
  // page). "Edit" turns type, size, rated output and exponent of every room
  // into one table that is saved at once (climate_mesh/config/radiators).
  radiatorsCard(district) {
    const t = this.t;
    const fmt = this.panel.fmt;
    const ed = this.radDraft;
    const num = (st) => (st && !["unknown", "unavailable"].includes(st.state) ? Number(st.state) : null);
    const has = (r) => {
      const d = r.data.radiator ?? {};
      return d.climate || d.valve || d.nominal_power;
    };
    const rows = (this.cfg.rooms ?? []).filter((r) => has(r) || (ed && ed[r.id])).map((r) => {
      const d = ed?.[r.id] ?? r.data.radiator ?? {};
      const ent = this.panel.desc?.rooms.find((x) => x.id === r.id)?.entities?.radiator_power;
      const st = ent && this.hass.states[ent];
      return { room: r, d, st, power: num(st), valve: st?.attributes.valve ?? null, method: st?.attributes.method ?? null };
    }).sort((a, b) => a.room.name.localeCompare(b.room.name));
    const total = rows.reduce((s, x) => s + (x.power ?? 0), 0);
    const roomNominal = (d) => (Number(d.nominal_power) || 0) + (d.more ?? []).reduce((s, m) => s + (Number(m.nominal_power) || 0), 0);
    const nominal = rows.reduce((s, x) => s + roomNominal(x.d), 0);
    const mst = district.district_heating_power && this.hass.states[district.district_heating_power];
    const unit = mst?.attributes.unit_of_measurement;
    const meter = num(mst) === null ? null : num(mst) * (unit === "kW" ? 1000 : unit === "MW" ? 1e6 : 1);
    const size = (d) => (d.length && d.height ? `${fmt(d.length, 0)} × ${fmt(d.height, 0)}` : d.height ? `– × ${fmt(d.height, 0)}` : "–");
    const td = (v, cls = "n") => h("td", { class: cls }, v);
    const roomLink = (x) => h("a", { class: "link", onclick: () => this.go("rooms", { kind: "room", id: x.room.id, part: "radiator", tab: "settings" }) }, x.room.name);
    const numIn = (d, k, step, cls = "tiny") => h("input", { class: `text ${cls}`, type: "number", inputmode: "decimal", step, value: d[k] ?? "",
      oninput: (e) => { d[k] = e.target.value === "" ? null : Number(e.target.value); this.dirty = true; }, onchange: () => this.touch() });
    let thead;
    let body;
    if (!ed) {
      thead = h("tr", {}, h("th", {}, t.rl_room), h("th", {}, t.rl_type), h("th", { class: "n" }, t.rl_size),
        h("th", { class: "n" }, t.rl_nominal), h("th", { class: "n" }, t.rl_valve), h("th", { class: "n" }, t.rl_power), h("th", { class: "n" }, t.rl_share));
      body = rows.flatMap((x) => [h("tr", { title: t.rad_methods[x.method] ?? "" },
        h("td", {}, roomLink(x)),
        td(x.d.type ? (t.ra_types[x.d.type] ?? x.d.type) : "–", ""),
        td(size(x.d)),
        td(x.d.nominal_power ? fmt(x.d.nominal_power, 0, " W") : "–"),
        td(x.valve !== null ? `${x.st?.attributes.valve_set_by_hand ? "✋ " : ""}${fmt(x.valve, 0)} %` : "–"),
        td(x.power !== null ? fmt(x.power, 0, " W") : "–"),
        td(x.power !== null && total > 0 ? `${fmt((x.power / total) * 100, 0)} %` : "–")),
      // Further radiators of the room on the same valve: their share of the output.
      ...(x.d.more ?? []).map((m) => h("tr", { class: "sub-row" },
        h("td", { class: "muted" }, `↳ ${t.rl_more}`),
        td(m.type ? (t.ra_types[m.type] ?? m.type) : "–", ""),
        td(size(m)),
        td(m.nominal_power ? fmt(m.nominal_power, 0, " W") : "–"),
        td(""),
        td(x.power !== null && roomNominal(x.d) > 0 ? fmt((x.power * (Number(m.nominal_power) || 0)) / roomNominal(x.d), 0, " W") : "–"),
        td("")))]);
    } else {
      thead = h("tr", {}, h("th", {}, t.rl_room), h("th", {}, t.rl_kind), h("th", {}, t.rl_type), h("th", { class: "n" }, t.rl_length),
        h("th", { class: "n" }, t.rl_height), h("th", { class: "n" }, t.rl_nominal_w), h("th", { class: "n" }, t.rl_exponent), h("th", {}, ""));
      body = rows.flatMap((x) => {
        const d = x.d;
        const smart = !!x.room.data.radiator?.climate;
        const kind = smart ? h("span", { class: "muted" }, t.st_rad_smart)
          : h("select", { class: "text tiny", onchange: (e) => { d.manual_valve = e.target.value; this.touch(); } },
            [["valve", t.st_rad_valve], ["thermostat_head", t.st_rad_head]].map(([k, l]) => h("option", { value: k, selected: (d.manual_valve ?? "valve") === k }, l)));
        const type = h("select", { class: "text tiny", onchange: (e) => { d.type = e.target.value || null; this.touch(); } },
          h("option", { value: "", selected: !d.type }, "–"),
          RAD_TYPES.map((k) => h("option", { value: k, selected: d.type === k }, t.ra_types[k] ?? k)));
        const calc = h("button", { class: "icon-btn", title: t.ra_title, onclick: () => openRadiatorAssistant(this.panel, d, (r) => {
          d.nominal_power = r.power;
          d.exponent = r.exponent;
          for (const k of ["type", "height", "length"]) if (r[k] !== undefined && r[k] !== null && r[k] !== "") d[k] = r[k];
          this.touch();
        }) }, icon("calculator-variant-outline"));
        const add = (d.more ?? []).length < 6 && d.nominal_power
          ? h("button", { class: "icon-btn", title: t.rl_more_add, onclick: () => { d.more = [...(d.more ?? []), { exponent: d.exponent ?? 1.3 }]; this.touch(); } }, icon("plus"))
          : null;
        const main = h("tr", {}, h("td", {}, x.room.name), h("td", {}, kind), h("td", {}, type),
          h("td", { class: "n" }, numIn(d, "length", 10, "short")), h("td", { class: "n" }, numIn(d, "height", 10, "short")),
          h("td", { class: "n" }, numIn(d, "nominal_power", 10, "short")), h("td", { class: "n" }, numIn(d, "exponent", 0.01)),
          h("td", {}, calc, add));
        const more = (d.more ?? []).map((m, i) => {
          const mType = h("select", { class: "text tiny", onchange: (e) => { m.type = e.target.value || null; this.touch(); } },
            h("option", { value: "", selected: !m.type }, "–"),
            RAD_TYPES.map((k) => h("option", { value: k, selected: m.type === k }, t.ra_types[k] ?? k)));
          const mCalc = h("button", { class: "icon-btn", title: t.ra_title, onclick: () => openRadiatorAssistant(this.panel, m, (r) => {
            m.nominal_power = r.power;
            m.exponent = r.exponent;
            for (const k of ["type", "height", "length"]) if (r[k] !== undefined && r[k] !== null && r[k] !== "") m[k] = r[k];
            this.touch();
          }) }, icon("calculator-variant-outline"));
          const del = h("button", { class: "icon-btn", title: t.rl_more_remove, onclick: () => { d.more = d.more.filter((_, j) => j !== i); this.touch(); } }, icon("delete-outline"));
          return h("tr", { class: "sub-row" }, h("td", { class: "muted" }, `↳ ${t.rl_more}`), h("td", {}, ""), h("td", {}, mType),
            h("td", { class: "n" }, numIn(m, "length", 10, "short")), h("td", { class: "n" }, numIn(m, "height", 10, "short")),
            h("td", { class: "n" }, numIn(m, "nominal_power", 10, "short")), h("td", { class: "n" }, numIn(m, "exponent", 0.01)),
            h("td", {}, mCalc, del));
        });
        return [main, ...more];
      });
    }
    const foot = ed
      ? h("tr", {}, h("td", {}, h("b", {}, t.rl_total)), td(""), td(""), td(""), td(""), td(nominal ? fmt(nominal, 0, " W") : "–"), td(""), td(""))
      : h("tr", {}, h("td", {}, h("b", {}, t.rl_total)), td(""), td(""), td(nominal ? fmt(nominal, 0, " W") : "–"), td(""),
        td(h("b", {}, fmt(total, 0, " W"))), td(total > 0 ? "100 %" : "–"));
    const table = h("table", { class: `hl-ov rad-list${ed ? " edit" : ""}` }, h("thead", {}, thead), h("tbody", {}, body), h("tfoot", {}, foot));
    const out = [h("div", { class: "hint" }, ed ? t.rl_edit_hint : t.rl_hint), h("div", { class: "hl-scroll" }, table)];
    if (ed) {
      const free = (this.cfg.rooms ?? []).filter((r) => !has(r) && !ed[r.id]).sort((a, b) => a.name.localeCompare(b.name));
      if (free.length) {
        out.push(h("select", { class: "text", onchange: (e) => {
          if (e.target.value) ed[e.target.value] = { manual_valve: "valve", exponent: 1.3 };
          this.touch();
        } }, h("option", { value: "", selected: true }, t.rl_add), free.map((r) => h("option", { value: r.id }, r.name))));
      }
    } else if (meter !== null) {
      out.push(h("div", { class: "muted small" }, t.rl_meter(fmt(meter, 0, " W"), meter > 0 && total > 0 ? fmt((total / meter) * 100, 0, " %") : "–")));
    }
    const action = ed ? null : h("button", { class: "chip act", disabled: !!this.busy, onclick: () => this.editRadiators() }, icon("pencil-outline"), t.rl_edit);
    return this.card("radiator", t.rl_title, out, null, action);
  }

  // A copy of every room's table fields to edit.
  editRadiators() {
    this.radDraft = {};
    for (const r of this.cfg.rooms ?? []) {
      const d = r.data.radiator ?? {};
      if (!(d.climate || d.valve || d.nominal_power)) continue;
      this.radDraft[r.id] = Object.fromEntries(RAD_FIELDS.filter((k) => d[k] !== undefined).map((k) => [k, k === "more" ? cleanMore(d[k]) : d[k]]));
    }
    this.rerender();
  }

  // Only what changed, per room (null clears a field).
  radiatorChanges() {
    const out = {};
    for (const [id, d] of Object.entries(this.radDraft ?? {})) {
      const cur = this.room(id)?.data.radiator ?? {};
      const diff = {};
      for (const k of RAD_FIELDS) {
        if (k === "more") {
          const now = cleanMore(d.more);
          if (JSON.stringify(now) !== JSON.stringify(cleanMore(cur.more))) diff.more = now.length ? now : null;
          continue;
        }
        const v = d[k] === undefined || d[k] === "" ? null : d[k];
        if (v !== (cur[k] ?? null)) diff[k] = v;
      }
      if (Object.keys(diff).length) out[id] = diff;
    }
    return out;
  }

  // Hydraulic check (core/hydraulics.py): is the flow temperature right,
  // which radiator is too small; a heating curve from the room models.
  hydraulicsCard() {
    const t = this.t;
    const fmt = this.panel.fmt;
    const hub = this.panel.desc?.hub ?? {};
    const withHyd = this.circuitList().filter((c) => hub[`required_flow_temperature${c.suffix}`]);
    if (!withHyd.length) return null;
    const cur = withHyd.find((c) => c.id === this.hyCircuit) ?? withHyd[0];
    const suffix = cur.suffix;
    const ent = hub[`required_flow_temperature${suffix}`];
    const a = this.hass.states[ent]?.attributes ?? {};
    const switcher = withHyd.length > 1 ? h("div", { class: "segment small" }, withHyd.map((c) =>
      h("button", { class: c.id === cur.id ? "active" : "", onclick: () => { this.hyCircuit = c.id; this.rerender(); } }, c.name))) : null;
    const name = (rid) => (this.cfg?.rooms ?? []).find((r) => r.id === rid)?.name ?? rid;
    const link = (rid) => h("a", { class: "link", onclick: () => this.go("rooms", { kind: "room", id: rid }) }, name(rid));
    const rooms = Object.entries(a.rooms ?? {});
    const body = [switcher, h("div", { class: "hint" }, t.hy_hint)];
    // Faults of the circuit (core/faults.py)
    const faultEnt = this.panel.desc?.hub?.heating_fault;
    for (const f of this.hass.states[faultEnt]?.attributes?.faults ?? []) {
      body.push(h("div", { class: "hint" }, h("span", { class: "pill bad" }, t.fault_codes[f.code] ?? f.code), " ", f.reason));
    }
    if (!rooms.length) {
      body.push(h("div", { class: "hint" }, t.hy_no_rooms));
      return this.card("water-thermometer", t.hy_title, body);
    }
    const temp = (v) => (v === null || v === undefined ? "–" : fmt(v, 0, " °C"));
    const verdict = a.pump_off ? "pump_off" : a.verdict ?? "unknown";
    const pillCls = { ok: "ok", too_low: "bad", too_high: "warn" }[verdict] ?? "";
    const pill = h("span", { class: `pill ${pillCls}` }, t.hy_verdict[verdict]);
    const say = {
      ok: () => t.hy_ok(temp(a.flow), temp(a.required_flow), name(a.index_room)),
      too_low: () => t.hy_low(temp(a.flow), temp(a.required_flow), name(a.index_room)),
      too_high: () => t.hy_high(temp(a.flow), temp(a.required_flow), fmt(a.difference, 0, " K"), name(a.index_room)),
      unknown: () => (a.required_flow !== null && a.required_flow !== undefined ? t.hy_need(temp(a.required_flow), name(a.index_room)) : t.hy_unknown),
      pump_off: () => t.hy_pump_off,
    }[verdict];
    body.push(h("div", { class: "hy-verdict" }, pill, h("span", {}, say())));

    // Radiators: now and at the design outdoor temperature.
    const status = (r) => {
      const out = [];
      if (r.status) out.push(h("span", { class: `pill ${{ ok: "ok", tight: "warn", short: "bad" }[r.status]}` }, t.hy_status[r.status]));
      if (r.undersized) out.push(h("span", { class: "pill bad" }, t.hy_undersized));
      else if (r.bottleneck) out.push(h("span", { class: "pill warn" }, t.hy_bottleneck));
      if (r.index) out.push(h("span", { class: "pill" }, t.hy_index));
      if (r.note) out.push(h("span", { class: `pill ${{ warm: "ok", head_warm: "warn", closed: "warn" }[r.note]}` }, t.hy_note[r.note]));
      return out;
    };
    const order = rooms.sort((x, y) => (y[1].flow_design ?? 999) - (x[1].flow_design ?? 999));
    const td = (v, cls = "n") => h("td", { class: cls }, v);
    const pct = (v) => (v === null || v === undefined ? "–" : fmt(v, 0, " %"));
    const w = (v) => (v === null || v === undefined ? "–" : fmt(v, 0, " W"));
    // Two views: the figures, or per room its state, sizing and whether it
    // reaches its setpoint.
    this.hyView ??= "values";
    body.push(h("div", { class: "segment small hy-views" }, ["values", "status"].map((v) =>
      h("button", { class: this.hyView === v ? "active" : "", onclick: () => { this.hyView = v; this.rerender(); } }, t.hy_views[v]))));
    const kelvin = (v) => `${v > 0 ? "+" : v < 0 ? "−" : "±"}${fmt(Math.abs(v), 1, " K")}`;
    if (this.hyView === "status") {
      const reached = (r) => {
        if (r.temperature === null || r.temperature === undefined || r.setpoint === null || r.setpoint === undefined) return h("td", {}, "–");
        const d = r.temperature - r.setpoint;
        return h("td", { "data-v": String(d) }, h("span", { class: `pill ${d >= -0.3 ? "ok" : d >= -1 ? "warn" : "bad"}` }, d >= -0.3 ? t.yes : t.no),
          " ", h("span", { class: "muted small" }, `${fmt(r.temperature, 1, " °C")} / ${fmt(r.setpoint, 1, " °C")} (${kelvin(d)})`));
      };
      const sizing = (r) => (r.undersized ? h("span", { class: "pill bad" }, t.hy_undersized)
        : r.bottleneck ? h("span", { class: "pill warn" }, t.hy_bottleneck)
          : r.flow_design !== null && r.flow_design !== undefined ? h("span", { class: "pill ok" }, t.hy_sized_ok) : "–");
      const rank = { short: 3, tight: 2, ok: 1 };
      body.push(h("div", { class: "hl-scroll" }, sortable(h("table", { class: "hl-ov rad-list" },
        h("thead", {}, h("tr", {}, h("th", {}, t.rl_room), h("th", {}, t.hy_c_state), h("th", {}, t.hy_c_sizing),
          h("th", {}, t.hy_c_reached), h("th", {}, t.hy_c_notes))),
        h("tbody", {}, order.map(([rid, r]) => h("tr", {},
          h("td", {}, link(rid)),
          h("td", { "data-v": String(rank[r.status] ?? 0) }, r.status ? h("span", { class: `pill ${{ ok: "ok", tight: "warn", short: "bad" }[r.status]}` }, t.hy_status[r.status]) : "–"),
          h("td", { "data-v": r.undersized ? "2" : r.bottleneck ? "1" : "0" }, sizing(r), r.flow_design ? h("span", { class: "muted small" }, ` ${temp(r.flow_design)}`) : null),
          reached(r),
          h("td", {}, h("div", { class: "hy-tags" },
            r.index ? h("span", { class: "pill" }, t.hy_index) : null,
            r.note ? h("span", { class: `pill ${{ warm: "ok", head_warm: "warn", closed: "warn" }[r.note]}` }, t.hy_note[r.note]) : null)))))), "hy_status")));
      body.push(h("div", { class: "muted small" }, t.hy_status_hint));
    } else {
      body.push(h("div", { class: "hl-scroll" }, sortable(h("table", { class: "hl-ov rad-list" },
        h("thead", {},
          h("tr", {}, h("th", {}), h("th", { class: "n", colspan: 6 }, t.hy_now(temp(a.flow))),
            h("th", { class: "n", colspan: 2 }, t.hy_design(fmt(a.design_outdoor, 0, " °C")))),
          h("tr", {}, h("th", {}, t.rl_room), h("th", { class: "n" }, t.hy_demand_total), h("th", { class: "n" }, t.hy_demand_heating),
            h("th", { class: "n" }, t.hy_full), h("th", { class: "n" }, t.hy_valve_set), h("th", { class: "n" }, t.hy_valve_is),
            h("th", { class: "n" }, t.hy_flow), h("th", { class: "n" }, t.hy_demand), h("th", { class: "n" }, t.hy_flow))),
        h("tbody", {}, order.map(([rid, r]) => h("tr", {},
          h("td", {}, link(rid), h("div", { class: "hy-tags" }, status(r))),
          td(r.demand === null || r.demand === undefined ? "–" : w(r.demand + (r.other_heat ?? 0))),
          td(w(r.demand)),
          td(w(r.full_output)),
          td(pct(r.valve_needed), r.note === "warm" ? "n muted" : "n"),
          td(pct(r.valve)),
          td(temp(r.flow_needed)),
          td(w(r.demand_design)), td(r.flow_design === null && r.demand_design > 0 ? "> 110 °C" : temp(r.flow_design)),
        )))), "hy_values")));
      body.push(h("div", { class: "muted small" }, t.hy_columns));
    }
    for (const [rid, r] of order) {
      if (r.note === "head_warm") {
        body.push(h("div", { class: "st-note warn" }, icon("thermometer-alert"),
          h("span", { class: "grow" }, t.hy_head_warm(name(rid), fmt(r.thermostat, 1, " °C"), fmt(r.temperature, 1, " °C"), fmt(r.setpoint, 1, " °C"))),
          h("button", { class: "chip act", onclick: () => this.go("rooms", { kind: "room", id: rid }) }, t.hy_to_room)));
      } else if (r.note === "closed") {
        body.push(h("div", { class: "st-note warn" }, icon("valve-closed"),
          h("span", { class: "grow" }, t.hy_closed(name(rid), fmt(r.temperature, 1, " °C"), fmt(r.setpoint, 1, " °C")))));
      }
    }

    if (a.bottleneck) body.push(h("div", { class: "hint" }, t.hy_bottleneck_hint(name(a.bottleneck), a.bottleneck_gain === null ? "–" : fmt(a.bottleneck_gain, 0, " K"))));
    if (a.undersized?.length) body.push(h("div", { class: "hint" }, t.hy_undersized_hint(a.undersized.map(name).join(", "), fmt(a.max_flow, 0, " °C"))));
    if (a.missing?.length) body.push(h("div", { class: "muted small" }, t.hy_missing(a.missing.map(name).join(", "))));

    // Return temperature: ideal (every valve throttled exactly) against measured.
    const rc = a.return_check;
    if (rc && !a.pump_off) {
      const rcCls = { ok: "ok", too_high: "warn", too_low: "" }[rc.verdict] ?? "";
      const rows = [h("h4", { class: "hy-sub" }, t.hy_ret_title), h("div", { class: "hint" }, t.hy_ret_hint)];
      const deg = (v) => (v === null || v === undefined ? "–" : fmt(v, 1, " °C"));
      rows.push(h("div", { class: "hy-verdict" }, h("span", { class: `pill ${rcCls}` }, t.hy_ret_verdict[rc.verdict] ?? rc.verdict),
        h("span", {}, t.hy_ret_say(deg(rc.measured), deg(rc.ideal), rc.gap === null ? "–" : fmt(rc.gap, 1, " K")))));
      if (rc.verdict === "too_high") rows.push(h("div", { class: "hint" }, t.hy_ret_high));
      if (rc.verdict === "too_low") rows.push(h("div", { class: "hint" }, t.hy_ret_low));
      if (rc.drivers?.length) {
        rows.push(h("div", { class: "hint" }, t.hy_ret_drivers(rc.drivers.map((d) => `${name(d.room)} (${fmt(d.share, 0, " %")})`).join(", "))));
      }
      if (rc.lower) rows.push(h("div", { class: "hint" }, t.hy_ret_lower(deg(rc.lower.flow), deg(rc.lower.return))));
      if (rc.meter_flow_rate !== null && rc.meter_flow_rate !== undefined) {
        rows.push(h("div", { class: "muted small" }, t.hy_ret_flow(fmt(rc.meter_flow_rate, 0, " l/h"), fmt(rc.ideal_flow_rate, 0, " l/h"))));
      }
      body.push(...rows);
    }

    // Hydraulic balancing (core/hydraulics.balance): the water each radiator
    // should get at design, for the valves' presetting.
    const bal = a.balance;
    if (bal?.rooms && Object.keys(bal.rooms).length) {
      const rows = Object.entries(bal.rooms).sort((x, y) => (y[1].flow_rate ?? 1e9) - (x[1].flow_rate ?? 1e9));
      body.push(h("h4", { class: "hy-sub" }, t.hy_bal_title));
      body.push(h("div", { class: "hint" }, t.hy_bal_hint(fmt(bal.flow, 0, " °C"), fmt(bal.outdoor, 0, " °C"))));
      body.push(h("div", { class: "hl-scroll" }, h("table", { class: "hl-ov rad-list" },
        h("thead", {}, h("tr", {}, h("th", {}, t.rl_room), h("th", { class: "n" }, t.hy_bal_rate), h("th", { class: "n" }, t.hy_bal_share),
          h("th", { class: "n" }, t.hy_bal_return), h("th", {}, t.hy_bal_do))),
        h("tbody", {}, rows.map(([rid, r]) => h("tr", {},
          h("td", {}, link(rid)),
          td(r.open ? "–" : fmt(r.flow_rate, 0, " l/h")), td(r.open ? "–" : fmt(r.share, 0, " %")), td(r.open ? "–" : temp(r.return)),
          h("td", {}, r.open ? h("span", { class: "pill bad" }, t.hy_bal_open) : r.share >= 90 ? h("span", { class: "pill ok" }, t.hy_bal_full)
            : h("span", { class: "pill warn" }, t.hy_bal_set(fmt(r.share, 0, " %"))))))))));
      body.push(h("div", { class: "muted small" }, t.hy_bal_total(fmt(bal.total, 0, " l/h"))));
    }

    // Heating curve: flow temperature the index room needs per outdoor temperature,
    // the curve without undersized rooms, and the controller's (core/heating_curve.py).
    const hc = this.hass.states[this.panel.desc?.hub?.[`heating_curve${suffix}`]]?.attributes;
    const pts = (a.curve ?? []).filter((p) => p.flow !== null);
    if (pts.length >= 2) {
      const W = Math.max(Math.min((this.root?.clientWidth || innerWidth) - (this.compact ? 40 : 330), 1100), 300);
      const H = 190, L = 34, R = 10, T = 10, B = 24;
      const ctrl = (hc?.points ?? []).filter((p) => p.now !== null);
      const sugg = (hc?.points ?? []).filter((p) => p.suggested !== null && p.suggested !== undefined);
      const served = (a.curve ?? []).filter((p) => p.served !== null && p.served !== undefined);
      const xs = pts.map((p) => p.outdoor), ys = pts.map((p) => p.flow);
      ys.push(...ctrl.map((p) => p.now), ...sugg.map((p) => p.suggested), ...served.map((p) => p.served));
      if (a.flow !== null && a.flow !== undefined) ys.push(a.flow);
      const x0 = Math.min(...xs), x1 = Math.max(...xs);
      const y0 = Math.floor((Math.min(...ys) - 3) / 5) * 5, y1 = Math.ceil((Math.max(...ys) + 3) / 5) * 5;
      const X = (v) => L + ((v - x0) / (x1 - x0)) * (W - L - R);
      const Y = (v) => H - B - ((v - y0) / (y1 - y0)) * (H - T - B);
      const line = (list, key, color, dash = "") => (list.length >= 2
        ? `<polyline fill="none" stroke="${color}" stroke-width="2" ${dash ? `stroke-dasharray="${dash}"` : ""} points="${list.map((p) => `${X(p.outdoor)},${Y(p[key])}`).join(" ")}"/>`
        : "");
      let svg = "";
      for (let v = y0; v <= y1; v += 10) {
        svg += `<line x1="${L}" x2="${W - R}" y1="${Y(v)}" y2="${Y(v)}" stroke="var(--divider-color)" stroke-width="1"/>`;
        svg += `<text x="${L - 4}" y="${Y(v) + 3}" text-anchor="end" font-size="10" fill="var(--cm-sub)">${v}</text>`;
      }
      for (const p of pts) svg += `<text x="${X(p.outdoor)}" y="${H - 8}" text-anchor="middle" font-size="10" fill="var(--cm-sub)">${fmt(p.outdoor, 0)}</text>`;
      svg += `<polyline fill="none" stroke="var(--cm-heat)" stroke-width="2.5" points="${pts.map((p) => `${X(p.outdoor)},${Y(p.flow)}`).join(" ")}"/>`;
      for (const p of pts) svg += `<circle cx="${X(p.outdoor)}" cy="${Y(p.flow)}" r="3" fill="var(--cm-heat)"><title>${fmt(p.outdoor, 0)} °C → ${fmt(p.flow, 1)} °C</title></circle>`;
      svg += line(served, "served", "var(--cm-heat)", "5 4");
      svg += line(ctrl, "now", "var(--primary-color)");
      svg += line(sugg, "suggested", "var(--success-color, #43a047)", "2 3");
      if (a.flow !== null && a.flow !== undefined && a.outdoor !== null && a.outdoor !== undefined && a.outdoor >= x0 && a.outdoor <= x1) {
        svg += `<circle cx="${X(a.outdoor)}" cy="${Y(a.flow)}" r="5" fill="var(--primary-color)"><title>${t.hy_measured}: ${fmt(a.outdoor, 1)} °C → ${fmt(a.flow, 1)} °C</title></circle>`;
      }
      const chart = h("div", { class: "fc-chart" });
      chart.innerHTML = `<svg viewBox="0 0 ${W} ${H}" width="100%" height="${H}">${svg}</svg>`;
      const legend = [h("span", { class: "fc-key bar" }), t.hy_curve_line];
      if (served.length >= 2) legend.push(h("span", { class: "fc-key dash" }), t.hy_curve_served);
      if (ctrl.length >= 2) legend.push(h("span", { class: "fc-key line" }), t.hc_controller(fmt(hc.current, 1)));
      if (sugg.length >= 2) legend.push(h("span", { class: "fc-key sugg" }), t.hc_suggested(fmt(hc.candidate, 1)));
      legend.push(h("span", { class: "fc-key dot" }), t.hy_measured);
      body.push(h("h4", { class: "hy-sub" }, t.hy_curve), h("div", { class: "hint" }, t.hy_curve_hint(fmt(a.spread, 0, " K"))), chart,
        h("div", { class: "muted small fc-legend" }, ...legend));
    }
    // The controller's automatics as cards side by side.
    const tiles = [];
    const tile = (title, ...rest) => h("div", { class: "hy-tile" }, h("h4", {}, title), ...rest);
    // Return temperature of the day (core/return_index.py).
    const ri = this.hass.states[this.panel.desc?.hub?.return_index]?.attributes;
    if (ri?.rating) {
      const rcls = { good: "ok", fair: "warn", high: "bad" }[ri.rating] ?? "";
      tiles.push(tile(t.ri_title,
        h("div", { class: "hy-verdict" }, h("span", { class: `pill ${rcls}` }, `${fmt(ri.return, 1, " °C")} · ${t.ri_rating[ri.rating]}`), h("span", {}, ri.reason)),
        h("div", { class: "muted small" }, t.ri_hint(ri.day, fmt(ri.spread, 1, " K"), fmt(ri.hours, 1, " h"), ri.weighted === "power")),
        ri.today ? h("div", { class: "muted small" }, t.ri_today(fmt(ri.today.return, 1, " °C"), fmt(ri.today.spread, 1, " K"))) : null,
        (ri.history?.length ?? 0) > 1 ? h("div", { class: "muted small" }, t.ri_history(ri.history.map((d) => `${d.day.slice(5)} ${fmt(d.return, 0, "°")}`).join(" · "))) : null));
    }
    const rp = ri?.primary;
    if (rp?.rating) {
      const rcls = { good: "ok", fair: "warn", high: "bad" }[rp.rating] ?? "";
      tiles.push(tile(t.ri_primary_title,
        h("div", { class: "hy-verdict" }, h("span", { class: `pill ${rcls}` }, `${fmt(rp.return, 1, " °C")} · ${t.ri_rating[rp.rating]}`),
          h("span", {}, t.ri_primary_text(fmt(rp.flow, 1, " °C"), fmt(rp.spread, 1, " K")))),
        h("div", { class: "muted small" }, t.ri_hint(rp.day, fmt(rp.spread, 1, " K"), fmt(rp.hours, 1, " h"), rp.weighted === "power")),
        (rp.history?.length ?? 0) > 1 ? h("div", { class: "muted small" }, t.ri_history(rp.history.map((d) => `${d.day.slice(5)} ${fmt(d.return, 0, "°")}`).join(" · "))) : null));
    }
    if (hc) {
      const cls = hc.suggested !== null && hc.suggested !== undefined ? "warn" : hc.candidate !== null && hc.candidate !== undefined ? "ok" : "";
      tiles.push(tile(t.hc_title,
        h("div", { class: "hy-verdict" }, h("span", { class: `pill ${cls}` }, hc.current === null || hc.current === undefined ? "–" : fmt(hc.current, 1)),
          h("span", {}, hc.reason)),
        h("div", { class: "muted small" }, hc.automatic ? t.hc_auto_on : t.hc_auto_off)));
      const sh = hc.shift;
      if (sh) {
        const dcls = sh.direction > 0 ? "bad" : sh.direction < 0 ? "warn" : "ok";
        tiles.push(tile(t.cs_title,
          h("div", { class: "hy-verdict" }, h("span", { class: `pill ${dcls}` },
            sh.current === null || sh.current === undefined ? "–" : `${fmt(sh.current, 1, " °C")}${sh.shift ? ` (${sh.shift > 0 ? "+" : ""}${fmt(sh.shift, 1)} K)` : ""}`),
          h("span", {}, sh.reason)),
          h("div", { class: "muted small" }, sh.automatic ? t.cs_auto_on : t.cs_auto_off),
          sh.rooms?.length ? h("div", { class: "muted small" }, t.cs_rooms(sh.rooms.join(", "))) : null,
          sh.left_out?.length ? h("div", { class: "muted small" }, t.cs_left_out(sh.left_out.join(", "))) : null));
      }
      const as = hc.assist;
      if (as) {
        const acls = as.offset < 0 ? "warn" : "ok";
        tiles.push(tile(t.as_title,
          h("div", { class: "hy-verdict" }, h("span", { class: `pill ${acls}` },
            as.offset < 0 ? t.as_offset(fmt(as.offset, 1), fmt(as.flow_offset, 1)) : t.as_none),
          h("span", {}, as.reason)),
          h("div", { class: "muted small" }, t.as_hint(fmt(as.help, 0, " W"), as.excess === null || as.excess === undefined ? "–" : fmt(as.excess, 1, " K"), fmt(as.limit, 1, " K"), as.automatic))));
      }
      const bs = hc.base;
      if (bs?.owned) {
        tiles.push(tile(t.bs_title,
          h("div", { class: "hy-verdict" }, h("span", { class: "pill ok" }, fmt(bs.comfort, 1, " °C")),
            h("span", {}, t.bs_line(fmt(bs.shift, 1, " K"), fmt(bs.split, 1, " K"), fmt(bs.written, 1, " °C")))),
          bs.setback === null || bs.setback === undefined ? null
            : h("div", { class: "muted small" }, t.bs_setback(fmt(bs.setback, 1, " °C"), fmt(bs.setback_written, 1, " °C"))),
          h("div", { class: "muted small" }, t.bs_hint)));
      }
      const scls = hc.summer === true ? "warn" : hc.summer === false ? "bad" : "";
      tiles.push(tile(t.hc_summer_title,
        h("div", { class: "hy-verdict" }, h("span", { class: `pill ${scls}` }, hc.preset ?? "–"), h("span", {}, hc.summer_reason)),
        h("div", { class: "muted small" }, t.hc_summer_hint(fmt(hc.summer_limit, 1, " °C"), hc.outdoor_slow === null || hc.outdoor_slow === undefined ? "–" : fmt(hc.outdoor_slow, 1, " °C"), hc.summer_automatic))));
      const sa = hc.coast;
      if (sa) {
        tiles.push(tile(t.sa_title,
          h("div", { class: "hy-verdict" }, h("span", { class: `pill ${sa.coast ? "warn" : "ok"}` }, t.sa_state(sa.coast, sa.active)), h("span", {}, sa.reason)),
          h("div", { class: "muted small" }, t.sa_hint(fmt(sa.lead, 1, " h"), sa.preset, sa.automatic))));
      }
    }
    if (tiles.length) body.push(h("div", { class: "hy-tiles" }, tiles));
    return this.card("water-thermometer", t.hy_title, body);
  }

  // ── Energy and systems ──────────────────────────────────────────────────
  sysTree() {
    const t = this.t;
    const mods = this.modules;
    const cur = this.sel?.id ?? (this.compact ? null : "grid");
    const node = (key, ic, label, sub) => h("button", { class: `st-node ${cur === key ? "active" : ""}`, onclick: () => this.go("systems", { kind: "sys", id: key }) },
      icon(ic), h("span", { class: "grow name" }, label, sub ? h("span", { class: "sub" }, sub) : null), this.compact ? icon("chevron-right", "ico chev") : null);
    const out = [this.back(1), node("modules", "format-list-checks", t.st_sys_modules, t.st_sys_modules_sub)];
    for (const group of SYS_GROUPS) {
      const pages = SYS.filter((p) => p.group === group && (!p.module || mods.has(p.module)));
      if (!pages.length) continue;
      out.push(h("h4", {}, t[`st_sys_group_${group}`]));
      out.push(...pages.map((p) => node(p.key, p.icon, t[`st_sys_${p.key}`], this.sysCount(p))));
    }
    return h("div", { class: "st-col st-tree" }, out);
  }

  // How many rooms have a device of the page's kind.
  sysCount(p) {
    if (!p.part) return null;
    const part = PARTS.find((x) => x.key === p.part);
    const n = this.cfg.rooms.filter((r) => this.hasPart(part, r.data)).length;
    return this.t.st_sys_rooms(n);
  }

  sysPage() {
    const t = this.t;
    const key = this.sel?.id ?? "grid";
    if (key === "modules") return this.modulesPage();
    const page = SYS.find((p) => p.key === key);
    const out = this.head(t[`st_sys_${key}`], t[`st_sys_${key}_sub`]);
    if (page.module && !this.modules.has(page.module)) return [...out, h("p", { class: "empty" }, t.st_mod_off)];
    const energy = (this.draft.energy ??= {});
    const schema = fields(this.cfg.schema.hub, "energy");
    const by = Object.fromEntries(schema.map((f) => [f.name, f]));
    const f = (name) => this.field("hub", "energy", by[name], energy);
    if (key === "grid") {
      out.push(this.card("flash", t.st_power, [f("grid_power")]));
      for (const p of PRICES.filter((x) => x.key !== "district_heat_price")) out.push(this.priceCard(p, by, energy));
    } else if (key === "pv") {
      out.push(this.card("solar-power", t.st_pv, [f("pv_power"), f("pv_bonus"), f("pv_export_threshold")]));
    } else if (key === "district") {
      out.push(...this.districtCards(by, energy));
    } else if (key === "airing") {
      const notify = (this.draft.notifications ??= {});
      const fs = fields(this.cfg.schema.hub, "notifications").filter((x) => MOVED.notifications.has(x.name));
      out.push(this.card("window-open-variant", t.st_sys_airing, [h("div", { class: "hint" }, t.st_airing_hint),
        ...fs.map((x) => this.field("hub", "notifications", x, notify)),
        notify.notify_service ? null : h("div", { class: "st-note" }, icon("bell-off-outline"), h("span", { class: "grow" }, t.st_airing_no_recipient),
          h("button", { class: "chip act", onclick: () => this.go("notify") }, t.st_cat_notify))]));
    } else if (key === "radon") {
      out.push(this.radonCard());
    } else if (page.section) {
      // A central generator: its live state, then its settings (hub options).
      const sec = (this.draft[page.section] ??= {});
      const ent = this.panel.desc?.hub?.[page.sensor];
      const st = ent && this.hass.states[ent];
      if (st) out.push(this.generatorCard(page, st));
      if (ent) out.push(this.charts.card("chart-line", t.ch_history, [{ id: ent, label: st?.attributes?.friendly_name ?? t[`st_sys_${key}`] }],
        { unit: st?.attributes?.unit_of_measurement, key: `gen_${key}` }));
      out.push(this.card(page.icon, this.L(`options.step.init.sections.${page.section}.name`, t[`st_sys_${key}`]),
        [h("div", { class: "hint" }, this.L(`options.step.init.sections.${page.section}.description`, "")),
          ...fields(this.cfg.schema.hub, page.section).map((x) => this.field("hub", page.section, x, sec))]));
    } else {
      const part = PARTS.find((x) => x.key === page.part);
      out.push(...this.sourceOverview(part), this.partChart(part), ...this.sysDevices(part));
    }
    return out;
  }

  // Output of every device of a kind over time, one line per room.
  partChart(p) {
    const t = this.t;
    const key = { heat_pump: "heat_pump_thermal_power", radiator: "radiator_power", floor_heating: "floor_power", ceiling_heating: "floor_power", electric_heater: "heat_supply" }[p.key];
    if (!key) return null;
    const rooms = this.cfg.rooms.filter((r) => this.hasPart(p, r.data)).sort((a, b) => a.name.localeCompare(b.name));
    const series = rooms.map((r) => ({ id: this.panel.desc?.rooms.find((x) => x.id === r.id)?.entities?.[key], label: r.name }));
    return this.charts.card("chart-line", t.ch_output, series, { unit: "W", key: `part_${p.key}` });
  }

  // Every device of a kind, editable here as in its room (the same card);
  // saved with the page, each room on its own (climate_mesh/config/room).
  sysDevices(p) {
    const t = this.t;
    const draftOf = (r) => {
      let d = this.sysRooms.get(r.id);
      if (!d) {
        const data = clone(r.data);
        for (const f of this.cfg.schema.room) if (f.type === "expandable") data[f.name] ??= {};
        d = { name: r.name, data, orig: JSON.stringify(data) };
        this.sysRooms.set(r.id, d);
      }
      return d;
    };
    const rooms = this.cfg.rooms.filter((r) => this.hasPart(p, r.data) || this.sysRooms.get(r.id)?.added)
      .sort((a, b) => a.name.localeCompare(b.name));
    const out = [h("h3", { class: "st-devhead" }, t.st_sys_devices)];
    for (const r of rooms) {
      const key = `${p.key}@${r.id}`;
      const open = this.openParts.has(key);
      const toggle = () => { if (open) this.openParts.delete(key); else this.openParts.add(key); this.rerender(); };
      const d = draftOf(r);
      if (open) {
        const fold = h("button", { class: "icon-btn", title: t.st_fold, onclick: toggle }, icon("chevron-up"));
        out.push(this.partCard(p, d, false, fold, r.id, r.name));
      } else {
        const facts = this.partFacts(p, d.data[p.sec] ?? {});
        out.push(h("section", { class: "st-card folded" },
          h("button", { class: "st-fold", onclick: toggle }, icon(p.icon),
            h("span", { class: "grow txt" }, h("b", {}, r.name), facts ? h("span", { class: "sub" }, facts) : null),
            this.misplaced(p, d.data).length ? h("span", { class: "warnmark", title: t.st_area_mismatch_short }, icon("map-marker-alert-outline")) : null,
            icon("chevron-down", "ico chev"))));
      }
    }
    // Add the device to a room that has none yet.
    const others = this.cfg.rooms.filter((r) => !rooms.includes(r) && (p.key === "ventilation" || !this.hasPart(p, r.data)))
      .sort((a, b) => a.name.localeCompare(b.name));
    if (others.length) {
      out.push(h("div", { class: "st-field" }, h("label", {}, t.st_add_to_room),
        h("select", { class: "text", onchange: (e) => {
          const r = this.room(e.target.value);
          if (!r) return;
          draftOf(r).added = true;
          this.openParts.add(`${p.key}@${r.id}`);
          this.rerender();
        } }, h("option", { value: "" }, "–"), others.map((r) => h("option", { value: r.id }, r.name)))));
    }
    return out;
  }

  // District heating in sections: the meter, the heating circuits (the
  // first one in the section's own fields, further ones in ``circuits``),
  // warm water, summer, sun, the split's help and the price.
  districtCards(by, energy) {
    const t = this.t;
    const dh = (this.draft.district_heating ??= {});
    const schema = fields(this.cfg.schema.hub, "district_heating");
    const fby = Object.fromEntries(schema.map((f) => [f.name, f]));
    const f = (name, data = dh) => this.field("hub", "district_heating", fby[name], data);
    const live = (id, unit = "") => {
      const st = id && this.hass.states[id];
      if (!st || ["unknown", "unavailable"].includes(st.state)) return null;
      const v = st.entity_id.startsWith("climate.") || st.entity_id.startsWith("water_heater.") ? st.attributes.temperature : st.state;
      const n = Number(v);
      return Number.isFinite(n) ? this.panel.fmt(n, 1, unit) : this.hass.formatEntityState?.(st) ?? st.state;
    };
    const kv = (label, value) => (value === null || value === undefined ? null : h("div", { class: "st-kv" }, h("span", { class: "muted" }, label), h("b", {}, value)));
    const sub = (title) => h("h4", { class: "st-subhead" }, title);
    const hubEnt = this.panel.desc?.hub ?? {};
    const more = (dh.circuits ??= []);
    const multi = more.length > 0;
    const served = this.servedDevices();
    const circuit = (c, n, remove) => {
      const format = c.heating_curve_format ?? "decimal";
      const nameKey = n === 1 ? "circuit_name" : "name";
      const id = n === 1 ? "main" : c.id;
      const curve = this.hass.states[hubEnt[`heating_curve${n === 1 ? "" : `_${id}`}`]]?.attributes;
      const devices = served.get(id) ?? [];
      return this.card("pipe-valve", c[nameKey] || t.dh_circuit_n(n), [
        multi || n > 1 ? this.row(t.dh_circuit_name, h("input", { class: "text", value: c[nameKey] ?? "", placeholder: t.dh_circuit_n(n),
          onchange: (e) => { c[nameKey] = e.target.value.trim() || undefined; this.touch(); } })) : null,
        h("div", { class: "st-kvs" },
          kv(t.dh_live_flow, live(c.heating_circuit_flow_temperature, " °C")),
          kv(t.dh_live_return, live(c.heating_circuit_return_temperature, " °C")),
          kv(t.dh_live_pump, live(c.heating_circuit_pump)),
          kv(t.dh_curve_now, curve?.current ?? null),
          kv(t.dh_curve_fit, curve?.suggested ?? curve?.candidate ?? null)),
        multi ? h("div", { class: "hint" }, devices.length ? `${t.dh_served}: ${devices.join(", ")}` : t.dh_served_none) : null,
        sub(t.dh_sub_setpoints),
        f("heating_controller", c), f("comfort_entity", c), f("setback_entity", c), f("base_control", c),
        sub(t.dh_sub_circuit),
        f("heating_circuit_flow_temperature", c), f("heating_circuit_return_temperature", c), f("heating_circuit_pump", c),
        sub(t.dh_sub_curve),
        f("heating_curve_format", c),
        ...(format === "points" ? [f("heating_curve_points", c)]
          : format === "design" ? ["heating_curve_design_flow", "heating_curve_foot", "heating_curve_design_outdoor", "heating_curve_foot_outdoor"].map((x) => f(x, c))
          : [f("heating_curve_entity", c)]),
        f("heating_curve_auto", c), f("curve_shift_auto", c),
        sub(t.dh_sec_summer), f("summer_limit", c), f("summer_auto", c),
        sub(t.dh_sec_sun), f("sun_ahead_auto", c), f("sun_ahead_lead", c), f("sun_ahead_preset", c),
        ...(this.modules.has("split_ac") ? [sub(t.dh_sec_assist), ...["split_assist_auto", "split_assist_limit", "split_assist_lower_hold",
          "split_assist_raise_hold", "split_assist_cold"].map((x) => f(x, c))] : []),
        remove ? h("div", { class: "st-danger" }, this.deleteButton(t.dh_circuit_remove, remove)) : null,
      ]);
    };
    const out = [];
    out.push(this.card("meter-electric-outline", t.dh_sec_energy, [f("district_heating_power"),
      h("div", { class: "st-kvs" }, kv(t.st_now, live(dh.district_heating_power)))]));
    // Substation: heat from the plant (primary) into the master circuit,
    // which feeds the heating circuits' pumps and the boiler's.
    const spread = (a, b) => {
      const x = Number(this.hass.states[a]?.state), y = Number(this.hass.states[b]?.state);
      return Number.isFinite(x) && Number.isFinite(y) ? this.panel.fmt(x - y, 1, " K") : null;
    };
    out.push(this.card("swap-horizontal-bold", t.dh_sec_station, [h("div", { class: "hint" }, t.dh_station_hint),
      sub(t.dh_sub_primary), f("primary_flow_temperature"), f("primary_return_temperature"),
      f("return_limit_active"),
      sub(t.dh_sub_master), f("master_flow_temperature"), f("master_return_temperature"),
      h("div", { class: "st-kvs" },
        kv(t.dh_return_limit, live(this.panel.desc?.hub?.return_limit, " %")),
        kv(t.dh_primary_flow, live(dh.primary_flow_temperature, " °C")), kv(t.dh_primary_return, live(dh.primary_return_temperature, " °C")),
        kv(t.dh_primary_spread, spread(dh.primary_flow_temperature, dh.primary_return_temperature)),
        kv(t.dh_master_flow, live(dh.master_flow_temperature, " °C")), kv(t.dh_master_return, live(dh.master_return_temperature, " °C")))]));
    out.push(h("h3", { class: "st-devhead" }, t.dh_sec_circuits));
    out.push(circuit(dh, 1, null));
    more.forEach((c, i) => out.push(circuit(c, i + 2, () => { more.splice(i, 1); this.touch(); })));
    out.push(h("button", { class: "chip act", onclick: () => { more.push({ id: `c${Date.now().toString(36)}` }); this.touch(); } }, icon("plus"), t.dh_circuit_add));
    // Charts from what is saved (not the unsaved draft).
    const saved = this.cfg.options?.district_heating ?? {};
    const circuits = [saved, ...(saved.circuits ?? [])];
    const temps = circuits.flatMap((c, i) => {
      const name = circuits.length > 1 ? ` ${c.name || t.dh_circuit_n(i + 1)}` : "";
      return [{ id: c.heating_circuit_flow_temperature, label: `${t.dh_live_flow}${name}` }, { id: c.heating_circuit_return_temperature, label: `${t.dh_live_return}${name}` }];
    });
    temps.unshift({ id: saved.primary_flow_temperature, label: t.dh_primary_flow }, { id: saved.primary_return_temperature, label: t.dh_primary_return },
      { id: saved.master_flow_temperature, label: t.dh_master_flow }, { id: saved.master_return_temperature, label: t.dh_master_return });
    temps.push({ id: this.cfg.options?.outdoor?.outdoor_temperature, label: t.lg_curve_outdoor });
    if (saved.hot_water_temperature) temps.push({ id: saved.hot_water_temperature, label: t.dh_live_water });
    out.push(this.charts.card("chart-line", t.ch_flow_return, temps, { unit: "°C", key: "dh_temps" }));
    const meter = saved.district_heating_power;
    const unit = meter && this.hass.states[meter]?.attributes?.unit_of_measurement;
    out.push(this.charts.card("chart-areaspline", t.ch_meter, [{ id: meter, label: t.dh_sec_energy }],
      { unit: "kW", scale: unit === "W" ? 0.001 : unit === "MW" ? 1000 : 1, key: "dh_meter" }));
    out.push(this.card("water-boiler", t.dh_sec_water, [f("hot_water_active"), f("hot_water_temperature"), f("hot_water_setpoint"),
      f("heating_energy"), f("hot_water_energy"),
      h("div", { class: "st-kvs" }, kv(t.dh_water_today, live(this.panel.desc?.hub?.hot_water_heat_today, " kWh")), kv(t.dh_live_water, live(dh.hot_water_temperature, " °C")), kv(t.dh_live_water_set, live(dh.hot_water_setpoint, " °C")),
        kv(t.dh_live_water_on, live(dh.hot_water_active)))]));
    // Fields this page does not place itself (added later): at the end.
    const placed = new Set(["district_heating_power", "heating_controller", "comfort_entity", "setback_entity", "base_control", "heating_circuit_flow_temperature",
      "heating_circuit_return_temperature", "heating_circuit_pump", "heating_curve_format", "heating_curve_points", "heating_curve_entity", "heating_curve_auto",
      "curve_shift_auto", "hot_water_active", "hot_water_temperature", "hot_water_setpoint", "summer_limit", "summer_auto", "sun_ahead_auto", "sun_ahead_lead",
      "sun_ahead_preset", "split_assist_auto", "split_assist_limit", "split_assist_lower_hold", "split_assist_raise_hold", "split_assist_cold", "circuits", "circuit_name", "primary_flow_temperature",
      "primary_return_temperature", "master_flow_temperature", "master_return_temperature",
      "heating_curve_design_flow", "heating_curve_foot", "heating_curve_design_outdoor", "heating_curve_foot_outdoor",
      "return_limit_active", "heating_energy", "hot_water_energy"]);
    const rest = schema.filter((x) => !placed.has(x.name));
    if (rest.length) out.push(this.card("tune-variant", t.st_more, rest.map((x) => f(x.name))));
    out.push(this.priceCard(PRICES.find((x) => x.key === "district_heat_price"), by, energy));
    return out;
  }

  // Heating circuits of the district heating (core/circuits.py), as saved.
  circuitList() {
    const dh = this.cfg?.options?.district_heating ?? {};
    return [{ id: "main", suffix: "", name: dh.circuit_name || this.t.dh_circuit_n(1) },
      ...(dh.circuits ?? []).map((c, i) => ({ id: c.id ?? `c${i + 2}`, suffix: `_${c.id ?? `c${i + 2}`}`, name: c.name || this.t.dh_circuit_n(i + 2) }))];
  }

  // What each circuit heats: "Room · radiator", from the saved rooms.
  servedDevices() {
    const ids = new Set(this.circuitList().map((c) => c.id));
    const out = new Map();
    for (const r of this.cfg?.rooms ?? []) {
      for (const [sec, label] of [["radiator", this.t.st_part_radiator], ["floor_heating", this.t.st_part_floor_heating], ["ceiling_heating", this.t.st_part_ceiling_heating]]) {
        const d = r.data?.[sec];
        if (!d || (sec === "radiator" ? !(d.climate || d.valve || d.nominal_power) : !d.surface)) continue;
        const id = ids.has(d.heating_circuit) ? d.heating_circuit : "main";
        if (!out.has(id)) out.set(id, []);
        out.get(id).push(`${r.name} · ${label}`);
      }
    }
    return out;
  }

  // Live values of a central generator (core/central_heat_pump.py, buffer_tank.py, solar_thermal.py).
  generatorCard(page, st) {
    const t = this.t;
    const fmt = this.panel.fmt;
    const a = st.attributes;
    const row = (label, value) => (value === null || value === undefined || value === "" ? null
      : h("div", { class: "st-kv" }, h("span", { class: "muted" }, label), h("b", {}, value)));
    let rows = [];
    if (page.key === "central_hp") {
      rows = [row(t.gen_status, a.reason), row("COP", a.cop !== null ? fmt(a.cop, 2) : null),
        row(t.gen_cop_model, a.cop_model !== null ? `${fmt(a.cop_model, 2)} (η ${fmt(a.eta, 2)}${a.eta_learned ? ` · ${t.cp_learned}` : ""})` : null),
        row(t.gen_source, a.source !== null ? fmt(a.source, 1, " °C") : null), row(t.gen_flow, a.flow !== null ? fmt(a.flow, 1, " °C") : null),
        row(t.gen_heat_price, a.heat_price !== null ? fmt(a.heat_price, 3, " €/kWh") : null)];
    } else if (page.key === "buffer") {
      rows = [row(t.gen_charge, `${fmt(Number(st.state), 0)} %`), row(t.gen_energy, `${fmt(a.energy_kwh, 1)} / ${fmt(a.capacity_kwh, 1)} kWh`),
        row(t.gen_layers, `${fmt(a.top, 1)} → ${fmt(a.bottom, 1)} °C`), row(t.gen_usable_from, fmt(a.t_min, 1, " °C")),
        row(t.gen_pv, `${a.reason}${a.pv_automatic ? "" : ` · ${t.gen_pv_manual}`}`)];
    } else {
      rows = [row(t.gen_power, st.state !== "unknown" ? fmt(Number(st.state), 0, " W") : null), row(t.gen_today, fmt(a.today_kwh, 1, " kWh")),
        row(t.gen_collector, a.collector !== null ? fmt(a.collector, 1, " °C") : null), row(t.gen_tank, a.tank !== null ? fmt(a.tank, 1, " °C") : null),
        row(t.gen_priority, a.reason)];
    }
    return this.card("information-outline", t.gen_now, rows.filter(Boolean));
  }

  // A price: fixed, from an entity, or with a low tariff (electricity).
  priceCard(p, by, data) {
    const t = this.t;
    const f = (name) => this.field("hub", "energy", by[name], data);
    const mode = data[p.entity] ? "entity" : p.tou && !empty(data.low_tariff_price) ? "tou" : (this._mode?.[p.key] ?? "fixed");
    const modes = ["entity", "fixed", ...(p.tou ? ["tou"] : [])];
    const set = (m) => {
      (this._mode ??= {})[p.key] = m;
      if (m !== "entity") delete data[p.entity];
      if (m !== "tou" && p.tou) for (const k of TOU) delete data[k];
      if (m === "entity") this.shown.add(`energy.${p.entity}`);
      this.touch();
    };
    const live = this.panel.desc?.hub?.[p.key];
    const st = live && this.hass.states[live];
    const now = st && !["unknown", "unavailable"].includes(st.state)
      ? h("span", { class: "pill ok" }, `${t.st_now} ${Number(st.state).toLocaleString(this.hass.language, { maximumFractionDigits: 4 })} €/kWh`) : null;
    const body = [
      h("div", { class: "st-field" }, h("label", {}, t.st_source),
        h("div", { class: "segment small" }, modes.map((m) => h("button", { class: mode === m ? "active" : "", onclick: () => set(m) }, t[`st_src_${m}`])))),
    ];
    if (mode === "entity") body.push(f(p.entity), this.field("hub", "energy", by[p.key], data, t.st_fallback));
    else body.push(f(p.key));
    if (mode === "tou") body.push(...TOU.map(f));
    return this.card(p.key === "district_heat_price" ? "radiator" : p.key === "feed_in_tariff" ? "transmission-tower-export" : "transmission-tower-import",
      this.label("hub", "energy", p.key), body, null, now);
  }

  // Radon per room: the sensor, its level, and what ClimateMesh does with it.
  radonCard() {
    const t = this.t;
    const fmt = this.panel.fmt;
    const rooms = this.cfg.rooms.filter((r) => r.data.sensors?.radon).sort((a, b) => a.name.localeCompare(b.name));
    const body = [h("div", { class: "hint" }, t.st_radon_hint)];
    if (!rooms.length) body.push(h("p", { class: "empty" }, t.st_radon_none));
    else {
      const ents = (r) => this.panel.desc?.rooms.find((x) => x.id === r.id)?.entities ?? {};
      body.push(h("div", { class: "hl-scroll" }, h("table", { class: "hl-ov rad-list" },
        h("thead", {}, h("tr", {}, h("th", {}, t.rl_room), h("th", { class: "n" }, t.st_radon_now), h("th", {}, t.st_radon_level))),
        h("tbody", {}, rooms.map((r) => {
          const st = this.hass.states[r.data.sensors.radon];
          const v = st && !["unknown", "unavailable"].includes(st.state) ? Number(st.state) : null;
          const lvl = this.hass.states[ents(r).air_quality]?.attributes?.pollutants?.radon;
          return h("tr", {},
            h("td", {}, h("a", { class: "link", onclick: () => this.go("rooms", { kind: "room", id: r.id, part: "sensors", tab: "settings" }) }, r.name)),
            h("td", { class: "n" }, v === null ? "–" : fmt(v, 0, ` ${st.attributes.unit_of_measurement ?? "Bq/m³"}`)),
            h("td", {}, lvl ? h("span", { class: "row" }, h("span", { class: `dot lvl-${lvl}` }), t.levels[lvl] ?? lvl) : "–"));
        })))));
    }
    return this.card("radioactive", t.st_sys_radon, body);
  }

  // Which systems the house has: decides the pages above and the devices a
  // room offers. Saved with the house settings.
  modulesPage() {
    const t = this.t;
    const mods = this.modules;
    const saved = !!this.cfg.options?.modules?.enabled?.length;
    const toggle = (m) => {
      const next = new Set(mods);
      if (next.has(m)) next.delete(m);
      else next.add(m);
      this.draft.modules = { enabled: MODULES.filter((x) => next.has(x)) };
      this.touch();
    };
    const out = this.head(t.st_sys_modules, t.st_sys_modules_sub);
    out.push(this.card("format-list-checks", t.st_sys_modules, [
      h("div", { class: "hint" }, t.st_mod_hint),
      saved || this.dirty ? null : h("div", { class: "st-note" }, icon("information-outline"), h("span", { class: "grow" }, t.st_mod_derived)),
      ...MODULES.map((m) => h("label", { class: "st-check" },
        h("input", { type: "checkbox", checked: mods.has(m), onchange: () => toggle(m) }),
        icon(MODULE_ICON[m]), h("span", { class: "grow" }, t.st_mod_names[m], h("span", { class: "sub" }, t.st_mod_desc[m])))),
    ]));
    return out;
  }

  // ── Room page ───────────────────────────────────────────────────────────
  roomPage() {
    const t = this.t;
    const d = this.draft;
    const isNew = !this.sel.id;
    const area = this.areas.find((a) => a.area_id === d.data.area);
    const floorId = d.newArea ? d.newArea.floor : d.floorChange ? d.floorChange.floor : area?.floor_id;
    const floor = this.floors.find((f) => f.floor_id === floorId);
    const out = this.head(d.name || t.st_new_room, floor ? floor.name : t.no_floor, isNew ? [] : [this.deleteButton(t.st_delete_room, () => this.removeRoom())]);
    if (isNew) return [...out, ...this.roomSettings(floorId, area)];
    const tab = this.roomTab;
    out.push(h("div", { class: "segment st-tabs" }, [["settings", "cog-outline", t.st_room_tab_settings], ["heat", "home-thermometer-outline", t.st_room_tab_heat]].map(([key, ic, label]) =>
      h("button", { class: tab === key ? "active" : "", onclick: () => { this.hl.flush(); this.roomTab = key; this.rerender(); } }, icon(ic), label))));
    out.push(...(tab === "heat" ? this.roomHeat() : this.roomSettings(floorId, area)));
    return out;
  }

  // Room page, settings tab: the room, its neighbours, its devices.
  roomSettings(floorId, area) {
    const t = this.t;
    const d = this.draft;
    const isNew = !this.sel.id;
    const schema = this.cfg.schema.room;
    const out = [];
    // Name, area and floor
    const nameInput = h("input", { class: "text grow", value: d.name, placeholder: t.st_room_name,
      oninput: (e) => { d.name = e.target.value; this.dirty = true; }, onchange: () => this.touch() });
    const areaSel = h("select", { class: "text grow", onchange: (e) => {
      const v = e.target.value;
      d.floorChange = null;
      if (v === "__new") {
        d.newArea = { floor: this.sel.floor ?? this.floors[0]?.floor_id ?? null };
        delete d.data.area;
      } else {
        d.newArea = null;
        if (v) d.data.area = v;
        else delete d.data.area;
      }
      this.touch();
    } },
    h("option", { value: "" }, t.st_no_area),
    h("option", { value: "__new", selected: !!d.newArea }, t.st_new_area),
    this.areas.slice().sort((a, b) => a.name.localeCompare(b.name)).map((a) =>
      h("option", { value: a.area_id, selected: a.area_id === d.data.area }, a.name)));
    const floorSel = (area || d.newArea) ? h("select", { class: "text grow", onchange: (e) => {
      const v = e.target.value || null;
      if (d.newArea) d.newArea.floor = v;
      else d.floorChange = v === (area.floor_id ?? null) ? null : { area: area.area_id, floor: v };
      this.touch();
    } },
    h("option", { value: "" }, t.no_floor),
    this.floors.map((f) => h("option", { value: f.floor_id, selected: f.floor_id === floorId }, f.name))) : null;
    out.push(this.card("home-outline", t.room, [
      this.row(t.st_room_name, nameInput),
      this.row(this.L("config_subentries.room.step.user.data.area", "Area"), areaSel, d.newArea ? t.st_new_area_hint : t.st_area_hint),
      floorSel ? this.row(t.st_floor, floorSel) : null,
    ]));

    // Connections of this room
    if (!isNew) {
      const conns = this.cfg.connections.filter((c) => c.data.room_a === this.sel.id || c.data.room_b === this.sel.id);
      out.push(this.card("transit-connection-variant", t.st_connections, [
        conns.length ? null : h("div", { class: "hint" }, t.st_no_connections),
        ...conns.map((c) => {
          const other = c.data.room_a === this.sel.id ? c.data.room_b : c.data.room_a;
          return h("button", { class: "item", onclick: () => this.go("rooms", { kind: "conn", id: c.id }) },
            icon(KIND_ICON[c.data.kind]), h("span", { class: "txt" }, this.roomName(other),
              h("span", { class: "sub" }, `${this.option("connection_kind", c.data.kind)} · ${t.st_transfer} ${c.data.transfer ?? KIND_DEFAULT[c.data.kind]} %${c.data.transfer ? "" : ` (${t.st_default})`}`)),
            icon("chevron-right"));
        }),
        h("button", { class: "chip act", onclick: () => this.go("rooms", { kind: "conn", preset: { room_a: this.sel.id } }) }, icon("plus"), t.st_add_conn),
      ]));
    }

    // Device strip: present parts highlighted, others to add
    const present = (p) => p.fixed || this.added.has(p.key) || (p.present ? p.present(d.data[p.sec] ?? {}) : p.fields.some((n) => !empty(d.data[p.sec]?.[n])));
    const mods = this.modules;
    const offered = PARTS.filter((p) => !PART_MODULE[p.key] || mods.has(PART_MODULE[p.key]) || present(p));
    out.push(h("div", { class: "st-strip" }, offered.map((p) => h("button", {
      class: `st-comp ${present(p) ? "on" : "off"}`,
      onclick: () => {
        if (!present(p)) this.added.add(p.key);
        this.openParts.add(p.key);
        this.rerender();
        this.root.querySelector(`[data-part="${p.key}"]`)?.scrollIntoView({ behavior: "smooth", block: "start" });
      },
    }, icon(present(p) ? p.icon : "plus"), t[`st_part_${p.key}`]))));

    for (const p of PARTS) {
      if (!present(p)) continue;
      out.push(...[this.foldPart(p, d, isNew)].flat());
    }

    // Advanced: quiet hours, schedule entity
    const sched = d.data.schedule;
    const open = this.shown.has("advanced");
    out.push(h("button", { class: "st-advanced", onclick: () => { open ? this.shown.delete("advanced") : this.shown.add("advanced"); this.rerender(); } },
      icon(open ? "chevron-down" : "chevron-right"), t.st_advanced));
    if (open) out.push(this.card("clock-outline", this.L("config_subentries.room.step.user.sections.schedule.name", t.st_advanced),
      fields(schema, "schedule").map((f) => this.field("room", "schedule", f, sched))));
    return out;
  }

  // One device part of a room as a card (also used by the heat-source pages).
  partCard(p, d, isNew, fold = null, roomId = this.sel?.id, title = null) {
    const t = this.t;
    const schema = this.cfg.schema.room;
    const sec = d.data[p.sec];
    const secSchema = fields(schema, p.sec);
    const by = Object.fromEntries(secSchema.map((f) => [f.name, f]));
    let body;
    if (p.key === "radiator") body = [this.field("room", p.sec, by.heating_circuit, sec), ...[this.radiatorBody(sec, by)].flat()];
    else {
      body = p.fields.map((n) => by[n] && this.field("room", p.sec, by[n], sec));
      if (p.extras) {
        const extra = p.extras.filter((n) => !empty(sec[n]) || this.shown.has(`${p.sec}.${n}`));
        body.push(...extra.map((n) => this.field("room", p.sec, by[n], sec)));
        const more = p.extras.filter((n) => !extra.includes(n) && (n !== "radon" || this.modules.has("radon")));
        if (more.length) body.push(h("div", { class: "chips st-more" }, more.map((n) =>
          h("button", { class: "chip", onclick: () => { this.shown.add(`${p.sec}.${n}`); this.rerender(); } }, icon("plus"), this.label("room", p.sec, n)))));
      }
    }
    const hint = p.key === "electric_heater" ? this.L("config_subentries.room.step.user.sections.electric_heater.description", "") : "";
    const onRoomPage = roomId === this.sel?.id && this.cat === "rooms";
    const saved = !isNew && onRoomPage && MOVABLE.has(p.key) && this.hasPart(p, this.room(roomId)?.data);
    const move = saved ? h("button", { class: "icon-btn", title: t.st_move, onclick: () => this.openMove(p) }, icon("swap-horizontal")) : null;
    // Removing sits at the bottom and asks twice, away from the fold arrow.
    const remove = p.fixed ? null : h("div", { class: "st-danger" }, this.deleteButton(t.st_remove_part(t[`st_part_${p.key}`]),
      () => { for (const n of p.fields) delete sec[n]; this.added.delete(p.key); this.openParts.delete(p.key); this.touch(); }));
    return this.card(p.icon, title ?? t[`st_part_${p.key}`], [hint ? h("div", { class: "hint" }, hint) : null, this.areaWarning(p, d.data, saved), ...body, remove],
      null, [move, fold], p.key);
  }

  // Room page, heat-load tab: geometry and building elements (heat-load.js),
  // saved automatically; phones show the result only.
  roomHeat() {
    const t = this.t;
    const hl = this.hl;
    const id = this.sel.id;
    if (!hl.data) {
      if (!hl._loading) hl._loading = hl.load().finally(() => (hl._loading = null));
      return [h("p", { class: "empty" }, t.loading)];
    }
    if (hl.draftFor !== id || !hl.draft) hl.startDraft();
    if (this.compact) {
      return [hl.summary(hl.draft) ?? h("p", { class: "empty" }, hl.data.rooms[id] ? t.loading : t.hl_not_entered),
        h("div", { class: "st-note" }, icon("tablet"), h("span", { class: "grow" }, t.st_room_heat_tablet))];
    }
    return [hl.saveNote(), ...hl.roomCards(id)];
  }

  // A device of the room page: folded to one line with what it is, open as
  // its card. New rooms show every card open.
  foldPart(p, d, isNew) {
    const t = this.t;
    const open = isNew || this.openParts.has(p.key) || this.added.has(p.key);
    const toggle = () => { if (open) this.openParts.delete(p.key); else this.openParts.add(p.key); this.rerender(); };
    if (open) {
      const fold = isNew ? null : h("button", { class: "icon-btn", title: t.st_fold, onclick: toggle }, icon("chevron-up"));
      return [this.partCard(p, d, isNew, fold), isNew ? null : this.deviceLive(p)];
    }
    const facts = this.partFacts(p, d.data[p.sec] ?? {});
    const warn = this.misplaced(p, d.data).length;
    return h("section", { class: "st-card folded", dataset: { part: p.key } },
      h("button", { class: "st-fold", onclick: toggle }, icon(p.icon),
        h("span", { class: "grow txt" }, h("b", {}, t[`st_part_${p.key}`]), facts ? h("span", { class: "sub" }, facts) : null),
        warn ? h("span", { class: "warnmark", title: t.st_area_mismatch_short }, icon("map-marker-alert-outline")) : null,
        icon("chevron-down", "ico chev")));
  }

  // One line about a device: power and type for heat sources, else the
  // names of its entities.
  partFacts(p, sec) {
    const t = this.t;
    const name = (id) => this.hass.states[id]?.attributes?.friendly_name ?? id;
    const facts = [];
    if (p.key === "radiator") {
      if (sec.nominal_power) facts.push(this.panel.fmt(Number(sec.nominal_power), 0, " W"));
      if (sec.type) facts.push(t.ra_types[sec.type] ?? sec.type);
      facts.push(sec.climate ? t.st_rad_smart : sec.manual_valve === "thermostat_head" ? t.st_rad_head : t.st_rad_valve);
    } else if (p.key === "heat_pump") {
      if (sec.climate) facts.push(name(sec.climate));
      if (sec.scop) facts.push(`SCOP ${sec.scop}`);
    } else if (p.key === "electric_heater") {
      if (sec.heater) facts.push(name(sec.heater));
      if (sec.rated_power) facts.push(this.panel.fmt(Number(sec.rated_power), 0, " W"));
    } else {
      const ids = p.fields.flatMap((n) => (Array.isArray(sec[n]) ? sec[n] : [sec[n]])).filter((v) => typeof v === "string" && v.includes("."));
      facts.push(...ids.slice(0, 3).map(name));
      if (ids.length > 3) facts.push(`+${ids.length - 3}`);
    }
    return facts.join(" · ");
  }

  // What the device does now (read from the room's entities).
  deviceLive(p) {
    const t = this.t;
    const fmt = this.panel.fmt;
    const ents = this.panel.desc?.rooms.find((r) => r.id === this.sel.id)?.entities ?? {};
    const keys = { radiator: ["radiator_power", "thermostat_offset"], heat_pump: ["heat_pump_thermal_power", "heat_pump_cop", "defrosts", "heat_pump_heat_cost"], electric_heater: ["heat_supply"] }[p.key] ?? [];
    const rows = keys.map((k) => {
      const st = ents[k] && this.hass.states[ents[k]];
      if (!st || ["unknown", "unavailable"].includes(st.state)) return null;
      const unit = st.attributes.unit_of_measurement ?? "";
      const v = Number(st.state);
      const val = Number.isFinite(v) ? fmt(v, Math.abs(v) < 10 ? 2 : 0, unit ? ` ${unit}` : "") : st.state;
      return h("button", { class: "item", onclick: () => moreInfo(this.panel, ents[k]) },
        h("span", { class: "txt" }, st.attributes.friendly_name ?? k), h("span", { class: "val" }, val));
    }).filter(Boolean);
    return rows.length ? this.card("chart-line", t.st_src_now, [h("div", { class: "list" }, rows)]) : null;
  }

  // All devices of a kind at a glance; each is edited in its room.
  sourceOverview(p) {
    const t = this.t;
    if (p.key === "radiator") return [this.radiatorsCard(this.draft?.district_heating ?? this.cfg.options?.district_heating ?? {})];
    const out = [h("div", { class: "hint" }, t.st_sys_edit_in_room)];
    const fmt = this.panel.fmt;
    const rooms = this.cfg.rooms.filter((r) => this.hasPart(p, r.data)).sort((a, b) => a.name.localeCompare(b.name));
    if (!rooms.length) {
      out.push(h("p", { class: "empty" }, t.st_src_none));
      return out;
    }
    const num = (st) => (st && !["unknown", "unavailable"].includes(st.state) ? Number(st.state) : null);
    const ent = (r, k) => this.panel.desc?.rooms.find((x) => x.id === r.id)?.entities?.[k];
    const td = (v, cls = "n") => h("td", { class: cls }, v);
    const w = (v) => (v === null || v === undefined ? "–" : fmt(v, 0, " W"));
    const link = (r) => h("a", { class: "link", onclick: () => this.go("rooms", { kind: "room", id: r.id, part: p.key, tab: "settings" }) }, r.name);
    let table;
    if (p.key === "heat_pump") {
      table = h("table", { class: "hl-ov rad-list" },
        h("thead", {}, h("tr", {}, h("th", {}, t.rl_room), h("th", {}, t.sp_kind), h("th", { class: "n" }, "SCOP"),
          h("th", { class: "n" }, t.sp_min_out), h("th", { class: "n" }, t.sp_heat), h("th", { class: "n" }, "COP"))),
        h("tbody", {}, rooms.map((r) => {
          const d = r.data.heat_pump ?? {};
          const cop = num(this.hass.states[ent(r, "heat_pump_cop")]);
          return h("tr", {}, h("td", {}, link(r)), td(d.kind ? this.option("heat_pump_kind", d.kind) : "–", ""),
            td(d.scop ? fmt(Number(d.scop), 1) : "–"),
            td(d.min_outdoor_temperature !== undefined && d.min_outdoor_temperature !== null ? fmt(Number(d.min_outdoor_temperature), 0, " °C") : "–"),
            td(w(num(this.hass.states[ent(r, "heat_pump_thermal_power")]))), td(cop === null ? "–" : fmt(cop, 1)));
        })));
    } else if (p.key === "ventilation") {
      const name = (id) => this.hass.states[id]?.attributes?.friendly_name ?? id;
      const state = (id) => {
        const st = this.hass.states[id];
        return st ? this.hass.formatEntityState?.(st) ?? st.state : "–";
      };
      const purpose = (r) => (r.data.air?.ventilation_purpose ?? ["humidity"]).map((x) => this.option("ventilation_purpose", x)).join(", ");
      table = h("table", { class: "hl-ov rad-list" },
        h("thead", {}, h("tr", {}, h("th", {}, t.rl_room), h("th", {}, t.st_fans_col), h("th", {}, t.st_vent_purpose), h("th", {}, t.st_now))),
        h("tbody", {}, rooms.flatMap((r) => [
          ...(r.data.air?.ventilation ?? []).map((id) => [id, ""]),
          ...(r.data.air?.ventilation_supply ?? []).map((id) => [id, `${t.st_vent_supply}: `]),
        ].map(([id, pre], i) =>
          h("tr", {}, h("td", {}, i ? "" : link(r)), td(pre + name(id), ""), td(i ? "" : purpose(r), ""), td(state(id), ""))))));
    } else if (p.key === "fuel_heater") {
      table = h("table", { class: "hl-ov rad-list" },
        h("thead", {}, h("tr", {}, h("th", {}, t.rl_room), h("th", { class: "n" }, t.hs_rated), h("th", { class: "n" }, t.st_now))),
        h("tbody", {}, rooms.map((r) => {
          const d = r.data.fuel_heater ?? {};
          const src = this.hass.states[ent(r, "heat_supply")]?.attributes?.sources?.fuel_heater;
          return h("tr", {}, h("td", {}, link(r)), td(d.rated_power ? w(Number(d.rated_power)) : "–"), td(w(src?.power ?? null)));
        })));
    } else {
      table = h("table", { class: "hl-ov rad-list" },
        h("thead", {}, h("tr", {}, h("th", {}, t.rl_room), h("th", { class: "n" }, t.hs_rated), h("th", { class: "n" }, t.hs_below))),
        h("tbody", {}, rooms.map((r) => {
          const d = r.data.electric_heater ?? {};
          return h("tr", {}, h("td", {}, link(r)), td(d.rated_power ? w(Number(d.rated_power)) : "–"),
            td(d.start_below !== undefined && d.start_below !== null ? fmt(Number(d.start_below), 1, " K") : "–"));
        })));
    }
    out.push(this.card(p.icon, t[`st_sys_${this.sel.id}`], [h("div", { class: "hl-scroll" }, table)]));
    return out;
  }

  hasPart(p, data) {
    if (!data) return false;
    return p.present ? p.present(data[p.sec] ?? {}) : p.fields.some((n) => !empty(data[p.sec]?.[n]));
  }

  // ── Areas: where Home Assistant puts a device vs. the room it serves ────
  entityArea(id) {
    const e = this.hass.entities?.[id];
    return e?.area_id ?? this.hass.devices?.[e?.device_id]?.area_id ?? null;
  }

  // Entities of a part that sit in another HA area than the room.
  misplaced(p, data) {
    const room = data?.area;
    if (!room) return [];
    const sec = data[p.sec] ?? {};
    const ids = [...p.fields, ...(p.extras ?? [])].filter((n) => !AREA_SKIP.has(n))
      .flatMap((n) => (Array.isArray(sec[n]) ? sec[n] : [sec[n]]))
      .filter((v) => typeof v === "string" && /^[a-z_]+\.[^\s]+$/.test(v));
    return ids.map((id) => ({ id, area: this.entityArea(id) })).filter((x) => x.area && x.area !== room);
  }

  roomMisplaced(r) {
    return PARTS.some((p) => this.misplaced(p, r.data).length);
  }

  areaName(id) {
    return this.areas.find((a) => a.area_id === id)?.name ?? id;
  }

  areaWarning(p, data, movable) {
    const t = this.t;
    const bad = this.misplaced(p, data);
    if (!bad.length) return null;
    const areas = [...new Set(bad.map((b) => b.area))];
    const home = movable && areas.length === 1
      ? this.cfg.rooms.find((r) => r.data.area === areas[0] && r.id !== this.sel.id && (p.key === "ventilation" || !this.hasPart(p, r.data))) : null;
    const name = (id) => this.hass.states[id]?.attributes.friendly_name ?? id;
    return h("div", { class: "st-note warn" }, icon("map-marker-alert-outline"),
      h("span", { class: "grow" }, t.st_area_mismatch(bad.map((b) => `${name(b.id)} → ${this.areaName(b.area)}`).join(", "), this.areaName(data.area))),
      home ? h("button", { class: "chip act", disabled: !!this.busy, onclick: () => this.moveTo(p, home.id) }, icon("swap-horizontal"), t.st_move_to(home.name)) : null,
      h("button", { class: "chip act", disabled: !!this.busy, onclick: () => this.fixAreas(bad, data.area) }, icon("map-marker-check-outline"), t.st_area_fix(this.areaName(data.area))));
  }

  // Put the entities into the room's area (entity registry; no reload).
  async fixAreas(bad, area) {
    try {
      for (const b of bad) await this.hass.callWS({ type: "config/entity_registry/update", entity_id: b.id, area_id: area });
      this.panel.toast(this.t.st_area_fixed);
    } catch (err) {
      this.error = this.errorText(err);
    }
    setTimeout(() => this.rerender(), 600);
  }

  // ── Moving a device to another room ─────────────────────────────────────
  openMove(p) {
    const t = this.t;
    if (!this.leave()) return;
    const taken = (r) => p.key !== "ventilation" && this.hasPart(p, r.data);
    const rooms = this.cfg.rooms.filter((r) => r.id !== this.sel.id)
      .sort((a, b) => taken(a) - taken(b) || a.name.localeCompare(b.name));
    const list = rooms.map((r) => {
      const busy = taken(r);
      return h("button", { class: "item", disabled: busy, onclick: () => { this.panel.select(null); this.moveTo(p, r.id); } },
        icon(busy ? "block-helper" : "floor-plan"),
        h("span", { class: "txt" }, r.name, h("span", { class: "sub" }, busy ? t.st_move_taken : r.data.area ? this.areaName(r.data.area) : t.st_no_area)),
        busy ? null : icon("chevron-right"));
    });
    this.panel.openOverlay({
      static: true,
      header: () => [h("div", { class: "stitle" }, h("b", {}, t.st_move_title(t[`st_part_${p.key}`])), h("span", { class: "muted small" }, t.st_move_hint)),
        h("button", { class: "icon-btn", title: t.close, onclick: () => this.panel.select(null) }, icon("close"))],
      body: () => [h("div", { class: "list" }, list)],
    });
  }

  async moveTo(p, to) {
    if (!this.leave()) return;
    await this.change({ type: "climate_mesh/config/move_device", from: this.sel.id, to, device: p.key }, { kind: "room", id: to });
  }

  radiatorBody(sec, by) {
    const t = this.t;
    const kind = sec.climate ? "smart" : (sec.manual_valve ?? "valve");
    const set = (k) => {
      if (k === "smart") { this.shown.add("radiator.smart"); sec.manual_valve = "valve"; }
      else { this.shown.delete("radiator.smart"); delete sec.climate; delete sec.valve; delete sec.offset_entity; delete sec.position_entity; delete sec.manual_mode_entity; delete sec.position_kp; delete sec.position_ti; delete sec.pump_off; delete sec.wireless_thermostat; sec.manual_valve = k; }
      this.touch();
    };
    const shownKind = this.shown.has("radiator.smart") ? "smart" : kind;
    const rows = [h("div", { class: "st-field" }, h("label", {}, t.st_rad_kind),
      h("div", { class: "segment small" }, [["smart", t.st_rad_smart], ["valve", t.st_rad_valve], ["thermostat_head", t.st_rad_head]].map(([k, l]) =>
        h("button", { class: shownKind === k ? "active" : "", onclick: () => set(k) }, l))))];
    // The valve controller's gains only matter once the valve takes a position.
    const pos = sec.position_entity ? ["position_entity", "manual_mode_entity", "position_kp", "position_ti", "pump_off"] : ["position_entity"];
    const names = shownKind === "smart" ? ["climate", "valve", "offset_entity", ...pos, "wireless_thermostat", "nominal_power", "exponent"] : ["nominal_power", "exponent"];
    rows.push(...[...names, "type", "height", "length"].filter((n) => by[n]).map((n) => this.field("room", "radiator", by[n], sec)));
    rows.push(h("button", { class: "st-addent", onclick: () => openRadiatorAssistant(this.panel, sec, (r) => {
      sec.nominal_power = r.power;
      sec.exponent = r.exponent;
      // Type and size only when the assistant worked them out from the shape.
      for (const k of ["type", "height", "length"]) {
        if (r[k] !== undefined && r[k] !== null && r[k] !== "") sec[k] = r[k];
      }
      this.touch();
    }) }, icon("calculator-variant-outline"), t.ra_title));
    if (shownKind !== "smart") rows.push(h("div", { class: "hint" }, t.st_rad_manual_hint));
    return rows;
  }

  // ── Connection page ─────────────────────────────────────────────────────
  connPage() {
    const t = this.t;
    const d = this.draft.data;
    const isNew = !this.sel.id;
    const rooms = this.cfg.rooms.slice().sort((a, b) => a.name.localeCompare(b.name));
    const pick = (key, withOutside) => h("select", { class: "text grow", onchange: (e) => { d[key] = e.target.value; this.touch(); } },
      h("option", { value: "", disabled: true, selected: !d[key] }, t.st_choose),
      rooms.map((r) => h("option", { value: r.id, selected: d[key] === r.id }, r.name)),
      withOutside ? h("option", { value: "outside", selected: d[key] === "outside" }, t.outside) : null);
    const title = d.room_a && d.room_b ? `${this.roomName(d.room_a)} ↔ ${this.roomName(d.room_b)}` : t.st_new_conn;
    const out = this.head(title, this.option("connection_kind", d.kind), isNew ? [] : [this.deleteButton(t.st_delete_conn, () => this.removeConn())]);
    const schema = this.cfg.schema.connection;
    const by = Object.fromEntries(schema.map((f) => [f.name, f]));
    const pct = d.transfer ?? KIND_DEFAULT[d.kind];
    out.push(this.card(KIND_ICON[d.kind] ?? "door", t.st_connection, [
      this.row(this.label("conn", "", "room_a"), pick("room_a", false)),
      this.row(this.label("conn", "", "room_b"), pick("room_b", true), this.help("conn", "", "room_b")),
      h("div", { class: "st-field" }, h("label", {}, this.label("conn", "", "kind")),
        h("div", { class: "segment small" }, ["door", "passage", "stairs"].map((k) =>
          h("button", { class: d.kind === k ? "active" : "", onclick: () => { d.kind = k; this.touch(); } }, icon(KIND_ICON[k]), this.option("connection_kind", k))))),
      this.field("conn", "", by.contact, d),
      this.field("conn", "", by.transfer, d, null, h("div", { class: "st-bar" }, h("span", { style: { width: `${pct}%` } }), h("b", {}, `${pct} %${d.transfer ? "" : ` · ${t.st_default}`}`))),
    ]));
    return out;
  }

  deleteButton(label, action, ico = "delete-outline") {
    const t = this.t;
    const armed = this.armed === label;
    return h("button", { class: `chip act danger`, disabled: !!this.busy, onclick: () => {
      if (!armed) { this.armed = label; this.rerender(); return; }
      this.armed = null;
      action();
    } }, icon(ico), armed ? t.st_confirm_delete : label);
  }

  // ── Generic pieces ──────────────────────────────────────────────────────
  card(ic, title, body, onRemove = null, extra = null, part = null) {
    return h("section", { class: "st-card", dataset: part ? { part } : {} },
      h("div", { class: "st-ch" }, icon(ic), h("b", { class: "grow" }, title), extra,
        onRemove ? h("button", { class: "icon-btn", title: this.t.st_remove, onclick: onRemove }, icon("close")) : null),
      h("div", { class: "st-cb" }, body));
  }

  row(label, control, help = "") {
    return h("div", { class: "st-field" }, h("label", {}, label), h("div", { class: "ctl" }, control), help ? h("div", { class: "help" }, help) : null);
  }

  // One schema field: entity picker, number, time, choice, text or object.
  field(scope, sec, f, data, labelOverride = null, below = null) {
    if (!f) return null;
    const sel = f.selector ?? {};
    const name = f.name;
    const label = (labelOverride ?? this.label(scope, sec, name)) + (f.required ? " *" : "");
    const help = this.help(scope, sec, name);
    const set = (v, redraw = true) => {
      if (empty(v)) delete data[name];
      else data[name] = v;
      if (redraw) this.touch();
      else this.dirty = true;
    };
    let ctl;
    if (name === "heating_circuit") {
      // Only with several circuits; the first one is the default.
      const cs = this.circuitList();
      if (cs.length < 2) return null;
      const cur = cs.some((c) => c.id === data[name]) ? data[name] : "main";
      ctl = h("select", { class: "text grow", onchange: (e) => set(e.target.value === "main" ? null : e.target.value) },
        cs.map((c) => h("option", { value: c.id, selected: c.id === cur }, c.name)));
    } else if (name === "notify_service") ctl = this.notifyControl(data[name], set);
    else if (sel.entity) ctl = this.entityControl(sel.entity, data[name], set);
    else if (sel.number) {
      const n = sel.number;
      ctl = h("div", { class: "num" },
        h("input", { class: "text", type: "number", inputmode: "decimal", step: n.step === "any" ? "any" : n.step, min: n.min, max: n.max,
          value: data[name] ?? "", placeholder: f.default ?? "",
          onchange: (e) => set(e.target.value === "" ? null : Number(e.target.value)) }),
        n.unit_of_measurement ? h("span", { class: "muted" }, n.unit_of_measurement) : null);
    } else if (sel.boolean !== undefined) {
      const cur = !!(data[name] ?? f.default);
      ctl = h("div", { class: "segment small" },
        h("button", { class: cur ? "" : "active", onclick: () => set(null) }, this.t.off),
        h("button", { class: cur ? "active" : "", onclick: () => set(true) }, this.t.on_state));
    } else if (sel.time !== undefined) {
      ctl = h("input", { class: "text time", type: "time", value: String(data[name] ?? f.default ?? "").slice(0, 5),
        onchange: (e) => set(e.target.value ? `${e.target.value}:00` : null) });
    } else if (sel.select) {
      const s = sel.select;
      const opts = s.options.map((o) => (typeof o === "string" ? { value: o, label: this.option(s.translation_key, o) } : o));
      const cur = data[name] ?? f.default;
      if (s.multiple) {
        const list = Array.isArray(cur) ? cur : [];
        ctl = h("div", { class: "chips" }, opts.map((o) => h("button", { class: `chip ${list.includes(o.value) ? "active" : ""}`,
          onclick: () => set(list.includes(o.value) ? list.filter((v) => v !== o.value) : [...list, o.value]) }, o.label)));
      } else if (opts.length <= 3) {
        ctl = h("div", { class: "segment small" }, opts.map((o) => h("button", { class: cur === o.value ? "active" : "", onclick: () => set(o.value) }, o.label)));
      } else {
        ctl = h("select", { class: "text grow", onchange: (e) => set(e.target.value) }, opts.map((o) => h("option", { value: o.value, selected: o.value === cur }, o.label)));
      }
    } else if (sel.object !== undefined) {
      const text = empty(data[name]) ? "" : JSON.stringify(data[name], null, 2);
      ctl = h("textarea", { class: "text", rows: 3, placeholder: '{"priority": "high"}', value: text,
        onchange: (e) => {
          const v = e.target.value.trim();
          if (!v) return set(null);
          try { set(JSON.parse(v)); } catch { this.error = this.t.st_bad_json; this.rerender(); }
        } });
    } else {
      ctl = h("input", { class: "text grow", value: data[name] ?? "", placeholder: f.default ?? "",
        onchange: (e) => set(e.target.value.trim() || null) });
    }
    return h("div", { class: "st-field" }, h("label", {}, label), h("div", { class: "ctl" }, ctl, below), help ? h("div", { class: "help" }, help) : null);
  }

  // The notify services Home Assistant offers (the phone's companion app,
  // groups ...) to pick from; anything else can still be typed.
  notifyControl(value, set) {
    const t = this.t;
    const names = Object.keys(this.hass.services?.notify ?? {})
      .filter((n) => n !== "send_message" && n !== "persistent_notification")
      .map((n) => `notify.${n}`)
      .sort();
    if (value && !names.includes(value)) names.unshift(value);
    const label = (svc) => {
      const n = svc.replace(/^notify\./, "");
      const phone = n.match(/^mobile_app_(.+)$/);
      const pretty = (s) => s.replace(/_/g, " ");
      return phone ? `${t.st_notify_app} ${pretty(phone[1])}` : pretty(n);
    };
    this._notifyCustom ??= false;
    if (this._notifyCustom) {
      return h("div", { class: "row grow" },
        h("input", { class: "text grow", value: value ?? "", placeholder: "notify.mobile_app_…",
          onchange: (e) => set(e.target.value.trim() || null) }),
        h("button", { class: "chip", onclick: () => { this._notifyCustom = false; this.rerender(); } }, t.st_notify_list));
    }
    return h("div", { class: "row grow" },
      h("select", { class: "text grow", onchange: (e) => {
        if (e.target.value === "__custom") { this._notifyCustom = true; this.rerender(); return; }
        set(e.target.value || null);
      } },
        h("option", { value: "", selected: !value }, t.st_notify_none),
        names.map((n) => h("option", { value: n, selected: n === value }, `${label(n)}  (${n})`)),
        h("option", { value: "__custom" }, t.st_notify_custom)));
  }

  entityControl(conf, value, set) {
    const t = this.t;
    if (conf.multiple) {
      const list = Array.isArray(value) ? value : [];
      return h("div", { class: "multi" },
        list.map((id, i) => this.pickerButton(id, conf, (v) => set(v ? list.map((x, j) => (j === i ? v : x)) : list.filter((_, j) => j !== i)), true)),
        h("button", { class: "st-addent", onclick: () => this.openPicker(conf, null, (v) => v && set([...list, v])) }, icon("plus"), t.st_add_entity));
    }
    return this.pickerButton(value, conf, set, true);
  }

  pickerButton(id, conf, set, removable) {
    const t = this.t;
    const st = id && this.hass.states[id];
    if (!id) return h("button", { class: "picker empty", onclick: () => this.openPicker(conf, null, set) }, icon("magnify"), h("span", { class: "grow" }, t.st_pick_entity));
    return h("div", { class: "picker" },
      h("button", { class: "pmain", onclick: () => this.openPicker(conf, id, set) },
        icon(DOMAIN_ICON[id.split(".")[0]] ?? "shape-outline"),
        h("span", { class: "pname" }, st?.attributes.friendly_name ?? id),
        h("span", { class: "pval" }, this.value(st)),
        h("span", { class: "eid" }, id)),
      removable ? h("button", { class: "rm", title: t.st_remove, onclick: () => set(null) }, icon("close")) : null);
  }

  value(st) {
    if (!st) return this.t.st_missing;
    const unit = st.attributes.unit_of_measurement;
    const v = st.state;
    if (["unavailable", "unknown"].includes(v)) return v;
    if (unit) return `${v} ${unit}`;
    return this.hass.formatEntityState?.(st) ?? v;
  }

  // Entities that fit the selector; the room's own area first.
  candidates(conf, query) {
    const hass = this.hass;
    const domains = conf.domain ?? null;
    const classes = conf.device_class ?? null;
    const areaId = this.roomCat && this.sel?.kind === "room" ? this.draft?.data?.area : null;
    const q = (query || "").toLowerCase().trim();
    const reg = hass.entities || {};
    const devs = hass.devices || {};
    const list = [];
    for (const [id, st] of Object.entries(hass.states)) {
      const domain = id.split(".")[0];
      if (domains && !domains.includes(domain)) continue;
      if (classes && !classes.includes(st.attributes.device_class)) continue;
      const entry = reg[id];
      if (entry?.platform === "climate_mesh") continue;
      const name = st.attributes.friendly_name ?? id;
      if (q && !`${name} ${id}`.toLowerCase().includes(q)) continue;
      const area = entry?.area_id ?? devs[entry?.device_id]?.area_id ?? null;
      list.push({ id, name, st, here: !!areaId && area === areaId });
    }
    list.sort((a, b) => (b.here - a.here) || a.name.localeCompare(b.name));
    return list.slice(0, 200);
  }

  openPicker(conf, current, set) {
    const t = this.t;
    let query = "";
    const listEl = h("div", { class: "list" });
    const fillList = () => {
      const items = this.candidates(conf, query);
      const out = [];
      let lastHere = null;
      for (const c of items) {
        if (c.here !== lastHere && items.some((i) => i.here)) {
          out.push(h("div", { class: "st-group" }, c.here ? t.st_in_room : t.st_other));
          lastHere = c.here;
        }
        out.push(h("button", { class: `item ${c.id === current ? "selected" : ""}`, onclick: () => { this.panel.select(null); set(c.id); } },
          icon(DOMAIN_ICON[c.id.split(".")[0]] ?? "shape-outline"),
          h("span", { class: "txt" }, c.name, h("span", { class: "sub" }, c.id)),
          h("span", { class: "val" }, this.value(c.st))));
      }
      listEl.replaceChildren(...(out.length ? out : [h("div", { class: "hint", style: { padding: "12px" } }, t.st_no_match)]));
    };
    const input = h("input", { class: "text grow", type: "search", placeholder: t.st_search, oninput: (e) => { query = e.target.value; fillList(); } });
    fillList();
    const filter = [...(conf.domain ?? []), ...(conf.device_class ?? [])].join(" · ");
    this.panel.openOverlay({
      static: true,
      header: () => [h("div", { class: "stitle" }, h("b", {}, t.st_pick_entity), filter ? h("span", { class: "muted small" }, filter) : null),
        h("button", { class: "icon-btn", title: t.close, onclick: () => this.panel.select(null) }, icon("close"))],
      body: () => [input, listEl],
      focus: () => { if (!this.panel.hasAttribute("narrow")) setTimeout(() => input.focus(), 50); },
    });
  }

  // ── Saving ──────────────────────────────────────────────────────────────
  async save() {
    const t = this.t;
    const hass = this.hass;
    this.error = null;
    if (this.cat === "air") return this.air.save();
    try {
      if (this.radDraft) {
        this.busy = t.st_saving;
        this.rerender();
        await hass.callWS({ type: "climate_mesh/config/radiators", rooms: this.radiatorChanges() });
      } else if (!this.roomCat) {
        this.busy = t.st_saving;
        this.rerender();
        // Devices edited on a system page: each changed room on its own.
        for (const [id, d] of this.sysRooms) {
          if (JSON.stringify(d.data) === d.orig) continue;
          if (!d.data.sensors?.temperature) throw { code: "temperature_required" };
          await hass.callWS({ type: "climate_mesh/config/room", subentry_id: id, name: d.name, data: d.data });
        }
        if (JSON.stringify(trimmed(this.draft)) !== JSON.stringify(trimmed(this.cfg.options))) {
          await hass.callWS({ type: "climate_mesh/config/hub", options: this.draft });
        }
      } else if (this.sel.kind === "room") {
        const d = this.draft;
        if (!d.name.trim()) throw { code: "name_required" };
        if (!d.data.sensors?.temperature) throw { code: "temperature_required" };
        this.busy = t.st_saving;
        this.rerender();
        if (d.newArea) {
          const area = await hass.callWS({ type: "config/area_registry/create", name: d.name.trim(), ...(d.newArea.floor ? { floor_id: d.newArea.floor } : {}) });
          d.data.area = area.area_id;
          d.newArea = null;
        } else if (d.floorChange) {
          await hass.callWS({ type: "config/area_registry/update", area_id: d.floorChange.area, floor_id: d.floorChange.floor });
        }
        const res = await hass.callWS({ type: "climate_mesh/config/room", name: d.name.trim(), data: d.data, ...(this.sel.id ? { subentry_id: this.sel.id } : {}) });
        this.sel = { kind: "room", id: res.subentry_id };
      } else {
        const d = this.draft.data;
        if (!d.room_a || !d.room_b) throw { code: "rooms_required" };
        this.busy = t.st_saving;
        this.rerender();
        const res = await hass.callWS({ type: "climate_mesh/config/connection", data: d, ...(this.sel.id ? { subentry_id: this.sel.id } : {}) });
        this.sel = { kind: "conn", id: res.subentry_id };
      }
    } catch (err) {
      this.busy = null;
      this.error = this.errorText(err);
      this.rerender();
      return;
    }
    await this.afterChange();
  }

  async removeRoom() {
    await this.change({ type: "climate_mesh/config/room/remove", subentry_id: this.sel.id }, null);
  }

  async removeConn() {
    const room = this.conn(this.sel.id)?.data.room_a;
    await this.change({ type: "climate_mesh/config/connection/remove", subentry_id: this.sel.id }, room ? { kind: "room", id: room } : null);
  }

  async change(msg, next) {
    this.busy = this.t.st_saving;
    this.rerender();
    try {
      await this.hass.callWS(msg);
    } catch (err) {
      this.busy = null;
      this.error = this.errorText(err);
      this.rerender();
      return;
    }
    this.sel = next;
    if (!next) this.level = 2;
    await this.afterChange();
  }

  // ClimateMesh reloads after every change; wait until it answers again.
  async afterChange() {
    this.busy = this.t.st_reloading;
    this.dirty = false;
    this.rerender();
    const until = Date.now() + 45000;
    await new Promise((r) => setTimeout(r, 1500));
    while (Date.now() < until) {
      try {
        const cfg = await this.hass.callWS({ type: "climate_mesh/config/get" });
        if (cfg.loaded) break;
      } catch {
        // still reloading
      }
      await new Promise((r) => setTimeout(r, 1000));
    }
    this.busy = null;
    this.draft = null;
    await this.load().catch(() => {});
    this.startDraft();
    this.panel.toast(this.t.st_saved);
    this.panel.load();
    this.rerender();
  }

  errorText(err) {
    const t = this.t;
    const code = err?.code;
    if (code === "invalid") return `${t.st_err_invalid}: ${err.message}`;
    // The radiator table names the room the error is in.
    const where = this.radDraft && err?.message && err.message !== code ? `${err.message}: ` : "";
    if (t[`st_err_${code}`]) return where + t[`st_err_${code}`];
    if (this.radDraft) {
      const known = this.res[`component.climate_mesh.config_subentries.room.error.${code}`];
      if (known) return where + known;
    }
    const scope = !this.roomCat ? "options" : this.sel?.kind === "conn" ? "config_subentries.connection" : "config_subentries.room";
    const known = this.res[`component.climate_mesh.${scope}.error.${code}`];
    if (known) return known;
    return `${t.st_err_generic}: ${err?.message ?? code ?? err}`;
  }

  async addFloor() {
    const t = this.t;
    const name = window.prompt(t.st_floor_name);
    if (!name?.trim()) return;
    const level = this.floors.length ? Math.max(...this.floors.map((f) => f.level ?? 0)) + 1 : 0;
    try {
      await this.hass.callWS({ type: "config/floor_registry/create", name: name.trim(), level });
      await this.load();
    } catch (err) {
      this.error = this.errorText(err);
    }
    this.rerender();
  }
}
