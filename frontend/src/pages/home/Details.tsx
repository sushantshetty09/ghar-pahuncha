import { useLayoutEffect, useRef, type CSSProperties } from "react";
import { motion, useMotionValue, useReducedMotion, useScroll, useTransform, type MotionValue } from "framer-motion";
import { Lantern, LanternGlyph, type LanternStatus } from "../../components/scene";
import { EYEBROW, Reveal, Stage, WhenNear, useStageProgress } from "./shared";

/* ---- The hard part ---------------------------------------------------- */

const CASES: { status: LanternStatus; name: string; label: string; caption: string }[] = [
  { status: "travelling", name: "Aarav", label: "travelling", caption: "12 min to go. Nobody is bothered." },
  { status: "stopped", name: "Meher", label: "stopped ☕", caption: "“Stopped, all good”: ETA pushed back, ladder reset." },
  { status: "alert", name: "Kabir", label: "alert", caption: "Silent 8 min after a nudge. The group is told." },
];

export function HardPart() {
  return (
    <section aria-labelledby="hard-title" className="relative py-28 md:py-40">
      <div className="mx-auto max-w-6xl px-6 md:px-[6vw]">
        <Reveal className="story-scrim isolate mx-auto max-w-2xl text-center">
          <p className={EYEBROW}>The hard part</p>
          <h2 id="hard-title" className="mt-3 font-hand text-6xl leading-none text-slate-100 md:text-8xl">
            Late, or just a chai stop?
          </h2>
        </Reveal>

        <ul className="mx-auto mt-14 grid max-w-4xl grid-cols-1 gap-12 sm:grid-cols-3 sm:gap-6">
          {CASES.map((c, i) => (
            <Reveal as="li" key={c.status} delay={i * 0.15} className="flex flex-col items-center text-center">
              <span className="mb-4 font-sans text-[11px] font-semibold tracking-[0.2em] text-slate-300/70 uppercase">{c.label}</span>
              <WhenNear minHeight={150} className="flex items-end justify-center">
                <Lantern name={c.name} status={c.status} progress={0.6} size={64} />
              </WhenNear>
              <p className="story-scrim isolate mt-4 max-w-[15rem] text-[15px] leading-snug text-slate-200/85">
                <span className="sr-only">
                  {c.name}, {c.label}:{" "}
                </span>
                {c.caption}
              </p>
            </Reveal>
          ))}
        </ul>

        <Reveal className="story-scrim isolate mx-auto mt-16 max-w-2xl text-center text-lg leading-relaxed text-slate-100/90 md:text-xl">
          <p>
            The AI weighs fog, timing and replies.{" "}
            <span className="text-window">
              Safety rules guarantee an alert after 30 silent minutes. The AI can never switch that off.
            </span>
          </p>
        </Reveal>
      </div>
    </section>
  );
}

/* ---- Privacy ---------------------------------------------------------- */

const ROUTE = "M 20 250 C 120 250 140 150 230 140 S 320 70 380 52";
/** Lengths (as a fraction of the route) of the fading trail segments behind the lantern. */
const TRAIL: [number, number][] = [
  [0.4, 0.08],
  [0.24, 0.2],
  [0.1, 0.5],
];

export function Privacy() {
  const ref = useRef<HTMLElement>(null);
  const p = useStageProgress(ref);
  const at = useTransform(p, [0.08, 0.85], [0.03, 0.97]);
  const pathRef = useRef<SVGPathElement>(null);
  const x = useMotionValue(20);
  const y = useMotionValue(250);

  useLayoutEffect(() => {
    const place = (v: number) => {
      const el = pathRef.current;
      if (!el) return;
      const pt = el.getPointAtLength(v * el.getTotalLength());
      x.set(pt.x);
      y.set(pt.y);
    };
    place(at.get());
    return at.on("change", place);
  }, [at, x, y]);

  // The lantern in viewBox units -> percentages of the drawing.
  const left = useTransform(x, (v) => `${(v / 420) * 100}%`);
  const top = useTransform(y, (v) => `${(v / 290) * 100}%`);

  return (
    <Stage ref={ref} height="200vh" labelledBy="privacy-title">
      <div className="mx-auto grid w-full max-w-6xl items-center gap-8 px-6 md:grid-cols-2 md:gap-16 md:px-[6vw]">
        <div aria-hidden className="relative mx-auto mt-6 aspect-[420/290] w-[88%] max-w-md md:order-2 md:mt-0 md:w-full">
          <svg viewBox="0 0 420 290" className="absolute inset-0 h-full w-full overflow-visible">
            <path ref={pathRef} d={ROUTE} fill="none" stroke="none" />
            {TRAIL.map(([len, opacity]) => (
              <TrailSegment key={len} length={len} opacity={opacity} at={at} />
            ))}
            {/* home is an area, not a point */}
            <circle cx="380" cy="52" r="30" fill="rgb(255 233 168 / 0.05)" stroke="var(--color-window)" strokeOpacity="0.45" strokeDasharray="2 5" />
          </svg>
          <span className="absolute top-[31%] right-0 font-hand text-lg whitespace-nowrap text-window/85">Indiranagar · ~1 km</span>
          <motion.div className="absolute" style={{ left, top, x: "-50%", y: "-56%" }}>
            <LanternGlyph size={40} />
          </motion.div>
        </div>

        <div className="story-scrim isolate md:order-1">
          <p className={EYEBROW}>Privacy</p>
          <h2 id="privacy-title" className="mt-3 font-hand text-5xl leading-[0.95] text-slate-100 md:text-7xl">
            Only your area. Never your live location.
          </h2>
          <ul className="mt-6 max-w-md space-y-2.5 text-[15px] leading-relaxed text-slate-200/85 md:text-base">
            <li>No GPS tracking on the way. Lit Home knows when you left, your ETA and your replies.</li>
            <li>Home is a neighbourhood, rounded to about a kilometre. Never an address.</li>
            <li>Alerts say who, how long and how foggy. Never where.</li>
          </ul>
        </div>
      </div>
    </Stage>
  );
}

