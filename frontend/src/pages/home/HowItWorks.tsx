import { useRef, useState, type ReactNode, type RefObject } from "react";
import { motion, useMotionValueEvent, useTransform, type MotionValue } from "framer-motion";
import { House, Lantern, LanternGlyph, type LanternStatus } from "../../components/scene";
import { EYEBROW, Reveal, Stage, between, useStageProgress } from "./shared";

export default function HowItWorks() {
  return (
    <section aria-labelledby="how-title">
      <div className="mx-auto max-w-6xl px-6 pt-24 pb-4 md:px-[6vw] md:pt-32">
        <Reveal className="story-scrim isolate max-w-xl">
          <p className={EYEBROW}>How it works</p>
          <h2 id="how-title" className="mt-3 font-hand text-5xl leading-none text-slate-100 md:text-7xl">
            Three lantern moments
          </h2>
        </Reveal>
      </div>
      <LeaveStep />
      <EtaStep />
      <NudgeStep />
    </section>
  );
}

function Step({
  n,
  title,
  children,
  visual,
  sectionRef,
  story,
}: {
  n: number;
  title: string;
  children: ReactNode;
  visual: ReactNode;
  sectionRef: RefObject<HTMLElement | null>;
  story?: string;
}) {
  return (
    <Stage ref={sectionRef} story={story} height="200vh" labelledBy={`step-${n}`}>
      <div className="mx-auto grid w-full max-w-6xl items-center gap-6 px-6 md:grid-cols-2 md:gap-16 md:px-[6vw]">
        <div className="flex min-h-[18rem] items-center justify-center md:order-2 md:min-h-[28rem]">{visual}</div>
        <div className="story-scrim isolate md:order-1">
          <p aria-hidden className="font-hand text-3xl text-lantern/80">
            {n} / 3
          </p>
          <h3 id={`step-${n}`} className="mt-1 font-hand text-5xl leading-none text-lantern-soft md:text-6xl">
            {title}
          </h3>
          <div className="mt-4 max-w-md space-y-3 text-[15px] leading-relaxed text-slate-200/85 md:text-base">{children}</div>
        </div>
      </div>
    </Stage>
  );
}

/* ---- 1. Hold to leave ------------------------------------------------- */

const AURA_MASK = "radial-gradient(circle, black 0%, rgb(0 0 0 / 0.35) 40%, transparent 70%)";

function LeaveStep() {
  const ref = useRef<HTMLElement>(null);
  const p = useStageProgress(ref);
  // The hold fills the ring from 15% to 60% of the step, then the lantern ignites.
  const hold = useTransform(p, [0.15, 0.6], [0, 1]);
  const glass = useTransform(hold, [0, 1], [0.15, 1]);
  const auraOpacity = useTransform(hold, [0, 1], [0.06, 0.95]);
  const auraScale = useTransform(hold, [0, 1], [0.7, 1.15]);
  const ringOpacity = useTransform(hold, [0, 0.02], [0, 1]);
  const burstScale = useTransform(p, [0.6, 0.78], [0.7, 1.9]);
  const burstOpacity = useTransform(p, [0.6, 0.62, 0.78], [0, 0.9, 0]);
  const holdingOpacity = useTransform(p, [0.12, 0.18, 0.58, 0.62], [0, 1, 1, 0]);
  const litOpacity = useTransform(p, [0.6, 0.66], [0, 1]);
  const size = 168;

  return (
    <Step
      n={1}
      title="Hold to leave"
      sectionRef={ref}
      visual={
        <div aria-hidden className="flex flex-col items-center">
          <div className="relative grid place-items-center" style={{ width: size, height: size }}>
            <motion.span
              className="absolute -inset-[35%]"
              style={{
                opacity: auraOpacity,
                scale: auraScale,
                backgroundColor: "var(--color-lantern)",
                maskImage: AURA_MASK,
                WebkitMaskImage: AURA_MASK,
              }}
            />
            <svg viewBox="0 0 100 100" className="absolute inset-0 -rotate-90">
              <circle cx="50" cy="50" r="46" fill="rgb(11 16 32 / 0.55)" stroke="var(--color-fog-strong)" strokeWidth="2" />
              <motion.circle
                cx="50"
                cy="50"
                r="46"
                fill="none"
                stroke="var(--color-lantern)"
                strokeWidth="3.5"
                strokeLinecap="round"
                style={{ pathLength: hold, opacity: ringOpacity }}
              />
            </svg>
            <span className="relative">
              <LanternGlyph size={size * 0.36} lit={glass} bloom={0.8} />
            </span>
            <motion.span
              className="absolute inset-0 rounded-full border-2 border-lantern-soft"
              style={{ scale: burstScale, opacity: burstOpacity }}
            />
          </div>
          <div className="relative mt-3 h-8 w-56 text-center font-hand text-2xl leading-none text-lantern-soft">
            <motion.span className="absolute inset-x-0" style={{ opacity: holdingOpacity }}>
              keep holding…
            </motion.span>
            <motion.span className="absolute inset-x-0" style={{ opacity: litOpacity }}>
              on your way · ETA 12:40
            </motion.span>
          </div>
        </div>
      }
    >
      <p>Leaving the party? Hold your lantern for a moment. A long press, so a tap in your pocket never sends you home by accident.</p>
      <p>Your lantern lights and your friends see you on the way, with an ETA for tonight's roads.</p>
    </Step>
  );
}

