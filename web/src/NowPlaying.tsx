import { useEffect, useState, type ReactNode } from "react";
import type { LaptopState } from "./lib/socket.ts";
import { clock, positionNow } from "./lib/time.ts";
import Slider from "./Slider.tsx";

const LONG_TITLE = 50; // characters; longer titles get smaller letters
const HOLD_MS = 3500; // a little longer than the laptop waits before reporting a failed seek

type Props = {
  laptop: LaptopState & { receivedAt: number };
  disabled: boolean;
  onSeek(seconds: number): void;
  onStep(up: boolean): void;
  /** The message line, shown under the artist. */
  children: ReactNode;
};

export default function NowPlaying({ laptop, disabled, onSeek, onStep, children }: Props) {
  const [now, setNow] = useState(Date.now);
  const [dragged, setDragged] = useState<number | null>(null);
  const [asked, setAsked] = useState<number | null>(null); // a seek the laptop hasn't shown yet

  useEffect(() => {
    if (!laptop.playing) return;
    const timer = setInterval(() => setNow(Date.now()), 500);
    return () => clearInterval(timer);
  }, [laptop.playing]);

  // Without this the thumb would jump back for a moment after each seek.
  useEffect(() => {
    if (asked === null) return;
    const timer = setTimeout(() => setAsked(null), HOLD_MS);
    return () => clearTimeout(timer);
  }, [asked]);
  useEffect(() => {
    if (asked !== null && Math.abs((laptop.position ?? 0) - asked) < 3) setAsked(null);
  }, [laptop]);

  if (laptop.title === null) return <div className="now"><h1 className="quiet">Nothing is playing</h1>{children}</div>;

  const position = asked ?? Math.floor(positionNow(laptop, Math.max(now, laptop.receivedAt)));
  return (
    <div className="now">
      <h1 className={laptop.title.length > LONG_TITLE ? "long" : ""} dir="auto">{laptop.title || "No title"}</h1>
      {laptop.artist && <p className="artist" dir="auto">{laptop.artist}</p>}
      {children}
      {laptop.length !== null && (
        <div className="time">
          <Slider label="Time" value={position} max={laptop.length} disabled={disabled}
            text={(value) => `${clock(value)} of ${clock(laptop.length!)}`} onDrag={setDragged}
            onRelease={(seconds) => { setAsked(seconds); onSeek(seconds); }} onStep={onStep} />
          <div><span>{clock(dragged ?? position)}</span><span>{clock(laptop.length)}</span></div>
        </div>
      )}
    </div>
  );
}
