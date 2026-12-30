// Weekly plans. A plan has up to four tracks: temperature switch points
// (presets) and blocks for ventilation, humidity and the purifier. A room can
// be in several plans; per track the most specific plan (fewest rooms) wins.
// The list shows each plan as a week chart, one line per track; tapping one
// opens the editor in the sheet.
import { h, icon } from "./util.js";

const TRACKS = ["ventilation", "humidity", "purifier", "pressure"];
// Pressure targets in Pa (core/air_schedule.py MAX_PRESSURE = 30).
const PA_TARGETS = [-30, -20, -15, -10, -8, -5, -3, -2, -1, 1, 2, 3, 5, 8, 10, 15, 20, 30];
const PALETTE = ["#00acc1", "#ab47bc", "#8d6e63", "#fdd835", "#26a69a", "#ec407a"];
const COLOURS = {
  comfort: "var(--state-climate-heat-color, #ff8100)",
  eco: "#43a047",
  sleep: "#5c6bc0",
  away: "#9e9e9e",
  boost: "#e53935",
};
const VENT = { exhaust: "#e53935", supply: "#1e88e5", both: "#8e24aa" };
const PURIFIER = "#2e7d32";
const LEVELS = [0, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100];
const TARGETS = [30, 35, 40, 45, 50, 55, 60, 65, 70];

const minuteOf = (time) => {
  const [hh, mm] = String(time).split(":").map(Number);
  return hh * 60 + mm;
};
const clock = (m) => `${String(Math.floor(m / 60) % 24).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`;

// Humidity: lighter blue for drier air (40 %), deeper for 60 %.
export function humidityColour(target) {
  const x = Math.min(1, Math.max(0, (Number(target) - 40) / 20));
  return `hsl(195, 70%, ${Math.round(88 - x * 24)}%)`;
}

export function blockColour(track, b) {
  if (track === "humidity") return humidityColour(b.target);
  if (track === "ventilation") return VENT[b.direction ?? "both"];
  // Under pressure blue-violet, over pressure orange; stronger when larger.
  if (track === "pressure") {
    const x = Math.min(1, Math.abs(Number(b.target) || 0) / 20);
    return Number(b.target) < 0 ? `hsl(250, 55%, ${Math.round(80 - x * 25)}%)` : `hsl(28, 80%, ${Math.round(78 - x * 23)}%)`;
  }
  return PURIFIER;
}

function blockOpacity(track, b) {
  if (track === "ventilation") return b.level === 0 ? 0.15 : 0.35 + 0.65 * ((b.level ?? 100) / 100);
  if (track === "purifier") return b.mode === "night" ? 0.45 : b.mode === "level" ? 0.35 + 0.65 * ((b.level ?? 40) / 100) : 0.9;
  return 0.95;
}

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

// Pieces of the blocks on weekday d: [from, to, block] in minutes of that day.
function blockPieces(blocks, d) {
  const out = [];
  for (const b of blocks) {
    const s = minuteOf(b.start);
    const len = ((minuteOf(b.end) - s + 1440) % 1440) || 1440;
    if (b.days.includes(d)) out.push([s, Math.min(1440, s + len), b]);
    if (b.days.includes((d + 6) % 7) && s + len > 1440) out.push([0, s + len - 1440, b]);
  }
  return out;
}

function weekMinute(date = new Date()) {
  return ((date.getDay() + 6) % 7) * 1440 + date.getHours() * 60 + date.getMinutes();
}

// Whether a plan's condition holds now (true without one; unknown counts as on).
export function conditionHolds(plan, hass) {
  const c = plan.condition;
  if (!c?.entity) return true;
  const st = hass?.states?.[c.entity]?.state;
  if (st !== "on" && st !== "off") return null;
  return (st === "on") !== Boolean(c.invert);
}

