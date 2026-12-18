// node --test tests/js
import assert from "node:assert/strict";
import { test } from "node:test";
import { gapOf, model, patch, plan } from "../../custom_components/climate_mesh/frontend/layout-edit.js";

// Two rooms side by side (0.15 m wall), a store east of them, outer walls.
const floor = { id: "EG", wall: 0.3, spaces: [{ name: "Store", rects: [[7.3, 0, 1, 3]] }] };
const room = (id, rects, extra = {}) => ({ id, name: id, layout: { floor: "EG", rects, ...extra }, elements: [] });
const near = (a, b) => assert.ok(Math.abs(a - b) < 1e-6, `${a} != ${b}`);

test("measured width moves the far wall and the neighbour shrinks", () => {
  const m = model(floor, [room("a", [[0, 0, 4, 3]]), room("b", [[4.15, 0, 3, 3]])]);
  const r = plan(m, { type: "size", owner: 0, rect: 0, axis: "x", value: 4.2, ref: "start" });
  assert.deepEqual(r.model.owners[0].rects[0], [0, 0, 4.2, 3]);
  assert.deepEqual(r.model.owners[1].rects[0], [4.35, 0, 2.8, 3]); // wall kept its 0.15 m
  assert.deepEqual(r.model.owners[2].rects[0], [7.3, 0, 1, 3]); // beyond the 0.15 m wall: untouched
  assert.equal(r.conflicts.length, 0);
});

test("a confirmed neighbour width shifts it instead, and a confirmed wall warns", () => {
  const m = model(floor, [room("a", [[0, 0, 4, 3]]), room("b", [[4.15, 0, 3, 3]], { fixed: ["0w"] })]);
  const r = plan(m, { type: "size", owner: 0, rect: 0, axis: "x", value: 4.2, ref: "start" });
  assert.deepEqual(r.model.owners[1].rects[0], [4.35, 0, 3, 3]);
  // b's east edge moved 0.2 m: the store 0.15 m beyond follows (wall), shrinking.
  assert.deepEqual(r.model.owners[2].rects[0], [7.5, 0, 0.8, 3]);
  const locked = model({ ...floor, spaces: [{ name: "Store", rects: [[7.3, 0, 1, 3]], fixed: ["0W"] }] },
    [room("a", [[0, 0, 4, 3]]), room("b", [[4.15, 0, 3, 3]], { fixed: ["0w"] })]);
  const r2 = plan(locked, { type: "size", owner: 0, rect: 0, axis: "x", value: 4.2, ref: "start" });
  assert.deepEqual(r2.conflicts.map((c) => c.kind), ["edge"]);
});

test("measuring from the east keeps the east wall", () => {
  const m = model({ id: "EG", spaces: [] }, [room("a", [[0, 0, 4, 3]])]);
  const r = plan(m, { type: "size", owner: 0, rect: 0, axis: "x", value: 3.5, ref: "end" });
  assert.deepEqual(r.model.owners[0].rects[0], [0.5, 0, 3.5, 3]);
});

test("a continuous wall moves as one line", () => {
  // a and c share the north facade, an inner wall apart; measuring a's depth from the south moves both.
  const m = model({ id: "EG", spaces: [] }, [room("a", [[0, 0, 4, 3]]), room("c", [[4.15, 0, 3, 3]])]);
  const r = plan(m, { type: "size", owner: 0, rect: 0, axis: "y", value: 3.2, ref: "end" });
  near(r.model.owners[0].rects[0][1], -0.2);
  near(r.model.owners[1].rects[0][1], -0.2);
  near(r.model.owners[1].rects[0][3], 3.2);
});

test("an L-shaped room keeps its seam", () => {
  const m = model({ id: "EG", spaces: [] }, [room("l", [[0, 0, 2, 2], [0, 2, 4, 1]])]);
  const r = plan(m, { type: "size", owner: 0, rect: 0, axis: "y", value: 2.5, ref: "start" });
  assert.deepEqual(r.model.owners[0].rects, [[0, 0, 2, 2.5], [0, 2.5, 4, 0.5]]);
});

test("openings keep their distance to the measured corner", () => {
  const a = room("a", [[0, 0, 4, 3]]);
  a.elements = [{ id: "d", kind: "door", side: "N", width: 0.8, at: 1, ref: "end" }];
  const m = model({ id: "EG", spaces: [] }, [a]);
  near(gapOf(m.owners[0].openings[0], m.owners[0].rects), 2.6);
  const r = plan(m, { type: "size", owner: 0, rect: 0, axis: "x", value: 4.5, ref: "start" });
  near(r.model.owners[0].openings[0].at, 1.5); // 2.6 m from the east corner still
  const o = plan(m, { type: "opening", owner: 0, id: "d", gap: 0.45, ref: "start" });
  near(o.model.owners[0].openings[0].at, 0.85);
  const p = patch(m, o.model, [{ id: "EG", spaces: [] }]);
  assert.deepEqual(p.rooms.a.elements, { d: { at: 0.85, ref: "start", fixed: null } });
});

test("a confirmed opening that would move is a conflict", () => {
  const a = room("a", [[0, 0, 4, 3]]);
  a.elements = [{ id: "d", kind: "door", side: "N", width: 0.8, at: 1, ref: "start", fixed: true }];
  const m = model({ id: "EG", spaces: [] }, [a]);
  const r = plan(m, { type: "size", owner: 0, rect: 0, axis: "x", value: 4.5, ref: "end" });
  assert.deepEqual(r.conflicts.map((c) => c.kind), ["opening"]);
});

test("spaces go back into the floors", () => {
  const m = model(floor, [room("a", [[8.45, 0, 2, 3]])]);
  const r = plan(m, { type: "size", owner: 0, rect: 0, axis: "x", value: 2.5, ref: "end" });
  const p = patch(m, r.model, [floor]);
  assert.deepEqual(p.floors[0].spaces[0].rects, [[7.3, 0, 0.5, 3]]);
});

test("unmeasured openings stay put when their wall's corner moves", () => {
  const a = room("a", [[0, 0, 4, 3]]);
  a.elements = [{ id: "w", kind: "window", side: "S", width: 1, at: 2 }];
  const m = model({ id: "EG", spaces: [] }, [a]);
  const r = plan(m, { type: "size", owner: 0, rect: 0, axis: "x", value: 4.5, ref: "end" });
  near(r.model.owners[0].openings[0].at, 2.5); // west corner moved 0.5 m west
  assert.equal(r.openings.length, 0);
});
