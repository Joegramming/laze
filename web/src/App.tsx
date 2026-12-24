import { useEffect, useRef, useState } from "react";
import { forgetToken, pair, savedToken, takeCode } from "./lib/pairing.ts";
import { connect, type Connection, type Status } from "./lib/socket.ts";

const UNPAIRED = "Scan the QR on your laptop";
const STATUS_TEXT: Record<Status, string> = {
  online: "Connected",
  offline: "Reconnecting…",
  refused: UNPAIRED,
  unavailable: "Your laptop can't read its list of paired phones. Check the Laze window.",
};

export default function App() {
  const connection = useRef<Connection>(null);
  const nextId = useRef(1);
  const [status, setStatus] = useState<Status>("offline");
  const [message, setMessage] = useState("");

  useEffect(() => {
    // Scanning a new QR into this same tab only changes the part after '#'.
    window.addEventListener("hashchange", () => location.reload());
    start().catch((error: Error) => {
      setStatus("refused");
      setMessage(error.message);
    });

    async function start() {
      const code = takeCode();
      if (code) {
        setMessage("Pairing…");
        await pair(code);
      }
      const token = savedToken();
      if (!token) throw new Error(UNPAIRED);
      setMessage("");
      connection.current = connect(token, (next) => {
        if (next === "refused") forgetToken();
        setStatus(next);
        setMessage("");
      }, (msg) => setMessage(msg.type === "error" ? msg.message : ""));
    }
  }, []);

  function playPause() {
    navigator.vibrate?.(10);
    connection.current?.send({ type: "cmd", id: `c-${nextId.current++}`, action: "play_pause" });
  }

  return (
    <main>
      <h1>Laze</h1>
      <button aria-label="Play or pause" disabled={status !== "online"} onClick={playPause}>
        <svg viewBox="0 0 48 24" aria-hidden="true">
          <path d="M4 3v18l16-9zM28 3h5v18h-5zM38 3h5v18h-5z" />
        </svg>
      </button>
      <p role="status">{message || STATUS_TEXT[status]}</p>
    </main>
  );
}
