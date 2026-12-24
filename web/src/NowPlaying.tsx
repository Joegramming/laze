import { useEffect, useState } from "react";
import type { LaptopState } from "./lib/socket.ts";
import { clock, positionNow } from "./lib/time.ts";
import Slider from "./Slider.tsx";

const HOLD_MS = 3500; // a little longer than the laptop waits before reporting a failed seek

type Props = {
  laptop: LaptopState & { receivedAt: number };
  disabled: boolean;
  onSeek(seconds: number): void;
  onStep(up: boolean): void;
};

export default function NowPlaying({ laptop, disabled, onSeek, onStep }: Props) {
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

  if (laptop.title === null) return <div className="now"><p className="title">Nothing is playing</p></div>;

  const position = asked ?? Math.floor(positionNow(laptop, Math.max(now, laptop.receivedAt)));
  return (
    <div className="now">
      <p className="title" dir="auto">{laptop.title || "No title"}</p>
      <p className="artist" dir="auto">{laptop.artist}</p>
      {laptop.length !== null && (
        <div className="row">
          <span className="time">{clock(dragged ?? position)}</span>
          <Slider label="Time" value={position} max={laptop.length} disabled={disabled}
            text={(value) => `${clock(value)} of ${clock(laptop.length!)}`} onDrag={setDragged}
            onRelease={(seconds) => { setAsked(seconds); onSeek(seconds); }} onStep={onStep} />
          <span className="time">{clock(laptop.length)}</span>
        </div>
      )}
    </div>
  );
}
