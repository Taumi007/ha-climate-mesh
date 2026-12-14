// Styles: only Home Assistant theme variables, so light and dark follow the theme.
export const STYLE = `
:host {
  --cm-bg: var(--primary-background-color);
  --cm-card: var(--card-background-color, var(--ha-card-background, #fff));
  --cm-text: var(--primary-text-color);
  --cm-sub: var(--secondary-text-color);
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
.small { font-size: 12px; }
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
.tabs { display: flex; align-self: stretch; margin-left: auto; overflow-x: auto; scrollbar-width: none; }
.tabs::-webkit-scrollbar { display: none; }
.tab { flex: none; background: none; border: 0; border-bottom: 2px solid transparent; padding: 0 12px; min-width: 56px; color: inherit; opacity: .7; font-weight: 500; }
.tab.active { opacity: 1; border-bottom-color: currentColor; }
:host([narrow]) .brand .name { display: none; }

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
.hint { font-size: 12px; color: var(--cm-sub); line-height: 1.4; }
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
.wbar .now { position: absolute; top: -1px; bottom: -1px; width: 2px; margin-left: -1px; background: var(--cm-text); }
.wscale { display: flex; justify-content: space-between; margin-left: 36px; font-size: 10px; color: var(--cm-sub); }
.legend2 { display: flex; flex-wrap: wrap; gap: 4px 12px; font-size: 12px; color: var(--cm-sub); margin-top: 2px; }
.legend2 > span, .next { display: inline-flex; align-items: center; gap: 4px; }
.dot { display: inline-block; width: 10px; height: 10px; border-radius: 50%; flex: none; }
.prow { display: flex; align-items: center; gap: 8px; }
.prow .grow, input.grow { flex: 1; min-width: 0; }
input.time { width: 124px; flex: none; }
.point { display: flex; flex-direction: column; gap: 6px; padding: 10px 0; border-bottom: 1px solid var(--cm-div); }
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
.pcell .h { color: var(--cm-heat); font-weight: 500; opacity: .75; }
.pcell .c { color: var(--cm-cool); font-size: 11px; opacity: .75; }
.pcell.own .h, .pcell.own .c { opacity: 1; }
.pcell.own .h { font-weight: 700; }
.pcell.active { background: var(--cm-sel); box-shadow: inset 0 0 0 2px var(--cm-accent); }
button.pcell:hover, button.rname:hover, button.phead:hover { background: var(--cm-hover); }
`;
