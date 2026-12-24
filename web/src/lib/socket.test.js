import assert from "node:assert/strict";
import { beforeEach, mock, test } from "node:test";
import { connect } from "./socket.ts";

let sockets, online, connection;

class FakeSocket {
  static OPEN = 1;
  readyState = 0;
  sent = [];
  constructor(url) { this.url = url; sockets.push(this); }
  accept() { this.readyState = 1; this.onopen(); }
  send(text) { this.sent.push(text); }
  close() { this.readyState = 3; }
  drop() { this.readyState = 3; this.onclose(); }
}

beforeEach(() => {
  mock.timers.reset();
  mock.timers.enable({ apis: ["setTimeout"] });
  sockets = [];
  online = [];
  globalThis.WebSocket = FakeSocket;
  globalThis.location = { host: "laptop:8765" };
  globalThis.window = new EventTarget();
  globalThis.document = Object.assign(new EventTarget(), { visibilityState: "visible" });
  connection = connect((value) => online.push(value), () => {});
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
  assert.deepEqual(online, [false, true, false]);
});

test("gives up on a connection that never opens", () => {
  mock.timers.tick(5000);
  mock.timers.tick(500);
  assert.equal(sockets.length, 2);
  sockets[0].onclose(); // late report from the abandoned one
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

test("commands are sent when connected and dropped when not", () => {
  connection.send({ n: 1 });
  sockets[0].accept();
  connection.send({ n: 2 });
  assert.deepEqual(sockets[0].sent, ['{"n":2}']);
});

test("close stops retrying", () => {
  sockets[0].drop();
  connection.close();
  mock.timers.tick(60000);
  assert.equal(sockets.length, 1);
});
