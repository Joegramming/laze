const FIRST_RETRY_MS = 500;
const MAX_RETRY_MS = 8000;
const OPEN_TIMEOUT_MS = 5000;
const REPLY_TIMEOUT_MS = 4000;
const CLOSE_NOT_PAIRED = 4401;
const CLOSE_UNAVAILABLE = 4503;

export type Status = "online" | "offline" | "refused" | "unavailable";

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
  | { type: "hello" }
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
      if (msg.type === "hello") {
        clearTimeout(openTimer);
        ready = true;
        failures = 0;
        onStatus("online");
      } else {
        if (msg.type !== "state" && msg.id) answered(msg.id);
        onMessage(msg);
      }
    };
    s.onclose = (event) => lost(s, event.code);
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
    s.send(JSON.stringify(msg));
    unanswered.set(msg.id, setTimeout(() => lost(s), REPLY_TIMEOUT_MS));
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
    clearTimeout(openTimer);
    s.close();
    onStatus(code === CLOSE_UNAVAILABLE ? "unavailable" : "offline");
    if (unanswered.size) {
      forgetUnanswered();
      onMessage({ type: "error", code: "lost", message: "No answer from your laptop. Reconnecting…" });
    }
    retryTimer = setTimeout(open, Math.min(FIRST_RETRY_MS * 2 ** failures++, MAX_RETRY_MS));
  }

  // Phones pause timers in the background, so retry as soon as the page is back.
  function wake() {
    if (document.visibilityState === "visible" && socket === null) {
      failures = 0;
      open();
    }
  }

  function close() {
    document.removeEventListener("visibilitychange", wake);
    window.removeEventListener("online", wake);
    clearTimeout(retryTimer);
    clearTimeout(openTimer);
    const s = socket;
    socket = null;
    ready = false;
    forgetUnanswered();
    s?.close();
  }

  document.addEventListener("visibilitychange", wake);
  window.addEventListener("online", wake);
  open();

  return { send, sendNewest, close };
}
