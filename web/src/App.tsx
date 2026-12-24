import { useEffect, useRef, useState } from "react";
import { connect, type Connection } from "./lib/socket.ts";

export default function App() {
  const connection = useRef<Connection>(null);
  const nextId = useRef(1);
  const [online, setOnline] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    const c = connect(setOnline, (msg) => setError(msg.type === "error" ? msg.message : ""));
    connection.current = c;
    return () => c.close();
  }, []);

  function playPause() {
    navigator.vibrate?.(10);
    connection.current?.send({ type: "cmd", id: `c-${nextId.current++}`, action: "play_pause" });
  }

  return (
    <main>
      <h1>Laze</h1>
      <button aria-label="Play or pause" disabled={!online} onClick={playPause}>
        <svg viewBox="0 0 48 24" aria-hidden="true">
          <path d="M4 3v18l16-9zM28 3h5v18h-5zM38 3h5v18h-5z" />
        </svg>
      </button>
      <p role="status">{online ? error || "Connected" : "Reconnecting…"}</p>
    </main>
  );
}
