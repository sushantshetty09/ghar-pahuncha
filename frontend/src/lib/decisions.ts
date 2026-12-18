import type { DecidedBy, Decision, TripInfo } from "./api";

const FOG_WORDS: Record<string, string> = { haze: " in haze", mist: " in mist", fog: " in fog", dense: " in dense fog" };

export const DECIDED_BY_TAG: Record<DecidedBy, string> = {
  agent: "AI",
  rules: "rules",
  "hard-floor": "safety rule",
};

/** The checker's latest decision, while it still describes what's going on. */
export function currentDecision(trip: TripInfo | undefined): Decision | null {
  const d = trip?.lastDecision;
  if (!trip || !d) return null;
  if (trip.status !== "late" && trip.status !== "alert") return null;
  // a reply after the decision (e.g. "stopped, all good") supersedes it
  if (trip.lastReplyAt && Date.parse(trip.lastReplyAt) > Date.parse(d.at)) return null;
  return d;
}

/** "6 min past ETA in dense fog → sent Kabir a gentle nudge" */
export function decisionNote(d: Decision, name: string): string {
  const late = d.minutesOverdue >= 1 ? `${d.minutesOverdue} min past ETA` : "Just past ETA";
  const fog = FOG_WORDS[d.fogLevel ?? ""] ?? "";
  const what =
    d.action === "nudge"
      ? `sent ${name} a gentle nudge`
      : d.action === "wait"
        ? `giving ${name} a few more minutes`
        : `asked everyone to check on ${name}`;
  return `${late}${fog} → ${what}`;
}

/** Real-world minutes for a span of trip time (sped up in demo mode). */
export function storyMinutes(ms: number, timeScale = 1): number {
  return Math.max(0, Math.round((ms * timeScale) / 60_000));
}

/** "12 min", "1 h 5 min" */
export function formatDuration(minutes: number): string {
  if (minutes < 60) return `${minutes} min`;
  const h = Math.floor(minutes / 60);
  const m = minutes % 60;
  return m ? `${h} h ${m} min` : `${h} h`;
}

/** What we last heard, for "Check on <name>". */
export function lastKnown(trip: TripInfo, nowMs: number, timeScale = 1): string {
  const left = `left ${formatDuration(storyMinutes(nowMs - Date.parse(trip.leftAt), timeScale))} ago`;
  if (trip.lastReply === "stopped_ok" && trip.lastReplyAt) {
    const ago = formatDuration(storyMinutes(nowMs - Date.parse(trip.lastReplyAt), timeScale));
    return `Last said they'd stopped for a bit, ${ago} ago. They ${left}.`;
  }
  return `No word since they left. They ${left}.`;
}
