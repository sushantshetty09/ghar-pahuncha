import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useParams, useSearchParams } from "react-router";
import { AnimatePresence, motion } from "framer-motion";
import {
  FogScene,
  HoldToLight,
  HouseRow,
  Journeys,
  useSceneLayout,
  type HouseSpec,
  type LanternStatus,
  type Traveller,
} from "../components/scene";
import FogMessage from "../components/ui/FogMessage";
import HelpButton from "../components/ui/HelpButton";
import HoodPanel from "../components/ui/HoodPanel";
import { GlowButton, GlowLink } from "../components/ui/GlowButton";
import { ApiError, getGroup, leave, reply, type DemoSettings, type FogInfo, type GroupState, type TripInfo } from "../lib/api";
import { DECIDED_BY_TAG, currentDecision, decisionNote, formatDuration, lastKnown, storyMinutes } from "../lib/decisions";
import { DEFAULT_DENSITY, FOG_DENSITY, demoLabel, demoLabelShort, fogBadge, fogReason, formatVisibility } from "../lib/fog";
import {
  askPermission,
  claimUnseen,
  currentPermission,
  dismissPrompt,
  notificationsFor,
  promptDismissed,
  showNotification,
} from "../lib/notifications";
import { clearSession, loadSession, saveSession } from "../lib/session";
import { formatClock, tripProgress } from "../lib/time";

const POLL_MS = 10_000;
const HOUSE_SLOTS = 6;

/** Polls the group every 10s (and right away when the tab comes back). */
function useGroup(groupId: string) {
  const [state, setState] = useState<GroupState | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [clockOffset, setClockOffset] = useState(0);
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);

  const refresh = useCallback(async () => {
    clearTimeout(timer.current);
    try {
      const s = await getGroup(groupId);
      setState(s);
      setClockOffset(Date.parse(s.serverTime) - Date.now());
      setError(null);
    } catch (err) {
      setError(err instanceof ApiError ? err : new ApiError("network", 0, "network", String(err)));
    } finally {
      timer.current = setTimeout(refresh, POLL_MS);
    }
  }, [groupId]);

  useEffect(() => {
    refresh();
    const onVisible = () => document.visibilityState === "visible" && refresh();
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      clearTimeout(timer.current);
      document.removeEventListener("visibilitychange", onVisible);
    };
  }, [refresh]);

  return { state, error, clockOffset, refresh };
}

/** A link like /g/<id>#member=<id>&token=<token> signs this browser in as that member (used by the
 * demo seed to open each friend in their own window). The fragment never reaches a server, and it's
 * removed from the address bar straight away. */
function adoptSessionFromLink(groupId: string) {
  const params = new URLSearchParams(window.location.hash.slice(1));
  const memberId = params.get("member");
  const memberToken = params.get("token");
  if (!memberId || !memberToken) return;
  saveSession({ groupId, memberId, memberToken });
  window.history.replaceState(null, "", window.location.pathname + window.location.search);
}

/** Raises a browser notification when a poll brings a new nudge for me or a new group alert. */
function useNotifications(state: GroupState | null, myId: string | undefined) {
  const primed = useRef(false);
  useEffect(() => {
    if (!state) return;
    const keys = notificationsFor(state, myId);
    // What's already there when the board opens is history, not news.
    if (!primed.current) {
      primed.current = true;
      claimUnseen(keys.map((k) => k.key));
      return;
    }
    const fresh = new Set(claimUnseen(keys.map((k) => k.key)));
    for (const n of keys) if (fresh.has(n.key)) void showNotification(n);
  }, [state, myId]);
}

/** Server-aligned "now", ticking every few seconds so progress and ETAs move between polls. */
function useNow(offset: number, everyMs = 5000) {
  const [now, setNow] = useState(() => Date.now() + offset);
  useEffect(() => {
    setNow(Date.now() + offset);
    const id = setInterval(() => setNow(Date.now() + offset), everyMs);
    return () => clearInterval(id);
  }, [offset, everyMs]);
  return now;
}

