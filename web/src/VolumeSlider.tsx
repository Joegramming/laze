import { useRef, useState, type KeyboardEvent, type PointerEvent } from "react";
import { startDrag } from "./lib/drag.ts";

type Props = {
  value: number;
  muted: boolean;
  disabled: boolean;
  onSet(value: number): void;
  onStep(action: "volume_up" | "volume_down"): void;
};

export default function VolumeSlider({ value, muted, disabled, onSet, onStep }: Props) {
  const drag = useRef<ReturnType<typeof startDrag>>(null);
  const [dragged, setDragged] = useState<number | null>(null);
  const shown = dragged ?? value; // the laptop's updates wait until the finger lifts

  function down(event: PointerEvent<HTMLDivElement>) {
    if (disabled || drag.current || !event.isPrimary) return;
    event.currentTarget.setPointerCapture(event.pointerId);
    drag.current = startDrag(event.clientX, event.currentTarget.clientWidth, value,
      (next) => { setDragged(next); onSet(next); });
  }

  function up() {
    drag.current = null;
    setDragged(null);
  }

  function key(event: KeyboardEvent) {
    const raise = event.key === "ArrowUp" || event.key === "ArrowRight";
    if (disabled || (!raise && event.key !== "ArrowDown" && event.key !== "ArrowLeft")) return;
    event.preventDefault();
    onStep(raise ? "volume_up" : "volume_down");
  }

  return (
    <div
      className="slider" role="slider" tabIndex={disabled ? -1 : 0} aria-label="Volume"
      aria-valuemin={0} aria-valuemax={100} aria-valuenow={shown}
      aria-valuetext={`${shown}%${muted ? ", muted" : ""}`} aria-disabled={disabled}
      onPointerDown={down} onPointerMove={(event) => event.isPrimary && drag.current?.(event.clientX)}
      onPointerUp={(event) => event.isPrimary && up()}
      onPointerCancel={(event) => event.isPrimary && up()} onKeyDown={key}
    >
      <div className="track"><div className="fill" style={{ width: `${shown}%` }} /></div>
      <div className="thumb" style={{ left: `${shown}%` }} />
    </div>
  );
}
