const DEAD_ZONE_PX = 8;
const SEND_EVERY_MS = 100;

/** Drag a 0-100 slider from its current value. Touching it without moving does nothing. */
export function startDrag(
  startX: number,
  width: number,
  startValue: number,
  onDrag: (value: number) => void,
  send: (value: number) => void,
) {
  let origin: number | null = null; // where the finger left the dead zone
  let value = startValue;
  let sent = startValue;
  let timer: ReturnType<typeof setTimeout> | undefined;

  function flush() {
    timer = undefined;
    if (value !== sent) send(sent = value);
  }

  return {
    move(x: number) {
      if (origin === null) {
        if (Math.abs(x - startX) < DEAD_ZONE_PX) return;
        origin = x;
      }
      value = Math.round(Math.min(100, Math.max(0, startValue + ((x - origin) / width) * 100)));
      onDrag(value);
      timer ??= setTimeout(flush, SEND_EVERY_MS);
    },
    end() {
      clearTimeout(timer);
      flush();
    },
  };
}