export default function Board() {
  const { groupId = "" } = useParams();
  useState(() => adoptSessionFromLink(groupId)); // once, before the session is read
  const { state, error, clockOffset, refresh } = useGroup(groupId);
  const now = useNow(clockOffset);
  const session = loadSession();
  const [arrived, setArrived] = useState<ReadonlySet<string>>(new Set());

  const members = useMemo(() => state?.members ?? [], [state]);
  const trips = useMemo(() => new Map((state?.trips ?? []).map((t) => [t.memberId, t])), [state]);
  const mine = session?.groupId === groupId;
  const me = mine ? members.find((m) => m.memberId === session.memberId) : undefined;
  // A saved lantern that isn't on this street any more (e.g. the party's data was reset). Two polls
  // in a row must agree, so a just-joined member missed by one eventually consistent read isn't "lost".
  const missing = mine && !!state && !me;
  const misses = useRef(0);
  const [lost, setLost] = useState(false);
  useEffect(() => {
    if (!state) return;
    misses.current = missing ? misses.current + 1 : 0;
    if (misses.current >= 2) setLost(true);
  }, [state, missing]);
  const [params] = useSearchParams();
  const showHood = params.get("hood") === "1";
  const myTrip = me ? trips.get(me.memberId) : undefined;
  useNotifications(state, me?.memberId);
  const statusOf = (memberId: string): LanternStatus => trips.get(memberId)?.status ?? "idle";
  const allHome = members.length > 0 && members.every((m) => statusOf(m.memberId) === "home");

  // Forget an arrival when that member sets off again.
  useEffect(() => {
    setArrived((a) => {
      const next = new Set([...a].filter((id) => trips.get(id)?.status === "home"));
      return next.size === a.size ? a : next;
    });
  }, [trips]);

  const houses: HouseSpec[] = Array.from({ length: HOUSE_SLOTS }, (_, i) => {
    const m = members.find((x) => x.houseIndex === i);
    if (!m) return { id: `empty-${i}`, lit: allHome };
    return {
      id: m.memberId,
      label: m.memberId === me?.memberId ? "You" : m.displayName,
      lit: statusOf(m.memberId) === "home" && arrived.has(m.memberId),
    };
  });
  const houseKey = houses.map((h) => h.id).join("|");
  const { stageRef, horizonRef, controlsRef, layout } = useSceneLayout(houseKey);

  const travellers: Traveller[] = layout
    ? members.flatMap((m, rank) => {
        const home = layout.anchors[m.memberId];
        if (!home) return [];
        const trip = trips.get(m.memberId);
        const decision = currentDecision(trip);
        return [
          {
            id: m.memberId,
            name: m.memberId === me?.memberId ? `${m.displayName} (you)` : m.displayName,
            status: trip?.status ?? "idle",
            // still at the party: resting on the start line, staggered in two rows so names don't collide
            progress: trip ? tripProgress(trip, now) : (rank % 2) * 0.09,
            home,
            note: decision
              ? {
                  text: decisionNote(decision, m.memberId === me?.memberId ? "you" : m.displayName),
                  tag: DECIDED_BY_TAG[decision.decidedBy],
                  detail: decision.reason,
                  tone: decision.action === "alert_group" ? "alert" : "soft",
                }
              : undefined,
          },
        ];
      })
    : [];

  const markArrived = useCallback((id: string) => setArrived((a) => (a.has(id) ? a : new Set(a).add(id))), []);
  const sizeScale = layout ? Math.min(1.3, Math.max(1, layout.width / 480)) : 1;
  const fatal = error?.kind === "http" && error.status === 404;
  // Forget a saved session that points at a party or lantern that no longer exists.
  useEffect(() => {
    if ((fatal || lost) && loadSession()?.groupId === groupId) clearSession();
  }, [fatal, lost, groupId]);
  const timeScale = state?.demoSettings?.timeScale ?? 1;
  // Friends the group has been asked to check on (not me: I get my own message below).
  const alerts = members.flatMap((m) => {
    const trip = trips.get(m.memberId);
    return trip?.status === "alert" && m.memberId !== me?.memberId ? [{ member: m, trip }] : [];
  });
  // Real fog at the party sets the scene. When everyone's home it thins a little, so the glow shows.
  const realDensity = state ? FOG_DENSITY[state.fog.fogLevel] ?? DEFAULT_DENSITY : DEFAULT_DENSITY;
  const fogDensity = allHome ? realDensity * 0.6 : realDensity;

  const hud = (
    <>
      <header className="absolute top-0 left-0 max-w-[52%] px-6 md:max-w-[62%] pt-[max(env(safe-area-inset-top),1.25rem)] md:px-10 md:pt-8">
        <div className="flex items-center gap-2">
          {/* on phones the demo chip takes this row, so nothing wraps */}
          <p className={`text-[11px] tracking-[0.2em] whitespace-nowrap text-slate-300/60 uppercase ${state?.demo ? "hidden md:block" : ""}`}>
            Lit Home
          </p>
          {state?.demo && <DemoChip settings={state.demoSettings} />}
        </div>
        <h1 className="mt-0.5 line-clamp-2 font-hand text-[1.65rem] leading-[0.95] text-lantern-soft md:text-5xl">
          {state?.group.name ?? " "}
        </h1>
      </header>

      <div className="pointer-events-auto absolute top-[max(env(safe-area-inset-top),1.25rem)] right-4 flex items-center gap-2 md:top-8 md:right-10">
        {state && <CodeChip code={state.group.joinCode} />}
        <HelpButton />
      </div>
      {state && <FogBadge fog={state.fog} />}

      {/* status messages float in the field, below the horizon */}
      <div className="absolute inset-x-0 flex justify-center px-6" style={{ top: "calc(var(--horizon) + 9vh)" }}>
        {!state && !error && <FogMessage busy title="Lighting the lanterns…" />}
        {!state && error && !fatal && (
          <FogMessage busy tone="cold" title="The fog is too thick, retrying…">
            Lit Home's server isn't answering. We'll keep trying every few seconds.
          </FogMessage>
        )}
        {fatal && (
          <div className="pointer-events-auto">
            <FogMessage tone="cold" title="This party drifted away in the fog.">
              <p>The link may be wrong, or the party has ended.</p>
              <GlowLink to="/" variant="quiet" className="mt-2">
                Back to Lit Home
              </GlowLink>
            </FogMessage>
          </div>
        )}
        {state && members.length === 0 && (
          <FogMessage title="No lanterns on the street yet.">
            Share the code <span className="font-semibold tracking-widest text-window">{state.group.joinCode}</span> to bring everyone in.
          </FogMessage>
        )}
        <AnimatePresence>
          {allHome && (
            <motion.p
              role="status"
              initial={{ opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0 }}
              transition={{ duration: 1.2, delay: 0.6 }}
              className="font-hand text-5xl text-window [text-shadow:0_0_24px_rgb(255_181_71/0.7)] md:text-6xl"
            >
              Everyone's home 🏮
            </motion.p>
          )}
        </AnimatePresence>
      </div>

      {state && error && (
        <p role="status" className="absolute inset-x-0 top-[calc(var(--horizon)+1rem)] text-center font-hand text-xl text-cold">
          The fog is too thick, retrying…
        </p>
      )}

      <footer className="absolute inset-x-0 bottom-0 bg-linear-to-t from-night-950 via-night-950/85 to-transparent pt-10 pb-[max(env(safe-area-inset-bottom),1.25rem)]">
        <div ref={controlsRef} className="pointer-events-auto mx-auto max-w-md px-6">
          {alerts.length > 0 && (
            <div role="alert" className="mb-4 flex flex-col gap-2">
              {alerts.map(({ member, trip }) => (
                <div key={member.memberId} className="border-l-2 border-alert/70 pl-3">
                  <p className="font-hand text-2xl leading-tight text-cold">Check on {member.displayName}</p>
                  <p className="text-sm leading-snug text-slate-200/85">
                    {formatDuration(storyMinutes(now - Date.parse(trip.expectedArrivalAt), timeScale))} past their ETA.{" "}
                    {lastKnown(trip, now, timeScale)}
                  </p>
                  <p className="mt-0.5 text-xs text-slate-300/65">Give them a call, or ask whoever lives nearby.</p>
                </div>
              ))}
            </div>
          )}
          {me && <NotifyPrompt />}
          {state && (
            <MyActions
              groupId={groupId}
              credentials={me && session ? { memberId: me.memberId, memberToken: session.memberToken } : null}
              trip={myTrip}
              fog={state.fog}
              baseEtaMinutes={me?.baseEtaMinutes}
              allHome={allHome}
              joinCode={state.group.joinCode}
              lost={lost}
              onChange={refresh}
            />
          )}
        </div>
      </footer>
    </>
  );

  const scene = (
    <FogScene density={fogDensity} hud={hud} className={showHood ? "md:min-w-0 md:flex-1" : ""}>
      <div ref={stageRef} className="absolute inset-0">
        {/* the whole street glows when everyone is home */}
        <div
          aria-hidden
          className="pointer-events-none absolute inset-x-0 transition-opacity duration-[2500ms]"
          style={{
            top: "calc(var(--horizon) - 22vh)",
            height: "36vh",
            opacity: allHome ? 1 : 0,
            background: "radial-gradient(60% 50% at 50% 62%, rgb(255 181 71 / 0.28), rgb(255 181 71 / 0.08) 55%, transparent 75%)",
          }}
        />
        <div ref={horizonRef} className="absolute inset-x-0" style={{ bottom: "calc(100% - var(--horizon))" }}>
          <HouseRow houses={houses} />
        </div>
        {layout && (
          <Journeys
            travellers={travellers}
            width={layout.width}
            startY={layout.startY}
            sizeScale={sizeScale}
            onArrive={markArrived}
          />
        )}
      </div>
    </FogScene>
  );

  if (!showHood) return scene;
  // ?hood=1: the panel sits beside the street (below it on phones), never over a lantern.
  return (
    <div className="flex min-h-dvh flex-col md:flex-row">
      {scene}
      <HoodPanel groupId={groupId} />
    </div>
  );
}

