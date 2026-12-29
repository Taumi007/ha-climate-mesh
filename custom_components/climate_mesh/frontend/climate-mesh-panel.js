// ClimateMesh panel: rooms by floor, the room network, and a sheet per room.
import { texts } from "./i18n.js";
import { adviceCount, adviceItems, renderAdvice } from "./advice.js";
import { DataView } from "./data.js";
import { formatter, powerText, roomInfo } from "./model.js";
import { FloorPlanView } from "./floorplan.js";
import { renderNet, renderTree } from "./net.js";
import { PresetsView } from "./presets.js";
import { SchedulesView } from "./schedules.js";
import { SettingsView } from "./settings.js";
import { RoomSheet } from "./sheet.js";
import { STYLE } from "./style.js";
import { debounce, fireEvent, h, icon, keepScroll, moreInfo, num } from "./util.js";

const WEATHER_ICONS = {
  "clear-night": "weather-night", cloudy: "weather-cloudy", fog: "weather-fog", hail: "weather-hail",
  lightning: "weather-lightning", "lightning-rainy": "weather-lightning-rainy", partlycloudy: "weather-partly-cloudy",
  pouring: "weather-pouring", rainy: "weather-rainy", snowy: "weather-snowy", "snowy-rainy": "weather-snowy-rainy",
  sunny: "weather-sunny", windy: "weather-windy", "windy-variant": "weather-windy-variant", exceptional: "alert-circle-outline",
};

class ClimateMeshPanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this.view = "rooms";
    this.selected = null;
    this.desc = null;
    this.sheet = new RoomSheet(this);
    this.presets = new PresetsView(this);
    this.schedules = new SchedulesView(this);
    this.settings = new SettingsView(this);
    this.dataView = new DataView(this);
    this.floorplan = new FloorPlanView(this);
    this.overlay = null; // an editor shown in the sheet instead of a room
    this.flowOn = localStorage.getItem("climate_mesh_flow") === "1";
    this.netLayout = localStorage.getItem("climate_mesh_net_layout") ?? "tree";
    this.tick = debounce(() => this.update(), 250);
  }

  // Height of the visible area below the panel's top (iOS safe areas, companion app)
  connectedCallback() {
    this._fit = () => {
      const vh = window.visualViewport?.height ?? window.innerHeight;
      const top = Math.max(0, this.getBoundingClientRect().top);
      this.style.height = `${Math.max(240, Math.floor(vh - top))}px`;
      if (this.view === "network") this.tick();
    };
    this._fit();
    requestAnimationFrame(this._fit);
    window.addEventListener("resize", this._fit);
    window.visualViewport?.addEventListener("resize", this._fit);
    this._visible = () => document.visibilityState === "visible" && this._hass && this.load();
    document.addEventListener("visibilitychange", this._visible);
    if (this._hass && this.desc) this.load();
  }

  disconnectedCallback() {
    window.removeEventListener("resize", this._fit);
    window.visualViewport?.removeEventListener("resize", this._fit);
    document.removeEventListener("visibilitychange", this._visible);
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    this.t = texts(hass);
    this.fmt = formatter(hass);
    this.toggleAttribute("sidebar-hidden", hass?.dockedSidebar === "always_hidden");
    if (first) this.load();
    else if (this.changed()) this.tick();
  }

  // Only redraw when a state the panel shows has changed (taps stay reliable).
  changed() {
    if (!this.desc) return false;
    const ids = this._ids ??= [
      ...this.desc.rooms.flatMap((r) => Object.values(r.entities || {})),
      ...(this.desc.connections || []).map((c) => c.contact).filter(Boolean),
      this.desc.hub?.room_network,
      this.desc.outdoor?.temperature,
      this.desc.outdoor?.weather,
    ].filter(Boolean);
    const now = ids.map((id) => this._hass.states[id]);
    const before = this._seen;
    this._seen = now;
    return !before || now.some((s, i) => s !== before[i]);
  }

  get hass() {
    return this._hass;
  }

  set narrow(v) {
    this.toggleAttribute("narrow", !!v);
  }

  set panel(v) {
    this._panel = v;
  }

  set route(v) {
    this._route = v;
  }

  // ── Data ────────────────────────────────────────────────────────────────
  async load() {
    if (!this.shell) this.renderShell();
    try {
      this.desc = await this.hass.callWS({ type: "climate_mesh/get" });
    } catch (err) {
      if (this.view === "settings") return;
      this.main.replaceChildren(h("p", { class: "empty" }, `${this.t.load_failed}: ${err?.message ?? err}`));
      return;
    }
    this._ids = null;
    this._seen = null;
    if (this.selected && !this.room(this.selected)) this.selected = null;
    this.update();
  }

  room(id) {
    return this.desc?.rooms.find((r) => r.id === id);
  }

  floorName(id) {
    return this.desc?.floors.find((f) => f.id === id)?.name ?? null;
  }

  // Show an editor ({header, body, focus?}) in the sheet.
  openOverlay(editor) {
    this.selected = null;
    this.overlay = editor;
    this.sheetEl.classList.add("open");
    this.scrim.classList.add("open");
    this.renderSheet();
    this.sheetBody.scrollTop = 0;
    editor.focus?.();
  }

  select(id) {
    this.selected = id;
    this.overlay = null;
    if (!id) {
      this.sheetEl.classList.remove("open");
      this.scrim.classList.remove("open");
    }
    this.update();
    if (id) {
      this.sheetEl.classList.add("open");
      this.scrim.classList.add("open");
      this.sheetBody.scrollTop = 0;
    }
  }

  toast(message) {
    fireEvent(this, "hass-notification", { message });
  }

  // ── Rendering ───────────────────────────────────────────────────────────
  renderShell() {
    const t = this.t;
    this.shadowRoot.replaceChildren();
    this.shadowRoot.append(h("style", {}, STYLE));
    this.tabs = {};
    // Phones show the tabs' icons only (four labels do not fit).
    const tab = (key, label, ico) =>
      (this.tabs[key] = h("button", { class: `tab ${this.view === key ? "active" : ""}`, title: label, onclick: () => this.setView(key) },
        icon(ico, "ico tico"), h("span", { class: "tl" }, label)));
    // Tabs on the left, the gear (settings of the building) on the right.
    this.gear = h("button", { class: `icon-btn gear ${this.view === "settings" ? "active" : ""}`, title: t.settings, onclick: () => this.setView("settings") }, icon("cog-outline"));
    // Recommendations next to it, with how many need doing.
    this.tabs.advice = h("button", { class: `icon-btn adv-btn ${this.view === "advice" ? "active" : ""}`, title: t.adv_tab, onclick: () => this.setView("advice") },
      icon("lightbulb-on-outline"), h("span", { class: "tbadge", hidden: true }));
    const header = h("header", {},
      h("button", { class: "icon-btn menu-btn", title: "Menu", onclick: () => fireEvent(this, "hass-toggle-menu") }, icon("menu")),
      h("div", { class: "brand" }, icon("home-thermometer-outline"), h("span", { class: "name" }, "ClimateMesh")),
      h("nav", { class: "tabs" }, tab("rooms", t.rooms, "view-grid-outline"), tab("plans", t.plans_tab, "calendar-clock"), tab("network", t.network, "transit-connection-variant"), tab("floorplan", t.fp_tab, "floor-plan"), tab("data", t.data_tab, "chart-box-outline")),
      h("span", { class: "grow" }),
      (this.outdoorEl = h("button", { class: "outdoor", title: t.outdoor, onclick: () => moreInfo(this, this.desc?.outdoor?.temperature) })),
      this.tabs.advice,
      this.gear);
    this.main = h("main", {}, h("p", { class: "empty" }, t.loading));
    this.scrim = h("div", { class: "scrim", onclick: () => this.select(null) });
    this.sheetHead = h("div", { class: "shead" });
    this.sheetBody = h("div", { class: "sbody" });
    this.sheetEl = h("aside", { class: "sheet" }, h("div", { class: "grip" }), this.sheetHead, this.sheetBody);
    this.addSwipeToClose();
    this.shadowRoot.append(header, this.main, this.scrim, this.sheetEl);
    this.shell = true;
  }

  // Phones: pull the sheet down by its header to close it.
  addSwipeToClose() {
    let startY = null;
    const head = this.sheetHead;
    head.addEventListener("touchstart", (e) => (startY = e.touches[0].clientY), { passive: true });
    head.addEventListener("touchmove", (e) => {
      if (startY === null) return;
      const dy = Math.max(0, e.touches[0].clientY - startY);
      this.sheetEl.style.transition = "none";
      this.sheetEl.style.transform = `translateY(${dy}px)`;
    }, { passive: true });
    head.addEventListener("touchend", (e) => {
      if (startY === null) return;
      const dy = e.changedTouches[0].clientY - startY;
      startY = null;
      this.sheetEl.style.transition = "";
      this.sheetEl.style.transform = "";
      if (dy > 80) this.select(null);
    });
  }

  // Settings opened at a category (and a page), e.g. from the room sheet,
  // the floor plan or a link in the data tab.
  openSettings(cat, sel = null) {
    if (!this.leaveView("settings")) return;
    this.select(null);
    if (!this.settings.leave()) return;
    this.settings.go(cat, sel);
    this.setView("settings");
  }

  // The settings and the data tab keep unsaved changes until decided.
  leaveView(next) {
    const cur = this.view === "settings" ? this.settings : this.view === "data" ? this.dataView : null;
    return !cur || this.view === next || cur.leave();
  }

  setView(view) {
    if (!this.leaveView(view)) return;
    this.view = view;
    for (const [k, el] of Object.entries(this.tabs)) el.classList.toggle("active", k === view);
    this.gear.classList.toggle("active", view === "settings");
    this._scroll = 0;
    this.update();
  }

  // Outdoor temperature (and the weather's icon) at the top right.
  renderOutdoor() {
    const ids = this.desc?.outdoor || {};
    const temp = num(this.hass.states[ids.temperature]?.state);
    const weather = this.hass.states[ids.weather]?.state;
    this.outdoorEl.hidden = temp === null;
    if (temp === null) return;
    this.outdoorEl.replaceChildren(icon(WEATHER_ICONS[weather] ?? "thermometer"), this.fmt(temp, 1, "°"));
  }

  update() {
    if (!this.shell) return;
    if (this.desc) {
      this.renderOutdoor();
      this.renderBadge();
    }
    if (this.view === "settings" || this.view === "data") {
      // These views redraw themselves; state changes must not reset forms.
      const sv = this.view === "data" ? this.dataView : this.settings;
      if (!sv.root?.isConnected) this.main.replaceChildren(h("div", { class: "view st-view" }, sv.render()));
      else if (sv.live) sv.rerender();
      if (!this.overlay?.static) this.renderSheet();
      return;
    }
    if (!this.desc) return;
    if (this.view === "floorplan") {
      // The plan keeps its own data and 3D view; state changes do not rebuild it.
      if (this.floorplan.root?.isConnected) this.floorplan.sync();
      else {
        const view = h("div", { class: "view fp-view" }, this.floorplan.render());
        this.main.replaceChildren(view);
      }
      if (!this.overlay?.static) this.renderSheet();
      return;
    }
    const scroller = this.main.firstElementChild;
    const scroll = scroller?.classList.contains("view") ? scroller.scrollTop : 0;
    const restore = keepScroll(this.main);
    // A tap on empty space closes the room sheet.
    const view = h("div", { class: "view", onclick: (e) => {
      if (!this.selected && !this.overlay) return;
      if (e.composedPath().some((el) => el.classList?.contains("tile") || el.classList?.contains("node") || el.tagName === "BUTTON")) return;
      this.select(null);
    } });
    if (!this.desc.rooms.length) view.append(h("p", { class: "empty" }, this.t.no_rooms));
    else if (this.view === "network") {
      const width = Math.max(280, (this.main.clientWidth || 360) - 32);
      view.append(this.legend(), (this.netLayout === "grid" ? renderNet : renderTree)(this, width));
    } else if (this.view === "plans") view.append(...this.plansView());
    else if (this.view === "advice") view.append(h("div", { class: "adv-view" }, ...renderAdvice(this)));
    else view.append(...this.roomsView());
    this.main.replaceChildren(view);
    view.scrollTop = scroll;
    restore();
    if (!this.overlay?.static) this.renderSheet();
  }

  renderSheet() {
    const room = this.selected && this.room(this.selected);
    const editor = this.overlay ?? (room ? { header: () => this.sheet.header(room), body: () => this.sheet.body(room) } : null);
    if (!editor) return;
    // Do not rebuild while someone types in the sheet.
    if (this.overlay && this.sheetBody.contains(this.shadowRoot.activeElement) && this.shadowRoot.activeElement.tagName === "INPUT") return;
    const scroll = this.sheetBody.scrollTop;
    const restoreHead = keepScroll(this.sheetHead);
    const restoreBody = keepScroll(this.sheetBody);
    this.sheetHead.replaceChildren(...editor.header());
    this.sheetBody.replaceChildren(...editor.body());
    this.sheetBody.scrollTop = scroll;
    restoreHead();
    restoreBody();
  }

  // Schedules and presets: what normal users change, outside the settings.
  plansView() {
    const t = this.t;
    const mode = this.plansMode ?? "schedules";
    return [
      h("div", { class: "segment plans-seg" },
        [["schedules", t.schedules_tab, "calendar-clock"], ["presets", t.presets_tab, "tune-vertical"]].map(([k, l, ic]) =>
          h("button", { class: mode === k ? "active" : "", onclick: () => { this.plansMode = k; this.update(); } }, icon(ic), l))),
      h("div", { class: "plans-body" }, ...(mode === "presets" ? this.presets : this.schedules).render()),
    ];
  }

  // The data tab at a page, e.g. from a recommendation.
  openData(cat) {
    if (!this.leaveView("data")) return;
    this.select(null);
    this.setView("data");
    this.dataView.go(cat);
  }

  // The decision log of one room, e.g. from the room sheet.
  openLog(roomId) {
    if (!this.leaveView("data")) return;
    this.select(null);
    this.setView("data");
    this.dataView.log.focus({ room: roomId });
    this.dataView.go("log");
  }

  // Recommendations to do, on the rooms view (phones have no room for
  // the header button).
  adviceChip() {
    const items = adviceItems(this);
    const n = items.filter((i) => i.urgency >= 2).length;
    if (!n) return null;
    const urgent = items.some((i) => i.urgency >= 3);
    return h("button", { class: `chip ${urgent ? "bad" : "warn"}`, onclick: () => this.setView("advice") },
      icon("lightbulb-on-outline"), this.t.adv_count(n));
  }

  // How many recommendations need doing, on the tab.
  renderBadge() {
    const badge = this.tabs.advice?.querySelector(".tbadge");
    if (!badge) return;
    const n = adviceCount(this);
    badge.hidden = !n;
    badge.textContent = n > 9 ? "9+" : String(n);
  }

  // Open the schedules tab, e.g. from the room sheet's plan line.
  openPlans(mode = "schedules") {
    this.select(null);
    this.plansMode = mode;
    this.setView("plans");
  }

  legend() {
    const t = this.t;
    return h("div", { class: "legend" },
      h("span", {}, h("i"), t.legend_open),
      h("span", {}, h("i", { class: "closed" }), t.legend_closed),
      h("button", { class: `chip flowtoggle ${this.flowOn ? "active" : ""}`, onclick: () => {
        this.flowOn = !this.flowOn;
        localStorage.setItem("climate_mesh_flow", this.flowOn ? "1" : "0");
        this.update();
      } }, icon(this.flowOn ? "checkbox-marked-outline" : "checkbox-blank-outline"), t.flow_toggle),
      h("div", { class: "segment small" }, [["tree", "file-tree-outline", t.net_tree], ["grid", "view-grid-outline", t.net_grid]].map(([k, ic, l]) =>
        h("button", { class: this.netLayout === k ? "active" : "", onclick: () => {
          this.netLayout = k;
          localStorage.setItem("climate_mesh_net_layout", k);
          this.update();
        } }, icon(ic), l))));
  }

  roomsView() {
    const t = this.t;
    const out = [];
    const infos = new Map(this.desc.rooms.map((r) => [r.id, roomInfo(this.hass, r)]));
    const all = [...infos.values()];
    const heating = all.filter((i) => i.action === "heating").length;
    const cooling = all.filter((i) => i.action === "cooling").length;
    const windows = all.filter((i) => i.window).length;
    const active = all.filter((i) => i.control?.state === "active").length;
    out.push(h("div", { class: "summary" },
      heating ? h("span", { class: "chip heat" }, icon("fire"), `${heating} ${t.heating}`) : null,
      cooling ? h("span", { class: "chip cool" }, icon("snowflake"), `${cooling} ${t.cooling}`) : null,
      windows ? h("span", { class: "chip warn" }, icon("window-open-variant"), `${windows} ${t.window_open}`) : null,
      h("span", { class: "chip" }, icon("robot-outline"), `${active}/${all.length} ${t.active}`),
      this.balanceBadge(),
      this.adviceChip()));
    // The heat balance in full only after a tap on its badge.
    const balance = this.balanceOpen ? this.balanceCard() : null;
    if (balance) out.push(balance);
    const groups = [...this.desc.floors.map((f) => ({ id: f.id, name: f.name })), { id: null, name: t.no_floor }];
    for (const g of groups) {
      const rooms = this.desc.rooms.filter((r) => (r.floor ?? null) === g.id).sort((a, b) => a.name.localeCompare(b.name));
      if (!rooms.length) continue;
      out.push(h("section", { class: "floor" },
        h("h2", {}, g.name),
        h("div", { class: "grid" }, rooms.map((r) => this.tile(r, infos.get(r.id))))));
    }
    return out;
  }

  // Heat balance as a small chip; a tap opens or closes the full card.
  balanceBadge() {
    const t = this.t;
    const ent = this.desc.hub?.heat_balance;
    const st = ent && this.hass.states[ent];
    if (!st) return null;
    const a = st.attributes;
    const net = a.balance;
    const cls = net === null || net === undefined ? "" : Math.abs(net) < (a.loss || 0) * 0.1 ? "ok" : net > 0 ? "plus" : "minus";
    const value = net === null || net === undefined ? "–" : (net > 0 ? "+" : "") + powerText(this.fmt, net);
    return h("button", { class: `chip bl-chip ${cls} ${this.balanceOpen ? "active" : ""}`, title: `${t.bl_title} · ${t.bl_reason[cls] ?? ""}`,
      onclick: () => { this.balanceOpen = !this.balanceOpen; this.update(); } },
    icon("scale-balance"), value, icon("information-outline", "ico info"));
  }

  // Heat sources, the house's heat loss and the balance (sensor heat_balance).
  // ``wide``: three columns, supply | balance with a gauge | loss (Data tab).
  balanceCard(wide = false) {
    const t = this.t;
    const fmt = this.fmt;
    const ent = this.desc.hub?.heat_balance;
    const st = ent && this.hass.states[ent];
    if (!st) return null;
    const a = st.attributes;
    const w = (v) => powerText(fmt, v);
    const row = (ico, label, value, sub, cls = "") =>
      h("div", { class: `bl-row ${cls}` }, icon(ico),
        h("div", { class: "txt" }, h("span", {}, label), sub ? h("span", { class: "sub" }, sub) : null),
        h("span", { class: "val" }, value));
    const rows = [];
    if (a.district?.power !== null && a.district?.power !== undefined) {
      rows.push(row("radiator", t.bl_district, w(a.district.power),
        a.district.source === "meter" ? t.bl_meter(w(a.district.radiators)) : t.bl_model));
      if (a.district.pipes) rows.push(row("pipe", t.bl_pipes, w(a.district.pipes),
        a.district.unexplained === null || a.district.unexplained === undefined ? null : t.bl_unexplained(w(a.district.unexplained))));
    }
    const hp = a.heat_pump ?? {};
    if (hp.heat !== null && hp.heat !== undefined) {
      const sub = [hp.electric !== null ? t.bl_electric(w(hp.electric)) : null, hp.cop ? `COP ${fmt(hp.cop, 1)}` : null].filter(Boolean).join(" · ");
      rows.push(row("air-conditioner", t.bl_split, w(hp.heat), sub));
    }
    if (hp.cooling) rows.push(row("snowflake", t.bl_cooling, w(hp.cooling)));
    if (a.heater?.power !== null && a.heater?.power !== undefined) rows.push(row("heat-wave", t.bl_heater, w(a.heater.power)));
    if (a.fuel?.power !== null && a.fuel?.power !== undefined) rows.push(row("fire", t.bl_fuel, w(a.fuel.power)));
    const vu = a.ventilation ?? {};
    if (vu.power !== null && vu.power !== undefined) rows.push(row("hvac", t.bl_ventilation, w(vu.power), vu.cooling ? t.bl_vent_split(w(vu.heat ?? 0), w(vu.cooling)) : null));
    const supplyRow = row("sigma", t.bl_supply, w(a.supply), null, "sum");
    const lossRow = row("home-thermometer-outline", t.bl_loss, w(a.loss), [a.learned?.length ? t.bl_learned(a.learned.length) : null, a.missing?.length ? t.bl_missing(a.missing.length) : null].filter(Boolean).join(" · ") || null);
    const net = a.balance;
    const cls = net === null || net === undefined ? "" : Math.abs(net) < (a.loss || 0) * 0.1 ? "ok" : net > 0 ? "plus" : "minus";
    const signed = (v) => (v === null || v === undefined ? "–" : (v > 0 ? "+" : "") + w(v));
    const balRow = row("scale-balance", t.bl_balance, signed(net), a.averaged_min && a.now ? t.bl_now(signed(a.now.balance)) : null, `sum ${cls}`);
    if (wide) {
      // Gauge from the middle: a surplus leans to the supply (left), a deficit to the loss (right).
      const scale = Math.max(a.supply || 0, a.loss || 0, Math.abs(net || 0), 1);
      const part = Math.min(50, (Math.abs(net || 0) / scale) * 50);
      const gauge = h("div", { class: `bl-gauge ${cls}` }, h("span", { class: "mid" }),
        h("span", { class: "bar", style: net > 0 ? { right: "50%", width: `${part}%` } : { left: "50%", width: `${part}%` } }));
      return h("button", { class: "balance wide", onclick: () => moreInfo(this, ent) },
        h("div", { class: "bl-head" }, `${t.bl_title} · ${t.bl_avg(a.averaged_min ?? 0)}`),
        h("div", { class: "bl-cols" },
          h("div", { class: "bl-col" }, h("div", { class: "bl-ctitle" }, t.bl_col_supply), ...rows, supplyRow),
          h("div", { class: `bl-col bl-mid ${cls}` }, h("div", { class: "bl-ctitle" }, t.bl_balance),
            h("div", { class: "bl-big" }, signed(net)), gauge,
            h("div", { class: "bl-ends small" }, h("span", {}, t.bl_col_supply), h("span", {}, t.bl_col_loss)),
            a.averaged_min && a.now ? h("div", { class: "sub small" }, t.bl_now(signed(a.now.balance))) : null,
            h("div", { class: "bl-reason" }, t.bl_reason[cls] ?? "")),
          h("div", { class: "bl-col" }, h("div", { class: "bl-ctitle" }, t.bl_col_loss), lossRow)));
    }
    rows.push(supplyRow, lossRow, balRow);
    return h("button", { class: "balance", onclick: () => moreInfo(this, ent) },
      h("div", { class: "bl-head" }, `${t.bl_title} · ${t.bl_avg(a.averaged_min ?? 0)}`),
      ...rows,
      h("div", { class: "bl-reason" }, t.bl_reason[cls] ?? ""));
  }

  tile(room, info) {
    const t = this.t;
    const fmt = this.fmt;
    const act = info.action === "heating" ? "heating" : info.action === "cooling" ? "cooling" : "";
    let target = "";
    if (info.mode === "heat") target = fmt(info.effHeat, 1, "°");
    else if (info.mode === "cool") target = fmt(info.effCool, 1, "°");
    else if (info.mode === "heat_cool") target = `${fmt(info.effHeat, 1)}–${fmt(info.effCool, 1, "°")}`;
    else if (info.mode === "off") target = t.off;
    const badges = [];
    if (info.humidity !== null) badges.push(h("span", { class: "badge" }, icon("water-percent"), fmt(info.humidity, 0, " %")));
    if (info.aq) badges.push(h("span", { class: "badge" }, h("span", { class: `dot lvl-${info.aq}` }), t.levels[info.aq] ?? info.aq));
    if (info.window) badges.push(h("span", { class: "badge warn" }, icon("window-open-variant"), t.window_open));
    if (info.draught) badges.push(h("span", { class: "badge warn" }, icon("weather-windy"), t.draught));
    if (info.faults.length) badges.push(h("span", { class: "badge bad", title: info.faults.map((f) => t.fault_codes[f.code] ?? f.code).join(", ") }, icon("alert-circle-outline"), t.fault));
    if (info.mould) badges.push(h("span", { class: "badge bad" }, icon("mushroom-outline")));
    if (info.served) badges.push(h("span", { class: "badge on" }, icon("transit-connection-variant"), info.served));
    if (info.control?.state === "active") badges.push(h("span", { class: "badge on" }, icon("robot-outline"), t.active));
    return h("button", { class: `tile ${act} ${this.selected === room.id ? "selected" : ""}`, onclick: () => this.select(room.id) },
      h("div", { class: "top" },
        h("span", { class: "name" }, room.name),
        Math.abs(info.supply ?? 0) >= 10 ? h("span", { class: "pw" }, powerText(fmt, info.supply)) : null,
        h("span", { class: "act" }, act ? icon(act === "heating" ? "fire" : "snowflake") : info.mode === "off" ? icon("power") : null)),
      h("div", { class: "temps" },
        h("span", { class: `big ${info.feel}` }, fmt(info.temp, 1, "°")),
        target ? h("span", { class: "target" }, target) : null),
      h("div", { class: "badges" }, badges));
  }
}

// After an update HA loads the module again under a new URL while the old
// element is still registered; the page needs a reload to pick it up.
if (!customElements.get("climate-mesh-panel")) customElements.define("climate-mesh-panel", ClimateMeshPanel);
