import assert from "node:assert/strict";
import { beforeEach, mock, test } from "node:test";
import { connect } from "./socket.ts";

let sockets, statuses, connection;

class FakeSocket {
  static OPEN = 1;
  readyState = 0;
  sent = [];
  constructor(url) { this.url = url; sockets.push(this); }
  open() { this.readyState = 1; this.onopen(); }
  accept() { this.open(); this.onmessage({ data: '{"type":"hello"}' }); }
  send(text) { this.sent.push(text); }
  close() { this.readyState = 3; }
  drop(code = 1006) { this.readyState = 3; this.onclose({ code }); }
}

beforeEach(() => {
  mock.timers.reset();
  mock.timers.enable({ apis: ["setTimeout"] });
  sockets = [];
  statuses = [];
  globalThis.WebSocket = FakeSocket;
  globalThis.location = { host: "laptop:8765" };
  globalThis.window = new EventTarget();
  globalThis.document = Object.assign(new EventTarget(), { visibilityState: "visible" });
  connection = connect("secret", (value) => statuses.push(value), () => {});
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
  assert.equal(sockets[0].sent.at(-1), '{"n":3}');
  assert.ok(!sockets[0].sent.includes('{"n":2}'));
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