/** Asks, in the scene's voice, whether Lit Home may notify you. Only once, only for members. */
function NotifyPrompt() {
  const [permission, setPermission] = useState(currentPermission);
  const [hidden, setHidden] = useState(promptDismissed);
  if (hidden || permission !== "default") return null;
  return (
    <div className="mb-4 flex flex-col items-center gap-2 text-center" role="group" aria-label="Notifications">
      <p className="font-hand text-2xl leading-tight text-lantern-soft">Let Lit Home tap your shoulder if a friend is late?</p>
      <div className="flex items-center gap-3">
        <GlowButton variant="secondary" className="!px-5 !py-2 !text-xl" onClick={async () => setPermission(await askPermission())}>
          Yes, tap me
        </GlowButton>
        <GlowButton
          variant="quiet"
          className="!text-base"
          onClick={() => {
            dismissPrompt();
            setHidden(true);
          }}
        >
          Not now
        </GlowButton>
      </div>
    </div>
  );
}

/** Fog level and visibility at the party, under the moon. */
function FogBadge({ fog }: { fog: FogInfo }) {
  const unknown = fog.source === "fallback";
  const spoken = unknown
    ? "Fog at the party: weather unavailable."
    : `Fog at the party: ${fog.fogLevel}${fog.visibilityM == null ? "" : `, visibility ${formatVisibility(fog.visibilityM).replace("~", "about ")}`}${fog.source === "override" ? ", simulated for the demo" : ""}.`;
  return (
    <p
      aria-label={spoken}
      className="absolute top-[calc(7vh+46px)] right-[calc(12%+18px)] translate-x-1/2 rounded-full border border-fog-strong/70 bg-night-950/40 px-2.5 py-0.5 text-[11px] whitespace-nowrap text-slate-200/80"
    >
      {unknown ? "weather unavailable" : fogBadge(fog)}
    </p>
  );
}

