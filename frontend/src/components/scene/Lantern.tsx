import { motion, useReducedMotion, type TargetAndTransition, type Transition } from "framer-motion";
import ChaiCup from "./ChaiCup";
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
  idle: "still at the party",
  travelling: "on the way",
  late: "running late",
  alert: "hasn't checked in",
  stopped: "stopped for a bit",
  home: "reached home",
};

/** Trail / accent colour per status, shared with the journey paths. */
export const STATUS_COLOR: Record<LanternStatus, string> = {
  idle: "rgb(226 232 255 / 0.5)",
  travelling: "var(--color-lantern)",
  late: "var(--color-ember)",
  alert: "var(--color-cold)",
  stopped: "#eabf78",
  home: "var(--color-window)",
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
  /** Optional looping animation of the glass itself. */
  glass?: Part;
}

const loop = (duration: number, ease: Transition["ease"] = "easeInOut"): Transition => ({
  duration,
  repeat: Infinity,
  ease,
});
const settle: Transition = { duration: 0.8, ease: "easeOut" };

// An irregular gutter: uneven dips at uneven times, so it never reads as a regular pulse.
const FLICKER_TIMES = [0, 0.07, 0.13, 0.3, 0.38, 0.55, 0.6, 0.66, 0.85, 1];
const flicker = (duration: number): Transition => ({
  duration,
  repeat: Infinity,
  ease: "linear",
  times: FLICKER_TIMES,
});

