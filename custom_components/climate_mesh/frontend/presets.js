// Presets: a table of rooms × presets. Tap a cell to change its setpoints or
// switch the room to that preset; tap a column head to apply it everywhere,
// add or delete presets.
import { state } from "./model.js";
import { h, icon, num } from "./util.js";

const STEP = 0.5;

export class PresetsView {
  constructor(panel) {
    this.p = panel;
    this.pending = {}; // `${room}|${preset}` -> {heat, cool}
    this.timers = {};
  }

  get hass() {
    return this.p.hass;
  }

  get data() {
    return this.p.desc.presets;
  }

  label(name) {
    return this.p.t.presets[name] ?? name;
  }

  rooms() {
    const level = (r) => (r.level ?? -99);
    return [...this.p.desc.rooms].sort((a, b) => level(b) - level(a) || a.name.localeCompare(b.name));
  }

  activePreset(room) {
    return state(this.hass, room.entities.thermostat)?.attributes?.preset_mode ?? null;
  }

  values(room, preset) {
    const key = `${room.id}|${preset}`;
    return { ...this.data.rooms[room.id]?.[preset], ...this.pending[key] };
  }

  render() {
    const t = this.p.t;
    const fmt = this.p.fmt;
    const names = this.data.names;
    const head = h("tr", {},
      h("th", { class: "rcol" }, t.room),
      names.map((n) => h("th", {}, h("button", { class: "phead", onclick: () => this.p.openOverlay(this.columnEditor(n)) }, this.label(n)))),
      h("th", {}, h("button", { class: "phead add", title: t.preset_add, onclick: () => this.p.openOverlay(this.addEditor()) }, icon("plus"))));
    const rows = [];
    let floor;
    for (const room of this.rooms()) {
      if (room.floor !== floor) {
        floor = room.floor;
        rows.push(h("tr", { class: "fl" }, h("td", { colspan: names.length + 2 }, this.p.floorName(floor) ?? t.no_floor)));
      }
      const active = this.activePreset(room);
      rows.push(h("tr", {},
        h("th", { class: "rcol" }, h("button", { class: "rname", onclick: () => this.p.select(room.id) }, room.name,
          active === "manual" ? h("span", { class: "sub" }, t.presets.manual) : null)),
        names.map((n) => {
          const v = this.values(room, n);
          return h("td", {},
            h("button", {
              class: `pcell ${active === n ? "active" : ""} ${v.own ? "own" : ""}`,
              onclick: () => this.p.openOverlay(this.cellEditor(room, n)),
            },
              h("span", { class: "h" }, fmt(num(v.heat), 1, "°")),
              h("span", { class: "c" }, fmt(num(v.cool), 1, "°"))));
        }),
        h("td")));
    }
    return [
      h("p", { class: "hint" }, t.presets_hint),
      h("div", { class: "ptable" }, h("table", {}, h("thead", {}, head), h("tbody", {}, rows))),
    ];
  }

  // ── Editors in the sheet ──────────────────────────────────────────────
  cellEditor(room, preset) {
    const t = this.p.t;
    return {
      header: () => this.title(room.name, this.label(preset)),
      body: () => {
        const v = this.values(room, preset);
        const active = this.activePreset(room) === preset;
        return [
          h("div", { class: "section" },
            h("h3", {}, t.setpoints),
            this.stepper(room, preset, "heat", v.heat),
            this.stepper(room, preset, "cool", v.cool),
            v.own ? null : h("div", { class: "hint" }, t.preset_default_hint)),
          h("div", { class: "section" },
            active
              ? h("div", { class: "hint" }, t.preset_is_active)
              : h("button", { class: "chip act", onclick: () => this.activate([room], preset) }, icon("check"), t.preset_activate)),
        ];
      },
    };
  }