function TrailSegment({ length, opacity, at }: { length: number; opacity: number; at: MotionValue<number> }) {
  const offset = useTransform(at, (v) => -(v - length));
  return (
    <motion.path
      d={ROUTE}
      pathLength={1}
      fill="none"
      stroke="var(--color-lantern)"
      strokeWidth={2.2}
      strokeLinecap="round"
      opacity={opacity}
      strokeDasharray={`${length} 2`}
      style={{ strokeDashoffset: offset }}
    />
  );
}

/* ---- Built on AWS ----------------------------------------------------- */

const NODES: { name: string; role: string; mdCol: number; mdRow: number }[] = [
  { name: "Strands Agents", role: "Judges late, stopped or silent", mdCol: 1, mdRow: 1 },
  { name: "AWS Lambda", role: "One small function per route", mdCol: 2, mdRow: 1 },
  { name: "Open-Meteo", role: "Live visibility at the party", mdCol: 2, mdRow: 2 },
  { name: "DynamoDB", role: "Trips, replies, atomic house claims", mdCol: 3, mdRow: 1 },
  { name: "EventBridge Scheduler", role: "Runs the checker every minute", mdCol: 4, mdRow: 1 },
  { name: "Amazon SNS", role: "Emails the nudge, then friends", mdCol: 5, mdRow: 1 },
];

export function BuiltOnAws() {
  const ref = useRef<HTMLElement>(null);
  const reduce = useReducedMotion() ?? false;
  const { scrollYProgress } = useScroll({ target: ref, offset: ["start 0.85", "center 0.5"] });
  const lit = useTransform(scrollYProgress, (v) => (reduce ? 1 : v));

  return (
    <section ref={ref} aria-labelledby="aws-title" className="relative py-28 md:py-40">
      <div className="mx-auto max-w-6xl px-6 md:px-[6vw]">
        <Reveal className="story-scrim isolate max-w-xl">
          <p className={EYEBROW}>Under the hood</p>
          <h2 id="aws-title" className="mt-3 font-hand text-5xl leading-none text-slate-100 md:text-7xl">
            Built on AWS
          </h2>
        </Reveal>

        <motion.ol
          className="aws-strip relative mt-12 grid grid-cols-1 gap-y-7 md:grid-cols-5 md:gap-x-4 md:gap-y-10"
          style={{ "--lit": lit } as unknown as CSSProperties}
        >
          <li aria-hidden className="aws-line" />
          {NODES.map((n) => {
            const branch = n.mdRow === 2;
            return (
              <li
                key={n.name}
                className={`aws-node relative flex items-start gap-4 md:flex-col md:items-center md:gap-3 md:text-center ${branch ? "aws-node--branch" : ""}`}
                style={{ "--col": n.mdCol, "--row": n.mdRow } as CSSProperties}
              >
                <span aria-hidden className={`aws-dot ${branch ? "aws-dot--branch" : ""}`} />
                <span className="flex flex-col">
                  <span className="text-[15px] font-semibold text-slate-100">{n.name}</span>
                  <span className="text-sm text-slate-300/75">
                    {branch && <span className="font-hand text-base text-lantern-soft/80">fog · </span>}
                    {n.role}
                  </span>
                </span>
              </li>
            );
          })}
        </motion.ol>
      </div>
    </section>
  );
}