const LOOKS: Record<LanternStatus, Look> = {
  idle: {
    tone: "warm",
    lit: 0.18,
    auraColor: "var(--color-lantern)",
    body: { animate: { y: 0 } },
    aura: { animate: { opacity: 0.08, scale: 0.85 } },
    flame: { animate: { scaleY: 0.7, opacity: 0.5 } },
  },
  // Steady amber, gentle bob.
  travelling: {
    tone: "warm",
    lit: 1,
    auraColor: "var(--color-lantern)",
    body: { animate: { y: [0, -5, 0] }, transition: loop(3.2) },
    aura: { animate: { opacity: 0.75, scale: 1 } },
    flame: { animate: { scaleY: [1, 1.06, 0.97, 1], opacity: 1 }, transition: loop(1.4) },
  },
  // Deeper orange with a clearly visible, irregular flicker.
  late: {
    tone: "ember",
    lit: 1,
    auraColor: "var(--color-ember)",
    body: { animate: { y: [0, -2, 0] }, transition: loop(2.6) },
    aura: {
      animate: { opacity: [0.85, 0.2, 0.75, 0.15, 0.8, 0.55, 0.1, 0.7, 0.3, 0.85], scale: 1 },
      transition: flicker(2.4),
    },
    glass: {
      animate: { opacity: [1, 0.4, 0.95, 0.3, 1, 0.75, 0.25, 0.9, 0.5, 1] },
      transition: flicker(2.4),
    },
    flame: {
      animate: { scaleY: [1, 0.6, 1.1, 0.5, 1, 0.85, 0.45, 1.05, 0.7, 1] },
      transition: flicker(2.4),
    },
  },
  // Cold blue; the red ring is drawn separately.
  alert: {
    tone: "cold",
    lit: 1,
    auraColor: "var(--color-cold)",
    body: { animate: { y: 0 } },
    aura: { animate: { opacity: [0.5, 0.9, 0.5], scale: [0.9, 1.12, 0.9] }, transition: loop(1.6) },
    flame: { animate: { scaleY: [0.85, 1, 0.85], opacity: 1 }, transition: loop(1.6) },
  },
  // Still and soft, with a chai cup.
  stopped: {
    tone: "soft",
    lit: 0.7,
    auraColor: "#eabf78",
    body: { animate: { y: 0 } },
    aura: { animate: { opacity: 0.4, scale: 0.9 } },
    flame: { animate: { scaleY: 0.85, opacity: 0.9 } },
  },
  // Steady and calm: the parent moves it into its house on the horizon.
  home: {
    tone: "warm",
    lit: 1,
    auraColor: "var(--color-window)",
    body: { animate: { y: 0 } },
    aura: { animate: { opacity: 0.8, scale: 1 } },
    flame: { animate: { scaleY: 1, opacity: 1 } },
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

const NAME_COLOR: Partial<Record<LanternStatus, string>> = {
  late: "text-[#ffa25c]",
  alert: "text-cold",
  stopped: "text-[#f3d295]",
};
const CAPTION_COLOR: Partial<Record<LanternStatus, string>> = {
  idle: "text-slate-300/60",
  late: "text-[#ffa25c]",
  alert: "text-alert",
  stopped: "text-slate-300/70",
};

export default function Lantern({ name, status, progress = 0, size = 56, className = "" }: LanternProps) {
  const reduce = useReducedMotion() ?? false;
  const pct = Math.round(Math.min(1, Math.max(0, progress)) * 100);
  const height = size * 1.25;
  const showProgress = status !== "idle" && status !== "home";
  const label = `${name}, ${STATUS_TEXT[status]}${showProgress ? `, ${pct}% of the way home` : ""}`;
  const caption = status in CAPTION_COLOR ? STATUS_TEXT[status] : null;

  return (
    // isolate: each lantern's glow composites on its own, so neighbouring auras don't add up into one blob
    <div
      role="img"
      aria-label={label}
      className={`isolate flex flex-col items-center [text-shadow:0_1px_6px_rgb(11_16_32/0.95)] ${className}`}
    >
      <div className="relative" style={{ width: size, height }}>
        <LanternBody status={status} size={size} height={height} reduce={reduce} />
      </div>

      <span aria-hidden className={`mt-1 font-hand text-2xl leading-none ${NAME_COLOR[status] ?? "text-lantern-soft"}`}>
        {name}
      </span>
      {caption && (
        <span aria-hidden className={`mt-0.5 whitespace-nowrap text-[11px] leading-tight ${CAPTION_COLOR[status]}`}>
          {caption}
        </span>
      )}
      {showProgress && (
        <span aria-hidden className="mt-1 h-[3px] w-10 overflow-hidden rounded-full bg-fog">
          <span
            className="block h-full rounded-full transition-[width] duration-700"
            style={{ width: `${pct}%`, backgroundColor: STATUS_COLOR[status] }}
          />
        </span>
      )}
    </div>
  );
}

const AURA_MASK = "radial-gradient(circle, black 0%, rgb(0 0 0 / 0.45) 30%, transparent 68%)";

function LanternBody({
  status,
  size,
  height,
  reduce,
}: {
  status: LanternStatus;
  size: number;
  height: number;
  reduce: boolean;
}) {
  const look = LOOKS[status];
  const body = resolve(look.body, reduce);
  const aura = resolve(look.aura, reduce);
  const flame = resolve(look.flame, reduce);
  const glass = look.glass ? resolve(look.glass, reduce) : undefined;
  const auraSize = size * 1.7;
  const ringSize = size * 1.15;
  const centerY = height * GLASS_CENTER_Y;

  return (
    <>
      {/* aura: a solid colour masked to a soft circle, so the colour can transition */}
      <div
        className="pointer-events-none absolute left-1/2 -translate-x-1/2 -translate-y-1/2"
        style={{ top: centerY, width: auraSize, height: auraSize }}
      >
        <motion.div
          className="h-full w-full"
          style={{
            backgroundColor: look.auraColor,
            maskImage: AURA_MASK,
            WebkitMaskImage: AURA_MASK,
            transition: "background-color 0.8s ease",
          }}
          initial={false}
          animate={aura.animate}
          transition={aura.transition}
        />
      </div>

      {status === "alert" && (
        <div
          className="pointer-events-none absolute left-1/2 -translate-x-1/2 -translate-y-1/2"
          style={{ top: centerY, width: ringSize, height: ringSize }}
        >
          <motion.div
            className="h-full w-full rounded-full border-2 border-alert"
            style={{ boxShadow: "0 0 10px 1px rgb(255 107 107 / 0.45), inset 0 0 8px rgb(255 107 107 / 0.35)" }}
            initial={{ opacity: 0.9, scale: 1 }}
            animate={reduce ? { opacity: 0.9, scale: 1 } : { opacity: [0.95, 0.35, 0.95], scale: [0.92, 1.14, 0.92] }}
            transition={reduce ? settle : loop(1.4)}
          />
        </div>
      )}

      <motion.div className="relative" initial={false} animate={body.animate} transition={body.transition}>
        <LanternGlyph
          size={size}
          tone={look.tone}
          lit={look.lit}
          litMotion={glass}
          bloom={look.lit}
          flame={{ animate: flame.animate, transition: flame.transition }}
        />
      </motion.div>

      {status === "stopped" && <ChaiCup className="absolute -right-5 bottom-0" size={size * 0.48} />}
    </>
  );
}