  stepper(room, preset, which, value) {
    const t = this.p.t;
    const key = `${room.id}|${preset}`;
    const change = (delta) => {
      const cur = this.values(room, preset);
      const next = Math.round(((num(cur[which]) ?? (which === "heat" ? 21 : 25)) + delta) / STEP) * STEP;
      this.pending[key] = { ...this.pending[key], [which]: Math.min(30, Math.max(5, next)) };
      this.p.renderSheet();
      this.p.update();
      clearTimeout(this.timers[key]);
      this.timers[key] = setTimeout(() => this.save(room, preset), 600);
    };
    return h("div", { class: `stepper ${which}` },
      h("span", { class: "lbl" }, t[which]),
      h("button", { class: "icon-btn", onclick: () => change(-STEP) }, icon("minus")),
      h("span", { class: `val ${this.pending[key]?.[which] !== undefined ? "pending" : ""}` }, this.p.fmt(num(value), 1, "°")),
      h("button", { class: "icon-btn", onclick: () => change(STEP) }, icon("plus")));
  }

  async save(room, preset) {
    const key = `${room.id}|${preset}`;
    const pend = this.pending[key];
    if (!pend) return;
    await this.ws({ type: "climate_mesh/preset/set", room_id: room.id, preset, ...pend });
    delete this.pending[key];
    this.p.renderSheet();
    this.p.update();
  }

  columnEditor(preset) {
    const t = this.p.t;
    const builtin = this.data.builtin.includes(preset);
    let confirm = false;
    const editor = {
      header: () => this.title(this.label(preset), t.preset),
      body: () => [
        h("div", { class: "section" },
          h("button", { class: "chip act", onclick: () => this.activate(this.p.desc.rooms, preset) }, icon("home-thermometer-outline"), t.preset_all_rooms),
          h("div", { class: "hint" }, t.preset_all_rooms_hint)),
        builtin
          ? h("div", { class: "hint" }, t.preset_builtin)
          : h("div", { class: "section" },
              h("button", {
                class: `chip act ${confirm ? "danger" : ""}`,
                onclick: async () => {
                  if (!confirm) {
                    confirm = true;
                    this.p.renderSheet();
                    return;
                  }
                  if (await this.ws({ type: "climate_mesh/preset/remove", name: preset })) this.p.select(null);
                },
              }, icon("delete-outline"), confirm ? t.preset_delete_confirm : t.preset_delete)),
      ],
    };
    return editor;
  }

  addEditor() {
    const t = this.p.t;
    const input = h("input", { class: "text", type: "text", maxlength: 24, placeholder: t.preset_name, enterkeyhint: "done" });
    const add = async () => {
      const name = input.value.trim();
      if (!name) return;
      if (await this.ws({ type: "climate_mesh/preset/add", name })) this.p.select(null);
    };
    input.addEventListener("keydown", (e) => e.key === "Enter" && add());
    return {
      header: () => this.title(t.preset_add, ""),
      body: () => [
        h("div", { class: "section" },
          input,
          h("div", { class: "hint" }, t.preset_add_hint),
          h("button", { class: "chip act", onclick: add }, icon("plus"), t.preset_create)),
      ],
      focus: () => input.focus(),
    };
  }

  title(main, sub) {
    const t = this.p.t;
    return [
      h("div", { class: "stitle" }, h("b", {}, main), h("span", { class: "muted small" }, sub)),
      h("button", { class: "icon-btn", title: t.close, onclick: () => this.p.select(null) }, icon("close")),
    ];
  }

  async activate(rooms, preset) {
    const ids = rooms.map((r) => r.entities.thermostat).filter(Boolean);
    if (!ids.length) return;
    try {
      await this.hass.callService("climate", "set_preset_mode", { entity_id: ids, preset_mode: preset });
    } catch (err) {
      this.p.toast(err?.message ?? String(err));
    }
  }

  async ws(msg) {
    try {
      this.p.desc.presets = await this.hass.callWS(msg);
      this.p.update();
      return true;
    } catch (err) {
      this.p.toast(err?.message ?? String(err));
      return false;
    }
  }
}
