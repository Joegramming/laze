import assert from "node:assert/strict";
import { beforeEach, mock, test } from "node:test";
import { connect } from "./socket.ts";

let sockets, statuses, messages, connection;

class FakeSocket {
  static OPEN = 1;
  readyState = 0;
  sent = [];
  constructor(url) { this.url = url; sockets.push(this); }
  open() { this.readyState = 1; this.onopen(); }
  accept() { this.open(); this.onmessage({ data: '{"type":"hello","time":1000}' }); }
  pong(time = 1000) { this.onmessage({ data: `{"type":"pong","time":${time}}` }); }
  get commands() { return this.sent.map((text) => JSON.parse(text)).filter((m) => !["auth", "ping"].includes(m.type)); }
  get pings() { return this.sent.filter((text) => text === '{"type":"ping"}').length; }
  send(text) { this.sent.push(text); }
  close() { this.readyState = 3; }
  drop(code = 1006) { this.readyState = 3; this.onclose({ code }); }
}

beforeEach(() => {
  mock.timers.reset();
  mock.timers.enable({ apis: ["setTimeout", "setInterval", "Date"] });
  const ticks = Date.now; // only moves with mock.timers
  performance.now = () => ticks();
  sockets = [];
  statuses = [];
  messages = [];
  globalThis.WebSocket = FakeSocket;
  globalThis.location = { host: "laptop:8765" };
  globalThis.window = new EventTarget();
  globalThis.document = Object.assign(new EventTarget(), { visibilityState: "visible" });
  connection = connect("secret", (value) => statuses.push(value), (msg) => messages.push(msg));
});

test("waits longer after each failure, up to 8 seconds", () => {
  for (const delay of [500, 1000, 2000, 4000, 8000, 8000]) {
    const before = sockets.length;
    sockets.at(-1).drop();
    mock.timers.tick(delay - 1);
    assert.equal(sockets.length, before);
    mock.timers.tick(1);
    assert.equal(sockets.length, before + 1);
  }
});

test("a successful connection resets the wait", () => {
  sockets[0].drop();
  mock.timers.tick(500);
  sockets[1].accept();
  sockets[1].drop();
  mock.timers.tick(500);
  assert.equal(sockets.length, 3);
  assert.deepEqual(statuses, ["offline", "online", "offline"]);
});

test("gives up on a connection that never opens", () => {
  mock.timers.tick(5000);
  mock.timers.tick(500);
  assert.equal(sockets.length, 2);
  sockets[0].drop(); // late report from the abandoned one
  mock.timers.tick(1000);
  assert.equal(sockets.length, 2);
});

test("returning to the page retries at once, and only once", () => {
  sockets[0].drop();
  document.dispatchEvent(new Event("visibilitychange"));
  window.dispatchEvent(new Event("online"));
  mock.timers.tick(4000);
  assert.equal(sockets.length, 2);
});

test("sends the token first, and commands only after hello", () => {
  connection.send({ n: 1 });
  sockets[0].open();
  connection.send({ n: 2 });
  assert.deepEqual(statuses, []);
  sockets[0].accept();
  connection.send({ n: 3 });
  assert.equal(sockets[0].sent[0], '{"type":"auth","token":"secret"}');
  assert.deepEqual(sockets[0].commands, [{ n: 3, sent: 1000 }]);
  assert.ok(!sockets[0].url.includes("secret"));
});

test("stops for good when the laptop says it is not paired", () => {
  sockets[0].accept();
  sockets[0].drop(4401);
  document.dispatchEvent(new Event("visibilitychange"));
  mock.timers.tick(60000);
  assert.equal(sockets.length, 1);
  assert.deepEqual(statuses, ["online", "refused"]);
});

test("keeps retrying when the laptop can't read its list", () => {
  sockets[0].drop(4503);
  mock.timers.tick(500);
  assert.equal(sockets.length, 2);
  assert.deepEqual(statuses, ["unavailable"]);
});

test("close stops retrying", () => {
  sockets[0].drop();
  connection.close();
  mock.timers.tick(60000);
  assert.equal(sockets.length, 1);
});

function pass(ms, answering) {
  for (let t = 0; t < ms; t += 500) {
    mock.timers.tick(500);
    if (answering) sockets.at(-1).pong();
  }
}

test("a command with no answer says so, without reconnecting", () => {
  sockets[0].accept();
  connection.send({ id: "c-1" });
  connection.send({ id: "c-2" });
  sockets[0].onmessage({ data: '{"type":"ack","id":"c-1"}' });
  pass(4000, true);
  assert.deepEqual(messages.filter((m) => m.type === "error").map((m) => m.code), ["slow"]);
  assert.deepEqual(statuses, ["online"]);
});

test("a laptop that keeps answering stays connected", () => {
  sockets[0].accept();
  pass(60000, true);
  assert.equal(sockets.length, 1);
  assert.ok(sockets[0].pings >= 30);
});

test("silence is noticed within 8 seconds, then it reconnects", () => {
  sockets[0].accept();
  pass(10000, true);
  pass(6500, false);
  assert.deepEqual(statuses, ["online"]);
  pass(1500, false);
  assert.deepEqual(statuses, ["online", "offline"]);
  assert.equal(sockets.length, 2);
  sockets[1].accept();
  assert.deepEqual(statuses, ["online", "offline", "online"]);
});

test("one slow reply does not make it flicker", () => {
  sockets[0].accept();
  pass(4000, true);
  pass(5000, false);
  pass(4000, true);
  assert.deepEqual(statuses, ["online"]);
});

test("taps while disconnected are dropped, not saved for later", () => {
  sockets[0].accept();
  connection.send({ id: "before" });
  sockets[0].drop();
  assert.equal(messages.at(-1).code, "lost");
  connection.send({ id: "during" });
  mock.timers.tick(500);
  connection.send({ id: "opening" });
  sockets[1].accept();
  assert.deepEqual(sockets[1].commands, []);
});

