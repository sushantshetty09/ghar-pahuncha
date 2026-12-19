import type { TripInfo } from "./api";

/** "11:42 pm" (or "11:42:07 pm" with seconds) */
export function formatClock(iso: string | number, seconds = false): string {
  return new Date(iso)
    .toLocaleTimeString("en-IN", { hour: "numeric", minute: "2-digit", ...(seconds ? { second: "2-digit" } : {}), hour12: true })
    .replace(/\s?(AM|PM)$/i, (m) => ` ${m.trim().toLowerCase()}`);
}

/** Never show a traveller at the door before they say they're home. */
const MAX_UNCONFIRMED = 0.94;

/** How far along the way home, 0..1, from timestamps only (we never track location). */
export function tripProgress(trip: TripInfo, nowMs: number): number {
  if (trip.status === "home") return 1;
  const left = Date.parse(trip.leftAt);
  const due = Date.parse(trip.expectedArrivalAt);
  // a stopped traveller stays where they stopped
  const at = trip.status === "stopped" && trip.lastReplyAt ? Date.parse(trip.lastReplyAt) : nowMs;
  if (!(due > left)) return MAX_UNCONFIRMED;
  return Math.min(MAX_UNCONFIRMED, Math.max(0.03, (at - left) / (due - left)));
}