// The plan that sets a track for a room: the most specific active one.
export function planFor(plans, roomId, track, hass = null) {
  const has = (p) => (track === "temperature" ? (p.points ?? []).length > 0 : Array.isArray(p[track]));
  return plans
    .filter((p) => p.enabled && conditionHolds(p, hass) !== false && p.rooms.includes(roomId) && has(p))
    .sort((a, b) => a.rooms.length - b.rooms.length || a.name.localeCompare(b.name))[0] ?? null;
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
      const holds = conditionHolds(plan, this.hass);
      const live = plan.enabled && holds !== false;
      return h("button", { class: `card plan ${live ? "" : "off"}`, onclick: () => this.p.openOverlay(this.editor(plan)) },
        h("div", { class: "phead2" },
          h("b", {}, plan.name),
          plan.enabled ? null : h("span", { class: "pill" }, t.schedule_paused),
          plan.enabled && holds === false ? h("span", { class: "pill" }, t.sch_cond_waiting) : null),
        h("div", { class: "muted small" }, rooms.length ? rooms.join(" · ") : t.schedule_no_rooms),
        plan.condition?.entity ? h("div", { class: "muted small" }, icon("link-variant"), " ", this.conditionText(plan)) : null,
        this.chart(this.tracksOf(plan), plan.enabled),
        plan.enabled && (plan.points ?? []).length ? this.next(plan.points) : null);
    });
    return [
      h("p", { class: "hint" }, t.schedules_hint),
      cards.length ? h("div", { class: "plans" }, cards) : h("p", { class: "empty" }, t.schedule_none),
      h("button", { class: "chip act", onclick: () => this.p.openOverlay(this.editor(null)) }, icon("plus"), t.schedule_new),
    ];
  }

  // The tracks a plan sets, as {track: data}.
  tracksOf(plan) {
    const out = {};
    if ((plan.points ?? []).length) out.temperature = plan.points;
    for (const k of TRACKS) if (Array.isArray(plan[k])) out[k] = plan[k];
    return out;
  }

  // The tracks in force for a room, each from its most specific plan.
  roomTracks(roomId) {
    const out = {};
    const from = {};
    for (const k of ["temperature", ...TRACKS]) {
      const plan = planFor(this.plans, roomId, k, this.hass);
      if (!plan) continue;
      out[k] = k === "temperature" ? plan.points : plan[k];
      from[k] = plan.name;
    }
    return { tracks: out, from };
  }

  conditionText(plan) {
    const t = this.p.t;
    const c = plan.condition;
    const name = this.hass?.states?.[c.entity]?.attributes?.friendly_name ?? c.entity;
    return c.invert ? t.sch_cond_off(name) : t.sch_cond_on(name);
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

  blockTitle(track, b) {
    const t = this.p.t;
    const span = `${b.start}–${b.end}`;
    if (track === "humidity") return `${span} ${b.target} %`;
    if (track === "ventilation") return `${span} ${t.sch_dir[b.direction ?? "both"]} ${b.level ?? 100} %`;
    return `${span} ${t.sch_pmode[b.mode ?? "auto"]}${b.mode === "level" ? ` ${b.level} %` : ""}`;
  }

  // One row per weekday with a line per track: temperature (presets),
  // humidity (light blues), ventilation (red exhaust, blue supply, violet
  // both) and the purifier (green). No block: the device is off.
  chart(tracks, live = true) {
    const t = this.p.t;
    const kinds = ["temperature", ...TRACKS].filter((k) => tracks[k]);
    if (!kinds.length) return h("div", { class: "muted small" }, t.sch_no_tracks);
    const occ = tracks.temperature ? occurrences(tracks.temperature) : [];
    const now = weekMinute();
    const many = kinds.length > 1;
    const bar = (kind, d) => {
      const start = d * 1440;
      let segs;
      if (kind === "temperature") {
        const marks = [[start, presetAt(occ, start)], ...occ.filter(([m]) => m > start && m < start + 1440)];
        segs = marks.map(([m, preset], i) => {
          const end = i + 1 < marks.length ? marks[i + 1][0] : start + 1440;
          if (!preset) return null;
          return h("span", {
            class: "seg",
            title: `${clock(m - start)} ${this.label(preset)}`,
            style: { left: `${((m - start) / 1440) * 100}%`, width: `${((end - m) / 1440) * 100}%`, background: this.colour(preset) },
          });
        });
      } else {
        segs = blockPieces(tracks[kind], d).map(([a, b, blk]) => h("span", {
          class: "seg",
          title: this.blockTitle(kind, blk),
          style: {
            left: `${(a / 1440) * 100}%`,
            width: `${((b - a) / 1440) * 100}%`,
            background: blockColour(kind, blk),
            opacity: blockOpacity(kind, blk),
          },
        }));
      }
      const isToday = live && now >= start && now < start + 1440;
      return h("div", { class: `wbar ${many && kind !== "temperature" ? "thin" : ""}`, title: t.sch_track[kind] }, segs,
        isToday ? h("span", { class: "now", style: { left: `${((now - start) / 1440) * 100}%` } }) : null);
    };
    const rows = t.days.map((day, d) => {
      const isToday = live && now >= d * 1440 && now < (d + 1) * 1440;
      return h("div", { class: "wrow" },
        h("span", { class: `wday ${isToday ? "today" : ""}` }, day),
        h("div", { class: "wbars" }, kinds.map((k) => bar(k, d))));
    });
    const legend = [];
    if (tracks.temperature) {
      for (const p of [...new Set(tracks.temperature.map((x) => x.preset))]) {
        legend.push(h("span", {}, h("span", { class: "dot", style: { background: this.colour(p) } }), this.label(p)));
      }
    }
    if (tracks.humidity) legend.push(h("span", {}, h("span", { class: "dot", style: { background: humidityColour(50) } }), t.sch_track.humidity));
    if (tracks.ventilation) {
      for (const dir of [...new Set(tracks.ventilation.map((b) => b.direction ?? "both"))]) {
        legend.push(h("span", {}, h("span", { class: "dot", style: { background: VENT[dir] } }), t.sch_dir[dir]));
      }
    }
    if (tracks.purifier) legend.push(h("span", {}, h("span", { class: "dot", style: { background: PURIFIER } }), t.sch_track.purifier));
    return h("div", { class: `week ${many ? "multi" : ""}` },
      rows,
      h("div", { class: "wscale" }, ["0", "6", "12", "18", "24"].map((x) => h("span", {}, x))),
      legend.length ? h("div", { class: "legend2" }, legend) : null);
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
    draft.points ??= [];
    let confirm = false;
    let tempOn = draft.points.length > 0;
    const rerender = () => this.p.renderSheet();
    const name = h("input", {
      class: "text grow", type: "text", maxlength: 32, value: draft.name, placeholder: t.schedule_name, enterkeyhint: "done",
      oninput: (e) => { draft.name = e.target.value; },
    });
    const others = (roomId) => this.plans.filter((p) => p.id !== draft.id && p.enabled && p.rooms.includes(roomId));

    const dayChips = (item) => h("div", { class: "days" },
      t.days.map((day, d) => h("button", {
        class: `daychip ${item.days.includes(d) ? "on" : ""}`,
        onclick: () => {
          item.days = item.days.includes(d) ? item.days.filter((x) => x !== d) : [...item.days, d].sort();
          rerender();
        },
      }, day)));

    const pointRow = (point, i) => h("div", { class: "point" },
      h("div", { class: "prow" },
        h("input", {
          class: "text time", type: "time", value: point.time, required: true,
          onchange: (e) => { if (e.target.value) { point.time = e.target.value.slice(0, 5); rerender(); } },
        }),
        h("select", { class: "text grow", onchange: (e) => { point.preset = e.target.value; rerender(); } },
          this.p.desc.presets.names.map((n) => h("option", { value: n, selected: n === point.preset }, this.label(n)))),
        h("button", { class: "icon-btn", title: t.schedule_remove_point, onclick: () => { draft.points.splice(i, 1); rerender(); } }, icon("delete-outline"))),
      dayChips(point));

    const choose = (value, options, set, labelOf = (x) => x) => h("select", {
      class: "text grow",
      onchange: (e) => { set(e.target.value); rerender(); },
    }, options.map((o) => h("option", { value: String(o), selected: String(o) === String(value ?? "") }, labelOf(o))));

    const field = (label, control) => h("label", { class: "bfield" }, h("span", { class: "muted small" }, label), control);

    const triState = (value, set) => choose(
      value === true ? "on" : value === false ? "off" : "",
      ["", "on", "off"],
      (v) => set(v === "" ? undefined : v === "on"),
      (v) => t.sch_tri[v || "keep"]);

    const blockFields = (track, b) => {
      if (track === "pressure") {
        return [
          field(t.sch_pa_target, choose(b.target ?? -5, PA_TARGETS, (v) => { b.target = Number(v); }, (v) => `${v > 0 ? "+" : ""}${v} Pa`)),
          field(t.sch_pa_ref, choose(b.ref ?? "house", ["house", "outside"], (v) => { b.ref = v; }, (v) => t.sch_ref[v])),
        ];
      }
      if (track === "humidity") {
        return [field(t.sch_target, choose(b.target ?? 50, TARGETS, (v) => { b.target = Number(v); }, (v) => `${v} %`))];
      }
      if (track === "ventilation") {
        return [
          field(t.sch_direction, choose(b.direction ?? "both", ["exhaust", "supply", "both"], (v) => { b.direction = v; }, (v) => t.sch_dir[v])),
          field(t.sch_level, choose(b.level ?? 100, LEVELS, (v) => { b.level = Number(v); }, (v) => (Number(v) === 0 ? t.sch_locked : `${v} %`))),
          field(t.sch_interval, h("div", { class: "prow" },
            h("input", {
              class: "text num", type: "number", min: 1, max: 1440, inputmode: "numeric", value: b.run ?? "", placeholder: "–",
              onchange: (e) => { b.run = e.target.value ? Number(e.target.value) : undefined; rerender(); },
            }),
            h("span", { class: "muted small" }, t.sch_every),
            h("input", {
              class: "text num", type: "number", min: 1, max: 1440, inputmode: "numeric", value: b.every ?? "", placeholder: "–",
              onchange: (e) => { b.every = e.target.value ? Number(e.target.value) : undefined; rerender(); },
            }),
            h("span", { class: "muted small" }, "min"))),
          field(t.sch_preset, h("input", {
            class: "text grow", type: "text", value: b.preset ?? "", placeholder: t.sch_preset_hint,
            onchange: (e) => { b.preset = e.target.value.trim() || undefined; },
          })),
          field(t.sch_oscillate, triState(b.oscillate, (v) => { b.oscillate = v; })),
          field(t.sch_air_direction, choose(b.air_direction ?? "", ["", "forward", "reverse"], (v) => { b.air_direction = v || undefined; }, (v) => t.sch_airdir[v || "keep"])),
          demandChip(b, "demand", t.sch_block_demand),
        ];
      }
      return [
        field(t.sch_mode, choose(b.mode ?? "auto", ["auto", "level", "night"], (v) => { b.mode = v; }, (v) => t.sch_pmode[v])),
        b.mode === "level"
          ? field(t.sch_level, choose(b.level ?? 40, LEVELS, (v) => { b.level = Number(v); }, (v) => (Number(v) === 0 ? t.sch_off : `${v} %`)))
          : null,
        field(t.sch_preset, h("input", {
          class: "text grow", type: "text", value: b.preset ?? "", placeholder: t.sch_preset_hint,
          onchange: (e) => { b.preset = e.target.value.trim() || undefined; },
        })),
        field(t.sch_oscillate, triState(b.oscillate, (v) => { b.oscillate = v; })),
        demandChip(b, "demand", t.sch_block_demand),
      ];
    };

    const demandChip = (obj, key, label) => h("button", {
      class: `chip act ${obj[key] !== false ? "active" : ""}`,
      onclick: () => { obj[key] = obj[key] === false; rerender(); },
    }, icon(obj[key] !== false ? "check" : "close"), label);

    const blockRow = (track, b, i) => h("div", { class: "point" },
      h("div", { class: "prow" },
        h("span", { class: "dot", style: { background: blockColour(track, b), opacity: blockOpacity(track, b) } }),
        h("input", {
          class: "text time", type: "time", value: b.start, required: true,
          onchange: (e) => { if (e.target.value) { b.start = e.target.value.slice(0, 5); rerender(); } },
        }),
        h("span", { class: "muted" }, "–"),
        h("input", {
          class: "text time", type: "time", value: b.end, required: true,
          onchange: (e) => { if (e.target.value) { b.end = e.target.value.slice(0, 5); rerender(); } },
        }),
        h("span", { class: "grow" }),
        h("button", { class: "icon-btn", title: t.sch_remove_block, onclick: () => { draft[track].splice(i, 1); rerender(); } }, icon("delete-outline"))),
      dayChips(b),
      h("div", { class: "bfields" }, blockFields(track, b)));

    const NEW = {
      ventilation: { direction: "exhaust", level: 60 },
      humidity: { target: 50 },
      purifier: { mode: "auto" },
      pressure: { target: -5, ref: "house" },
    };
    const trackSection = (track) => {
      const on = Array.isArray(draft[track]);
      return h("div", { class: "section" },
        h("div", { class: "phead2" },
          h("h3", { class: "grow" }, t.sch_track[track]),
          h("button", {
            class: `chip act ${on ? "active" : ""}`,
            onclick: () => {
              if (on) delete draft[track];
              else draft[track] = [];
              rerender();
            },
          }, icon(on ? "check" : "plus"), on ? t.sch_track_on : t.sch_track_off)),
        on
          ? [
              draft[track]
                .map((b, i) => [b, i])
                .sort((a, b) => a[0].start.localeCompare(b[0].start))
                .map(([b, i]) => blockRow(track, b, i)),
              h("button", {
                class: "chip act",
                onclick: () => { draft[track].push({ start: "07:00", end: "08:00", days: [0, 1, 2, 3, 4, 5, 6], ...NEW[track] }); rerender(); },
              }, icon("plus"), t.sch_add_block),
              track === "humidity" || track === "pressure" ? null : demandChip(draft, `${track}_demand`, t.sch_demand_outside),
              h("div", { class: "hint" }, t.sch_track_hint[track]),
            ]
          : h("div", { class: "hint" }, t.sch_track_unset));
    };

    const save = async () => {
      draft.name = name.value.trim();
      if (!draft.name) {
        this.p.toast(t.schedule_name_missing);
        name.focus();
        return;
      }
      const points = tempOn ? draft.points.filter((p) => p.days.length) : [];
      const out = { ...draft, id: draft.id ?? undefined, points };
      for (const k of TRACKS) {
        if (Array.isArray(draft[k])) out[k] = draft[k].filter((b) => b.days.length);
        if (Array.isArray(draft[k]) && draft[`${k}_demand`] === undefined) out[`${k}_demand`] = true;
      }
      if (await this.ws({ type: "climate_mesh/schedule/save", plan: out })) this.p.select(null);
    };

    const preview = () => {
      const tracks = {};
      if (tempOn) tracks.temperature = draft.points.filter((p) => p.days.length);
      for (const k of TRACKS) if (Array.isArray(draft[k])) tracks[k] = draft[k].filter((b) => b.days.length);
      return this.chart(tracks);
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
              const also = others(room.id);
              const on = draft.rooms.includes(room.id);
              return h("button", {
                class: `chip act ${on ? "active" : ""}`,
                title: also.length ? `${t.sch_also_in} ${also.map((p) => p.name).join(", ")}` : null,
                onclick: () => {
                  draft.rooms = on ? draft.rooms.filter((r) => r !== room.id) : [...draft.rooms, room.id];
                  rerender();
                },
              }, on ? icon("check") : null, room.name, also.length ? h("span", { class: "muted small" }, ` · ${also.map((p) => p.name).join(", ")}`) : null);
            })),
          h("div", { class: "hint" }, t.sch_rooms_hint)),
        h("div", { class: "section" },
          h("h3", {}, t.sch_condition),
          h("div", { class: "prow" },
            h("input", {
              class: "text grow", type: "text", list: "cm-cond-ids", value: draft.condition?.entity ?? "", placeholder: t.sch_cond_none,
              onchange: (e) => {
                const v = e.target.value.trim();
                draft.condition = v ? { entity: v, invert: Boolean(draft.condition?.invert) } : null;
                rerender();
              },
            }),
            h("datalist", { id: "cm-cond-ids" },
              Object.keys(this.hass?.states ?? {})
                .filter((id) => /^(binary_sensor|input_boolean|schedule)\./.test(id))
                .sort()
                .map((id) => h("option", { value: id }, this.hass.states[id].attributes?.friendly_name ?? id)))),
          draft.condition?.entity
            ? h("button", {
                class: `chip act ${draft.condition.invert ? "active" : ""}`,
                onclick: () => { draft.condition.invert = !draft.condition.invert; rerender(); },
              }, icon(draft.condition.invert ? "check" : "close"), t.sch_cond_invert)
            : null,
          h("div", { class: "hint" }, draft.condition?.entity ? this.conditionText(draft) : t.sch_cond_hint)),
        h("div", { class: "section" },
          h("h3", {}, t.schedule_preview),
          preview()),
        h("div", { class: "section" },
          h("div", { class: "phead2" },
            h("h3", { class: "grow" }, t.sch_track.temperature),
            h("button", {
              class: `chip act ${tempOn ? "active" : ""}`,
              onclick: () => {
                tempOn = !tempOn;
                if (tempOn && !draft.points.length) draft.points.push({ time: "06:00", days: [0, 1, 2, 3, 4, 5, 6], preset: "comfort" });
                rerender();
              },
            }, icon(tempOn ? "check" : "plus"), tempOn ? t.sch_track_on : t.sch_track_off)),
          tempOn
            ? [
                draft.points
                  .map((p, i) => [p, i])
                  .sort((a, b) => a[0].time.localeCompare(b[0].time))
                  .map(([p, i]) => pointRow(p, i)),
                h("button", {
                  class: "chip act",
                  onclick: () => { draft.points.push({ time: "12:00", days: [0, 1, 2, 3, 4, 5, 6], preset: "comfort" }); rerender(); },
                }, icon("plus"), t.schedule_add_point),
                h("div", { class: "hint" }, t.schedule_hold_hint),
              ]
            : h("div", { class: "hint" }, t.sch_track_unset)),
        ...TRACKS.map((k) => trackSection(k)),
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

