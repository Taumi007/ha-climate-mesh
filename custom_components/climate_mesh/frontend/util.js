// Helpers without dependencies

export function h(tag, props = {}, ...children) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (v === undefined || v === null || v === false) continue;
    if (k === "style" && typeof v === "object") {
      for (const [sk, sv] of Object.entries(v)) {
        if (sk.startsWith("--")) el.style.setProperty(sk, sv);
        else el.style[sk] = sv;
      }
    } else if (k === "class") el.className = v;
    else if (k === "dataset") Object.assign(el.dataset, v);
    else if (k.startsWith("on") && typeof v === "function") el.addEventListener(k.slice(2).toLowerCase(), v);
    else if (k in el && typeof v !== "string") el[k] = v;
    else el.setAttribute(k, v === true ? "" : v);
  }
  for (const c of children.flat(Infinity)) {
    if (c === null || c === undefined || c === false) continue;
    el.append(c instanceof Node ? c : document.createTextNode(String(c)));
  }
  return el;
}

export function svg(tag, attrs = {}, ...children) {
  const el = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [k, v] of Object.entries(attrs)) if (v !== undefined && v !== null) el.setAttribute(k, v);
  for (const c of children.flat()) if (c) el.append(c);
  return el;
}

export function icon(name, cls = "ico") {
  return h("ha-icon", { icon: name.startsWith("mdi:") ? name : `mdi:${name}`, class: cls });
}

export function debounce(fn, ms) {
  let t;
  return (...args) => {
    clearTimeout(t);
    t = setTimeout(() => fn(...args), ms);
  };
}

export function num(v) {
  if (v === null || v === undefined || v === "" || v === "unknown" || v === "unavailable") return null;
  const n = Number(v);
  return Number.isFinite(n) ? n : null;
}

export function fireEvent(node, type, detail = {}) {
  node.dispatchEvent(new CustomEvent(type, { detail, bubbles: true, composed: true }));
}

export function moreInfo(node, entityId) {
  if (entityId) fireEvent(node, "hass-more-info", { entityId });
}

// Sortable tables: a tap on a column head of the last header row sorts the
// body rows by that column (numbers by value, else text), a second tap the
// other way. Empty cells stay at the end. The choice is kept per ``key``, so a
// redraw keeps the order. A cell's ``data-v`` overrides its text.
const SORTS = new Map();

function cellValue(td) {
  if (!td) return null;
  const raw = td.dataset.v ?? td.textContent.trim();
  if (raw === "" || raw === "–" || raw === "-") return null;
  const num = Number(raw.replace(/\s/g, "").replace(/[−–]/g, "-").replace(/^±/, "").replace(/[^\d,.+-].*$/, "").replace(/\.(?=\d{3}\b)/g, "").replace(",", "."));
  return Number.isFinite(num) && /\d/.test(raw) ? num : raw.toLowerCase();
}

export function sortable(table, key) {
  const heads = table.tHead?.rows;
  const body = table.tBodies[0];
  if (!heads?.length || !body) return table;
  const row = heads[heads.length - 1];
  const apply = () => {
    const s = SORTS.get(key);
    [...row.cells].forEach((th, i) => {
      th.classList.add("sortable");
      th.classList.toggle("sorted", s?.col === i);
      th.dataset.dir = s?.col === i ? s.dir : "";
    });
    if (!s) return;
    const rows = [...body.rows];
    rows.sort((a, b) => {
      const x = cellValue(a.cells[s.col]);
      const y = cellValue(b.cells[s.col]);
      if (x === null || y === null) return (x === null) - (y === null);
      const c = typeof x === "number" && typeof y === "number" ? x - y : String(x).localeCompare(String(y));
      return s.dir === "asc" ? c : -c;
    });
    body.append(...rows);
  };
  [...row.cells].forEach((th, i) => th.addEventListener("click", (e) => {
    e.stopPropagation();
    const s = SORTS.get(key);
    const text = typeof cellValue(body.rows[0]?.cells[i]) !== "number";
    SORTS.set(key, { col: i, dir: s?.col === i ? (s.dir === "asc" ? "desc" : "asc") : text ? "asc" : "desc" });
    apply();
  }));
  apply();
  return table;
}

// Scroll positions of the scrolled boxes inside `root` (wide tables, chip
// rows, charts): a redraw replaces them, so each position is kept by the
// box's classes and its index among the boxes with those classes. Returns
// a function that restores them in the new content.
export function keepScroll(root) {
  if (!root) return () => {};
  const selector = (el) => (el.classList.length ? [...el.classList].map((c) => `.${CSS.escape(c)}`).join("") : el.tagName);
  const saved = [];
  for (const el of root.querySelectorAll("*")) {
    if (!el.scrollLeft && !el.scrollTop) continue;
    const sel = selector(el);
    saved.push({ sel, i: [...root.querySelectorAll(sel)].indexOf(el), left: el.scrollLeft, top: el.scrollTop });
  }
  return () => {
    for (const s of saved) {
      const el = root.querySelectorAll(s.sel)[s.i];
      if (!el) continue;
      el.scrollLeft = s.left;
      el.scrollTop = s.top;
    }
  };
}
