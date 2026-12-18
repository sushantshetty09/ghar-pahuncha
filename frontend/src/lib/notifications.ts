/** Browser notifications for nudges and group alerts, raised when a poll sees something new. */

import type { GroupState } from "./api";

const SEEN_KEY = "litHome.notified.v1";
const PROMPT_KEY = "litHome.notifyPrompt.v1";
const MAX_SEEN = 200;

export function notificationsSupported(): boolean {
  return typeof window !== "undefined" && "Notification" in window;
}

export function currentPermission(): NotificationPermission | "unsupported" {
  return notificationsSupported() ? Notification.permission : "unsupported";
}

/** Registers the tiny service worker so notifications still show while the tab is in the background. */
export async function registerNotificationWorker(): Promise<void> {
  if (!("serviceWorker" in navigator)) return;
  try {
    await navigator.serviceWorker.register("/sw.js", { scope: "/" });
  } catch {
    // no worker (e.g. not served over https): we fall back to plain Notification
  }
}

export async function askPermission(): Promise<NotificationPermission | "unsupported"> {
  if (!notificationsSupported()) return "unsupported";
  try {
    return await Notification.requestPermission();
  } catch {
    return Notification.permission;
  }
}

export function promptDismissed(): boolean {
  try {
    return localStorage.getItem(PROMPT_KEY) === "dismissed";
  } catch {
    return false;
  }
}

export function dismissPrompt(): void {
  try {
    localStorage.setItem(PROMPT_KEY, "dismissed");
  } catch {
    // storage blocked: the prompt may come back next time
  }
}

function loadSeen(): string[] {
  try {
    const raw = JSON.parse(localStorage.getItem(SEEN_KEY) ?? "[]");
    return Array.isArray(raw) ? raw.filter((x) => typeof x === "string") : [];
  } catch {
    return [];
  }
}

/** Records keys as seen. Returns the ones that weren't seen before (shared across tabs). */
export function claimUnseen(keys: string[]): string[] {
  const seen = loadSeen();
  const fresh = keys.filter((k) => !seen.includes(k));
  if (fresh.length) {
    try {
      localStorage.setItem(SEEN_KEY, JSON.stringify([...seen, ...fresh].slice(-MAX_SEEN)));
    } catch {
      // storage blocked: the notification tag still stops the OS from stacking duplicates
    }
  }
  return fresh;
}

export interface PendingNotification {
  /** One per trip per escalation level, so a repeated nudge never notifies twice. */
  key: string;
  title: string;
  body: string;
  url: string;
}

/** A new nudge for me, or a new group alert about someone else. */
export function notificationsFor(state: GroupState, myId: string | undefined): PendingNotification[] {
  const names = new Map(state.members.map((m) => [m.memberId, m.displayName]));
  const url = `/g/${state.group.groupId}`;
  const out: PendingNotification[] = [];
  for (const trip of state.trips) {
    const events = trip.events ?? [];
    const base = `${state.group.groupId}:${trip.memberId}:${trip.leftAt}`;
    const nudge = [...events].reverse().find((e) => e.kind === "nudge");
    if (nudge && myId && trip.memberId === myId && trip.status !== "home") {
      out.push({ key: `${base}:nudge`, title: "Lit Home is checking in 🏮", body: nudge.message, url });
    }
    const alert = [...events].reverse().find((e) => e.kind === "alert");
    if (alert && trip.memberId !== myId && trip.status === "alert") {
      const name = names.get(trip.memberId) ?? "A friend";
      out.push({ key: `${base}:alert`, title: `Check on ${name}`, body: [alert.message, alert.detail].filter(Boolean).join(" "), url });
    }
  }
  return out;
}

export async function showNotification(n: PendingNotification): Promise<void> {
  if (currentPermission() !== "granted") return;
  const options: NotificationOptions = { body: n.body, tag: n.key, data: { url: n.url } };
  try {
    const reg = "serviceWorker" in navigator ? await navigator.serviceWorker.getRegistration() : undefined;
    if (reg?.active) {
      await reg.showNotification(n.title, options);
      return;
    }
  } catch {
    // fall through to a page notification
  }
  try {
    const shown = new Notification(n.title, options);
    shown.onclick = () => {
      window.focus();
      if (location.pathname !== n.url) location.assign(n.url);
      shown.close();
    };
  } catch {
    // some mobile browsers only allow notifications through a service worker
  }
}
