import { motion, type MotionValue, type TargetAndTransition, type Transition } from "framer-motion";
import { useSvgId } from "./useSvgId";

/** warm: amber · ember: deeper orange (late) · cold: blue (alert) · soft: muted amber (stopped) */
export type LanternTone = "warm" | "ember" | "cold" | "soft";

export interface PartMotion {
  animate: TargetAndTransition;
  transition?: Transition;
}

interface LanternGlyphProps {
  /** Width in px. Height is 1.25x. */
  size?: number;
  tone?: LanternTone;
  /** 0 = unlit glass, 1 = fully lit. A MotionValue lets callers drive it frame by frame. */
  lit?: number | MotionValue<number>;
  /** Overrides `lit` with a looping animation of the glass (e.g. a flicker). */
  litMotion?: PartMotion;
  flame?: PartMotion;
  /** Strength of the static bloom around the frame, 0..1. */
  bloom?: number;
}

/** Vertical centre of the glass, as a fraction of the glyph height. */
export const GLASS_CENTER_Y = 45 / 80;

const STOPS: Record<LanternTone, [string, string, string]> = {
  warm: ["var(--color-window)", "var(--color-lantern-soft)", "var(--color-lantern)"],
  ember: ["#ffe0bd", "#ff9d4d", "#e2581b"],
  cold: ["#eef3ff", "#b9cfff", "var(--color-cold)"],
  soft: ["#fff0cc", "#f3d295", "#cf9d58"],
};
const FLAME: Record<LanternTone, [string, string]> = {
  warm: ["#fffdf2", "var(--color-lantern)"],
  ember: ["#fff1dc", "var(--color-ember)"],
  cold: ["#ffffff", "#9ab9ff"],
  soft: ["#fffaf0", "#eabf78"],
};
export const TONE_GLOW: Record<LanternTone, string> = {
  warm: "var(--color-lantern)",
  ember: "var(--color-ember)",
  cold: "var(--color-cold)",
  soft: "#eabf78",
};
const FRAME = "#262c48";
const stopStyle = (c: string) => ({ stopColor: c, transition: "stop-color 0.8s ease" });

export default function LanternGlyph({
  size = 64,
  tone = "warm",
  lit = 1,
  litMotion,
  flame,
  bloom = 1,
}: LanternGlyphProps) {
  const id = useSvgId("lantern");
  const [inner, mid, outer] = STOPS[tone];
  const [flameTop, flameBottom] = FLAME[tone];
  const litProps = litMotion
    ? { initial: false as const, animate: litMotion.animate, transition: litMotion.transition }
    : typeof lit === "number"
      ? { initial: false as const, animate: { opacity: lit }, transition: { duration: 0.8 } }
      : { style: { opacity: lit } };

  return (
    <svg
      aria-hidden
      width={size}
      height={size * 1.25}
      viewBox="0 0 64 80"
      className="overflow-visible"
      style={{
        filter: `drop-shadow(0 0 ${size / 8}px color-mix(in srgb, ${TONE_GLOW[tone]} ${Math.round(bloom * 55)}%, transparent))`,
        transition: "filter 0.8s ease",
      }}
    >
      <defs>
        <radialGradient id={`${id}-glass`} cx="50%" cy="55%" r="65%">
          <stop offset="0%" style={stopStyle(inner)} />
          <stop offset="45%" style={stopStyle(mid)} />
          <stop offset="100%" style={stopStyle(outer)} />
        </radialGradient>
        <linearGradient id={`${id}-flame`} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" style={stopStyle(flameTop)} />
          <stop offset="100%" style={stopStyle(flameBottom)} />
        </linearGradient>
      </defs>

      {/* handle and cap */}
      <path d="M25 15 C25 3 39 3 39 15" fill="none" stroke={FRAME} strokeWidth="2.5" strokeLinecap="round" />
      <path d="M20 22 L44 22 L39 14 L25 14 Z" fill={FRAME} />
      <rect x="18" y="21" width="28" height="4" rx="1.5" fill={FRAME} />

      {/* unlit glass */}
      <rect x="21" y="25" width="22" height="40" rx="3" fill="#1c2139" />

      {/* lit glass + flame */}
      <motion.g {...litProps}>
        <rect x="21" y="25" width="22" height="40" rx="3" fill={`url(#${id}-glass)`} />
        <motion.path
          d="M32 34 C38.5 44 38 53 32 57 C26 53 25.5 44 32 34 Z"
          fill={`url(#${id}-flame)`}
          style={{ originX: 0.5, originY: 1, transformBox: "fill-box" }}
          animate={flame?.animate}
          transition={flame?.transition}
        />
      </motion.g>

      {/* frame bars */}
      <rect x="21" y="25" width="22" height="40" rx="3" fill="none" stroke={FRAME} strokeWidth="2" />
      <line x1="26.5" y1="25" x2="26.5" y2="65" stroke={FRAME} strokeWidth="1" opacity="0.5" />
      <line x1="37.5" y1="25" x2="37.5" y2="65" stroke={FRAME} strokeWidth="1" opacity="0.5" />

      {/* base */}
      <rect x="18" y="64" width="28" height="4" rx="1.5" fill={FRAME} />
      <path d="M22 68 L42 68 L38 74 L26 74 Z" fill={FRAME} />
    </svg>
  );
}