/* ---- 2. Fog-aware ETA ------------------------------------------------- */

const NORMAL_RIDE = 18;
const FOGGY_RIDE = 33; // 18 min x 1.85 in dense fog

const VISIBILITY: [number, string][] = [
  [5000, "Clear"],
  [2000, "Haze"],
  [1000, "Mist"],
  [200, "Fog"],
  [0, "Dense fog"],
];

const visibilityText = (metres: number) => {
  const level = VISIBILITY.find(([min]) => metres > min)?.[1] ?? "Dense fog";
  const shown = metres >= 1000 ? `~${(metres / 1000).toFixed(metres >= 2000 ? 0 : 1)} km` : `~${Math.round(metres / 10) * 10} m`;
  return `${level} · visibility ${shown}`;
};

function EtaStep() {
  const sectionRef = useRef<HTMLElement>(null);
  const p = useStageProgress(sectionRef);
  const k = useTransform(p, [0.1, 0.8], [0, 1]);
  const eta = useTransform(k, (v) => `${Math.round(NORMAL_RIDE + (FOGGY_RIDE - NORMAL_RIDE) * v)} min`);
  const factor = useTransform(k, (v) => `×${(1 + 0.85 * v).toFixed(2)}`);
  // Visibility falls off logarithmically, 6 km down to 150 m.
  const vis = useTransform(k, (v) => visibilityText(Math.exp(Math.log(6000) + (Math.log(150) - Math.log(6000)) * v)));
  const fog = useTransform(k, [0, 1], [0.05, 0.95]);
  const houseOpacity = useTransform(k, [0, 1], [1, 0.3]);

  return (
    <Step
      n={2}
      title="Fog-aware ETA"
      sectionRef={sectionRef}
      story="eta"
      visual={
        <div aria-hidden className="flex w-full max-w-sm flex-col items-center">
          <div className="relative h-56 w-full">
            <motion.div className="absolute top-0 left-1/2 -translate-x-1/2" style={{ opacity: houseOpacity }}>
              <House lit={false} variant={1} size={64} />
            </motion.div>
            <svg viewBox="0 0 200 220" className="absolute inset-0 h-full w-full overflow-visible" preserveAspectRatio="none">
              <path
                d="M100 205 C150 160 40 110 100 56"
                fill="none"
                stroke="rgb(226 232 255 / 0.3)"
                strokeWidth="1.4"
                strokeDasharray="1 7"
                strokeLinecap="round"
              />
            </svg>
            <div className="absolute bottom-0 left-1/2 -translate-x-1/2">
              <LanternGlyph size={44} />
            </div>
            <motion.div className="eta-fog absolute inset-x-0 inset-y-0 md:-inset-x-10" style={{ opacity: fog }} />
          </div>

          <dl className="mt-5 grid w-full grid-cols-2 gap-x-6 gap-y-1 text-center">
            <dt className="text-xs tracking-wide text-slate-300/65 uppercase">Normal ride</dt>
            <dt className="text-xs tracking-wide text-slate-300/65 uppercase">Tonight</dt>
            <dd className="font-hand text-5xl leading-none text-slate-300/70 line-through decoration-1">{NORMAL_RIDE} min</dd>
            <dd className="font-hand text-5xl leading-none text-lantern-soft tabular-nums [text-shadow:0_0_20px_rgb(255_181_71/0.4)]">
              <motion.span>{eta}</motion.span>
            </dd>
          </dl>
          <p className="mt-3 text-sm text-slate-200/85">
            <motion.span>{vis}</motion.span>
            <span className="text-slate-300/55"> · </span>
            <motion.span className="font-semibold text-lantern">{factor}</motion.span>
          </p>
        </div>
      }
    >
      <p>
        When you leave, Lit Home checks the live visibility at the party and stretches your normal ride to match tonight's
        fog.
      </p>
      <p>
        An 18-minute ride in dense fog, with visibility around 150 m, becomes 33 minutes. Nobody worries about you for
        being slow on a night like this.
      </p>
    </Step>
  );
}

