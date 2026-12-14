// Weekly plans: switch points that set a preset for a group of rooms.
// The list shows each plan as a week chart; tapping one opens the editor in
// the sheet (name, rooms, switch points, live preview).
import { h, icon } from "./util.js";

const WEEK = 7 * 1440;
const PALETTE = ["#00acc1", "#ab47bc", "#8d6e63", "#fdd835", "#26a69a", "#ec407a"];
const COLOURS = {
  comfort: "var(--state-climate-heat-color, #ff8100)",
  eco: "#43a047",
  sleep: "#5c6bc0",
  away: "#9e9e9e",
  boost: "#e53935",
};

const minuteOf = (time) => {
  const [hh, mm] = String(time).split(":").map(Number);
  return hh * 60 + mm;
};
const clock = (m) => `${String(Math.floor(m / 60) % 24).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`;

// All switches of a week, as [week minute (Monday 00:00 = 0), preset], sorted.
function occurrences(points) {
  const out = [];
  for (const p of points) for (const d of p.days) out.push([d * 1440 + minuteOf(p.time), p.preset]);
  return out.sort((a, b) => a[0] - b[0]);
}

function presetAt(occ, minute) {
  if (!occ.length) return null;
  let current = occ[occ.length - 1][1]; // wraps from last week
  for (const [m, preset] of occ) if (m <= minute) current = preset;
  return current;
}

function weekMinute(date = new Date()) {
  return ((date.getDay() + 6) % 7) * 1440 + date.getHours() * 60 + date.getMinutes();
}

export class SchedulesView {
  constructor(panel) {
    this.p = panel;
  }

  get hass() {
    return this.p.hass;
  }

  get plans() {
    return this.p.desc.schedules ?? [];
  }

  label(preset) {
    return this.p.t.presets[preset] ?? preset;
  }

  colour(preset) {
    if (COLOURS[preset]) return COLOURS[preset];
    const custom = (this.p.desc.presets?.names ?? []).filter((n) => !COLOURS[n]);
    const i = Math.max(0, custom.indexOf(preset));
    return PALETTE[i % PALETTE.length];
  }

  roomName(id) {
    return this.p.desc.rooms.find((r) => r.id === id)?.name ?? null;
  }

  render() {
    const t = this.p.t;
    const cards = this.plans.map((plan) => {
      const rooms = plan.rooms.map((id) => this.roomName(id)).filter(Boolean);
      return h("button", { class: `card plan ${plan.enabled ? "" : "off"}`, onclick: () => this.p.openOverlay(this.editor(plan)) },
        h("div", { class: "phead2" },
          h("b", {}, plan.name),
          plan.enabled ? null : h("span", { class: "pill" }, t.schedule_paused)),
        h("div", { class: "muted small" }, rooms.length ? rooms.join(" · ") : t.schedule_no_rooms),
        this.chart(plan.points, plan.enabled),
        plan.enabled ? this.next(plan.points) : null);
    });
    return [
      h("p", { class: "hint" }, t.schedules_hint),
      cards.length ? h("div", { class: "plans" }, cards) : h("p", { class: "empty" }, t.schedule_none),
      h("button", { class: "chip act", onclick: () => this.p.openOverlay(this.editor(null)) }, icon("plus"), t.schedule_new),
    ];
  }

  next(points) {
    const occ = occurrences(points);
    if (!occ.length) return null;
    const now = weekMinute();
    const [m, preset] = occ.find(([om]) => om > now) ?? occ[0];
    const t = this.p.t;
    return h("div", { class: "small next" },
      `${t.schedule_next}: ${t.days[Math.floor(m / 1440) % 7]} ${clock(m % 1440)} → `,
      h("span", { class: "dot", style: { background: this.colour(preset) } }),
      this.label(preset));
  }

  // Seven bars, one per weekday, coloured by the preset in force.
  chart(points, live = true) {
    const t = this.p.t;
    const occ = occurrences(points);
    const now = weekMinute();
    const rows = t.days.map((day, d) => {
      const start = d * 1440;
      const marks = [[start, presetAt(occ, start)], ...occ.filter(([m]) => m > start && m < start + 1440)];
      const segs = marks.map(([m, preset], i) => {
        const end = i + 1 < marks.length ? marks[i + 1][0] : start + 1440;
        if (!preset) return null;
        return h("span", {
          class: "seg",
          title: `${clock(m - start)} ${this.label(preset)}`,
          style: { left: `${((m - start) / 1440) * 100}%`, width: `${((end - m) / 1440) * 100}%`, background: this.colour(preset) },
        });
      });
      const isToday = live && now >= start && now < start + 1440;
      return h("div", { class: "wrow" },
        h("span", { class: `wday ${isToday ? "today" : ""}` }, day),
        h("div", { class: "wbar" }, segs,
          isToday ? h("span", { class: "now", style: { left: `${((now - start) / 1440) * 100}%` } }) : null));
    });
    const used = [...new Set(points.map((p) => p.preset))];
    return h("div", { class: "week" },
      rows,
      h("div", { class: "wscale" }, ["0", "6", "12", "18", "24"].map((x) => h("span", {}, x))),
      used.length
        ? h("div", { class: "legend2" }, used.map((p) => h("span", {}, h("span", { class: "dot", style: { background: this.colour(p) } }), this.label(p))))
        : null);
  }

