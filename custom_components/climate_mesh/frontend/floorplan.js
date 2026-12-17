// Main tab "Floor plan": the heat-load plan in 2D (one floor) or 3D (one
// floor or the whole house), coloured by temperature or loss, with the heat
// flow as arrows and moving dots. Reads `climate_mesh/heat_load/get`.
import { create3D } from "./house3d.js";
import { animatePlan, particlesOn, setParticles } from "./particles.js";
import { drawFloor, LOSS_SPAN, planRooms, TEMP_SPAN } from "./plan.js";
import { h, icon } from "./util.js";

const pref = (key, fallback) => localStorage.getItem(key) ?? fallback;

export class FloorPlanView {
  constructor(panel) {
    this.p = panel;
    this.data = null;
    this.root = null;
    this.h3 = null;
    this.cam = { a: 0.7, e: 0.75, d: 1 };
  }

  get t() {
    return this.p.t;
  }

  render() {
    this.root = h("div", { class: "fp" });
    this.ctl = h("div", { class: "fp-ctl" });
    this.stage = h("div", { class: "fp-stage" });
    this.foot = h("div", { class: "fp-foot" });
    this.root.append(this.ctl, this.stage, this.foot);
    if (this.data) this.draw();
    else this.stage.append(h("p", { class: "empty" }, this.t.loading));
    this.load();
    clearInterval(this._timer);
    // Fresh temperatures and losses every minute while the tab is open.
    this._timer = setInterval(() => {
      if (!this.root?.isConnected) {
        clearInterval(this._timer);
        this.stop3D();
      } else if (!document.hidden) this.load();
    }, 60000);
    return this.root;
  }

  async load() {
    try {
      this.data = await this.p.hass.callWS({ type: "climate_mesh/heat_load/get" });
    } catch (err) {
      if (!this.data) this.stage.replaceChildren(h("p", { class: "empty" }, `${this.t.load_failed}: ${err?.message ?? err}`));
      return;
    }
    if (this.root?.isConnected) this.draw();
  }

  // The panel redraws on state changes: only follow the selected room.
  sync() {
    if (this._sel !== (this.p.selected ?? null) && this.view() === "2d") this.draw();
  }

  view() {
    return pref("climate_mesh_fp_view", "2d");
  }

  stop3D() {
    this.h3?.stop();
    this.h3 = null;
  }

  rooms() {
    return planRooms(this.data, (id) => this.p.room(id)?.name ?? id);
  }