/* ---- 3. Nudge first, then the group ---------------------------------- */

type Phase = "travelling" | "late" | "alert";
const STATUS: Record<Phase, LanternStatus> = { travelling: "travelling", late: "late", alert: "alert" };

function NudgeStep() {
  const ref = useRef<HTMLElement>(null);
  const p = useStageProgress(ref);
  const phaseAt = (v: number): Phase => (v < 0.25 ? "travelling" : v < 0.62 ? "late" : "alert");
  const [phase, setPhase] = useState<Phase>(() => phaseAt(p.get()));
  useMotionValueEvent(p, "change", (v) => setPhase(phaseAt(v)));

  return (
    <Step
      n={3}
      title="Nudge first, then the group"
      sectionRef={ref}
      visual={<NudgeVisual phase={phase} progress={p} />}
    >
      <p>
        Running late past a grace period that grows with the ride? Only you get a gentle check-in first:{" "}
        <span className="font-hand text-xl text-lantern-soft">“Fog's thick tonight. Sab theek?”</span>
      </p>
      <p>
        Tap <em>I'm home</em> or <em>Stopped, all good</em>. No answer in 8 minutes, and your friends see a cold glow:
        check on them.
      </p>
    </Step>
  );
}

function NudgeVisual({ phase, progress }: { phase: Phase; progress: MotionValue<number> }) {
  const noteOpacity = useTransform(progress, [0.28, 0.36, 0.6, 0.64], [0, 1, 1, 0.6]);
  const alertOpacity = useTransform(progress, [0.64, 0.74], [0, 1]);
  const alertY = useTransform(progress, [0.64, 0.74], [10, 0]);
  const lanternY = useTransform(progress, (v) => -16 * between(v, 0, 0.3));

  return (
    <div className="flex w-full max-w-sm flex-col items-center">
      <motion.div style={{ y: lanternY }} aria-hidden>
        <Lantern name="Kabir" status={STATUS[phase]} progress={0.55} size={72} />
      </motion.div>
      <div className="relative mt-5 min-h-[7.5rem] w-full text-center">
        <motion.p
          style={{ opacity: noteOpacity }}
          className="mx-auto w-max max-w-[17rem] rounded-lg bg-night-950/55 px-2.5 py-1 font-hand text-[1.35rem] leading-tight text-slate-100/90"
        >
          6 min past ETA in dense fog → gentle nudge to Kabir
          <span className="ml-1.5 inline-block rounded-full border border-fog-strong px-1.5 align-middle font-sans text-[9px] leading-[14px] tracking-wide text-slate-300/80 uppercase">
            AI
          </span>
        </motion.p>
        <motion.div style={{ opacity: alertOpacity, y: alertY }} className="mt-3">
          <p className="font-hand text-4xl leading-none text-cold [text-shadow:0_0_22px_rgb(122_167_255/0.6)]">
            Check on Kabir
          </p>
          <p className="mt-1 text-xs text-slate-300/75">8 min after the nudge, no reply · the group is told</p>
        </motion.div>
      </div>
    </div>
  );
}