  // ── Editor ────────────────────────────────────────────────────────────
  editor(plan) {
    const t = this.p.t;
    const draft = plan
      ? structuredClone(plan)
      : {
          id: null,
          name: "",
          enabled: true,
          rooms: [],
          points: [
            { time: "06:00", days: [0, 1, 2, 3, 4], preset: "comfort" },
            { time: "08:00", days: [5, 6], preset: "comfort" },
            { time: "22:00", days: [0, 1, 2, 3, 4, 5, 6], preset: "sleep" },
          ],
        };
    let confirm = false;
    const rerender = () => this.p.renderSheet();
    const name = h("input", {
      class: "text grow", type: "text", maxlength: 32, value: draft.name, placeholder: t.schedule_name, enterkeyhint: "done",
      oninput: (e) => { draft.name = e.target.value; },
    });
    const owner = (roomId) => this.plans.find((p) => p.id !== draft.id && p.enabled && p.rooms.includes(roomId));

    const pointRow = (point, i) => h("div", { class: "point" },
      h("div", { class: "prow" },
        h("input", {
          class: "text time", type: "time", value: point.time, required: true,
          onchange: (e) => { if (e.target.value) { point.time = e.target.value.slice(0, 5); rerender(); } },
        }),
        h("select", { class: "text grow", onchange: (e) => { point.preset = e.target.value; rerender(); } },
          this.p.desc.presets.names.map((n) => h("option", { value: n, selected: n === point.preset }, this.label(n)))),
        h("button", { class: "icon-btn", title: t.schedule_remove_point, onclick: () => { draft.points.splice(i, 1); rerender(); } }, icon("delete-outline"))),
      h("div", { class: "days" },
        t.days.map((day, d) => h("button", {
          class: `daychip ${point.days.includes(d) ? "on" : ""}`,
          onclick: () => {
            point.days = point.days.includes(d) ? point.days.filter((x) => x !== d) : [...point.days, d].sort();
            rerender();
          },
        }, day))));

    const save = async () => {
      draft.name = name.value.trim();
      if (!draft.name) {
        this.p.toast(t.schedule_name_missing);
        name.focus();
        return;
      }
      const points = draft.points.filter((p) => p.days.length);
      if (await this.ws({ type: "climate_mesh/schedule/save", plan: { ...draft, id: draft.id ?? undefined, points } })) this.p.select(null);
    };

    return {
      static: true, // the draft is not touched by live state updates
      header: () => this.title(plan ? plan.name : t.schedule_new, t.schedules_tab),
      body: () => [
        h("div", { class: "section" },
          h("div", { class: "prow" }, name,
            h("button", {
              class: `chip act ${draft.enabled ? "" : "muted"}`,
              onclick: () => { draft.enabled = !draft.enabled; rerender(); },
            }, icon(draft.enabled ? "calendar-check" : "calendar-remove"), draft.enabled ? t.schedule_enabled : t.schedule_paused))),
        h("div", { class: "section" },
          h("h3", {}, t.schedule_rooms),
          h("div", { class: "chips" },
            this.p.desc.rooms.map((room) => {
              const other = owner(room.id);
              const on = draft.rooms.includes(room.id);
              return h("button", {
                class: `chip act ${on ? "active" : ""}`,
                disabled: Boolean(other) && draft.enabled,
                title: other ? `${t.schedule_in} ${other.name}` : null,
                onclick: () => {
                  draft.rooms = on ? draft.rooms.filter((r) => r !== room.id) : [...draft.rooms, room.id];
                  rerender();
                },
              }, on ? icon("check") : null, room.name, other ? h("span", { class: "muted small" }, ` · ${other.name}`) : null);
            }))),
        h("div", { class: "section" },
          h("h3", {}, t.schedule_points),
          draft.points
            .map((p, i) => [p, i])
            .sort((a, b) => a[0].time.localeCompare(b[0].time))
            .map(([p, i]) => pointRow(p, i)),
          h("button", {
            class: "chip act",
            onclick: () => { draft.points.push({ time: "12:00", days: [0, 1, 2, 3, 4, 5, 6], preset: "comfort" }); rerender(); },
          }, icon("plus"), t.schedule_add_point),
          h("div", { class: "hint" }, t.schedule_hold_hint)),
        h("div", { class: "section" },
          h("h3", {}, t.schedule_preview),
          this.chart(draft.points.filter((p) => p.days.length))),
        h("div", { class: "section actions" },
          h("button", { class: "chip act primary", onclick: save }, icon("content-save-outline"), t.schedule_save),
          plan
            ? h("button", {
                class: `chip act ${confirm ? "danger" : ""}`,
                onclick: async () => {
                  if (!confirm) {
                    confirm = true;
                    rerender();
                    return;
                  }
                  if (await this.ws({ type: "climate_mesh/schedule/remove", plan_id: plan.id })) this.p.select(null);
                },
              }, icon("delete-outline"), confirm ? t.preset_delete_confirm : t.schedule_delete)
            : null),
      ],
      focus: () => { if (!plan) name.focus(); },
    };
  }

  title(main, sub) {
    const t = this.p.t;
    return [
      h("div", { class: "stitle" }, h("b", {}, main), h("span", { class: "muted small" }, sub)),
      h("button", { class: "icon-btn", title: t.close, onclick: () => this.p.select(null) }, icon("close")),
    ];
  }

  async ws(msg) {
    try {
      this.p.desc.schedules = await this.hass.callWS(msg);
      this.p.update();
      return true;
    } catch (err) {
      this.p.toast(err?.message ?? String(err));
      return false;
    }
  }
}
