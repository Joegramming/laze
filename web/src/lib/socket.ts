const FIRST_RETRY_MS = 500;
const MAX_RETRY_MS = 8000;
const OPEN_TIMEOUT_MS = 5000;
const REPLY_TIMEOUT_MS = 4000;
const PING_EVERY_MS = 2000;
const SILENCE_MS = 7000; // long enough that one slow reply is not a lost connection
const REOPEN_SILENCE_MS = 3000;
const UNREACHABLE_MS = 10000; // without a connection, before the page asks for help
const CLOSE_NOT_PAIRED = 4401;
const CLOSE_UNAVAILABLE = 4503;

/** "unreachable" is "offline" for so long that it probably won't fix itself. */
export type Status = "online" | "offline" | "unreachable" | "refused" | "unavailable";

/** What the laptop says is true now, never what we guess after a tap. */
export type LaptopState = {
  type: "state";
  title: string | null; // null: no player
  artist: string | null;
  position: number | null; // seconds, when this was sent
  length: number | null; // seconds; null: a live stream, or not known
  rate: number | null; // playback speed
  playing: boolean;
  next: boolean;
  previous: boolean;
  seek: boolean;
  volume: number | null; // null: no speakers
  muted: boolean;
};

export type ServerMessage =
  | { type: "hello"; time: number } // the laptop's clock, in seconds
  | { type: "pong"; time: number }
  | LaptopState
  | { type: "ack"; id: string }
  | { type: "error"; id?: string; code: string; message: string };

export type Command = { type: "cmd"; id: string; action: string; value?: number };
export type Connection = {
  send(msg: Command): void;
  /** For dragging: one message at a time, then only the newest of those that piled up. */
  sendNewest(msg: Command): void;
  close(): void;
};

