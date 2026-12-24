import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";
import { startDrag } from "./drag.ts";

let values, move;

beforeEach(() => {
  values = [];
  move = startDrag(100, 200, 30, 100, (value) => values.push(value));
});

test("touching without dragging changes nothing", () => {
  move(105);
  assert.deepEqual(values, []);
});

test("moves from the current level, wherever the finger landed", () => {
  move(110);
  assert.deepEqual(values, []);
  move(130);
  move(130);
  assert.deepEqual(values, [40]);
});

test("stays between 0 and 100", () => {
  move(110);
  move(9999);
  move(-9999);
  assert.deepEqual(values, [100, 0]);
});
