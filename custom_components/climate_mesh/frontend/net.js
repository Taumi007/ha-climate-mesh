// The room network: floors from top to bottom, each with its hallway (the room
// with most connections on that floor) on top and the other rooms below it.
// Stairs run down a lane on the left. The columns per row adapt to the width,
// so the same view works on a phone and on a desktop.
import { edgeOpen, powerText, roomInfo } from "./model.js";
import { h, icon, svg } from "./util.js";

const LANE = 28;
const GAP = 12;
const NODE_H = 58;
const BUS = 26; // vertical room for the lines between rows
const LABEL_H = 26;

function columns(width) {
  const avail = width - LANE;
  let cols = Math.floor((avail + GAP) / (150 + GAP));
  cols = Math.max(2, Math.min(8, cols - (cols % 2))); // even: the trunk runs in a gap
  const nodeW = Math.min(190, (avail - (cols - 1) * GAP) / cols);
  return { cols, nodeW };
}

// Column order that fills a row from the middle outwards.
function middleOut(cols, count) {
  const order = [];
  for (let i = 0; i < cols / 2; i++) order.push(cols / 2 - 1 - i, cols / 2 + i);
  return order.slice(0, count).sort((a, b) => a - b);
}

export function layout(desc, width) {
  const { cols, nodeW } = columns(width);
  const contentW = cols * nodeW + (cols - 1) * GAP;
  const x0 = LANE + Math.max(0, (width - LANE - contentW) / 2);
  const centre = x0 + contentW / 2;
  const pos = {};
  const labels = [];
  const conns = desc.connections || [];
  const floorOf = Object.fromEntries(desc.rooms.map((r) => [r.id, r.floor ?? "_none"]));
  const groups = [...desc.floors.map((f) => ({ id: f.id, name: f.name })), { id: "_none", name: null }];
  let y = 0;
  for (const g of groups) {
    const rooms = desc.rooms.filter((r) => (r.floor ?? "_none") === g.id);
    if (!rooms.length) continue;
    labels.push({ y, name: g.name });
    y += LABEL_H;
    const local = (id) => conns.filter((c) => (c.a === id || c.b === id) && floorOf[c.a] === floorOf[c.b]).length;
    const hub = rooms.reduce((best, r) => (local(r.id) > (best ? local(best.id) : 0) ? r : best), null);
    const neighbours = new Set(
      hub ? conns.filter((c) => c.a === hub.id || c.b === hub.id).map((c) => (c.a === hub.id ? c.b : c.a)) : [],
    );
    if (hub) {
      pos[hub.id] = { x: centre - nodeW / 2, y, w: nodeW, hub: true };
      y += NODE_H + BUS;
    }
    const others = rooms
      .filter((r) => r !== hub)
      .sort((a, b) => Number(neighbours.has(b.id)) - Number(neighbours.has(a.id)) || a.name.localeCompare(b.name));
    for (let i = 0; i < others.length; i += cols) {
      const row = others.slice(i, i + cols);
      const slots = middleOut(cols, row.length);
      row.forEach((r, k) => {
        pos[r.id] = { x: x0 + slots[k] * (nodeW + GAP), y, w: nodeW };
      });
      y += NODE_H + BUS;
    }
    y += 6;
  }
  return { pos, labels, width: Math.max(width, x0 + contentW), height: y, nodeW, centre };
}

function linkPath(a, b, centre, laneX, sameFloor) {
  const [top, bottom] = a.y <= b.y ? [a, b] : [b, a];
  if (!sameFloor) {
    // between floors: out to the lane on the left and back in
    return `M${top.x},${top.y + NODE_H / 2} H${laneX} V${bottom.y + NODE_H / 2} H${bottom.x}`;
  }
  const bx = bottom.x + bottom.w / 2;
  const by = bottom.y - BUS / 2;
  if (top.hub) return `M${centre},${top.y + NODE_H} V${by} H${bx} V${bottom.y}`;
  const tx = top.x + top.w / 2;
  // two rooms in one row: along the bus above them; else down to the lower row's bus
  if (Math.abs(top.y - bottom.y) < 1) return `M${tx},${top.y} V${by} H${bx} V${bottom.y}`;
  return `M${tx},${top.y + NODE_H} V${by} H${bx} V${bottom.y}`;
}

