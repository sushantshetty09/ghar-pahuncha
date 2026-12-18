import { AnimatePresence, motion, useReducedMotion, type TargetAndTransition, type Transition } from "framer-motion";
import ChaiCup from "./ChaiCup";
import House from "./House";
import LanternGlyph, { GLASS_CENTER_Y, type LanternTone } from "./LanternGlyph";

export type LanternStatus = "idle" | "travelling" | "late" | "alert" | "stopped" | "home";

interface LanternProps {
  name: string;
  status: LanternStatus;
  /** 0..1, how far along the way home. */
  progress?: number;
  /** Lantern width in px. */
  size?: number;
  className?: string;
}

export const STATUS_TEXT: Record<LanternStatus, string> = {
  idle: "not left yet",
  travelling: "on the way",
  late: "running late",
  alert: "hasn't checked in",
  stopped: "stopped for a bit",
  home: "reached home",
};

interface Part {
  animate: Record<string, number | number[]>;
  transition?: Transition;
}

interface Look {
  tone: LanternTone;
  lit: number;
  auraColor: string;
  body: Part;
  aura: Part;
  flame: Part;
}

const loop = (duration: number, ease: Transition["ease"] = "easeInOut"): Transition => ({
  duration,
  repeat: Infinity,
  ease,
});
const settle: Transition = { duration: 0.8, ease: "easeOut" };

const LOOKS: Record<Exclude<LanternStatus, "home">, Look> = {
  idle: {
    tone: "warm",
    lit: 0.18,
    auraColor: "var(--color-lantern)",
    body: { animate: { y: 0 } },
    aura: { animate: { opacity: 0.1, scale: 0.85 } },
    flame: { animate: { scaleY: 0.7, opacity: 0.5 } },
  },
  travelling: {
    tone: "warm",
    lit: 1,
    auraColor: "var(--color-lantern)",
    body: { animate: { y: [0, -6, 0] }, transition: loop(3.2) },
    aura: { animate: { opacity: [0.7, 0.9, 0.7], scale: [1, 1.06, 1] }, transition: loop(3.2) },
    flame: { animate: { scaleY: [1, 1.08, 0.96, 1], opacity: 1 }, transition: loop(1.3) },
  },
  late: {
    tone: "warm",
    lit: 0.9,
    auraColor: "var(--color-lantern)",
    body: { animate: { y: [0, -3, 0] }, transition: loop(2.6) },
    aura: {
      animate: { opacity: [0.85, 0.3, 0.75, 0.2, 0.9, 0.45, 0.85], scale: 1 },
      transition: loop(1.8, "linear"),
    },
    flame: {
      animate: { scaleY: [1, 0.65, 1.1, 0.55, 1, 0.8, 1], opacity: [1, 0.55, 1, 0.4, 1, 0.7, 1] },
      transition: loop(1.8, "linear"),
    },
  },
  alert: {
    tone: "cold",
    lit: 1,
    auraColor: "var(--color-cold)",
    body: { animate: { y: 0 } },
    aura: { animate: { opacity: [0.45, 1, 0.45], scale: [0.9, 1.4, 0.9] }, transition: loop(1.6) },
    flame: { animate: { scaleY: [0.85, 1, 0.85], opacity: 1 }, transition: loop(1.6) },
  },
  stopped: {
    tone: "warm",
    lit: 0.75,
    auraColor: "var(--color-lantern-soft)",
    body: { animate: { y: 0 } },
    aura: { animate: { opacity: 0.45, scale: 0.95 } },
    flame: { animate: { scaleY: 0.9, opacity: 0.9 } },
  },
};

/** Looping parts collapse to their first keyframe when reduced motion is on. */
function resolve(part: Part, reduce: boolean): { animate: TargetAndTransition; transition: Transition } {
  if (!part.transition) return { animate: part.animate as TargetAndTransition, transition: settle };
  if (!reduce) return { animate: part.animate as TargetAndTransition, transition: part.transition };
  const still = Object.fromEntries(
    Object.entries(part.animate).map(([k, v]) => [k, Array.isArray(v) ? v[0] : v]),
  );
  return { animate: still as TargetAndTransition, transition: settle };
}

