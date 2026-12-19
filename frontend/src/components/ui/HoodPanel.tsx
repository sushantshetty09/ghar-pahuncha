import { useEffect, useRef, useState, type ReactNode } from "react";
import { ApiError, getHood, type HoodState } from "../../lib/api";
import { currentPermission } from "../../lib/notifications";
import { formatClock } from "../../lib/time";

const POLL_MS = 2000;

/**
 * "Under the hood", for the demo video: what the backend is doing right now, read live from
 * GET /debug/hood. Only rendered with ?hood=1, and the endpoint only answers in demo mode.
 */
export default function HoodPanel({ groupId }: { groupId: string }) {
  const [hood, setHood] = useState<HoodState | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);

  useEffect(() => {
    let alive = true;
    const tick = async () => {
      try {
        const h = await getHood(groupId);
        if (!alive) return;
        setHood(h);
        setError(null);
      } catch (err) {
        if (alive) setError(err instanceof ApiError ? err : new ApiError("network", 0, "network", String(err)));
      } finally {
        if (alive) timer.current = setTimeout(tick, POLL_MS);
      }
    };
    tick();
    return () => {
      alive = false;
      clearTimeout(timer.current);
    };
  }, [groupId]);

  return (
    <aside
      aria-label="Under the hood: live backend status"
      className="w-full shrink-0 border-t border-fog-strong/60 bg-night-950 px-5 py-5 text-xs leading-snug text-slate-200/85 md:h-dvh md:w-[22rem] md:overflow-y-auto md:border-t-0 md:border-l"
    >
      <div className="flex items-baseline justify-between gap-3">
        <h2 className="font-hand text-3xl leading-none text-lantern-soft">Under the hood</h2>
        <span className="text-[10px] tracking-[0.16em] whitespace-nowrap text-slate-300/55 uppercase">live · demo only</span>
      </div>

      {!hood && !error && <p className="mt-4 text-slate-300/70">Opening the hood…</p>}
      {error && (
        <p className="mt-4 text-cold">
          {error.status === 404 && error.code === "not_found"
            ? "The hood is closed: demo mode is off on this server."
            : error.kind === "network"
              ? "Can't reach the backend. Retrying…"
              : error.message}
        </p>
      )}
      {hood && <HoodBody hood={hood} />}
    </aside>
  );
}

