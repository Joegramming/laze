type Playback = {
  position: number | null;
  length: number | null;
  rate: number | null;
  playing: boolean;
  receivedAt: number; // on the phone's clock, in ms
};

/** Where playback is now, counted on from the laptop's last report. */
export function positionNow(p: Playback, now: number): number {
  const passed = p.playing ? Math.max(0, now - p.receivedAt) / 1000 * (p.rate ?? 1) : 0;
  return Math.max(0, Math.min((p.position ?? 0) + passed, p.length ?? 0));
}

/** 75 becomes "1:15", and 3675 becomes "1:01:15". */
export function clock(seconds: number): string {
  const two = (n: number) => String(Math.floor(n) % 60).padStart(2, "0");
  const minutes = seconds / 60;
  return minutes < 60 ? `${Math.floor(minutes)}:${two(seconds)}`
    : `${Math.floor(minutes / 60)}:${two(minutes)}:${two(seconds)}`;
}