test("a tap says when it was made, on the laptop's clock", () => {
  sockets[0].accept();
  mock.timers.tick(1500);
  connection.send({ id: "a" });
  sockets[0].pong(5000); // the laptop's clock is the one that counts
  mock.timers.tick(250);
  connection.send({ id: "b" });
  assert.deepEqual(sockets[0].commands.map((c) => c.sent), [1001.5, 5000.25]);
});

test("changing the phone's clock does not change when a tap was made", () => {
  sockets[0].accept();
  const now = Date.now;
  for (const jump of [10000, -10000]) {
    Date.now = () => now() + jump;
    connection.send({ id: "a" });
  }
  assert.deepEqual(sockets[0].commands.map((c) => c.sent), [1000, 1000]);
});

function show(state) {
  document.visibilityState = state;
  document.dispatchEvent(new Event("visibilitychange"));
}

test("reopening the page checks at once, and reconnects if the laptop is gone", () => {
  sockets[0].accept();
  show("hidden");
  const before = sockets[0].pings;
  mock.timers.tick(600000);
  assert.deepEqual([sockets[0].pings, statuses.length], [before, 1]); // no checks in the background
  show("visible");
  assert.equal(sockets[0].pings, before + 1);
  mock.timers.tick(3000);
  assert.deepEqual(statuses, ["online", "offline"]);
});

test("reconnecting in the background does not start checking there", () => {
  show("hidden");
  sockets[0].accept();
  mock.timers.tick(600000);
  assert.deepEqual([statuses, sockets[0].pings], [["online"], 0]);
});

test("reopening the page with a live connection does not flicker", () => {
  sockets[0].accept();
  show("hidden");
  mock.timers.tick(600000);
  show("visible");
  pass(20000, true);
  assert.deepEqual([statuses, sockets.length], [["online"], 1]);
});

test("while dragging, only the newest waiting value is sent", () => {
  const answer = (id) => sockets[0].onmessage({ data: `{"type":"ack","id":"${id}"}` });
  const sent = () => sockets[0].commands.map((c) => c.id);
  sockets[0].accept();
  for (const id of ["c-1", "c-2", "c-3"]) connection.sendNewest({ id });
  connection.send({ id: "pause" }); // other buttons don't wait
  assert.deepEqual(sent(), ["c-1", "pause"]);
  answer("c-1");
  assert.deepEqual(sent(), ["c-1", "pause", "c-3"]);
  answer("c-3");
  connection.sendNewest({ id: "c-4" });
  assert.deepEqual(sent(), ["c-1", "pause", "c-3", "c-4"]);
});

test("a drag cut off by a lost connection is not finished later", () => {
  sockets[0].accept();
  connection.sendNewest({ id: "c-1" });
  connection.sendNewest({ id: "c-2" });
  sockets[0].drop();
  mock.timers.tick(500);
  sockets[1].accept();
  assert.equal(sockets[1].commands.length, 0);
  connection.sendNewest({ id: "c-3" });
  assert.equal(sockets[1].commands.length, 1);
});

test("after 10 seconds without a connection it asks for help, and failed retries don't hide that", () => {
  sockets[0].drop();
  mock.timers.tick(9999);
  assert.ok(!statuses.includes("unreachable"));
  mock.timers.tick(1);
  assert.equal(statuses.at(-1), "unreachable");
  const before = sockets.length;
  for (let i = 0; i < 3; i++) {
    mock.timers.tick(8000);
    sockets.at(-1).drop();
  }
  assert.ok(sockets.length >= before + 2); // still retrying
  assert.equal(statuses.at(-1), "unreachable");
  assert.equal(statuses.filter((s) => s === "unreachable").length, 1);
  mock.timers.tick(8000);
  sockets.at(-1).accept();
  assert.equal(statuses.at(-1), "online");
});

test("failed retries don't restart the 10 seconds", () => {
  sockets[0].accept();
  sockets[0].drop();
  for (const wait of [500, 1000, 2000, 4000]) {
    mock.timers.tick(wait);
    sockets.at(-1).drop();
  }
  mock.timers.tick(2500);
  assert.equal(statuses.at(-1), "unreachable");
});

test("each brief drop gets its own 10 seconds, so none asks for help", () => {
  sockets[0].accept();
  for (let i = 0; i < 5; i++) {
    sockets.at(-1).drop();
    mock.timers.tick(500);
    pass(6000, false);
    sockets.at(-1).accept();
    pass(3000, true);
  }
  assert.ok(!statuses.includes("unreachable"));
});

test("coming back to the page starts a fresh 10 seconds", () => {
  sockets[0].drop();
  mock.timers.tick(9000);
  show("hidden");
  mock.timers.tick(600000);
  assert.ok(!statuses.includes("unreachable")); // not counted in the background
  show("visible");
  mock.timers.tick(9999);
  assert.ok(!statuses.includes("unreachable"));
  mock.timers.tick(1);
  assert.equal(statuses.at(-1), "unreachable");
  show("hidden");
  assert.equal(statuses.at(-1), "offline"); // so unlocking doesn't flash the old message
});

test("a refused phone, or a laptop that can't read its list, never asks for help", () => {
  sockets[0].drop(4503);
  for (let i = 0; i < 5; i++) {
    mock.timers.tick(8000);
    sockets.at(-1).drop(4503);
  }
  assert.ok(statuses.every((s) => s === "unavailable"));
  mock.timers.tick(8000);
  sockets.at(-1).drop(4401);
  mock.timers.tick(60000);
  assert.equal(statuses.at(-1), "refused");
  assert.ok(!statuses.includes("unreachable"));
});