function HoodBody({ hood }: { hood: HoodState }) {
  const now = Date.parse(hood.serverTime);
  const c = hood.checker;
  const ago = c ? Math.max(0, Math.round((now - Date.parse(c.at)) / 1000)) : null;
  const latestEmail = hood.decisions.find((d) => d.notified?.email)?.notified?.email;
  const latestInApp = hood.decisions.find((d) => d.notified?.["in-app"])?.notified?.["in-app"];

  return (
    <div className="mt-4 flex flex-col gap-5">
      <Section title="Checker" aws={c?.source.startsWith("EventBridge") ? "EventBridge" : undefined}>
        {c ? (
          <>
            <p className="flex items-center gap-2 text-slate-100">
              <span
                aria-hidden
                className={`size-2 rounded-full ${ago !== null && ago < 10 ? "bg-lantern shadow-[0_0_8px_2px_rgb(255_181_71/0.6)]" : "bg-fog-strong"}`}
              />
              last run {formatClock(c.at, true)} · {ago}s ago
            </p>
            <p className="mt-1 text-slate-300/75">{c.source}</p>
            <p className="text-slate-300/75">
              {c.tripsChecked} overdue trip{c.tripsChecked === 1 ? "" : "s"} · {c.decisions} decision{c.decisions === 1 ? "" : "s"} · {c.durationMs} ms
            </p>
            <p className="mt-1 text-slate-300/60">{c.runtime}</p>
          </>
        ) : (
          <p className="text-slate-300/70">No run yet. It starts once a trip is past its ETA.</p>
        )}
      </Section>

      <Section title="Last decisions" aws={c?.agent.ready ? "Strands Agents" : undefined}>
        {hood.decisions.length === 0 && <p className="text-slate-300/70">None yet. Everyone is still on time.</p>}
        <ol className="flex flex-col gap-3">
          {hood.decisions.map((d) => (
            <li key={d.eventId}>
              <p className="flex flex-wrap items-center gap-x-2 gap-y-1">
                <span className="text-slate-300/60 tabular-nums">{formatClock(d.at, true)}</span>
                <span className="font-semibold text-slate-100">
                  {d.name} · {KIND_WORDS[d.kind]}
                </span>
                <DecidedByBadge decidedBy={d.decidedBy} model={c?.agent} />
              </p>
              {d.path && d.path !== "agent" && <p className="mt-0.5 font-mono text-[10.5px] text-slate-300/60">via {d.path}</p>}
              {d.message && <p className="mt-0.5 font-hand text-base leading-tight text-window/90">“{d.message}”</p>}
            </li>
          ))}
        </ol>
      </Section>

      <Section title="DynamoDB" aws="DynamoDB">
        <p className="mb-2 text-slate-300/60">{hood.store}</p>
        <ul className="flex flex-col gap-2">
          {hood.tables.map((t) => (
            <li key={t.table}>
              <p className="flex justify-between gap-2">
                <span className="font-mono text-[11px] text-slate-100">{t.table}</span>
                <span className="whitespace-nowrap text-slate-300/75 tabular-nums">
                  {t.partyItems} this party · {t.totalItems} total
                </span>
              </p>
              <p className="text-slate-300/60">{t.reads}</p>
            </li>
          ))}
        </ul>
      </Section>

      <Section title="Fog source">
        <p className="text-slate-100">
          {FOG_SOURCE[hood.fog.source] ?? hood.fog.source} · {hood.fog.fogLevel}
          {hood.fog.visibilityM != null && ` · ${hood.fog.visibilityM} m`} · ETA ×{hood.fog.fogFactor}
        </p>
      </Section>

      <Section title="Notifier channels" aws={latestEmail?.startsWith("published") ? "SNS" : undefined}>
        <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1">
          <dt className="text-slate-300/65">in-app</dt>
          <dd className="text-slate-100">{latestInApp ?? "always on: the board"}</dd>
          <dt className="text-slate-300/65">browser</dt>
          <dd className="text-slate-100">{BROWSER_WORDS[currentPermission()]}</dd>
          <dt className="text-slate-300/65">SNS email</dt>
          <dd className="text-slate-100">{latestEmail ?? "nothing sent yet"}</dd>
        </dl>
      </Section>
    </div>
  );
}

const KIND_WORDS = { wait: "wait", nudge: "nudge", alert: "group alert" } as const;

const FOG_SOURCE: Record<string, string> = {
  "open-meteo": "Open-Meteo (live)",
  override: "override (demo)",
  fallback: "weather unavailable",
};

const BROWSER_WORDS: Record<string, string> = {
  granted: "allowed in this tab",
  denied: "blocked in this tab",
  default: "not asked yet in this tab",
  unsupported: "not supported here",
};

function DecidedByBadge({ decidedBy, model }: { decidedBy: string | null; model?: { modelId: string } }) {
  if (decidedBy === "agent")
    return (
      <span className="rounded-full border border-lantern/60 bg-lantern/10 px-1.5 text-[10px] leading-[16px] font-semibold tracking-wide text-lantern-soft">
        AGENT · Strands{model?.modelId ? ` · ${model.modelId}` : ""}
      </span>
    );
  if (decidedBy === "hard-floor")
    return (
      <span className="rounded-full border border-alert/60 px-1.5 text-[10px] leading-[16px] font-semibold tracking-wide text-alert">
        SAFETY RULE
      </span>
    );
  return (
    <span className="rounded-full border border-fog-strong px-1.5 text-[10px] leading-[16px] font-semibold tracking-wide text-slate-300/85">
      RULES
    </span>
  );
}

function Section({ title, aws, children }: { title: string; aws?: string; children: ReactNode }) {
  return (
    <section>
      <h3 className="mb-1.5 flex items-center gap-2 text-[10px] font-semibold tracking-[0.18em] text-lantern-soft/80 uppercase">
        {title}
        {aws && <span className="rounded-sm bg-lantern/15 px-1 py-px tracking-normal text-lantern normal-case">{aws}</span>}
      </h3>
      {children}
    </section>
  );
}
