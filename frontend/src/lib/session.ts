/** Remembers which party you're in, so a refresh keeps you there. */

export interface Session {
  groupId: string;
  memberId: string;
  memberToken: string;
}

const KEY = "litHome.session.v1";

export function loadSession(): Session | null {
  try {
    const raw = localStorage.getItem(KEY);
    if (!raw) return null;
    const s = JSON.parse(raw);
    if (typeof s?.groupId === "string" && typeof s?.memberId === "string" && typeof s?.memberToken === "string") {
      return { groupId: s.groupId, memberId: s.memberId, memberToken: s.memberToken };
    }
  } catch {
    // storage blocked (private mode) or corrupted: behave as signed out
  }
  return null;
}

export function saveSession(session: Session): void {
  try {
    localStorage.setItem(KEY, JSON.stringify(session));
  } catch {
    // storage blocked: the session just won't survive a refresh
  }
}

export function clearSession(): void {
  try {
    localStorage.removeItem(KEY);
  } catch {
    // ignore
  }
}
