import assert from "node:assert/strict";
import { test } from "node:test";
import { clock, positionNow } from "./time.ts";

const playing = { position: 10, length: 60, rate: 2, playing: true, receivedAt: 1000 };

test("counts on from the last report, at the playback speed", () => {
  assert.equal(positionNow(playing, 6000), 20);
  assert.equal(positionNow({ ...playing, playing: false }, 6000), 10);
});

test("stays inside the video, even if the phone's clock jumps", () => {
  assert.equal(positionNow(playing, 999999), 60);
  assert.equal(positionNow(playing, 0), 10);
});

test("shows hours only when needed", () => {
  assert.deepEqual([0, 5, 75.9, 3599, 3600, 3675].map(clock),
    ["0:00", "0:05", "1:15", "59:59", "1:00:00", "1:01:15"]);
});
