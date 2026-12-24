const FIRST_RETRY_MS = 500;
const MAX_RETRY_MS = 8000;
const OPEN_TIMEOUT_MS = 5000;
const CLOSE_NOT_PAIRED = 4401;
const CLOSE_UNAVAILABLE = 4503;

export type Status = "online" | "offline" | "refused" | "unavailable";

export type ServerMessage =
  | { type: "hello" }
  | { type: "ack"; id: string }
  | { type: "error"; id?: string; code: string; message: string };

export type Connection = { send(msg: object): void; close(): void };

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
        onMessage(msg);
      }
    };
    s.onclose = (event) => lost(s, event.code);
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
    s?.close();
  }

  document.addEventListener("visibilitychange", wake);
  window.addEventListener("online", wake);
  open();

  return {
    // Dropped while offline: a late play/pause would be a surprise.
    send(msg) {
      if (ready && socket?.readyState === WebSocket.OPEN) socket.send(JSON.stringify(msg));
    },
    close,
  };
}
