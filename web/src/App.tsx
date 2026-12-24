import { useEffect, useRef, useState, type ReactNode } from "react";
import { forgetToken, pair, savedToken, takeCode } from "./lib/pairing.ts";
import { connect, type Command, type Connection, type LaptopState, type Status } from "./lib/socket.ts";
import NowPlaying from "./NowPlaying.tsx";
import Slider from "./Slider.tsx";

const UNPAIRED = "Scan the QR on your laptop";
const STATUS_TEXT: Record<Status, string> = {
  online: "Connected",
  offline: "Reconnecting…",
  refused: UNPAIRED,
  unavailable: "Your laptop can't read its list of paired phones. Check the Laze window.",
};

const MESSAGE_MS = 5000;

const ICONS = {
  play: "M7 4v16l13-8z",
  pause: "M6 4h4v16H6zM14 4h4v16h-4z",
  next: "M5 5v14l10-7zM16 5h3v14h-3z",
  previous: "M19 5v14L9 12zM5 5h3v14H5z",
  volume: "M4 9v6h4l5 4V5L8 9zM15.5 8.5v7a4 4 0 0 0 0-7z",
  muted: "M4 9v6h4l5 4V5L8 9zM15 9l1.2-1.2 2.3 2.3 2.3-2.3L22 9l-2.3 2.3L22 13.6l-1.2 1.2-2.3-2.3-2.3 2.3-1.2-1.2 2.3-2.3z",
};

function Icon({ name }: { name: keyof typeof ICONS }) {
  return <svg viewBox="0 0 24 24" aria-hidden="true"><path d={ICONS[name]} /></svg>;
}

export default function App() {
  const connection = useRef<Connection>(null);
  const nextId = useRef(1);
  const [status, setStatus] = useState<Status>("offline");
  const [message, setMessage] = useState("");
  const [laptop, setLaptop] = useState<(LaptopState & { receivedAt: number }) | null>(null);
  const online = status === "online" && laptop !== null;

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
      }, (msg) => {
        if (msg.type === "state") setLaptop({ ...msg, receivedAt: Date.now() });
        else if (msg.type === "error") setMessage(msg.message);
      });
    }
  }, []);

  useEffect(() => {
    if (status !== "online" || !message) return;
    const timer = setTimeout(() => setMessage(""), MESSAGE_MS);
    return () => clearTimeout(timer);
  }, [message, status]);

  function command(action: string, value?: number): Command {
    setMessage("");
    return { type: "cmd", id: `c-${nextId.current++}`, action, value };
  }

  const run = (action: string, value?: number) => connection.current?.send(command(action, value));

  /** A dimmed button still sends its tap: the laptop answers with the reason. */
  function button(action: string, label: string, content: ReactNode, available = true) {
    return (
      <button className={action} aria-label={label} disabled={!online} aria-disabled={!available}
        onClick={() => { navigator.vibrate?.(10); run(action); }}>
        {content}
      </button>
    );
  }

  const volume = laptop?.volume ?? null;
  const muted = laptop?.muted ?? false;
  return (
    <main>
      <p role="status">{message || STATUS_TEXT[status]}</p>
      {laptop && <NowPlaying key={laptop.title} laptop={laptop} disabled={!online || !laptop.seek}
        onSeek={(seconds) => run("seek_to", seconds)}
        onStep={(up) => run(up ? "seek_forward" : "seek_back")} />}
      <div className="controls">
        <div className="row">
          {button(muted ? "unmute" : "mute", muted ? "Unmute" : "Mute",
            <Icon name={muted ? "muted" : "volume"} />, volume !== null)}
          <span className="level">{volume === null ? "No volume" : muted ? `Muted (${volume}%)` : `${volume}%`}</span>
        </div>
        <div className="row">
          {button("volume_down", "Volume down", "−", volume !== null)}
          <Slider label="Volume" value={volume ?? 0} max={100} disabled={!online || volume === null}
            text={(value) => `${value}%${muted ? ", muted" : ""}`}
            onDrag={(value) => value !== null && connection.current?.sendNewest(command("set_volume", value))}
            onStep={(up) => run(up ? "volume_up" : "volume_down")} />
          {button("volume_up", "Volume up", "+", volume !== null)}
        </div>
        <div className="row">
          {button("seek_back", "Back 10 seconds", "−10s", laptop?.seek)}
          {button("seek_forward", "Forward 10 seconds", "+10s", laptop?.seek)}
        </div>
        <div className="row">
          {button("previous", "Previous", <Icon name="previous" />, laptop?.previous)}
          {button("next", "Next", <Icon name="next" />, laptop?.next)}
        </div>
        {button("play_pause", laptop?.playing ? "Pause" : "Play",
          <Icon name={laptop?.playing ? "pause" : "play"} />)}
      </div>
    </main>
  );
}