  draw() {
    const t = this.t;
    const floors = this.data.house.floors ?? [];
    const rooms = this.rooms();
    const used = floors.filter((f) => rooms.some((r) => r.layout?.floor === f.id) || f.spaces?.length);
    if (!used.length) {
      this.stop3D();
      this.ctl.replaceChildren();
      // Keep the chosen floor in sight where the buttons scroll (phones).
    requestAnimationFrame(() => this.ctl.querySelectorAll(".segment").forEach((sg) => {
      const on = sg.querySelector(".active");
      if (on && sg.scrollWidth > sg.clientWidth) sg.scrollLeft = on.offsetLeft - (sg.clientWidth - on.offsetWidth) / 2;
    }));
    this.foot.replaceChildren();
      this.stage.replaceChildren(h("div", { class: "empty fp-empty" }, h("p", {}, t.fp_empty),
        this.p.hass.user?.is_admin ? h("button", { class: "chip act", onclick: () => this.p.openSettings("heat_load") }, icon("home-thermometer-outline"), t.fp_open_editor) : null));
      return;
    }
    const view = this.view();
    const mode = pref("climate_mesh_pl_mode", "temp");
    const arrows = pref("climate_mesh_pl_flow", "1") !== "0";
    const dots = particlesOn();
    const roofOn = pref("climate_mesh_fp_roof", "1") !== "0";
    const stored = pref("climate_mesh_fp_floor", "");
    let fid = stored === "ALL" && view === "3d" ? "ALL" : used.some((f) => f.id === stored) ? stored : used[0].id;
    if (view === "2d" && fid === "ALL") fid = used[0].id;
    const set = (key, v) => { localStorage.setItem(key, v); this.draw(); };
    const seg = (items, cur, key) => h("div", { class: "segment" }, items.map(([v, label]) =>
      h("button", { class: v === cur ? "active" : "", "aria-pressed": String(v === cur), onclick: () => set(key, v) }, label)));
    const chip = (on, ico, label, fn) => h("button", { class: `chip fp-chip ${on ? "on" : ""}`, "aria-pressed": String(on), onclick: fn },
      icon(ico), label);
    const floorItems = used.map((f) => [f.id, f.name]);
    if (view === "3d") floorItems.push(["ALL", t.fp_house]);
    this.ctl.replaceChildren(
      h("div", { class: "fp-row" },
        seg([["2d", "2D"], ["3d", "3D"]], view, "climate_mesh_fp_view"),
        seg(floorItems, fid, "climate_mesh_fp_floor")),
      h("div", { class: "fp-row" },
        seg(["temp", "loss", "none"].map((m) => [m, t.pl_modes[m]]), mode, "climate_mesh_pl_mode"),
        view === "2d" ? chip(arrows, "arrow-expand-horizontal", t.fp_arrows, () => set("climate_mesh_pl_flow", arrows ? "0" : "1")) : null,
        chip(dots, "dots-horizontal", t.fp_particles, () => { setParticles(!dots); this.draw(); }),
        view === "3d" && this.data.house.roof && fid === "ALL" ? chip(roofOn, "home-roof", t.fp_roof, () => set("climate_mesh_fp_roof", roofOn ? "0" : "1")) : null));
    const fmtT = (v) => this.p.fmt(v, 1, " °C");
    if (view === "2d") {
      this.stop3D();
      this._sel = this.p.selected ?? null;
      const floor = floors.find((f) => f.id === fid);
      const svgEl = drawFloor({ floor, rooms, mode, flow: arrows || dots, highlight: this._sel, onRoom: (id) => this.p.select(id),
        fmtW: (v) => this.p.fmt(v, 0, " W"), fmtT, t });
      if (svgEl && !arrows) svgEl.querySelectorAll(".pl-flow").forEach((el) => el.remove());
      if (svgEl && dots) animatePlan(svgEl);
      this.stage.className = "fp-stage pl-view";
      this.stage.replaceChildren(svgEl ?? h("p", { class: "empty" }, t.pl_empty_floor));
    } else {
      const opts = { floors, rooms, roof: this.data.house.roof, mode, particles: dots, only: fid === "ALL" ? null : fid, showRoof: roofOn, fmtT };
      if (this.h3 && this.stage.classList.contains("fp-3d") && this.stage.isConnected) this.h3.update(opts);
      else {
        this.stop3D();
        this.stage.className = "fp-stage fp-3d";
        this.h3 = create3D(this.stage, opts, this.cam);
        if (!this.h3) this.stage.replaceChildren(h("p", { class: "empty" }, t.fp_no_gl));
      }
    }
    this.foot.replaceChildren(...[this.legend(mode), view === "3d" ? h("div", { class: "hint" }, t.fp_hint_3d) : null].filter(Boolean));
  }

  legend(mode) {
    const t = this.t;
    if (mode === "temp") {
      return h("div", { class: "pl-legend" }, h("span", {}, `−${TEMP_SPAN} K`), h("i", { class: "temp" }), h("span", {}, `+${TEMP_SPAN} K`),
        h("span", { class: "muted" }, t.pl_legend_temp));
    }
    if (mode === "loss") {
      return h("div", { class: "pl-legend" }, h("span", {}, "0"), h("i", { class: "loss" }), h("span", {}, `${LOSS_SPAN} W/m²`),
        h("span", { class: "muted" }, t.pl_legend_loss));
    }
    return null;
  }
}