/** Honest label when the fog or the clock is simulated. */
function DemoChip({ settings }: { settings: DemoSettings | undefined }) {
  return (
    <p
      aria-label={demoLabel(settings)}
      className="inline-block rounded-full border border-dashed border-lantern-soft/60 px-2 py-px text-[10px] whitespace-nowrap text-lantern-soft/90 md:px-2.5 md:text-[11px]"
    >
      <span aria-hidden className="md:hidden">
        {demoLabelShort(settings)}
      </span>
      <span aria-hidden className="hidden md:inline">
        {demoLabel(settings)}
      </span>
    </p>
  );
}

function CodeChip({ code }: { code: string }) {
  const [copied, setCopied] = useState(false);
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(code);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      // clipboard blocked: the code is still readable on the chip
    }
  };
  return (
    <button
      type="button"
      onClick={copy}
      aria-label={`Join code ${code.split("").join(" ")}. Copy it.`}
      className="min-h-11 rounded-full border border-fog-strong bg-night-950/50 px-3 py-1.5 text-xs whitespace-nowrap text-slate-200/85 outline-none transition hover:border-lantern-soft/70 focus-visible:ring-2 focus-visible:ring-lantern-soft"
    >
      {copied ? (
        "Copied!"
      ) : (
        <>
          code <span className="ml-1 font-semibold tracking-[0.2em] text-window">{code}</span>
        </>
      )}
    </button>
  );
}