/** Keep a connection to the laptop open, retrying until it says we are not paired. */
export function connect(
  token: string,
  onStatus: (status: Status) => void,
  onMessage: (msg: ServerMessage) => void,
): Connection {
  let socket: WebSocket | null = null;
  let ready = false; // the laptop accepted our token
  let failures = 0;
  let retryTimer: ReturnType<typeof setTimeout> | undefined;
  let openTimer: ReturnType<typeof setTimeout> | undefined;
  let pingTimer: ReturnType<typeof setInterval> | undefined;
  let silenceTimer: ReturnType<typeof setTimeout> | undefined;
  let graceTimer: ReturnType<typeof setTimeout> | undefined; // set from the drop until we connect
  let unreachable = false;
  // Both read when the laptop last answered. The phone side is a stopwatch, not its clock,
  // so a clock that is wrong, or gets corrected, changes nothing.
  let clock = { laptop: 0, phone: 0 };
  const unanswered = new Map<string, ReturnType<typeof setTimeout>>(); // by command id
  let dragging: string | null = null; // the unanswered sendNewest message
  let newest: Command | null = null; // the one to send after it

  function open() {
    clearTimeout(retryTimer);
    const s = new WebSocket(`ws://${location.host}/ws`);
    socket = s;
    openTimer = setTimeout(() => lost(s), OPEN_TIMEOUT_MS);
    s.onopen = () => s.send(JSON.stringify({ type: "auth", token }));
    s.onmessage = (event) => {
      if (s !== socket) return;
      const msg: ServerMessage = JSON.parse(event.data);
      if (msg.type === "hello" || msg.type === "pong") clock = { laptop: msg.time, phone: performance.now() };
      if (msg.type === "hello") {
        clearTimeout(openTimer);
        ready = true;
        failures = 0;
        stopGrace();
        onStatus("online");
        if (document.visibilityState === "visible") startPinging(SILENCE_MS);
      } else if (msg.type === "pong") {
        expectPong(SILENCE_MS);
      } else {
        if (msg.type !== "state" && msg.id) answered(msg.id);
        onMessage(msg);
      }
    };
    s.onclose = (event) => lost(s, event.code);
  }

  function expectPong(limit: number) {
    clearTimeout(silenceTimer);
    const s = socket;
    silenceTimer = setTimeout(() => s && lost(s), limit);
  }

  function startPinging(limit: number) {
    stopPinging();
    const ping = () => socket?.send('{"type":"ping"}');
    ping();
    pingTimer = setInterval(ping, PING_EVERY_MS);
    expectPong(limit);
  }

  function stopPinging() {
    clearInterval(pingTimer);
    clearTimeout(silenceTimer);
  }

  /** Failed retries call this too, and must not restart the wait. */
  function startGrace() {
    if (document.visibilityState !== "visible") return; // wake() starts it on return
    graceTimer ??= setTimeout(() => {
      unreachable = true;
      onStatus("unreachable");
    }, UNREACHABLE_MS);
  }

  function stopGrace() {
    clearTimeout(graceTimer);
    graceTimer = undefined;
    unreachable = false;
  }

  function answered(id: string) {
    clearTimeout(unanswered.get(id));
    unanswered.delete(id);
    if (id !== dragging) return;
    dragging = null;
    if (newest) sendNewest(newest);
  }

  function forgetUnanswered() {
    unanswered.forEach(clearTimeout);
    unanswered.clear();
    dragging = newest = null;
  }

  // Dropped while offline: a late play/pause would be a surprise.
  function send(msg: Command) {
    const s = socket;
    if (!ready || s?.readyState !== WebSocket.OPEN) return;
    const sent = clock.laptop + (performance.now() - clock.phone) / 1000;
    s.send(JSON.stringify({ ...msg, sent })); // the laptop refuses it if it arrives late
    unanswered.set(msg.id, setTimeout(() => onMessage(
      { type: "error", code: "slow", message: "No answer from your laptop yet" }), REPLY_TIMEOUT_MS));
  }

  function sendNewest(msg: Command) {
    newest = msg;
    if (dragging !== null) return;
    newest = null;
    send(msg);
    if (unanswered.has(msg.id)) dragging = msg.id;
  }

  function lost(s: WebSocket, code?: number) {
    if (s !== socket) return; // an old socket reporting late
    if (code === CLOSE_NOT_PAIRED) {
      close();
      onStatus("refused");
      return;
    }
    socket = null;
    ready = false;
    stopPinging();
    clearTimeout(openTimer);
    s.close();
    if (code === CLOSE_UNAVAILABLE) {
      stopGrace(); // it was reached
      onStatus("unavailable");
    } else {
      startGrace();
      if (!unreachable) onStatus("offline");
    }
    if (unanswered.size) {
      forgetUnanswered();
      onMessage({ type: "error", code: "lost", message: "No answer from your laptop. Reconnecting…" });
    }
    retryTimer = setTimeout(open, Math.min(FIRST_RETRY_MS * 2 ** failures++, MAX_RETRY_MS));
  }

  // Phones pause timers in the background, so stop checking there and check at once on return.
  function wake() {
    if (!ready) {
      if (unreachable) onStatus("offline"); // so unlocking the phone doesn't flash the old message
      stopGrace();
      startGrace();
    }
    if (document.visibilityState !== "visible") {
      stopPinging();
    } else if (socket === null) {
      failures = 0;
      open();
    } else if (ready) {
      startPinging(REOPEN_SILENCE_MS);
    }
  }

  function close() {
    document.removeEventListener("visibilitychange", wake);
    window.removeEventListener("online", wake);
    clearTimeout(retryTimer);
    clearTimeout(openTimer);
    stopPinging();
    stopGrace();
    const s = socket;
    socket = null;
    ready = false;
    forgetUnanswered();
    s?.close();
  }

  document.addEventListener("visibilitychange", wake);
  window.addEventListener("online", wake);
  startGrace();
  open();

  return { send, sendNewest, close };
}
