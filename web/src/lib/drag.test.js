import assert from "node:assert/strict";
import { beforeEach, mock, test } from "node:test";
import { startDrag } from "./drag.ts";

let shown, sent, drag;

beforeEach(() => {
  mock.timers.reset();
  mock.timers.enable({ apis: ["setTimeout"] });
  shown = [];
  sent = [];
  drag = startDrag(100, 200, 30, (value) => shown.push(value), (value) => sent.push(value));
});

test("touching without dragging changes nothing", () => {
  drag.move(105);
  drag.end();
  assert.deepEqual([shown, sent], [[], []]);
});

test("moves from the current level, wherever the finger landed", () => {
  drag.move(110);
  assert.deepEqual(shown, [30]);
  drag.move(130);
  assert.equal(shown.at(-1), 40);
});

test("stays between 0 and 100", () => {
  drag.move(110);
  drag.move(9999);
  drag.move(-9999);
  assert.deepEqual(shown, [30, 100, 0]);
});

test("sends at most ten times a second, and always the last value", () => {
  drag.move(110);
  for (let x = 111; x <= 150; x++) drag.move(x);
  assert.deepEqual(sent, []);
  mock.timers.tick(100);
  assert.deepEqual(sent, [50]);
  drag.move(130);
  drag.end();
  mock.timers.tick(1000);
  assert.deepEqual(sent, [50, 40]);
});