const STOP_CHOICES = [15, 30, 45];

function MyActions({
  groupId,
  credentials,
  trip,
  fog,
  baseEtaMinutes,
  allHome,
  joinCode,
  lost,
  onChange,
}: {
  groupId: string;
  credentials: { memberId: string; memberToken: string } | null;
  trip: TripInfo | undefined;
  fog: FogInfo;
  baseEtaMinutes: number | undefined;
  allHome: boolean;
  joinCode: string;
  lost: boolean;
  onChange: () => void;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [choosingStop, setChoosingStop] = useState(false);
  const [holdKey, setHoldKey] = useState(0);
  const [keyLost, setKeyLost] = useState(false);

  const act = async (fn: () => Promise<unknown>) => {
    setBusy(true);
    setError(null);
    try {
      await fn();
      setChoosingStop(false);
      onChange();
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        // The saved key no longer opens this lantern: forget it, so they can join again.
        clearSession();
        setError("This browser's key to your lantern has expired. Join again with the code to get a new one.");
        setKeyLost(true);
        return;
      }
      setError(
        err instanceof ApiError && err.kind === "network"
          ? "The fog swallowed that. Try again?"
          : err instanceof Error
            ? err.message
            : "Something went wrong.",
      );
      setHoldKey((k) => k + 1); // let them hold again
    } finally {
      setBusy(false);
    }
  };

  const errorLine = error && (
    <p role="alert" className="mt-2 text-center text-sm text-alert">
      {error}
    </p>
  );

  if (lost || keyLost) {
    return (
      <div className="flex flex-col items-center gap-3 pb-2 text-center">
        <p className="font-hand text-2xl leading-tight text-cold">
          {keyLost ? "Your lantern's key has expired." : "Your saved lantern isn't on this street any more."}
        </p>
        <p className="max-w-xs text-sm text-slate-300/75">Join again with the code to light a new one. Your friends will see it.</p>
        <GlowLink to={`/join?code=${joinCode}`} variant="secondary">
          Join again
        </GlowLink>
      </div>
    );
  }

  if (!credentials) {
    return (
      <div className="flex flex-col items-center gap-3 pb-2 text-center">
        <p className="text-sm text-slate-300/75">You're watching. Join to get your own lantern.</p>
        <GlowLink to={`/join?code=${joinCode}`} variant="secondary">
          Join with code
        </GlowLink>
      </div>
    );
  }

  // Not left yet (a finished trip from earlier counts as home, below).
  if (!trip) {
    const reason = fogReason(fog, baseEtaMinutes, fog.source !== "fallback");
    return (
      <div className="flex flex-col items-center pb-1">
        {reason && (
          <p id="leave-fog-reason" className="mb-3 max-w-sm text-center text-sm leading-snug text-slate-200/85">
            {reason}
          </p>
        )}
        <HoldToLight
          key={holdKey}
          size={120}
          label="Hold to leave"
          litLabel="Leaving…"
          confirmDescribedBy={reason ? "leave-fog-reason" : undefined}
          onComplete={() => act(() => leave(groupId, credentials))}
        />
        <p className="mt-2 text-center text-xs text-slate-300/60">Hold your lantern when you head out. Your friends will see it set off.</p>
        {errorLine}
      </div>
    );
  }

  if (trip.status === "home") {
    return (
      <div className="pb-4 text-center">
        <p className="font-hand text-3xl text-window [text-shadow:0_0_18px_rgb(255_181_71/0.55)]">
          {allHome ? "Sleep well." : "You're home."}
        </p>
        <p className="mt-1 text-sm text-slate-300/75">{allHome ? "Every lantern made it home tonight." : "Waiting for the others…"}</p>
      </div>
    );
  }

  const eta = formatClock(trip.expectedArrivalAt);
  const decision = currentDecision(trip);
  const nudge = decision && decision.action !== "wait" && decision.message ? decision : null;
  // The fog they left in explains their ETA (not tonight's latest reading).
  const tripReason = trip.fogLevel
    ? fogReason({ fogLevel: trip.fogLevel, visibilityM: trip.visibilityM ?? null, fogFactor: trip.fogFactor }, trip.baseEtaMinutes)
    : null;
  return (
    <div className="pb-1">
      <p className="text-center font-hand text-3xl text-lantern-soft">
        {trip.status === "stopped"
          ? `Taking a break. Home by ~${eta}`
          : trip.status === "late" || trip.status === "alert"
            ? `Expected home ~${eta}`
            : `Home by ~${eta}`}
      </p>
      {tripReason && trip.status !== "stopped" && !nudge && (
        <p className="mx-auto mt-0.5 max-w-sm text-center text-xs leading-snug text-slate-300/75">{tripReason}</p>
      )}
      {nudge ? (
        <div role="alert" className="mx-auto mt-3 max-w-sm text-center">
          <p className="text-[11px] tracking-[0.18em] text-slate-300/60 uppercase">
            {trip.status === "alert" ? "Your friends were told" : "Checking in on you"}
          </p>
          <p className="mt-1 font-hand text-2xl leading-tight text-window [text-shadow:0_0_18px_rgb(255_181_71/0.45)]">
            “{nudge.message}”
          </p>
          {trip.status === "alert" && <p className="mt-1 text-sm text-alert">Let them know you're okay.</p>}
        </div>
      ) : (
        <>
          {trip.status === "late" && <p className="text-center text-sm text-[#ffa25c]">Running a bit late. Tap below so no one worries.</p>}
          {trip.status === "alert" && <p className="text-center text-sm text-alert">Your friends are checking on you. Let them know you're okay.</p>}
        </>
      )}
      <div className="mt-4 flex flex-col gap-3">
        <GlowButton disabled={busy} onClick={() => act(() => reply(groupId, credentials, "reached"))}>
          I'm home
        </GlowButton>
        {!choosingStop ? (
          <GlowButton variant="secondary" disabled={busy} onClick={() => setChoosingStop(true)}>
            Stopped, all good
          </GlowButton>
        ) : (
          <div role="group" aria-label="How much longer will you be?" className="flex items-center justify-center gap-2">
            <span className="mr-1 font-hand text-xl text-slate-200/80">For</span>
            {STOP_CHOICES.map((m) => (
              <GlowButton
                key={m}
                variant="secondary"
                disabled={busy}
                className="!px-4 !py-2 !text-xl"
                onClick={() => act(() => reply(groupId, credentials, "stopped_ok", m))}
              >
                {m} min
              </GlowButton>
            ))}
            <GlowButton variant="quiet" onClick={() => setChoosingStop(false)} className="!text-base">
              cancel
            </GlowButton>
          </div>
        )}
      </div>
      {errorLine}
    </div>
  );
}
