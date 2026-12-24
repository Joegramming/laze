import { useRef, useState, type KeyboardEvent, type PointerEvent } from "react";
import { startDrag } from "./lib/drag.ts";

type Props = {
  label: string;
  value: number;
  max: number;
  disabled: boolean;
  text(value: number): string;
  /** Called for every new value while dragging, and with null when the drag ends. */
  onDrag(value: number | null): void;
  /** Called when the finger lifts after a drag, but not if Android takes the touch away. */
  onRelease?(value: number): void;
  onStep(up: boolean): void;
};

/** Only dragging moves it: a tap does nothing, so a stray touch is harmless. */
export default function Slider({ label, value, max, disabled, text, onDrag, onRelease, onStep }: Props) {
  const move = useRef<ReturnType<typeof startDrag>>(null);
  const [dragged, setDragged] = useState<number | null>(null);
  const shown = dragged ?? value; // the laptop's updates wait until the finger lifts

  function down(event: PointerEvent<HTMLDivElement>) {
    if (disabled || move.current || !event.isPrimary) return;
    event.currentTarget.setPointerCapture(event.pointerId);
    move.current = startDrag(event.clientX, event.currentTarget.clientWidth, value, max,
      (next) => { setDragged(next); onDrag(next); });
  }

  function end(event: PointerEvent) {
    if (!event.isPrimary || !move.current) return;
    move.current = null;
    if (event.type === "pointerup" && dragged !== null) onRelease?.(dragged);
    setDragged(null);
    onDrag(null);
  }

  function key(event: KeyboardEvent) {
    const up = event.key === "ArrowUp" || event.key === "ArrowRight";
    if (disabled || (!up && event.key !== "ArrowDown" && event.key !== "ArrowLeft")) return;
    event.preventDefault();
    onStep(up);
  }

  const place = `${(shown / max) * 100}%`;
  return (
    <div
      className="slider" role="slider" tabIndex={disabled ? -1 : 0} aria-label={label}
      aria-valuemin={0} aria-valuemax={max} aria-valuenow={shown} aria-valuetext={text(shown)}
      aria-disabled={disabled} onKeyDown={key}
      onPointerDown={down} onPointerMove={(event) => event.isPrimary && move.current?.(event.clientX)}
      onPointerUp={end} onPointerCancel={end}
    >
      <div className="track"><div className="fill" style={{ width: place }} /></div>
      {/* Shifted by its own share, so the dot stays inside the track at both ends. */}
      <div className="thumb" style={{ left: place, transform: `translate(-${place}, -50%)` }} />
    </div>
  );
}
