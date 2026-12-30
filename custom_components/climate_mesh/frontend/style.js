// Styles: only Home Assistant theme variables, so light and dark follow the theme.

// Settings categories as a tab bar on top instead of the sidebar.
const TABS = (r) => `
${r} { display: grid; grid-template-columns: auto minmax(0, 1fr); grid-template-rows: auto minmax(0, 1fr); }
${r} .st-cats { grid-column: 1 / -1; width: auto; display: flex; align-items: center; gap: 4px; overflow-x: auto; overflow-y: hidden;
  padding: 6px 8px; border-right: 0; border-bottom: 1px solid var(--cm-div); scrollbar-width: thin; }
${r}.flat .st-detail { grid-column: 1 / -1; }
${r} .st-title, ${r} .st-cat .sub, ${r} .st-layout .lbl, ${r} .st-group { display: none; }
${r} .st-cat.in-group { padding-left: 14px; }
${r} .st-cat { width: auto; flex: none; min-height: 44px; padding: 0 14px; gap: 8px; border-radius: 22px; white-space: nowrap; }
${r} .st-cat .ico { --mdc-icon-size: 20px; }
${r} .st-layout { position: sticky; right: 0; margin: 0 0 0 auto; width: 44px; padding: 0; justify-content: center; flex: none; background: var(--cm-bg); }
${r} .st-col { min-height: 0; }
`;