// Length of a path made of M/H/V commands (all that linkPath draws).
function pathLength(d) {
  let x = 0, y = 0, len = 0;
  for (const [, cmd, rest] of d.matchAll(/([MHV])([^MHV]+)/g)) {
    const v = rest.split(",").map(Number);
    if (cmd === "M") [x, y] = v;
    else if (cmd === "H") { len += Math.abs(v[0] - x); x = v[0]; }
    else { len += Math.abs(v[0] - y); y = v[0]; }
  }
  return len;
}

// Warm or cold air on its way: dots following the connection lines, from the
// running split into the rooms it reaches. Timed from the clock, so a redraw
// does not restart them.
function flowDots(flows, links) {
  const out = [];
  const now = performance.now();
  for (const f of flows) {
    const link = links.get(`${f.from}|${f.to}`) ?? links.get(`${f.to}|${f.from}`);
    if (!link) continue;
    const len = pathLength(link.d);
    const dur = Math.max(1.2, len / 55);
    const count = Math.max(2, Math.round(len / 45));
    const reverse = link.start !== f.from;
    for (let i = 0; i < count; i++) {
      const delay = -((now / 1000 + (i * dur) / count) % dur);
      out.push(h("span", {
        class: `fdot ${f.mode}`,
        style: {
          offsetPath: `path("${link.d}")`,
          animationDuration: `${dur}s`,
          animationDelay: `${delay}s`,
          animationDirection: reverse ? "reverse" : "normal",
          opacity: String(Math.max(0.35, Math.min(1, f.share + 0.2))),
        },
      }));
    }
  }
  return out.length ? h("div", { class: "flows" }, out) : null;
}

export function renderNet(panel, width) {
  const { desc, hass, t, fmt } = panel;
  const lay = layout(desc, width);
  const paths = { open: [], closed: [] };
  const floorOf = Object.fromEntries(desc.rooms.map((r) => [r.id, r.floor ?? "_none"]));
  let lane = 0;
  const links = new Map();
  for (const c of desc.connections || []) {
    const a = lay.pos[c.a];
    const b = lay.pos[c.b];
    if (!a || !b) continue; // outside or unknown room
    const sameFloor = floorOf[c.a] === floorOf[c.b];
    const laneX = sameFloor ? 0 : 8 + (lane++ % 3) * 6;
    const open = edgeOpen(hass, c);
    const d = linkPath(a, b, lay.centre, laneX, sameFloor);
    links.set(`${c.a}|${c.b}`, { d, start: a.y <= b.y ? c.a : c.b });
    paths[open ? "open" : "closed"].push(svg("path", { d, class: open ? "open" : "closed" }));
  }
  const nodes = desc.rooms
    .filter((r) => lay.pos[r.id])
    .map((r) => {
      const p = lay.pos[r.id];
      const info = roomInfo(hass, r);
      const act = info.action === "heating" ? "heating" : info.action === "cooling" ? "cooling" : "";
      return h("button", {
        class: `node ${act} ${info.draught ? "draught" : ""} ${panel.selected === r.id ? "selected" : ""}`,
        style: { left: `${p.x}px`, top: `${p.y}px`, width: `${p.w}px`, height: `${NODE_H}px` },
        onclick: () => panel.select(r.id),
      },
        h("span", { class: "nname" }, r.name),
        h("span", { class: "nval" },
          h("span", { class: info.feel }, fmt(info.temp, 1, "°")),
          act ? icon(act === "heating" ? "fire" : "snowflake") : null,
          info.window ? icon("window-open-variant") : null,
          info.served ? icon("transit-connection-variant") : null,
          Math.abs(info.supply ?? 0) >= 10 ? h("span", { class: "npw" }, powerText(fmt, info.supply)) : null));
    });
  const labels = lay.labels.map((l) => h("div", { class: "flabel", style: { top: `${l.y + 4}px`, left: `${LANE}px` } }, l.name ?? t.no_floor));
  const flows = panel.flowOn ? hass.states[desc.hub?.room_network]?.attributes?.flows ?? [] : [];
  return h("div", { class: "net", style: { width: `${lay.width}px`, height: `${lay.height}px` } },
    svg("svg", { width: lay.width, height: lay.height }, ...paths.closed, ...paths.open),
    flows.length ? flowDots(flows, links) : null,
    labels,
    nodes);
}
