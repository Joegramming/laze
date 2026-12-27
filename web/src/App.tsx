import { useEffect, useRef, useState, type ReactNode } from "react";
import { forgetToken, pair, savedToken, takeCode } from "./lib/pairing.ts";
import { savedSkip, saveSkip } from "./lib/skip.ts";
import { connect, type Command, type Connection, type LaptopState, type Status } from "./lib/socket.ts";
import NowPlaying from "./NowPlaying.tsx";
import Slider from "./Slider.tsx";

const MESSAGE_MS = 5000;

const ICONS = {
  play: "M7.5 4.2v15.6L20 12z",
  pause: "M6 4.5h4.2v15H6zM13.8 4.5H18v15h-4.2z",
  next: "M5 5.5v13L15.5 12zM16.8 5.5H19v13h-2.2z",
  previous: "M19 5.5v13L8.5 12zM5 5.5h2.2v13H5z",
  volume: "M4 9.5v5h3.5L12 18.5v-13L7.5 9.5zM15.5 9.2a4 4 0 0 1 0 5.6M18.2 6.8a7.5 7.5 0 0 1 0 10.4",
  muted: "M4 9.5v5h3.5L12 18.5v-13L7.5 9.5zM16 9.5l5 5M21 9.5l-5 5",
};

function Icon({ name }: { name: keyof typeof ICONS }) {
  return <svg viewBox="0 0 24 24" aria-hidden="true"><path d={ICONS[name]} /></svg>;
}

const CRATERS = (
  <svg className="craters" viewBox="0 0 520 520" aria-hidden="true">
    <circle cx="142" cy="122" r="27" /><circle cx="186" cy="186" r="13" /><circle cx="392" cy="150" r="38" />
    <circle cx="352" cy="62" r="12" /><circle cx="104" cy="196" r="16" />
  </svg>
);

/** Shown instead of the buttons when the laptop won't let this phone in. */
function Problem({ title, children }: { title: string; children: ReactNode }) {
  return (
    <main>
      <div role="alert"><h1>{title}</h1><p className="message">{children}</p></div>
      <div className="moon">{CRATERS}</div>
    </main>
  );
}

export default function App() {
  const connection = useRef<Connection>(null);
  const nextId = useRef(1);
  const [status, setStatus] = useState<Status>("offline");
  const [message, setMessage] = useState("");
  const [laptop, setLaptop] = useState<(LaptopState & { receivedAt: number }) | null>(null);
  const [skip, setSkip] = useState(savedSkip);
  const otherSkip = skip === 5 ? 10 : 5;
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
      if (!token) throw new Error("If no QR is showing, choose Pair a phone from the Laze icon on your laptop.");
      setMessage("");
      connection.current = connect(token, (next) => {
        if (next === "refused") forgetToken();
        setStatus(next);
        setMessage(next === "refused" ? "This phone is no longer paired. Choose Pair a phone from the Laze icon on your laptop." : "");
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
  function button(action: string, label: string, content: ReactNode, available = true, className = action, value?: number) {
    return (
      <button className={className} aria-label={label} disabled={!online} aria-disabled={!available}
        onClick={() => { navigator.vibrate?.(10); run(action, value); }}>
        {content}
      </button>
    );
  }

  if (status === "refused") return <Problem title="Scan the QR on your laptop">{message}</Problem>;
  if (status === "unavailable") {
    return <Problem title="Your laptop can't read its list of paired phones">Choose Pair a phone from the Laze icon on your laptop to see why.</Problem>;
  }

  const volume = laptop?.volume ?? null;
  const muted = laptop?.muted ?? false;
  const playing = laptop?.playing ?? false;
  return (
    <main className={online ? "" : "offline"}>
      {/* Before the first connection there is no artist to put a message under. */}
      <p className="connection" role="status">
        {(!laptop && message) || (status === "online" ? "Connected" : laptop ? "Reconnecting…" : "Connecting…")}
      </p>
      {/* Only this phone uses it, so it works without a connection too. */}
      <button className="skip" aria-label={`Skip: ${skip}s. Change to ${otherSkip} seconds`}
        onClick={() => { navigator.vibrate?.(10); saveSkip(otherSkip); setSkip(otherSkip); }}>
        Skip: {skip}s
      </button>
      {/* In place of the title and time bar: under a long title it would push the volume row into the buttons. */}
      {status === "unreachable" ? (
        <div className="now" role="alert">
          <h1>Can't reach your laptop.</h1>
          <p className="message">
            Check that it's awake, Laze is running, and both are on the same Wi-Fi. If it still
            doesn't work, choose Pair a phone on the laptop and scan again.
          </p>
        </div>
      ) : laptop && <NowPlaying key={laptop.title} laptop={laptop} disabled={!online || !laptop.seek}
        onSeek={(seconds) => run("seek_to", seconds)}
        onStep={(up) => run(up ? "seek_forward" : "seek_back", skip)}>
        <p className="message" role="status">{message}</p>
      </NowPlaying>}
      <div className="volume">
        {button(muted ? "unmute" : "mute", muted ? "Unmute" : "Mute",
          <Icon name={muted ? "muted" : "volume"} />, volume !== null)}
        {button("volume_down", "Volume down", "−", volume !== null)}
        <Slider label="Volume" value={volume ?? 0} max={100} disabled={!online || volume === null}
          text={(value) => `${value}%${muted ? ", muted" : ""}`}
          onDrag={(value) => value !== null && connection.current?.sendNewest(command("set_volume", value))}
          onStep={(up) => run(up ? "volume_up" : "volume_down")} />
        {button("volume_up", "Volume up", "+", volume !== null)}
        <span className="level">{volume ?? "–"}</span>
      </div>
      {button("previous", "Previous", <Icon name="previous" />, laptop?.previous)}
      {button("seek_back", `Back ${skip} seconds`, `−${skip}s`, laptop?.seek, "seek_back", skip)}
      {button("seek_forward", `Forward ${skip} seconds`, `+${skip}s`, laptop?.seek, "seek_forward", skip)}
      {button("next", "Next", <Icon name="next" />, laptop?.next)}
      {button("play_pause", playing ? "Pause" : "Play",
        <>{CRATERS}<Icon name={playing ? "pause" : "play"} /></>, true, playing ? "moon playing" : "moon")}
    </main>
  );
}