export const STYLE = `
:host {
  --cm-bg: var(--primary-background-color);
  --cm-card: var(--card-background-color, var(--ha-card-background, #fff));
  --cm-text: var(--primary-text-color);
  /* Secondary text a bit closer to the main text: the theme's own grey is hard to read. */
  --cm-sub: color-mix(in srgb, var(--secondary-text-color) 40%, var(--primary-text-color));
  --cm-div: var(--divider-color);
  --cm-accent: var(--primary-color);
  --cm-raised: color-mix(in srgb, var(--cm-card) 88%, var(--cm-text) 12%);
  --cm-hover: color-mix(in srgb, var(--cm-card) 82%, var(--cm-text) 18%);
  --cm-sel: color-mix(in srgb, var(--cm-card) 75%, var(--cm-accent) 25%);
  --cm-heat: var(--state-climate-heat-color, #ff8100);
  --cm-cool: var(--state-climate-cool-color, #2b9af9);
  --cm-ok: var(--success-color, #43a047);
  --cm-warn: var(--warning-color, #ffa600);
  --cm-bad: var(--error-color, #db4437);
  display: flex; flex-direction: column; height: 100vh; height: 100dvh; overflow: hidden;
  background: var(--cm-bg); color: var(--cm-text);
  font-family: var(--paper-font-body1_-_font-family, Roboto, system-ui, sans-serif); font-size: 14px;
  -webkit-tap-highlight-color: transparent;
}
* { box-sizing: border-box; }
button { font: inherit; color: inherit; cursor: pointer; }
.ico { flex: none; --mdc-icon-size: 20px; display: inline-flex; }
.muted { color: var(--cm-sub); }
.small { font-size: 12.5px; }
.grow { flex: 1; min-width: 0; }
.row { display: flex; align-items: center; gap: 8px; }
.empty { padding: 32px; color: var(--cm-sub); line-height: 1.5; }

header { flex: none; display: flex; align-items: center; gap: 8px; height: var(--header-height, 56px); padding: 0 8px; padding-left: max(8px, env(safe-area-inset-left));
  background: var(--app-header-background-color, var(--cm-card)); color: var(--app-header-text-color, var(--cm-text)); border-bottom: 1px solid var(--cm-div); }
.icon-btn { display: inline-flex; align-items: center; justify-content: center; width: 44px; height: 44px; border-radius: 50%; border: 0; background: transparent; flex: none; }
.icon-btn:hover { background: var(--cm-hover); }
.menu-btn { display: none; }
:host([narrow]) .menu-btn, :host([sidebar-hidden]) .menu-btn { display: inline-flex; }
.brand { display: flex; align-items: center; gap: 8px; font-size: 20px; padding-left: 8px; white-space: nowrap; }
.tabs { display: flex; align-self: stretch; margin-left: 8px; overflow-x: auto; scrollbar-width: none; }
.tabs::-webkit-scrollbar { display: none; }
.tab { flex: none; background: none; border: 0; border-bottom: 2px solid transparent; padding: 0 12px; min-width: 56px; color: inherit; opacity: .9; font-weight: 500; }
.tab.active { opacity: 1; border-bottom-color: currentColor; }
.tab .tico { display: none; --mdc-icon-size: 22px; }
@media (max-width: 560px) { .tab .tl { display: none; } .tab .tico { display: inline-flex; } .tab { min-width: 48px; padding: 0 10px; } }
:host([narrow]) .brand .name { display: none; }
:host([narrow]) header { gap: 4px; }
:host([narrow]) .brand { display: none; }
:host([narrow]) .tabs { margin-left: 0; }
:host([narrow]) .tab { padding: 0 8px; min-width: 44px; }
:host([narrow]) .outdoor { padding: 0 4px; }

main { flex: 1; min-height: 0; position: relative; }
.view { position: absolute; inset: 0; overflow-y: auto; overscroll-behavior: contain; -webkit-overflow-scrolling: touch;
  padding: 16px max(16px, env(safe-area-inset-right)) calc(24px + env(safe-area-inset-bottom)) max(16px, env(safe-area-inset-left)); }

/* Rooms */
.summary { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 8px; }
.chip { display: inline-flex; align-items: center; gap: 6px; min-height: 32px; padding: 0 12px; border-radius: 16px; border: 1px solid var(--cm-div); background: var(--cm-card); font-size: 13px; font-weight: 500; white-space: nowrap; }
.chip.act { min-height: 44px; color: var(--primary-color); }
.chip.heat { color: var(--cm-heat); }
.chip.cool { color: var(--cm-cool); }
.chip.warn { color: var(--cm-warn); }
.bl-chip { cursor: pointer; color: var(--primary-text-color); font: inherit; font-size: 13px; font-weight: 500; font-variant-numeric: tabular-nums; }
.bl-chip.plus { color: var(--cm-heat); }
.bl-chip.minus { color: var(--cm-cool); }
.bl-chip.active { border-color: var(--primary-color); }
.bl-chip .info { --mdc-icon-size: 16px; color: var(--cm-sub); }
.balance { display: flex; flex-direction: column; gap: 2px; width: 100%; max-width: 520px; margin: 8px 0; padding: 10px 14px; border-radius: 12px; border: 1px solid var(--cm-div); background: var(--cm-card); color: var(--primary-text-color); font: inherit; text-align: left; cursor: pointer; }
.bl-head { font-size: 13px; font-weight: 500; color: var(--cm-sub); text-transform: uppercase; letter-spacing: .6px; margin-bottom: 4px; }
.bl-row { display: flex; align-items: center; gap: 10px; min-height: 36px; }
.bl-row ha-icon { --mdc-icon-size: 20px; color: var(--cm-sub); }
.bl-row .txt { display: flex; flex-direction: column; flex: 1; min-width: 0; }
.bl-row .sub { font-size: 12px; color: var(--cm-sub); }
.bl-row .val { font-variant-numeric: tabular-nums; font-weight: 500; }
.bl-row.sum { border-top: 1px solid var(--cm-div); font-weight: 500; }
.bl-row.plus .val { color: var(--cm-heat); }
.bl-row.minus .val { color: var(--cm-cool); }
.bl-row.ok .val { color: var(--cm-ok); }
.bl-reason { font-size: 12px; color: var(--cm-sub); margin-top: 4px; }
.balance.wide { max-width: none; }
th.sortable { cursor: pointer; user-select: none; }
th.sortable::after { content: "↕"; opacity: .35; margin-left: 4px; font-size: 11px; }
th.sorted[data-dir="asc"]::after { content: "▲"; opacity: .9; }
th.sorted[data-dir="desc"]::after { content: "▼"; opacity: .9; }
.bl-cols { display: grid; grid-template-columns: 1fr minmax(200px, .8fr) 1fr; gap: 18px; align-items: start; }
.bl-col { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.bl-ctitle { font-size: 12px; font-weight: 500; color: var(--cm-sub); text-transform: uppercase; letter-spacing: .5px; padding-bottom: 4px; border-bottom: 1px solid var(--cm-div); }
.bl-mid { align-items: center; text-align: center; }
.bl-big { font-size: 28px; font-weight: 600; font-variant-numeric: tabular-nums; margin: 6px 0 4px; }
.bl-mid.plus .bl-big { color: var(--cm-heat); }
.bl-mid.minus .bl-big { color: var(--cm-cool); }
.bl-mid.ok .bl-big { color: var(--cm-ok); }
.bl-gauge { position: relative; width: 100%; height: 12px; border-radius: 6px; background: var(--cm-div); overflow: hidden; }
.bl-gauge .mid { position: absolute; left: 50%; top: 0; bottom: 0; width: 2px; margin-left: -1px; background: var(--cm-text); opacity: .6; }
.bl-gauge .bar { position: absolute; top: 0; bottom: 0; background: var(--cm-sub); }
.bl-gauge.plus .bar { background: var(--cm-heat); }
.bl-gauge.minus .bar { background: var(--cm-cool); }
.bl-gauge.ok .bar { background: var(--cm-ok); }
.bl-ends { display: flex; justify-content: space-between; width: 100%; color: var(--cm-sub); margin-top: 2px; }
@media (max-width: 760px) { .bl-cols { grid-template-columns: 1fr; } .bl-mid { order: 3; } }
.plans-seg { margin: 4px 0 12px; max-width: 420px; }
.plans-seg button { display: inline-flex; align-items: center; justify-content: center; gap: 6px; min-height: 44px; }
.heatv { color: var(--cm-heat); }
.coolv { color: var(--cm-cool); }
.floor { margin-top: 16px; }
.floor h2 { margin: 0 0 8px 4px; font-size: 13px; font-weight: 500; color: var(--cm-sub); text-transform: uppercase; letter-spacing: .6px; }
.grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(230px, 1fr)); gap: 12px; }
.tile { position: relative; display: flex; flex-direction: column; gap: 6px; text-align: left; padding: 12px 14px 12px 16px; min-height: 104px;
  border: 1px solid var(--cm-div); border-radius: var(--ha-card-border-radius, 12px); background: var(--cm-card); overflow: hidden; }
.tile::before { content: ""; position: absolute; left: 0; top: 0; bottom: 0; width: 4px; background: var(--edge, transparent); }
.tile:hover { border-color: var(--cm-sub); }
.tile.selected { border-color: var(--cm-accent); box-shadow: 0 0 0 1px var(--cm-accent); }
.tile.heating { --edge: var(--cm-heat); }
.tile.cooling { --edge: var(--cm-cool); }
.tile .top { display: flex; align-items: center; gap: 8px; }
.tile .name { flex: 1; min-width: 0; font-weight: 600; font-size: 15px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.tile .act { color: var(--cm-sub); }
.tile.heating .act { color: var(--cm-heat); }
.tile.cooling .act { color: var(--cm-cool); }
.tile .temps { display: flex; align-items: baseline; gap: 8px; }
.big { font-size: 28px; font-weight: 600; font-variant-numeric: tabular-nums; line-height: 1.1; }
.big.cold { color: var(--cm-cool); }
.big.warm { color: var(--cm-heat); }
.tile .target { color: var(--cm-sub); font-variant-numeric: tabular-nums; }
.tile .badges { display: flex; flex-wrap: wrap; gap: 6px 10px; color: var(--cm-sub); font-size: 12px; align-items: center; }
.badge { display: inline-flex; align-items: center; gap: 3px; --mdc-icon-size: 16px; }
.badge.warn { color: var(--cm-warn); }
.badge.bad { color: var(--cm-bad); }
.badge.on { color: var(--cm-accent); }
.dot { width: 8px; height: 8px; border-radius: 50%; display: inline-block; background: var(--c, var(--cm-sub)); }
.lvl-good { --c: var(--cm-ok); }
.lvl-moderate { --c: var(--cm-warn); }
.lvl-poor { --c: color-mix(in srgb, var(--cm-warn) 50%, var(--cm-bad)); }
.lvl-critical { --c: var(--cm-bad); }

/* Network */
.net { position: relative; margin: 0 auto; }
.net svg { position: absolute; left: 0; top: 0; overflow: visible; pointer-events: none; }
.net path { fill: none; stroke-linecap: round; stroke-linejoin: round; }
.net .open { stroke: var(--cm-accent); stroke-width: 2.5; }
.net .closed { stroke: var(--cm-sub); stroke-width: 1.5; stroke-dasharray: 4 5; opacity: .7; }
.net .bus { stroke: var(--cm-div); stroke-width: 1.5; }
.net .flabel.tl { display: flex; align-items: center; gap: 8px; height: 22px; }
.net .flabel.tl::after { content: ""; flex: 1; height: 1px; background: var(--cm-div); }
.net .flabel { position: absolute; left: 0; font-size: 12px; font-weight: 500; color: var(--cm-sub); text-transform: uppercase; letter-spacing: .6px; }
.node { position: absolute; display: flex; flex-direction: column; justify-content: center; gap: 2px; padding: 6px 10px; text-align: left;
  border: 1px solid var(--cm-div); border-radius: 10px; background: var(--cm-card); box-shadow: 0 1px 2px rgba(0,0,0,.12); overflow: hidden; }
.node::before { content: ""; position: absolute; left: 0; top: 0; bottom: 0; width: 4px; background: var(--edge, transparent); }
.node.heating { --edge: var(--cm-heat); }
.node.cooling { --edge: var(--cm-cool); }
.node.selected { border-color: var(--cm-accent); box-shadow: 0 0 0 1px var(--cm-accent); }
.node .nname { font-weight: 600; font-size: 13px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.node .nval { display: flex; align-items: center; gap: 6px; font-variant-numeric: tabular-nums; font-size: 15px; font-weight: 600; --mdc-icon-size: 16px; }
.node .nval .cold { color: var(--cm-cool); }
.node .nval .warm { color: var(--cm-heat); }
.node .nval .ico { color: var(--cm-sub); }
.node.draught { outline: 2px dashed var(--cm-warn); outline-offset: 2px; }
.legend { display: flex; gap: 18px; flex-wrap: wrap; font-size: 12px; color: var(--cm-sub); margin-bottom: 12px; }
.legend i { display: inline-block; width: 22px; height: 0; margin-right: 6px; vertical-align: middle; border-top: 2.5px solid var(--cm-accent); }
.flows { position: absolute; inset: 0; pointer-events: none; }
.fdot { position: absolute; left: 0; top: 0; width: 7px; height: 7px; margin: -3.5px 0 0 -3.5px; border-radius: 50%; offset-rotate: 0deg; offset-anchor: center;
  animation-name: cm-flow; animation-timing-function: linear; animation-iteration-count: infinite; }
.fdot.heat { background: var(--cm-heat); box-shadow: 0 0 6px var(--cm-heat); }
.fdot.cool { background: var(--cm-cool); box-shadow: 0 0 6px var(--cm-cool); }
@keyframes cm-flow { from { offset-distance: 0%; } to { offset-distance: 100%; } }
/* Heat-load editor (desktop) */
.st.hl .st-tree { width: 290px; }
.st.hl .st-inner { max-width: 1280px; }
.st.hl .st-node .pct { color: var(--cm-sub); }
.st.hl .st-node.active .pct { color: inherit; }
.hl-inline { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.num input.text.short { width: 110px; }
.num input.text.tiny { width: 60px; min-height: 36px; font-size: 14px; padding: 0 6px; }
.hl-table { width: 100%; border-collapse: collapse; font-size: 14px; font-variant-numeric: tabular-nums; }
.hl-table th { text-align: left; font-weight: 500; font-size: 12px; color: var(--cm-sub); padding: 8px 8px 6px; border-bottom: 1px solid var(--cm-div); }
.hl-table td { padding: 6px 8px; border-bottom: 1px solid var(--cm-div); }
.hl-table .n { text-align: right; white-space: nowrap; }
.hl-table tfoot td { font-weight: 600; border-bottom: 0; }
.hl-table tr.click { cursor: pointer; }
.hl-tools { display: flex; justify-content: flex-end; margin-bottom: 4px; }
.hl-scroll { overflow-x: auto; -webkit-overflow-scrolling: touch; }
/* The first column (the room or device) stays while the rest scrolls sideways. */
.hl-scroll > table > * > tr > :first-child:not([colspan]) { position: sticky; left: 0; z-index: 1; background: var(--cm-card); }
.hl-scroll > table > * > tr > :first-child:not([colspan])::after { content: ""; position: absolute; top: 0; right: 0; bottom: 0; width: 1px; background: var(--cm-div); }
.hl-ov th, .hl-ov td { padding-left: 6px; padding-right: 6px; }
.hl-zones .hl-ov { width: auto; min-width: 60%; }
.cop-bands { width: auto; min-width: 50%; margin-top: 8px; }
.cop-bands th { text-align: left; }
.cop-bands th.n, .cop-bands td.n { text-align: right; }
.fc-chart { margin: 8px 0 4px; }
.fc-legend { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.fc-key { display: inline-block; width: 14px; height: 8px; border-radius: 2px; margin-left: 8px; }
.fc-key.bar { background: var(--cm-heat); opacity: .75; }
.fc-key.line { height: 2px; background: var(--primary-color); }
.fc-key.dash { height: 0; border-top: 2px dashed var(--cm-heat); border-radius: 0; }
.fc-key.sugg { height: 0; border-top: 2px dotted var(--success-color, #43a047); border-radius: 0; }
.fc-key.dot { width: 10px; height: 10px; border-radius: 50%; background: var(--primary-color); }
.hy-verdict { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin: 10px 0; }
.df-events { display: flex; gap: 6px; flex-wrap: wrap; margin-top: 4px; }
.hy-tags { display: flex; gap: 4px; flex-wrap: wrap; margin-top: 2px; }
.hy-tags .pill { height: 18px; font-size: 11px; padding: 0 6px; }
.hy-sub { margin: 16px 0 4px; font-weight: 500; }
.hy-views { margin: 8px 0; }
.hy-tiles { display: grid; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); gap: 10px; margin-top: 14px; }
.hy-tile { border: 1px solid var(--cm-div); border-radius: 12px; padding: 10px 12px; background: var(--cm-card); display: flex; flex-direction: column; gap: 4px; min-width: 0; }
.hy-tile h4 { margin: 0; font-size: 14px; font-weight: 600; }
.hy-tile .hy-verdict { margin: 4px 0; }
.adv-btn { position: relative; }
:host([narrow]) .adv-btn { display: none; }
.summary .chip.bad { color: var(--cm-bad); }
.tbadge { position: absolute; top: 4px; right: 2px; min-width: 16px; height: 16px; padding: 0 4px; border-radius: 8px; background: var(--cm-warn); color: #fff; font-size: 11px; line-height: 16px; text-align: center; box-sizing: border-box; }
.tbadge[hidden] { display: none; }
.adv-view { max-width: 820px; margin: 0 auto; padding: 0 0 24px; }
.adv-head { display: flex; align-items: center; gap: 8px; }
.adv-list { display: flex; flex-direction: column; gap: 8px; }
.adv-item { display: flex; flex-wrap: wrap; align-items: flex-start; gap: 12px; padding: 12px; border-radius: 12px; background: var(--cm-card); border-left: 4px solid var(--cm-div); }
.adv-item.bad { border-left-color: var(--cm-bad); }
.adv-item.warn { border-left-color: var(--cm-warn); }
.adv-item > .grow { flex: 1 1 240px; min-width: 0; }
.adv-item .adv-ico { color: var(--cm-sub); margin-top: 2px; }
.adv-item.bad .adv-ico { color: var(--cm-bad); }
.adv-item.warn .adv-ico { color: var(--cm-warn); }
.adv-item .chip { min-height: 44px; }
.adv-title { font-weight: 500; }
.adv-reason { margin: 2px 0; overflow-wrap: anywhere; }
.adv-ok { display: flex; align-items: center; gap: 8px; padding: 16px; border-radius: 12px; background: var(--cm-card); color: var(--cm-ok); }
.fc-rooms { width: auto; min-width: 50%; margin-top: 8px; }
.fc-rooms th { text-align: left; }
.fc-rooms th.n, .fc-rooms td.n { text-align: right; }
.rad-list { width: 100%; }
.rad-list th { text-align: left; }
.rad-list th.n, .rad-list td.n { text-align: right; white-space: nowrap; }
.rad-list tfoot td { border-top: 1px solid var(--cm-div); }
.rad-list tr.sub-row td { padding-top: 0; font-size: 0.92em; }
.st-kv { display: flex; justify-content: space-between; gap: 12px; padding: 6px 0; min-height: 32px; align-items: center; border-bottom: 1px solid var(--cm-div); }
.st-kv:last-child { border-bottom: none; }
.rad-list a.link { cursor: pointer; color: var(--primary-color); }
.rad-list.edit td { padding: 2px 4px; vertical-align: middle; }
.rad-list.edit select.text.tiny { width: auto; max-width: 170px; min-height: 36px; font-size: 14px; padding: 0 6px; }
.rad-list.edit input.text.short { width: 84px; min-height: 36px; font-size: 14px; padding: 0 6px; }
.rad-list.edit input.text.tiny { width: 64px; min-height: 36px; font-size: 14px; padding: 0 6px; }
.hl-ov th.grp { text-align: center; font-size: 11px; letter-spacing: .5px; text-transform: uppercase; border-bottom: 2px solid var(--cm-div); padding-bottom: 4px; --mdc-icon-size: 14px; }
.hl-ov th.grp .ico { margin-right: 4px; vertical-align: -2px; }
.hl-ov th.grp.calc { color: var(--cm-sub); border-bottom-color: var(--cm-sub); }
.hl-ov th.grp.meas { color: var(--cm-accent); border-bottom-color: var(--cm-accent); }
.hl-ov th.grp.dev { color: var(--cm-text); border-bottom-color: var(--cm-text); }
.hl-ov td.meas { color: var(--cm-accent); }
.hl-ov td.meas.muted { color: var(--cm-sub); }
.hl-ov th .thsub { display: block; font-size: 11px; font-weight: 400; white-space: nowrap; }
.hl-ov th.grp.hk { color: var(--cm-sub); border-bottom-color: var(--cm-sub); }
.st-note.warn { background: color-mix(in srgb, var(--cm-warn) 14%, var(--cm-card)); }
.st-note.warn > .ico { color: var(--cm-warn); }
.st-note.warn > .grow { flex: 1 1 320px; }
.list .item:disabled { opacity: .5; cursor: default; }
.st-node .warnmark { display: inline-flex; color: var(--cm-warn); --mdc-icon-size: 16px; }
.hl-ov .gs { border-left: 1px solid var(--cm-div); }
.hl-ov td.dev.under { color: var(--cm-cool, #039be5); }
.hl-ov td.dev.over { color: var(--cm-heat, #ff8a00); }
.hl-ov tr.floor td { padding: 14px 8px 4px; font-size: 11px; font-weight: 500; letter-spacing: .6px; text-transform: uppercase; color: var(--cm-sub); }
.hl-ov tr.sub td { font-weight: 500; color: var(--cm-sub); border-bottom: 1px solid var(--cm-div); }
.hl-ov tr.sub td.meas, .hl-ov tr.total td.meas { color: var(--cm-accent); }
.hl-table tr.click:hover { background: var(--cm-hover); }
.hl-table select.text { min-height: 36px; font-size: 14px; }
.hl-result { display: flex; gap: 24px; padding: 12px 0 4px; color: var(--cm-sub); }
.hl-result b { color: var(--cm-text); font-size: 18px; margin-left: 6px; }
.hl-summary { padding: 16px; display: flex; flex-direction: column; gap: 14px; }
.hl-big { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 16px; }
.hl-big .big { font-size: 28px; font-weight: 500; font-variant-numeric: tabular-nums; margin: 2px 0; }
.hl-bars { display: flex; flex-direction: column; gap: 4px; }
.hl-bar { display: grid; grid-template-columns: 180px 1fr 70px; gap: 10px; align-items: center; font-size: 13px; }
.hl-bar .lbl { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.hl-bar .track { height: 8px; border-radius: 4px; background: var(--cm-raised); overflow: hidden; }
.hl-bar .track i { display: block; height: 100%; background: var(--cm-heat, #ff8a00); }
.hl-bar .track i.vent { background: var(--cm-accent); }
.hl-bar .n { text-align: right; font-variant-numeric: tabular-nums; }
.hl-els { display: flex; flex-direction: column; margin: 4px 0 10px; overflow-x: auto; }
/* Rows keep their columns (sum of the .hl-el minimums) and scroll together when narrower. */
.hl-els > * { box-sizing: border-box; min-width: 854px; }
.hl-els > .hl-wall { min-width: 880px; }
.hl-el { display: grid; grid-template-columns: minmax(120px, 1.4fr) minmax(64px, .8fr) 272px minmax(150px, 1.4fr) minmax(76px, .7fr) 104px 32px;
  gap: 6px; align-items: center; padding: 6px 0; border-bottom: 1px solid var(--cm-div); }
.ms-checks { display: flex; flex-direction: column; gap: 4px; padding: 6px 0 10px; font-size: 13px; }
.ms-check { display: flex; align-items: center; gap: 8px; --mdc-icon-size: 18px; }
.lr-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(180px, 1fr)); gap: 10px; margin: 12px 0; }
.lr-val { display: flex; flex-direction: column; gap: 3px; border: 1px solid var(--cm-div); border-radius: 12px; padding: 10px 12px; background: var(--cm-card); min-width: 0; }
.lr-val > .muted.small:first-child { font-weight: 500; text-transform: uppercase; letter-spacing: .4px; font-size: 11.5px; }
.lr-val b { font-size: 20px; font-weight: 600; font-variant-numeric: tabular-nums; }
.ms-check.ok ha-icon { color: var(--cm-ok); }
.ms-check.warn ha-icon { color: var(--cm-warn); }
.ms-check.bad ha-icon { color: var(--cm-bad); }
.ms-status { display: flex; flex-direction: column; gap: 8px; padding: 8px 0; }
.ms-status .row { display: flex; align-items: center; gap: 8px; }
.ms-track { display: block; height: 8px; border-radius: 4px; background: var(--cm-raised); overflow: hidden; }
.ms-track i { display: block; height: 100%; background: var(--cm-accent); }
.ms-result { display: flex; flex-direction: column; gap: 10px; padding: 8px 0; }
.ms-h { margin: 14px 0 4px; font-size: 12px; font-weight: 500; color: var(--cm-sub); text-transform: uppercase; letter-spacing: .6px; }
.hl-addopen { display: flex; align-items: center; gap: 6px; padding: 6px 0 2px 18px; color: var(--cm-sub); --mdc-icon-size: 18px; }
.hl-addopen select.hl-addsel { min-height: 36px; font-size: 13px; max-width: 320px; }
.hl-view { margin: 4px 0 8px; }
.lg-filters { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-bottom: 8px; }
.lg-filters select, .lg-filters input { min-height: 44px; }
.lg-text { flex: 1 1 160px; }
.lg-filters .segment button { white-space: nowrap; }
.lg-sep { width: 1px; align-self: stretch; background: var(--divider-color); margin: 0 4px; }
.lg-day { margin: 14px 0 4px; color: var(--cm-sub); font-weight: 500; }
.lg-entry { border-bottom: 1px solid var(--divider-color); padding: 2px 0 8px; }
.lg-head { display: flex; align-items: center; gap: 10px; width: 100%; min-height: 44px; background: none; border: 0; padding: 4px 0; color: inherit; font: inherit; text-align: left; cursor: pointer; }
.lg-time { font-variant-numeric: tabular-nums; color: var(--cm-sub); min-width: 3.2em; }
.lg-main { display: flex; flex-direction: column; min-width: 0; }
.lg-title { font-weight: 500; }
.lg-change { font-size: 13px; color: var(--cm-sub); overflow-wrap: anywhere; }
.lg-reason { font-size: 13px; padding-left: calc(3.2em + 44px); overflow-wrap: anywhere; }
.lg-detail { padding: 6px 0 0 calc(3.2em + 44px); display: grid; gap: 4px; }
.lg-vals { display: flex; flex-wrap: wrap; gap: 4px 14px; }
.pill.lg-active { background: color-mix(in srgb, var(--cm-heat) 20%, transparent); }
.pill.lg-user { background: color-mix(in srgb, var(--cm-warn) 25%, transparent); }
.lg-chart { width: 100%; margin: 6px 0 2px; }
.lg-legend { display: flex; flex-wrap: wrap; gap: 4px 14px; margin-bottom: 6px; color: var(--cm-sub); }
.lg-key { display: inline-block; width: 14px; height: 3px; border-radius: 2px; vertical-align: middle; margin-right: 5px; }
.lg-key.mark { width: 2px; height: 12px; background: var(--cm-heat); }
.lg-more, .lg-open { margin-top: 8px; min-height: 44px; }
@media (max-width: 600px) { .lg-reason, .lg-detail { padding-left: 0; } }
.hf-chart { width: 100%; overflow-x: auto; padding: 4px 0; }
.hf-chart path { transition: stroke-opacity .15s; }
.hf-chart path:hover { stroke-opacity: .7; }
.pp-run { border: 1px solid var(--cm-div); border-radius: 10px; padding: 8px 10px; margin: 8px 0; display: flex; flex-direction: column; gap: 4px; }
.pp-run .chips { display: flex; flex-wrap: wrap; gap: 6px; }
.pp-run .chip.on { background: var(--cm-sel); color: var(--cm-accent); border-color: var(--cm-accent); }
.hl-view .chip.on { background: var(--cm-sel); color: var(--cm-accent); border-color: var(--cm-accent); }
/* Floor plan (plan.js) */
.pl-view { --hm-cold: #2370cd; --hm-hot: #ec4647; --hm-mid: color-mix(in oklab, var(--cm-card) 86%, var(--cm-text) 14%);
  border: 1px solid var(--cm-div); border-radius: 12px; background: var(--cm-card); margin: 10px 0; overflow: hidden; }
.pl-view .pl-svg { display: block; width: 100%; height: auto; max-height: 70vh; }
.pl-dots circle { fill: #ff8a2e; pointer-events: none; }
/* Main tab "Floor plan" (floorplan.js, house3d.js) */
.fp { max-width: 1100px; margin: 0 auto; padding-bottom: 24px; }
.fp-ctl { display: flex; flex-direction: column; gap: 8px; }
.fp-row { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
.fp-row .segment { flex: none; max-width: 100%; overflow-x: auto; scrollbar-width: none; }
.fp-row .segment button { flex: none; padding: 0 12px; white-space: nowrap; }
.fp-chip { min-height: 44px; border-radius: 22px; color: var(--cm-sub); }
.fp-chip.on { background: var(--cm-sel); color: var(--cm-accent); border-color: var(--cm-accent); }
.fp-stage.pl-view .pl-svg { max-height: calc(100vh - 260px); min-height: 240px; }
.fp-3d { position: relative; height: min(68vh, 680px); min-height: 300px; margin: 10px 0; border: 1px solid var(--cm-div); border-radius: 12px; overflow: hidden;
  background: radial-gradient(ellipse at 50% 30%, color-mix(in oklab, var(--cm-card) 85%, var(--cm-text) 15%), var(--cm-card)); }
.h3-canvas { position: absolute; inset: 0; width: 100%; height: 100%; touch-action: none; cursor: grab; }
.h3-canvas:active { cursor: grabbing; }
.h3-tags { position: absolute; inset: 0; pointer-events: none; overflow: hidden; }
.h3-tag { position: absolute; transform: translate(-50%, -50%); text-align: center; font-size: 12px; line-height: 1.25; color: var(--cm-text);
  text-shadow: 0 0 3px var(--cm-card), 0 0 3px var(--cm-card), 0 0 6px var(--cm-card); white-space: nowrap; }
.fp-foot { display: flex; flex-direction: column; gap: 6px; }
.fp-cut { margin: 10px 0; }
.sc-ctl { display: flex; gap: 12px; align-items: center; }
.sc-mapbox { flex: none; width: 120px; }
.sc-map { display: block; width: 100%; height: auto; max-height: 150px; cursor: crosshair; }
.sc-map-r { fill: color-mix(in oklab, var(--cm-card) 75%, var(--cm-text) 25%); stroke: color-mix(in oklab, var(--cm-card) 75%, var(--cm-text) 25%); }
.sc-map-l { stroke: #ec4647; stroke-width: 12; }
.sc-slide { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 6px; }
.sc-row { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.sc-pos { font-variant-numeric: tabular-nums; color: var(--cm-sub); font-size: 13px; }
.sc-range { width: 100%; height: 44px; margin: 0; accent-color: var(--cm-accent); }
.sc-view .sc-svg { max-height: calc(100vh - 330px); min-height: 220px; }
.sc-slab { fill: color-mix(in oklab, var(--cm-card) 60%, var(--cm-text) 40%); }
.sc-roof { fill: #b8653f; stroke: #6b3a24; stroke-width: 3; }
.sc-ground { stroke: var(--cm-sub); stroke-width: 4; stroke-dasharray: 18 10; }
.fp-empty { display: flex; flex-direction: column; align-items: center; gap: 12px; text-align: center; }
.pl-view.room .pl-svg { max-height: 380px; }
.pl-wall { fill: color-mix(in oklab, var(--cm-card) 45%, var(--cm-text) 55%); }
.pl-space { fill: color-mix(in oklab, var(--cm-card) 94%, var(--cm-text) 6%); }
.pl-space-t { fill: var(--cm-sub); text-anchor: middle; pointer-events: none; }
.pl-room[role=button] { cursor: pointer; }
.pl-room[role=button]:hover rect, .pl-room:focus-visible rect { filter: brightness(.92); }
.pl-room:focus { outline: none; }
.pl-room.on rect { stroke: var(--cm-accent) !important; stroke-width: 5; }
.pl-op { stroke: color-mix(in oklab, var(--cm-card) 45%, var(--cm-text) 55%); stroke-width: 2; }
.pl-op.window { fill: #4b9ccc; }
.pl-furn { pointer-events: none; }
.pl-furn rect, .pl-furn circle, .pl-furn ellipse, .pl-furn path { fill: color-mix(in oklab, var(--cm-card) 72%, transparent); stroke: color-mix(in oklab, var(--cm-text) 55%, transparent); stroke-width: 1.5; vector-effect: non-scaling-stroke; }
.pl-furn line { stroke: color-mix(in oklab, var(--cm-text) 45%, transparent); stroke-width: 1.2; vector-effect: non-scaling-stroke; }
.pl-furn.kitchen_wall rect, .pl-furn.kitchen_wall_corner path, .pl-furn.boiler rect, .pl-furn.rug rect { fill: none; }
.pl-furn.stairs path { fill: color-mix(in oklab, var(--cm-card) 60%, var(--cm-text) 10%); }
.pl-furn.stairs path.open { fill: color-mix(in oklab, var(--cm-card) 80%, transparent); }
.pl-furn.stairs path.under { stroke-dasharray: 6 4; }
.pl-furn.stairs line.rail { stroke: var(--cm-text); stroke-width: 3; }
.pl-furn.stairs .walk { fill: none; stroke: var(--primary-color); stroke-width: 1.5; vector-effect: non-scaling-stroke; }
.pl-furn.stairs circle.walk-start { fill: var(--primary-color); stroke: none; }
.le-part { display: flex; flex-direction: column; gap: 8px; padding: 10px; border: 1px solid var(--cm-div); border-radius: 12px; }
.le-part .le-row .le-val { flex: 1; min-width: 90px; }
.le-part select.le-select { min-height: 44px; }
.pl-furn rect.solid { fill: color-mix(in oklab, var(--cm-text) 70%, transparent); }
.pl-furn.on rect, .pl-furn.on circle, .pl-furn.on ellipse, .pl-furn.on path { stroke: var(--primary-color); stroke-width: 2.5; }
.le-furn-type { max-width: 200px; }
.le-under { pointer-events: none; }
.le-calib { fill: var(--accent-color, #ff9800); stroke: var(--accent-color, #ff9800); stroke-width: 3; vector-effect: non-scaling-stroke; }
.le-file { max-width: 100%; }
.le-file-btn { position: relative; overflow: hidden; cursor: pointer; }
.le-file-btn input { position: absolute; inset: 0; opacity: 0; cursor: pointer; }
.pl-op.door { fill: #b57a45; }
/* Plan editor (heat-load editor, iPad) */
.le-ctl { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.le-ctl .segment button { flex: none; padding: 0 16px; }
.le-view .pl-svg { max-height: 62vh; min-height: 280px; touch-action: none; user-select: none; -webkit-user-select: none; }
.le-svg.tool-select { cursor: default; }
.le-svg.tool-room { cursor: crosshair; }
.le-svg.tool-window, .le-svg.tool-door { cursor: copy; }
.le-svg [data-op] { cursor: ew-resize; }
.le-tools button { display: inline-flex; align-items: center; gap: 6px; min-height: 44px; }
.le-zoom { display: flex; align-items: center; gap: 4px; }
.le-zoom .icon-btn { min-width: 44px; min-height: 44px; }
.le-compass { display: inline-flex; transition: transform .2s; }
.le-new { fill: color-mix(in oklab, var(--cm-accent) 22%, transparent); stroke: var(--cm-accent); stroke-width: 3; stroke-dasharray: 10 6; pointer-events: none; }
.le-new.op { fill: var(--cm-accent); stroke: none; opacity: .75; }
.le-drag { stroke: var(--cm-accent); stroke-width: 6; stroke-linecap: round; pointer-events: none; }
.le-ghost { pointer-events: none; }
.pl-op.on { stroke: var(--cm-accent); stroke-width: 5; }
.le-lab.outer .bg { fill: var(--cm-card); }
.le-select { min-height: 44px; }
.le-actions .le-del { margin-right: auto; }
@media (max-width: 1100px) { .le-tool-name { display: none; } }
.le-owner rect { fill: var(--hm-mid); stroke: none; }
.le-owner.space rect { fill: color-mix(in oklab, var(--cm-card) 94%, var(--cm-text) 6%); }
.le-owner[role=button] { cursor: pointer; }
.le-owner.on rect { fill: var(--cm-sel); stroke: var(--cm-accent); stroke-width: 4; }
.le-owner.moved rect { fill: color-mix(in oklab, var(--cm-warn) 22%, var(--hm-mid)); }
.le-owner.on.moved rect { fill: color-mix(in oklab, var(--cm-warn) 22%, var(--cm-sel)); }
.le-owner:focus { outline: none; }
.le-was { fill: none; stroke: var(--cm-text); stroke-width: 2; stroke-dasharray: 8 6; opacity: .55; pointer-events: none; }
.le-lock { stroke: var(--cm-ok); stroke-width: 7; stroke-linecap: round; pointer-events: none; }
.pl-op.fixed { stroke: var(--cm-ok); stroke-width: 4; }
.le-dimline { stroke: var(--cm-sub); stroke-width: 2; pointer-events: none; }
.le-dimline.op { stroke-dasharray: 6 4; }
.le-dimline.sure { stroke: var(--cm-ok); }
.le-dimline.on { stroke: var(--cm-accent); stroke-width: 3; }
.le-lab text { font: 600 14px var(--cm-font, system-ui, sans-serif); text-anchor: middle; fill: var(--cm-text); pointer-events: none; }
.le-lab .bg { fill: var(--cm-card); stroke: var(--cm-div); stroke-width: 1; }
.le-lab .hit { fill: transparent; }
.le-lab[role=button] { cursor: pointer; }
.le-lab.name .bg { fill: transparent; stroke: none; }
.le-lab.name text { font-weight: 500; fill: var(--cm-sub); }
.le-lab.sure .bg { stroke: var(--cm-ok); stroke-width: 2; }
.le-lab.sure text { fill: var(--cm-ok); }
.le-lab.on .bg { fill: var(--cm-sel); stroke: var(--cm-accent); stroke-width: 2; }
.le-lab:focus { outline: none; }
.le-lab:focus-visible .bg { stroke: var(--cm-accent); stroke-width: 3; }
.le-list { display: flex; flex-direction: column; gap: 8px; }
.le-list .chips { display: flex; flex-wrap: wrap; gap: 8px; }
.le-item { min-height: 44px; }
.le-item.sure { border-color: var(--cm-ok); }
/* Wide: the sheet has a column of its own that is always there, so the
   drawing never moves when one opens or closes. Narrower: a bottom sheet. */
.le-work { display: grid; grid-template-columns: minmax(0, 1fr) 360px; gap: 16px; align-items: start; }
.le-main { min-width: 0; display: flex; flex-direction: column; gap: 12px; }
.le-sheet { position: sticky; top: 0; z-index: 3; display: flex; flex-direction: column; gap: 12px; padding: 14px 16px;
  background: var(--cm-card); border: 1px solid var(--cm-div); border-radius: 16px; box-shadow: 0 4px 20px rgba(0,0,0,.14); max-height: calc(100vh - 140px); overflow: auto; }
.le-sheet.le-idle { box-shadow: none; border-style: dashed; background: transparent; flex-direction: row; align-items: center; gap: 10px; }
.le-sheet .le-row .segment { min-width: 100%; }
@media (max-width: 1099px) {
  .le-work { display: block; }
  .le-sheet { position: fixed; left: 0; right: 0; top: auto; bottom: 0; border-radius: 16px 16px 0 0; box-shadow: 0 -6px 24px rgba(0,0,0,.18);
    padding-bottom: calc(14px + env(safe-area-inset-bottom)); max-height: 55vh; z-index: 6; }
  .le-sheet.le-idle { display: none; }
  .le-sheet .le-row .segment { min-width: 260px; }
}
.le-sh-head { display: flex; align-items: center; gap: 8px; font-size: 1.05em; }
.le-row { display: flex; align-items: flex-end; gap: 12px; flex-wrap: wrap; }
.le-row .segment { flex: 1; }
.le-val { display: flex; flex-direction: column; gap: 4px; }
.le-val .num { display: flex; align-items: center; gap: 6px; }
.le-input { width: 7.5em; min-height: 44px; font-size: 1.3em; text-align: right; }
.le-locks { display: flex; flex-wrap: wrap; gap: 8px; }
.le-locks .chip { min-height: 44px; }
.le-locks .chip.on { background: color-mix(in oklab, var(--cm-ok) 16%, var(--cm-card)); color: var(--cm-ok); border-color: var(--cm-ok); }
.le-warn ul, .le-changes ul { margin: 4px 0 0; padding-left: 18px; }
.le-warn { color: var(--cm-bad); }
.le-changes li { margin: 2px 0; }
.le-changes li.le-big { color: var(--cm-warn); font-weight: 600; }
.le-areas { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 8px; }
.le-areas .chip { min-height: 44px; }
.le-actions { display: flex; flex-wrap: wrap; justify-content: flex-end; gap: 10px; }
.le-actions .chip { min-height: 48px; padding: 0 20px; }
.le-actions .chip.warn { background: color-mix(in oklab, var(--cm-bad) 14%, var(--cm-card)); color: var(--cm-bad); border-color: var(--cm-bad); }
.pl-t { fill: var(--cm-text); text-anchor: middle; pointer-events: none; paint-order: stroke; stroke: var(--hm-mid); stroke-width: 5px; stroke-linejoin: round; }
.pl-t.b { font-weight: 600; }
.pl-t.sub { fill: var(--cm-sub); }
.pl-flow { pointer-events: none; }
.pl-flow line { stroke: var(--cm-text); stroke-linecap: round; opacity: .8; }
.pl-flow path { fill: var(--cm-text); opacity: .8; }
.pl-flow-t { fill: var(--cm-text); font-weight: 600; paint-order: stroke; stroke: var(--cm-card); stroke-width: 6px; stroke-linejoin: round; }
.pl-north { fill: var(--cm-text); }
.pl-ctl { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-top: 8px; }
.pl-ctl .chip.on { background: var(--cm-sel); color: var(--cm-accent); border-color: var(--cm-accent); }
.pl-legend { display: flex; align-items: center; gap: 8px; font-size: 12px; flex-wrap: wrap; }
.pl-legend i { --hm-cold: #2370cd; --hm-hot: #ec4647; --hm-mid: color-mix(in oklab, var(--cm-card) 86%, var(--cm-text) 14%);
  display: block; width: 160px; height: 10px; border-radius: 5px; }
.pl-legend i.temp { background: linear-gradient(90deg, var(--hm-cold), var(--hm-mid), var(--hm-hot)); }
.pl-mould { stroke: none; pointer-events: auto; }
.pl-mould-c { stroke: var(--cm-card); stroke-width: 3px; }
.pl-ml { display: inline-flex; align-items: center; gap: 4px; }
.pl-ml b { width: 12px; height: 12px; border-radius: 3px; display: inline-block; }
.pl-legend i.loss { background: linear-gradient(90deg, var(--hm-mid), var(--hm-hot)); }
.pl-floors { margin-top: 12px; }
.pl-floors summary { min-height: 44px; display: flex; align-items: center; cursor: pointer; font-weight: 600; }
.pl-floor { display: flex; align-items: center; gap: 8px; padding: 4px 0; border-bottom: 1px solid var(--cm-div); }
.pl-floor input.text { max-width: 220px; }
.pl-roof .pl-floor { flex-wrap: wrap; }
.pl-fid { width: 40px; }
.pl-rects { display: flex; flex-direction: column; gap: 4px; margin: 8px 0; }
.pl-rect { display: grid; grid-template-columns: repeat(4, 124px) 32px; gap: 8px; align-items: center; }
.pl-rect.head { font-size: 12px; color: var(--cm-sub); }
.pl-rect .num input.text.short { width: 84px; }
.pl-sub { margin: 14px 0 2px; }
.hl-side { width: auto; min-height: 36px; font-size: 13px; }
.hl-wall { border: 1px solid var(--cm-div); border-radius: 12px; margin: 0 0 14px; background: color-mix(in srgb, var(--cm-card) 95%, var(--cm-text) 5%); }
.hl-wall-h { display: flex; align-items: center; gap: 8px; padding: 2px 12px 2px 4px; }
.hl-wall-t { display: flex; align-items: center; gap: 8px; flex: 1; min-height: 44px; border: 0; background: none; color: inherit;
  font: inherit; text-align: left; padding: 0 8px; cursor: pointer; --mdc-icon-size: 20px; min-width: 0; }
span.hl-wall-t { cursor: default; }
.hl-wall-t .muted { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.hl-wall-loss { font-variant-numeric: tabular-nums; font-size: 14px; white-space: nowrap; }
.hl-wall-b { padding: 0 12px 10px; border-top: 1px solid var(--cm-div); }
.hl-wall-b .hl-el:last-of-type { border-bottom: 0; }
.hl-els.kind .hl-el.inner > select:first-child { margin-left: 0; width: 100%; }
.hl-el.head { font-size: 12px; color: var(--cm-sub); padding: 4px 0; }
.hl-el.inner > select:first-child { margin-left: 18px; width: calc(100% - 18px); }
.hl-el select.text, .hl-el input.text { min-height: 36px; font-size: 14px; width: 100%; min-width: 0; }
.hl-el .num { gap: 4px; }
.hl-dims { display: flex; align-items: center; gap: 4px; color: var(--cm-sub); font-size: 13px; white-space: nowrap; }
.hl-el .hl-dims input.text, .hl-el .hl-adj input.text { width: 56px; }
.hl-el .hl-dims .num:first-child input.text.short { width: 90px; }
.hl-dims .num input.text.short { width: 90px; }
.hl-dims .mini, .hl-el .icon-btn { border: 0; background: none; color: var(--cm-sub); width: 32px; height: 32px; border-radius: 8px; --mdc-icon-size: 18px; }
.hl-adj { display: flex; gap: 4px; align-items: center; }
.hl-adj select.text { flex: 1; }
.hl-res { display: flex; flex-direction: column; align-items: flex-end; font-size: 12px; font-variant-numeric: tabular-nums; }
.hl-res b { font-size: 14px; }
.hl-res b.gain { color: var(--cm-accent); }
@media (prefers-reduced-motion: reduce) { .fdot { animation-duration: 0s !important; } }
.legend { align-items: center; }
.legend .flowtoggle { margin-left: auto; min-height: 36px; }
.legend i.closed { border-top: 2px dashed var(--cm-sub); }

/* Room sheet: side panel on wide screens, bottom sheet on phones */
.scrim { position: fixed; inset: 0; background: rgba(0,0,0,.4); z-index: 20; opacity: 0; pointer-events: none; transition: opacity .2s; }
.sheet { position: fixed; z-index: 21; background: var(--cm-card); display: flex; flex-direction: column; transition: transform .22s ease; }
.sheet .shead { flex: none; display: flex; align-items: center; gap: 8px; padding: 8px 8px 8px 20px; border-bottom: 1px solid var(--cm-div); }
.sheet .stitle { flex: 1; min-width: 0; }
.sheet .stitle b { display: block; font-size: 18px; font-weight: 500; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.sheet .sbody { flex: 1; min-height: 0; overflow-y: auto; overscroll-behavior: contain; -webkit-overflow-scrolling: touch;
  padding: 16px 20px calc(24px + env(safe-area-inset-bottom)); display: flex; flex-direction: column; gap: 18px; }
.grip { display: none; }
@media (min-width: 761px) {
  .sheet { top: 0; right: 0; bottom: 0; width: 420px; border-left: 1px solid var(--cm-div); transform: translateX(105%); box-shadow: -8px 0 24px rgba(0,0,0,.18); }
  .sheet.open { transform: none; }
}
@media (max-width: 760px) {
  .sheet { left: 0; right: 0; bottom: 0; max-height: calc(100% - 48px - env(safe-area-inset-top)); height: 85vh; height: 85dvh;
    border-radius: 16px 16px 0 0; transform: translateY(105%); box-shadow: 0 -8px 24px rgba(0,0,0,.25); }
  .sheet.open { transform: none; }
  .scrim.open { opacity: 1; pointer-events: auto; }
  .grip { display: block; position: absolute; top: 6px; left: 50%; width: 36px; height: 4px; margin-left: -18px; border-radius: 2px; background: var(--cm-div); }
  .sheet .shead { padding-top: 14px; }
  .grid { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }
  .tile { min-height: 96px; padding: 10px 10px 10px 14px; }
  .big { font-size: 24px; }
  .view { padding-left: max(12px, env(safe-area-inset-left)); padding-right: max(12px, env(safe-area-inset-right)); }
}
@media (max-width: 340px) { .grid { grid-template-columns: minmax(0, 1fr); } }

.section { display: flex; flex-direction: column; gap: 10px; }
.section h3 { margin: 0; font-size: 12px; font-weight: 500; color: var(--cm-sub); text-transform: uppercase; letter-spacing: .6px; }
.hero { display: flex; align-items: center; gap: 16px; }
.hero .big { font-size: 40px; }
.hero .meta { display: flex; flex-direction: column; gap: 2px; color: var(--cm-sub); }
.segment { display: flex; border: 1px solid var(--cm-div); border-radius: 10px; overflow: hidden; }
.segment button { flex: 1; min-height: 44px; border: 0; background: transparent; color: var(--cm-sub); padding: 0 6px; }
.segment button + button { border-left: 1px solid var(--cm-div); }
.segment button.active { background: var(--cm-sel); color: var(--cm-text); font-weight: 600; }
.stepper { display: flex; align-items: center; gap: 8px; }
.stepper .lbl { flex: 1; min-width: 0; color: var(--cm-sub); }
.stepper .val { min-width: 76px; text-align: center; font-size: 22px; font-weight: 600; font-variant-numeric: tabular-nums; }
.stepper .val.pending { opacity: .6; }
.stepper .icon-btn { border: 1px solid var(--cm-div); background: var(--cm-raised); }
.stepper.heat .val { color: var(--cm-heat); }
.stepper.cool .val { color: var(--cm-cool); }
.chips { display: flex; flex-wrap: wrap; gap: 8px; }
.chips .chip { min-height: 40px; padding: 0 14px; border-radius: 20px; }
.chips .chip.active { background: var(--cm-sel); border-color: var(--cm-accent); }
.hint { font-size: 13px; color: var(--cm-sub); line-height: 1.45; }
.reason { padding: 10px 12px; border-radius: 10px; background: var(--cm-raised); line-height: 1.4; }
.list { display: flex; flex-direction: column; border: 1px solid var(--cm-div); border-radius: 12px; overflow: hidden; }
.item { display: flex; align-items: center; gap: 12px; min-height: 48px; padding: 8px 12px; border: 0; background: transparent; text-align: left; width: 100%; }
.item + .item { border-top: 1px solid var(--cm-div); }
button.item:hover { background: var(--cm-hover); }
.item .ico { color: var(--cm-sub); }
.item .txt { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 2px; }
.item .txt .sub { color: var(--cm-sub); font-size: 12px; overflow-wrap: anywhere; }
.item .val { font-variant-numeric: tabular-nums; font-weight: 500; white-space: nowrap; text-align: right; }
.pill { display: inline-flex; align-items: center; height: 22px; padding: 0 8px; border-radius: 11px; font-size: 12px; font-weight: 500; background: var(--cm-raised); color: var(--cm-sub); white-space: nowrap; }
.pill.ok { color: var(--cm-ok); background: color-mix(in srgb, var(--cm-ok) 14%, transparent); }
.pill.warn { color: var(--cm-warn); background: color-mix(in srgb, var(--cm-warn) 14%, transparent); }
.pill.bad { color: var(--cm-bad); background: color-mix(in srgb, var(--cm-bad) 14%, transparent); }
.pill.busy { color: var(--cm-accent); background: color-mix(in srgb, var(--cm-accent) 14%, transparent); }
.pill.best { color: var(--cm-accent); background: var(--cm-sel); }
.chip.danger, .chip.act.danger { color: var(--cm-bad); border-color: var(--cm-bad); }
select.text { min-height: 44px; padding: 0 8px; border-radius: 10px; border: 1px solid var(--cm-div); background: var(--cm-raised); color: var(--cm-text); font: inherit; font-size: 16px; }
input.text { min-height: 44px; padding: 0 12px; border-radius: 10px; border: 1px solid var(--cm-div); background: var(--cm-raised); color: var(--cm-text); font: inherit; font-size: 16px; }

/* Weekly plans */
.plans { display: grid; gap: 12px; grid-template-columns: repeat(auto-fill, minmax(min(100%, 340px), 1fr)); margin-bottom: 12px; }
.card.plan { display: flex; flex-direction: column; align-items: stretch; gap: 6px; text-align: left; padding: 14px; border: 1px solid var(--cm-div); border-radius: 12px; background: var(--cm-card); color: var(--cm-text); font: inherit; }
.card.plan.off { opacity: .6; }
.phead2 { display: flex; align-items: center; gap: 8px; }
.week { display: flex; flex-direction: column; gap: 3px; margin-top: 4px; }
.wrow { display: flex; align-items: center; gap: 8px; }
.wday { width: 28px; font-size: 11px; color: var(--cm-sub); }
.wday.today { color: var(--cm-text); font-weight: 700; }
.wbar { position: relative; flex: 1; height: 12px; border-radius: 4px; overflow: hidden; background: var(--cm-raised); }
.wbar .seg { position: absolute; top: 0; bottom: 0; opacity: .85; }
.wbars { flex: 1; display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.wbars .wbar { flex: none; }
.week.multi { gap: 6px; }
.wbar.thin { height: 7px; border-radius: 3px; }
.bfields { display: grid; gap: 8px; grid-template-columns: repeat(auto-fill, minmax(min(100%, 200px), 1fr)); align-items: end; }
.bfield { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
input.num { width: 72px; flex: none; }
.wbar .now { position: absolute; top: -1px; bottom: -1px; width: 2px; margin-left: -1px; background: var(--cm-text); }
.wscale { display: flex; justify-content: space-between; margin-left: 36px; font-size: 10px; color: var(--cm-sub); }
.legend2 { display: flex; flex-wrap: wrap; gap: 4px 12px; font-size: 12px; color: var(--cm-sub); margin-top: 2px; }
.legend2 > span, .next { display: inline-flex; align-items: center; gap: 4px; }
.dot { display: inline-block; width: 10px; height: 10px; border-radius: 50%; flex: none; }
.prow { display: flex; align-items: center; gap: 8px; }
.prow .grow, input.grow { flex: 1; min-width: 0; }
input.time { width: 124px; flex: none; }
.point { display: flex; flex-direction: column; gap: 6px; padding: 10px 0; border-bottom: 1px solid var(--cm-div); }
.af-ed { display: flex; flex-direction: column; gap: 4px; margin: 0 0 6px 10px; padding: 0 0 8px 12px; border-left: 3px solid var(--cm-div); }
.af-ed > .chips, .af-ed > .chip { align-self: flex-start; }
.st-cb .chips { display: flex; flex-wrap: wrap; gap: 8px; }
.af-calc { display: flex; flex-direction: column; gap: 2px; padding: 10px 14px; margin: 4px 0; border-radius: 12px; background: var(--cm-raised); }
.af-calc .st-field:last-of-type { border-bottom: none; }
.af-ed .st-field, .af-calc .st-field { grid-template-columns: 160px minmax(0, 1fr); }
.af-ed .st-field .ctl > .prow, .af-calc .st-field .ctl > .prow { flex-wrap: wrap; }
.days { display: flex; gap: 3px; }
.daychip { flex: 1; min-width: 0; min-height: 44px; border-radius: 10px; border: 1px solid var(--cm-div); background: var(--cm-card); color: var(--cm-sub); font: inherit; font-size: 13px; font-weight: 500; }
.daychip.on { background: var(--cm-sel); color: var(--cm-accent); border-color: var(--cm-accent); }
.section.actions { display: flex; flex-wrap: wrap; gap: 8px; }
.chip.act.primary { background: var(--cm-sel); border-color: var(--cm-accent); }
.chip[disabled] { opacity: .45; }
.chip.active { background: var(--cm-sel); color: var(--cm-accent); border-color: var(--cm-accent); }
button.linkish { display: flex; align-items: center; gap: 4px; min-height: 44px; border: 0; background: none; padding: 0; color: var(--cm-sub); font: inherit; font-size: 13px; text-align: left; }

/* Presets table: room names stay put while the presets scroll sideways */
.ptable { overflow-x: auto; -webkit-overflow-scrolling: touch; border: 1px solid var(--cm-div); border-radius: 12px; background: var(--cm-card); }
.ptable table { border-collapse: separate; border-spacing: 0; min-width: 100%; }
.ptable th, .ptable td { padding: 0; border-bottom: 1px solid var(--cm-div); text-align: center; }
.ptable tr:last-child > * { border-bottom: 0; }
.ptable .rcol { position: sticky; left: 0; z-index: 1; background: var(--cm-card); text-align: left; border-right: 1px solid var(--cm-div); min-width: 112px; max-width: 150px; }
.ptable thead th { font-size: 12px; font-weight: 500; color: var(--cm-sub); }
.ptable thead .rcol { padding: 0 12px; }
.ptable tr.fl td { text-align: left; padding: 10px 12px 4px; font-size: 11px; font-weight: 500; color: var(--cm-sub); text-transform: uppercase; letter-spacing: .6px; background: var(--cm-bg); }
.phead { min-height: 44px; min-width: 72px; padding: 0 10px; border: 0; background: transparent; color: var(--cm-sub); font-weight: 500; white-space: nowrap; }
.phead.add { min-width: 48px; color: var(--cm-accent); }
.rname { display: flex; flex-direction: column; align-items: flex-start; justify-content: center; width: 100%; min-height: 52px; padding: 4px 12px; border: 0; background: transparent; text-align: left; font-weight: 500; }
.rname .sub { font-size: 11px; font-weight: 400; color: var(--cm-sub); }
.pcell { display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 1px; width: 100%; min-width: 72px; min-height: 52px; border: 0; background: transparent; font-variant-numeric: tabular-nums; }
.pcell .h { color: var(--cm-heat); font-weight: 500; opacity: .9; }
.pcell .c { color: var(--cm-cool); font-size: 11px; opacity: .9; }
.pcell.own .h, .pcell.own .c { opacity: 1; }
.pcell.own .h { font-weight: 700; }
.pcell.active { background: var(--cm-sel); box-shadow: inset 0 0 0 2px var(--cm-accent); }
button.pcell:hover, button.rname:hover, button.phead:hover { background: var(--cm-hover); }

/* Header: gear at the far right; on phones a view menu replaces the tabs */
.gear { margin-left: 4px; }
.outdoor { display: inline-flex; align-items: center; gap: 6px; min-height: 44px; padding: 0 10px; border: 0; border-radius: 22px; background: transparent;
  font-size: 16px; font-weight: 500; white-space: nowrap; }
.outdoor:hover { background: var(--cm-hover); }
.outdoor[hidden] { display: none; }
.gear.active, .adv-btn.active { color: var(--cm-accent); background: var(--cm-sel); }
.viewbtn { display: none; align-items: center; gap: 2px; margin-left: auto; min-height: 44px; padding: 0 8px 0 12px; border: 0; border-radius: 22px; background: var(--cm-raised); font-weight: 500; }
.vmenu { display: none; position: absolute; z-index: 30; top: calc(var(--header-height, 56px) - 4px); right: 52px; min-width: 180px; padding: 6px;
  border: 1px solid var(--cm-div); border-radius: 12px; background: var(--cm-card); box-shadow: 0 8px 24px rgba(0,0,0,.25); flex-direction: column; }
.vmenu.open { display: flex; }
.vmenu .item { border-radius: 8px; font-weight: 500; }
.vmenu .item.selected { color: var(--cm-accent); background: var(--cm-sel); }
header { position: relative; }


/* Settings: categories | room tree | detail; phones drill down */
.view.st-view { padding: 0; overflow: hidden; container: st / inline-size; }
.st-layout { display: flex; align-items: center; gap: 10px; width: 100%; min-height: 44px; margin-top: 12px; padding: 0 12px; border: 0; border-radius: 10px;
  background: none; color: var(--cm-sub); font-size: 12px; text-align: left; --mdc-icon-size: 18px; }
.st-layout:hover { background: var(--cm-hover); }
@media (min-width: 761px) {
  ${TABS(".st.lay-tabs")}
  @container st (max-width: 1180px) { ${TABS(".st.lay-auto")} }
}
.st { display: flex; height: 100%; min-height: 0; }
.st-col { overflow-y: auto; overscroll-behavior: contain; -webkit-overflow-scrolling: touch; padding: 8px; }
.st-cats { width: 230px; flex: none; border-right: 1px solid var(--cm-div); }
.st-tree { width: 270px; flex: none; border-right: 1px solid var(--cm-div); padding-bottom: calc(24px + env(safe-area-inset-bottom)); }
.st-detail { flex: 1; min-width: 0; padding: 16px 24px calc(48px + env(safe-area-inset-bottom)); }
.st-inner { max-width: 780px; display: flex; flex-direction: column; gap: 14px; }
.st-inner.wide { max-width: 1400px; }
.st-devhead { margin: 10px 0 -4px; font-size: 15px; font-weight: 600; }
.st-subhead { margin: 14px 0 2px; font-size: 12px; font-weight: 600; letter-spacing: .5px; text-transform: uppercase; color: var(--cm-sub); }
.st-kvs { display: flex; flex-wrap: wrap; gap: 4px 18px; }
.st-kvs:empty { display: none; }
.st-kvs .st-kv { gap: 6px; border-bottom: 0; padding: 2px 0; min-height: 0; }
.st-title { padding: 8px 12px 10px; font-size: 18px; font-weight: 500; }
.st-cat { display: flex; align-items: center; gap: 12px; width: 100%; min-height: 52px; padding: 0 12px; border: 0; border-radius: 10px; background: none; text-align: left; font-weight: 500; }
.st-cat .sub { display: block; font-size: 11px; font-weight: 400; color: var(--cm-sub); }
.st-cat .ico { --mdc-icon-size: 22px; color: var(--cm-sub); }
.st-cat .chev { display: none; }
.st-group { margin: 12px 12px 2px; font-size: 11px; font-weight: 500; letter-spacing: .6px; text-transform: uppercase; color: var(--cm-sub); }
.st-cat.in-group { padding-left: 20px; }
.st-src-add { width: calc(100% - 16px); margin: 4px 8px; min-height: 44px; }
.st-cat:hover, .st-node:hover { background: var(--cm-hover); }
.st-cat.active, .st-node.active { background: var(--cm-sel); color: var(--cm-accent); }
.st-cat.active .ico { color: var(--cm-accent); }
.st-tree h4 { display: flex; align-items: center; margin: 14px 8px 2px; font-size: 11px; font-weight: 500; letter-spacing: .6px; text-transform: uppercase; color: var(--cm-sub); }
.st-tree .mini { border: 0; background: none; color: var(--cm-sub); width: 36px; height: 36px; border-radius: 8px; --mdc-icon-size: 18px; }
.st-none { padding: 4px 12px 8px; color: var(--cm-sub); font-size: 12px; }
.st-node { display: flex; align-items: center; gap: 8px; width: 100%; min-height: 44px; padding: 0 10px; border: 0; border-radius: 10px; background: none; text-align: left; }
.st-node .name { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.st-node .devs { display: flex; gap: 2px; color: var(--cm-sub); --mdc-icon-size: 16px; }
.st-node.child { padding-left: 26px; min-height: 38px; color: var(--cm-sub); font-size: 13px; --mdc-icon-size: 16px; }
.st-node.child.active { color: var(--cm-accent); }
.st-node .pct { font-variant-numeric: tabular-nums; font-size: 12px; }
.st-node .pct.own { color: var(--cm-accent); font-weight: 600; }
.st-addrow { display: flex; flex-wrap: wrap; gap: 6px; padding: 14px 4px; }
.st-back { display: none; align-items: center; gap: 2px; border: 0; background: none; color: var(--cm-accent); min-height: 44px; padding: 0; font-weight: 500; align-self: flex-start; }
.st-head { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; }
.st-head h2 { margin: 0; font-size: 22px; font-weight: 500; }
.st-note { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; padding: 10px 14px; border-radius: 12px; background: var(--cm-raised); font-size: 13px; line-height: 1.4; }
.st-note.save { position: sticky; top: -16px; z-index: 2; border: 1px solid var(--cm-accent); background: color-mix(in srgb, var(--cm-card) 85%, var(--cm-accent)); }
.st-note.bad { color: var(--cm-bad); background: color-mix(in srgb, var(--cm-bad) 12%, var(--cm-card)); }
.st-note.busy { color: var(--cm-accent); }
.st-strip { display: flex; flex-wrap: wrap; gap: 8px; }
.st-comp { display: inline-flex; align-items: center; gap: 8px; min-height: 44px; padding: 0 14px; border-radius: 12px; border: 1px solid var(--cm-div); background: var(--cm-card); font-weight: 500; }
.st-comp.on { border-color: var(--cm-accent); background: var(--cm-sel); color: var(--cm-accent); }
.st-comp.off { border-style: dashed; color: var(--cm-sub); }
.st-card { border: 1px solid var(--cm-div); border-radius: 14px; background: var(--cm-card); scroll-margin-top: 70px; }
.st-ch { display: flex; align-items: center; gap: 10px; min-height: 48px; padding: 2px 4px 2px 16px; border-bottom: 1px solid var(--cm-div); }
.st-ch b { font-weight: 500; }
.st-ch .icon-btn { color: var(--cm-sub); }
.st-cb { padding: 4px 16px 10px; display: flex; flex-direction: column; }
.st-cb > .hint { padding: 8px 0; }
.st-field { display: grid; grid-template-columns: 200px minmax(0, 1fr); gap: 4px 14px; align-items: center; padding: 8px 0; border-bottom: 1px solid var(--cm-div); }
.st-cb > :last-child { border-bottom: 0; }
.st-field > label { font-weight: 500; }
.st-field .ctl { min-width: 0; display: flex; flex-direction: column; gap: 6px; }
.st-field .help { grid-column: 2; font-size: 12px; color: var(--cm-sub); line-height: 1.4; }
.st-field select.text, .st-field input.text { width: 100%; }
.st-field input.text.num { width: 96px; flex: none; }
.af-ed .st-field .ctl > .chip, .af-calc .st-field .ctl > .chip, .af-ed .multi > .chip, .af-calc .multi > .chip { align-self: flex-start; }
.af-calc .multi .prow, .af-ed .multi .prow { flex-wrap: nowrap; }
.st-field input.time { width: 130px; }
.st-field textarea.text { width: 100%; min-height: 72px; padding: 8px 12px; border-radius: 10px; border: 1px solid var(--cm-div); background: var(--cm-raised); color: var(--cm-text); font: 13px/1.4 monospace; }
.num { display: flex; align-items: center; gap: 8px; }
.num input.text { width: 130px; }
.segment.small { display: inline-flex; flex-wrap: wrap; align-self: flex-start; max-width: 100%; }
.segment.small button { flex: 1 1 auto; font-size: 14px; display: inline-flex; align-items: center; justify-content: center; gap: 6px; padding: 0 14px; min-height: 40px; --mdc-icon-size: 18px; }
.picker { display: flex; align-items: center; min-height: 44px; border-radius: 10px; border: 1px solid var(--cm-div); background: var(--cm-raised); min-width: 0; }
.picker .pmain { flex: 1; min-width: 0; display: flex; align-items: center; gap: 8px; min-height: 44px; padding: 0 4px 0 12px; border: 0; background: none; text-align: left; }
.picker .ico { --mdc-icon-size: 18px; color: var(--cm-sub); }
.picker .pname { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.picker .pval { flex: none; color: var(--cm-sub); font-size: 12px; font-variant-numeric: tabular-nums; white-space: nowrap; }
.picker .eid { margin-left: auto; min-width: 0; max-width: 45%; color: var(--cm-sub); font-size: 12px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.picker .rm { flex: none; width: 40px; height: 40px; border: 0; background: none; color: var(--cm-sub); }
button.picker.empty { gap: 8px; padding: 0 12px; color: var(--cm-sub); text-align: left; width: 100%; }
.multi { display: flex; flex-direction: column; gap: 6px; }
.st-addent { display: inline-flex; align-items: center; gap: 6px; align-self: flex-start; min-height: 40px; padding: 0 12px; border-radius: 10px; border: 1px dashed var(--cm-div); background: none; color: var(--cm-accent); font-weight: 500; }
.st-more { padding: 10px 0 4px; }
.st-bar { display: flex; align-items: center; gap: 10px; font-size: 12px; color: var(--cm-sub); }
.st-bar span { display: block; height: 6px; max-width: 220px; border-radius: 3px; background: var(--cm-accent); }
.st-bar b { font-weight: 500; }
.st-check { display: flex; align-items: center; gap: 12px; min-height: 52px; padding: 4px 0; border-bottom: 1px solid var(--cm-div); cursor: pointer; }
.st-check input { width: 22px; height: 22px; margin: 0; accent-color: var(--cm-accent); flex: none; }
.st-check .sub, .st-node .name .sub { display: block; color: var(--cm-sub); font-size: 0.85em; font-weight: 400; }
.st-tabs { max-width: 420px; }
.st-tabs button { display: inline-flex; align-items: center; justify-content: center; gap: 6px; }
.st-card.folded { overflow: hidden; }
.st-fold { display: flex; align-items: center; gap: 10px; width: 100%; min-height: 52px; padding: 6px 12px 6px 16px; border: 0; background: none; color: inherit; font: inherit; text-align: left; cursor: pointer; }
.st-fold .txt { display: flex; flex-direction: column; min-width: 0; }
.st-fold .txt b { font-weight: 500; }
.st-fold .sub { color: var(--cm-sub); font-size: 0.9em; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.st-fold .chev { color: var(--cm-sub); }
.st-fold .warnmark { display: inline-flex; color: var(--cm-warn); }
.st-danger { display: flex; justify-content: flex-end; }
.st-cb > .st-danger { padding-top: 10px; }
.hl-autosave { display: flex; align-items: center; gap: 6px; --mdc-icon-size: 16px; }
.st-advanced { display: flex; align-items: center; gap: 6px; min-height: 44px; border: 0; background: none; color: var(--cm-sub); font-weight: 500; padding: 0; align-self: flex-start; }
.st-group { padding: 10px 12px 4px; font-size: 11px; font-weight: 500; letter-spacing: .6px; text-transform: uppercase; color: var(--cm-sub); }
.list .item.selected { background: var(--cm-sel); }
.sheet .sbody > input[type=search] { flex: none; }
@media (max-width: 760px) {
  .st-cats, .st-tree, .st-detail { width: auto; flex: 1; border: 0; }
  .st[data-level="1"] .st-tree, .st[data-level="1"] .st-detail { display: none; }
  .st[data-level="2"] .st-cats, .st[data-level="2"] .st-detail { display: none; }
  .st[data-level="3"] .st-cats, .st[data-level="3"] .st-tree { display: none; }
  .st.flat[data-level="2"] .st-detail { display: block; }
  .st-back { display: inline-flex; }
  .st-cat .chev { display: inline-flex; }
  .st-detail { padding: 8px 12px calc(48px + env(safe-area-inset-bottom)); }
  .st-field { grid-template-columns: minmax(0, 1fr); }
  .af-ed .st-field, .af-calc .st-field { grid-template-columns: minmax(0, 1fr); }
  .af-ed { margin-left: 0; padding-left: 8px; }
  .st-field .help { grid-column: 1; }
  .picker .eid { display: none; }
  .st-note.save { top: -8px; }
}

/* Heat supply, utilisation, target humidity */
.tile .pw { flex: none; font-size: 12px; font-weight: 600; color: var(--cm-sub); font-variant-numeric: tabular-nums; }
.tile.heating .pw { color: var(--cm-heat); }
.tile.cooling .pw { color: var(--cm-cool); }
.node .nval .npw { margin-left: auto; font-size: 12px; font-weight: 600; color: var(--cm-heat); }
.node.cooling .nval .npw { color: var(--cm-cool); }
.load { display: flex; align-items: center; gap: 6px; font-size: 11px; color: var(--cm-sub); font-variant-numeric: tabular-nums; }
.lbar { flex: 0 0 64px; height: 4px; border-radius: 2px; background: var(--cm-raised); overflow: hidden; }
.lbar i { display: block; height: 100%; background: var(--cm-accent); }
.sbar { display: flex; height: 10px; border-radius: 5px; overflow: hidden; background: var(--cm-raised); }
.sbar i { display: block; height: 100%; }
.src-heat_pump { background: var(--cm-accent); }
.src-radiator { background: var(--cm-heat); }
.src-heater { background: var(--cm-bad); }
.src-fuel_heater { background: var(--cm-warn); }
.src-ventilation_unit { background: var(--cm-cool); }
.fan-timer { align-items: center; margin-top: 8px; }
.fan-timer .chip { min-height: 44px; }
.swatch { flex: none; width: 4px; align-self: stretch; border-radius: 2px; background: var(--cm-div); }
.item .val .share { display: block; font-size: 11px; color: var(--cm-sub); font-weight: 400; }
.section .row h3 { margin: 0; }
.section .row b.cool { color: var(--cm-cool); }
.hint.warnline { color: var(--cm-warn); }
.stepper.hum .val { color: var(--cm-accent); }
.st-live { display: flex; flex-direction: column; gap: 12px; }
@media (max-width: 760px) { .tile .pw { font-size: 11px; letter-spacing: -.2px; } .tile .top { gap: 4px; } }
.ra-types { display: grid; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); gap: 8px; }
.ra-type { display: flex; flex-direction: column; align-items: center; gap: 2px; padding: 8px 6px 10px; border: 1px solid var(--cm-div); border-radius: 12px; background: var(--cm-card); }
.ra-type.active { border-color: var(--cm-accent); background: var(--cm-sel); }
.ra-type b { font-weight: 500; }
.ra-type.active b { color: var(--cm-accent); }
.ra-type > span:not(.ra-pic) { font-size: 11px; color: var(--cm-sub); text-align: center; line-height: 1.3; }
.ra-pic svg { display: block; }
.ra-row { display: grid; grid-template-columns: minmax(0, 1fr) 120px 40px; gap: 8px; align-items: center; }
.ra-row input.text { width: 100%; }
.ra-result { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; justify-content: space-between; padding: 12px 14px; border-radius: 12px; background: var(--cm-raised); }
.ra-result b { font-size: 22px; margin-left: 8px; }
`;
