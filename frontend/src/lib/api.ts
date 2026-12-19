/** Typed client for the Lit Home API. */

export type TripStatus = "travelling" | "late" | "alert" | "stopped" | "home";
export type Reply = "reached" | "stopped_ok";
export type FogLevel = "clear" | "haze" | "mist" | "fog" | "dense";

export interface FogInfo {
  /** null when the weather couldn't be fetched. */
  visibilityM: number | null;
  fogFactor: number;
  fogLevel: FogLevel;
  source: "open-meteo" | "override" | "fallback";
}

export type DecisionAction = "wait" | "nudge" | "alert_group";
export type DecidedBy = "agent" | "rules" | "hard-floor";

/** What the checker decided about an overdue trip. */
export interface Decision {
  action: DecisionAction;
  /** One plain sentence. */
  reason: string;
  /** What was sent (empty for wait). */
  message: string;
  decidedBy: DecidedBy;
  at: string;
  minutesOverdue: number;
  fogLevel?: FogLevel | null;
}

export interface TripEvent {
  kind: "late" | "wait" | "nudge" | "alert" | "stopped" | "reached";
  id?: string;
  at: string;
  message: string;
  detail?: string;
  decidedBy?: DecidedBy | null;
}

export interface DemoSettings {
  fogOverride: FogLevel | null;
  timeScale: number;
}

export interface GroupInfo {
  groupId: string;
  name: string;
  joinCode: string;
  createdAt: string;
  partyLabel?: string | null;
}

export interface MemberInfo {
  memberId: string;
  displayName: string;
  /** Position of their house on the horizon, 0-5. */
  houseIndex: number;
  homeLabel: string;
  joinedAt: string;
  /** Clear-weather ride from the party, in minutes. Only on the board. */
  baseEtaMinutes?: number;
}

export interface TripInfo {
  memberId: string;
  status: TripStatus;
  leftAt: string;
  baseEtaMinutes: number;
  fogFactor: number;
  visibilityM?: number | null;
  fogLevel?: FogLevel | null;
  expectedArrivalAt: string;
  escalationLevel: 0 | 1 | 2;
  lastPingAt?: string | null;
  lastReplyAt?: string | null;
  lastReply?: Reply | null;
  lastDecision?: Decision | null;
  events?: TripEvent[];
  updatedAt: string;
}

export interface GroupState {
  group: GroupInfo;
  members: MemberInfo[];
  trips: TripInfo[];
  /** Fog at the party right now. */
  fog: FogInfo;
  serverTime: string;
  /** Simulated fog and/or sped-up time, for recording demos. */
  demo: boolean;
  demoSettings?: DemoSettings;
}

export interface JoinResult {
  groupId: string;
  memberToken: string;
  member: MemberInfo;
}

export interface Credentials {
  memberId: string;
  memberToken: string;
}

export class ApiError extends Error {
  /** "network": couldn't reach the server at all. "http": the server said no. */
  readonly kind: "network" | "http";
  readonly status: number;
  readonly code: string;

  constructor(kind: "network" | "http", status: number, code: string, message: string) {
    super(message);
    this.kind = kind;
    this.status = status;
    this.code = code;
  }
}

const BASE = (import.meta.env.VITE_API_URL ?? (import.meta.env.DEV ? "http://localhost:3000" : "")).replace(/\/+$/, "");
const TIMEOUT_MS = 12_000;

async function request<T>(method: "GET" | "POST", path: string, body?: unknown, token?: string): Promise<T> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), TIMEOUT_MS);
  let res: Response;
  try {
    res = await fetch(`${BASE}${path}`, {
      method,
      headers: {
        ...(body !== undefined ? { "Content-Type": "application/json" } : {}),
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: body !== undefined ? JSON.stringify(body) : undefined,
      signal: controller.signal,
    });
  } catch {
    throw new ApiError("network", 0, "network", "Couldn't reach the server");
  } finally {
    clearTimeout(timer);
  }
  const data = await res.json().catch(() => null);
  if (!res.ok) {
    throw new ApiError("http", res.status, data?.error?.code ?? "http_error", data?.error?.message ?? `Request failed (${res.status})`);
  }
  return data as T;
}

/** POST /groups */
export async function createGroup(input: {
  name: string;
  partyLabel?: string;
  partyLat?: number;
  partyLng?: number;
}): Promise<GroupInfo> {
  return (await request<{ group: GroupInfo }>("POST", "/groups", input)).group;
}

/** POST /groups/join */
export function joinGroup(input: {
  joinCode: string;
  displayName: string;
  homeLabel: string;
  homeLat: number;
  homeLng: number;
  contactEmail?: string;
}): Promise<JoinResult> {
  return request<JoinResult>("POST", "/groups/join", input);
}

/** GET /groups/{groupId} */
export function getGroup(groupId: string): Promise<GroupState> {
  return request<GroupState>("GET", `/groups/${encodeURIComponent(groupId)}`);
}

/** POST /groups/{groupId}/leave */
export async function leave(groupId: string, me: Credentials): Promise<TripInfo> {
  return (
    await request<{ trip: TripInfo }>("POST", `/groups/${encodeURIComponent(groupId)}/leave`, { memberId: me.memberId }, me.memberToken)
  ).trip;
}

/** POST /groups/{groupId}/reply */
export async function reply(groupId: string, me: Credentials, answer: Reply, minutes?: number): Promise<TripInfo> {
  return (
    await request<{ trip: TripInfo }>(
      "POST",
      `/groups/${encodeURIComponent(groupId)}/reply`,
      { memberId: me.memberId, reply: answer, ...(minutes ? { minutes } : {}) },
      me.memberToken,
    )
  ).trip;
}

/** What the backend is doing, for the demo's "under the hood" panel (GET /debug/hood, demo mode only). */
export interface HoodState {
  serverTime: string;
  runtime: string;
  store: string;
  checker: {
    at: string;
    source: string;
    runtime: string;
    tripsChecked: number;
    decisions: number;
    durationMs: number;
    agent: { framework: string; provider: string; modelId: string; ready: boolean };
  } | null;
  decisions: {
    eventId: string;
    at: string;
    name: string;
    kind: "wait" | "nudge" | "alert";
    message: string;
    decidedBy: DecidedBy | null;
    /** Which route produced it, e.g. "agent" or "rules (timeout)". Null for runs before the panel. */
    path: string | null;
    /** What each channel answered, e.g. {"in-app": "on the board for 4", "email": "published for 2"}. */
    notified: Record<string, string> | null;
  }[];
  tables: { table: string; reads: string; partyItems: number; totalItems: number }[];
  fog: FogInfo;
  demoSettings: DemoSettings;
}

/** GET /debug/hood?groupId=... (404 outside demo mode) */
export function getHood(groupId: string): Promise<HoodState> {
  return request<HoodState>("GET", `/debug/hood?groupId=${encodeURIComponent(groupId)}`);
}
