// Data tab: what ClimateMesh calculated, learned and measured, apart from
// the settings. Same layout as the settings (categories on the left, a
// room list where needed, the page on the right; drill-down on phones), so
// it builds on SettingsView and reuses the cards of the heat-load editor.
import { SettingsView } from "./settings.js";
import { h, icon } from "./util.js";

const DATA_CATS = [
  { key: "overview", icon: "table" },
  { key: "forecast", icon: "weather-snowy-heavy" },
  { key: "hydraulics", icon: "pipe-valve", hydraulics: true },
  { key: "learning", icon: "school-outline" },
];
const KEYS = new Set(DATA_CATS.map((c) => c.key));
const REFRESH_MS = 60000; // live figures of the overview and the forecast

export class DataView extends SettingsView {
  constructor(panel) {
    super(panel);
    this.cat = "overview";
    this.dataMode = true;
  }

  get cats() {
    const hydraulics = !!this.panel.desc?.hub?.required_flow_temperature;
    return DATA_CATS.filter((c) => !c.hydraulics || hydraulics);
  }

  get title() {
    return this.t.data_tab;
  }

  catLabel(key) {
    return this.t[`dt_cat_${key}`];
  }

  catSub(key) {
    return this.t[`dt_cat_${key}_sub`];
  }

  get roomCat() {
    return this.cat === "learning";
  }

  get planPage() {
    return false;
  }

  // Redrawn by state changes only where something live is shown, and the
  // measurement form is never interrupted while typing.
  get live() {
    if (this.root?.contains(this.root.getRootNode().activeElement)) return false;
    if (this.cat === "learning") return this.hl.liveChanged();
    if (this.cat === "hydraulics") {
      const ent = this.panel.desc?.hub?.required_flow_temperature;
      const st = this.hass.states[ent];
      const key = st ? st.last_updated : null;
      const changed = this._hyKey !== undefined && key !== this._hyKey;
      this._hyKey = key;
      return changed;
    }
    return false;
  }

  startDraft() {
    this.dirty = false;
    this.error = null;
    this.armed = null;
    this.draft = null;
    this.hl.startDraft();
  }

  // Links to settings pages (a room's heat load, the radiators) leave the tab.
  go(cat, sel = null, level = null) {
    if (!KEYS.has(cat)) {
      if (this.leave()) this.panel.openSettings(cat, sel);
      return;
    }
    super.go(cat, sel, level);
  }

  // Only the learning pages edit something: the air change a measurement
  // found, saved into the room's heat load (automatically, heat-load.js).
  async save() {
    await this.hl.save();
  }

  fill() {
    this.root.classList.toggle("flat", !this.roomCat);
    this.root.classList.toggle("hl", !this.compact);
    this.root.append(this.categories());
    if (this.roomCat) this.root.append(this.roomTree());
    this.root.append(this.detail());
  }

  // Rooms by floor with the state of their learned model.
  roomTree() {
    const t = this.t;
    const areaFloor = new Map(this.areas.map((a) => [a.area_id, a.floor_id]));
    const groups = [...this.floors.map((f) => ({ id: f.floor_id, name: f.name })), { id: null, name: t.no_floor }];
    const out = [this.back(1)];
    for (const g of groups) {
      const rooms = this.cfg.rooms.filter((r) => (areaFloor.get(r.data.area) ?? null) === g.id).sort((a, b) => a.name.localeCompare(b.name));
      if (!rooms.length) continue;
      out.push(h("h4", {}, g.name));
      for (const r of rooms) {
        const l = this.hl.data ? this.hl.learned(r.id) : null;
        const running = this.hl.data && ["heat_up", "settle", "measure", "cool_down"].includes(this.hl.run(r.id)?.phase);
        out.push(h("button", { class: `st-node ${this.sel?.id === r.id ? "active" : ""}`, onclick: () => this.go("learning", { kind: "room", id: r.id }) },
          h("span", { class: "grow name" }, r.name),
          running ? icon("chart-bell-curve-cumulative") : null,
          h("span", { class: `pct ${l?.status === "learned" ? "" : "muted"}` }, l ? t.lr_status[l.status] : "")));
      }
    }
    return h("div", { class: "st-col st-tree" }, out);
  }

  detail() {
    const t = this.t;
    const body = h("div", { class: "st-inner" });
    body.append(this.back(this.roomCat ? 2 : 1));
    const hl = this.hl;
    let page;
    if (!hl.data) {
      if (!hl._loading) hl._loading = hl.load().finally(() => (hl._loading = null));
      page = [h("p", { class: "empty" }, this.error ?? t.loading)];
    } else {
      this.keepFresh();
      if (this.cat === "learning") page = this.roomPage();
      else if (this.cat === "hydraulics") page = [...hl.head(t.dt_cat_hydraulics, t.dt_cat_hydraulics_sub), this.hydraulicsCard()];
      else if (this.cat === "forecast") page = [...hl.head(t.dt_cat_forecast, t.dt_cat_forecast_sub), hl.forecastCard()];
      else page = [...hl.head(t.dt_cat_overview, t.dt_cat_overview_sub), this.panel.balanceCard(), hl.overview()];
    }
    body.append(...page.filter(Boolean));
    return h("div", { class: "st-col st-detail" }, body);
  }

  // Learned model, split efficiency, defrosts and the heat-loss measurement.
  roomPage() {
    const t = this.t;
    const hl = this.hl;
    const id = this.sel?.kind === "room" ? this.sel.id : null;
    if (!id) return [h("p", { class: "empty" }, t.dt_pick_room)];
    const cards = [hl.learnCard(id), hl.copCard(id), hl.defrostCard(id), hl.measureCard(id, hl.draft ?? {}), hl.tuneCard(id), hl.bivalenceCard(id)];
    return [...hl.head(this.roomName(id), t.dt_cat_learning_sub), hl.saveState ? hl.saveNote() : null, ...cards];
  }

  // Overview and forecast follow the house once a minute.
  keepFresh() {
    clearInterval(this._timer);
    if (this.cat === "learning") return;
    this._timer = setInterval(() => {
      if (!this.root?.isConnected) clearInterval(this._timer);
      else if (!document.hidden && !this.dirty) this.hl.refreshData();
    }, REFRESH_MS);
  }
}
