// Recommendations: what ClimateMesh found (core/advice.py), most urgent first.
// Read from the hub's "advice" sensor; urgent ones are also repair notices.
import { h, icon } from "./util.js";

const ICONS = {
  fault: "alert-octagon-outline", room_fault: "alert-outline", heat_curve: "chart-bell-curve-cumulative",
  curve_shift: "arrow-up-down", return_high: "thermometer-chevron-down", return_fair: "thermometer-chevron-down",
  flow_too_high: "thermometer-chevron-up", flow_too_low: "thermometer-chevron-down", undersized: "radiator-disabled",
  balance: "valve", mould_risk: "water-alert-outline", mould_condensation: "water-alert",
  mould_watch: "water-outline", radon: "radioactive", co2: "molecule-co2",
};
// Findings shown on the data tab's hydraulics page.
const HYDRAULICS = new Set(["fault", "heat_curve", "curve_shift", "return_high", "return_fair", "flow_too_high", "flow_too_low", "undersized", "balance"]);
const LEVELS = [[3, "urgent", "bad"], [2, "advice", "warn"], [1, "info", ""]];

export function adviceItems(panel) {
  const id = panel.desc?.hub?.advice;
  return panel.hass?.states[id]?.attributes?.items ?? [];
}

// How many need doing (urgent and advice), for the tab's badge.
export function adviceCount(panel) {
  return adviceItems(panel).filter((i) => i.urgency >= 2).length;
}

export function renderAdvice(panel) {
  const t = panel.t;
  const items = adviceItems(panel);
  const out = [h("div", { class: "hint" }, t.adv_hint)];
  if (!panel.desc?.hub?.advice) return [...out, h("p", { class: "empty" }, t.adv_none)];
  if (!items.length) {
    return [...out, h("div", { class: "adv-ok" }, icon("check-circle-outline"), h("span", {}, t.adv_all_good))];
  }
  const ago = (since) => {
    const m = Math.max(0, (Date.now() / 1000 - since) / 60);
    return m < 60 ? t.adv_since_min(Math.round(m)) : m < 2880 ? t.adv_since_h(Math.round(m / 60)) : t.adv_since_d(Math.round(m / 1440));
  };
  for (const [level, key, cls] of LEVELS) {
    const group = items.filter((i) => i.urgency === level);
    if (!group.length) continue;
    out.push(h("h4", { class: "hy-sub adv-head" }, h("span", { class: `pill ${cls}` }, t[`adv_${key}`]), h("span", { class: "muted small" }, String(group.length))));
    out.push(h("div", { class: "adv-list" }, group.map((i) => {
      const room = i.room ? panel.room(i.room) : null;
      const go = room
        ? h("button", { class: "chip act", onclick: () => panel.select(i.room) }, icon("arrow-right"), t.adv_to_room)
        : HYDRAULICS.has(i.code)
          ? h("button", { class: "chip act", onclick: () => panel.openData("hydraulics") }, icon("pipe-valve"), t.adv_to_hydraulics)
          : null;
      return h("div", { class: `adv-item ${cls}` },
        icon(ICONS[i.code] ?? "lightbulb-on-outline", "ico adv-ico"),
        h("div", { class: "grow" },
          h("div", { class: "adv-title" }, t.adv_codes[i.code] ?? i.code, room || i.room_name ? h("span", { class: "muted" }, ` · ${room?.name ?? i.room_name}`) : null),
          h("div", { class: "adv-reason" }, i.reason),
          h("div", { class: "muted small" }, ago(i.since), level === 3 ? ` · ${t.adv_repair}` : "")),
        go);
    })));
  }
  return out;
}