export default function Lantern({ name, status, progress = 0, size = 56, className = "" }: LanternProps) {
  const reduce = useReducedMotion() ?? false;
  const pct = Math.round(Math.min(1, Math.max(0, progress)) * 100);
  const height = size * 1.25;
  const showProgress = status !== "idle" && status !== "home";
  const label = `${name}, ${STATUS_TEXT[status]}${showProgress ? `, ${pct}% of the way home` : ""}`;

  const caption =
    status === "late" || status === "alert" || status === "stopped" ? STATUS_TEXT[status] : null;
  const captionColor =
    status === "alert" ? "text-alert" : status === "late" ? "text-lantern" : "text-slate-300/70";

  return (
    <div role="img" aria-label={label} className={`flex flex-col items-center ${className}`}>
      <div className="relative" style={{ width: size, height }}>
        <AnimatePresence mode="wait" initial={false}>
          {status === "home" ? (
            <motion.div
              key="home"
              className="absolute inset-0 flex items-end justify-center"
              initial={{ opacity: 0, scale: 0.85 }}
              animate={{ opacity: 1, scale: 1 }}
              exit={{ opacity: 0 }}
              transition={{ duration: 0.9, ease: "easeOut" }}
            >
              <House lit size={size * 1.1} />
            </motion.div>
          ) : (
            <motion.div
              key="lantern"
              className="absolute inset-0"
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0, scale: 0.75, y: -10, transition: { duration: 0.7 } }}
            >
              <LanternBody status={status} size={size} height={height} reduce={reduce} />
            </motion.div>
          )}
        </AnimatePresence>
      </div>

      <span aria-hidden className={`mt-1 font-hand text-2xl leading-none ${status === "alert" ? "text-cold" : "text-lantern-soft"}`}>
        {name}
      </span>
      {caption && (
        <span aria-hidden className={`mt-0.5 whitespace-nowrap text-[11px] leading-tight ${captionColor}`}>
          {caption}
        </span>
      )}
      {showProgress && (
        <span aria-hidden className="mt-1 h-[3px] w-10 overflow-hidden rounded-full bg-fog">
          <span
            className="block h-full rounded-full bg-lantern-soft/80 transition-[width] duration-700"
            style={{ width: `${pct}%` }}
          />
        </span>
      )}
    </div>
  );
}

function LanternBody({
  status,
  size,
  height,
  reduce,
}: {
  status: Exclude<LanternStatus, "home">;
  size: number;
  height: number;
  reduce: boolean;
}) {
  const look = LOOKS[status];
  const body = resolve(look.body, reduce);
  const aura = resolve(look.aura, reduce);
  const flame = resolve(look.flame, reduce);
  const auraSize = size * 2.8;
  const mask = "radial-gradient(circle, black 0%, rgb(0 0 0 / 0.4) 35%, transparent 68%)";

  return (
    <>
      {/* aura: a solid colour masked to a soft circle, so the colour can transition */}
      <div
        className="pointer-events-none absolute left-1/2 -translate-x-1/2 -translate-y-1/2"
        style={{ top: height * GLASS_CENTER_Y, width: auraSize, height: auraSize }}
      >
        <motion.div
          className="h-full w-full"
          style={{
            backgroundColor: look.auraColor,
            maskImage: mask,
            WebkitMaskImage: mask,
            mixBlendMode: "screen",
            transition: "background-color 0.8s ease",
          }}
          initial={false}
          animate={aura.animate}
          transition={aura.transition}
        />
        {status === "alert" && (
          <motion.div
            className="absolute inset-[22%] rounded-full border-2 border-alert/70"
            initial={{ opacity: 0, scale: 0.5 }}
            animate={reduce ? { opacity: 0.5, scale: 0.8 } : { opacity: [0.7, 0], scale: [0.5, 1.3] }}
            transition={reduce ? settle : { duration: 1.6, repeat: Infinity, ease: "easeOut" }}
          />
        )}
      </div>

      <motion.div className="relative" initial={false} animate={body.animate} transition={body.transition}>
        <LanternGlyph
          size={size}
          tone={look.tone}
          lit={look.lit}
          bloom={look.lit}
          flame={{ animate: flame.animate, transition: flame.transition }}
        />
      </motion.div>

      {status === "stopped" && <ChaiCup className="absolute -right-4 bottom-0" size={size * 0.42} />}
    </>
  );
}
