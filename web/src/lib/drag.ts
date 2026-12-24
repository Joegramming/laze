const DEAD_ZONE_PX = 8;

/** Drag a 0-100 slider from its current value. Touching it without moving does nothing. */
export function startDrag(startX: number, width: number, startValue: number,
  onDrag: (value: number) => void) {
  let origin: number | null = null; // where the finger left the dead zone
  let value = startValue;

  return function move(x: number) {
    if (origin === null) {
      if (Math.abs(x - startX) < DEAD_ZONE_PX) return;
      origin = x;
    }
    const next = Math.round(Math.min(100, Math.max(0, startValue + ((x - origin) / width) * 100)));
    if (next !== value) onDrag(value = next);
  };
}
