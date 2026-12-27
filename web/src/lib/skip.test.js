import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";
import { savedSkip, saveSkip } from "./skip.ts";

const saved = new Map();
beforeEach(() => {
  saved.clear();
  const value = { getItem: (key) => saved.get(key) ?? null, setItem: (key, text) => saved.set(key, String(text)) };
  Object.defineProperty(globalThis, "localStorage", { value, configurable: true });
});

test("skips 5 seconds until 10 is chosen, and remembers the choice", () => {
  assert.equal(savedSkip(), 5);
  saveSkip(10);
  assert.equal(savedSkip(), 10);
  saveSkip(5);
  assert.equal(savedSkip(), 5);
});

test("a damaged choice means 5", () => {
  saveSkip(10);
  const [key] = saved.keys();
  for (const text of ["", "0", "7", "10.0", "null", "ten"]) {
    saved.set(key, text);
    assert.equal(savedSkip(), 5);
  }
});
