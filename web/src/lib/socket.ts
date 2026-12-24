const FIRST_RETRY_MS = 500;
const MAX_RETRY_MS = 8000;
const OPEN_TIMEOUT_MS = 5000;

export type ServerMessage =
  | { type: "ack"; id: string }
  | { type: "error"; id?: string; code: string; message: string };

export type Connection = { send(msg: object): void; close(): void };

/** Keep a connection to the laptop open, retrying until close() is called. */
export function connect(
  onOnline: (online: boolean) => void,
  onMessage: (msg: ServerMessage) => void,
): Connection {
  let socket: WebSocket | null = null;
  let failures = 0;
  let retryTimer: ReturnType<typeof setTimeout> | undefined;
  let openTimer: ReturnType<typeof setTimeout> | undefined;

  function open() {
    clearTimeout(retryTimer);
    const s = new WebSocket(`ws://${location.host}/ws`);
    socket = s;
    openTimer = setTimeout(() => lost(s), OPEN_TIMEOUT_MS);
    s.onopen = () => {
      if (s !== socket) return;
      clearTimeout(openTimer);
      failures = 0;
      onOnline(true);
    };
    s.onmessage = (event) => { if (s === socket) onMessage(JSON.parse(event.data)); };
    s.onclose = () => lost(s);
  }

  function lost(s: WebSocket) {
    if (s !== socket) return; // an old socket reporting late
    socket = null;
    clearTimeout(openTimer);
    s.close();
    onOnline(false);
    retryTimer = setTimeout(open, Math.min(FIRST_RETRY_MS * 2 ** failures++, MAX_RETRY_MS));
  }

  // Phones pause timers in the background, so retry as soon as the page is back.
  function wake() {
    if (document.visibilityState === "visible" && socket === null) {
      failures = 0;
      open();
    }
  }

  document.addEventListener("visibilitychange", wake);
  window.addEventListener("online", wake);
  open();

  return {
    // Dropped while offline: a late play/pause would be a surprise.
    send(msg) {
      if (socket?.readyState === WebSocket.OPEN) socket.send(JSON.stringify(msg));
    },
    close() {
      document.removeEventListener("visibilitychange", wake);
      window.removeEventListener("online", wake);
      clearTimeout(retryTimer);
      clearTimeout(openTimer);
      const s = socket;
      socket = null;
      s?.close();
    },
  };
}
