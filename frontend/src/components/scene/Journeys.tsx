import { useEffect, useLayoutEffect, useRef } from "react";
import {
  animate,
  motion,
  useMotionValue,
  useReducedMotion,
  useTransform,
  type AnimationPlaybackControls,
  type MotionValue,
} from "framer-motion";
import Lantern, { STATUS_COLOR, type LanternStatus } from "./Lantern";
import { GLASS_CENTER_Y } from "./LanternGlyph";

export interface Point {
  x: number;
  y: number;
}

export interface Traveller {
  id: string;
  name: string;
  status: LanternStatus;
  /** 0 = at the start line, 1 = at the house. Ignored when status is "home". */
  progress: number;
  /** Centre of this traveller's own window on the horizon, in container px. */
  home: Point;
  /** A small handwritten note under the lantern, e.g. what the checker just decided. */
  note?: TravellerNote;
}

export interface TravellerNote {
  text: string;
  /** Who decided: "AI", "rules", "safety rule". */
  tag: string;
  /** Longer explanation for screen readers and hover. */
  detail?: string;
  tone?: "soft" | "alert";
}

interface JourneysProps {
  travellers: Traveller[];
  /** Container width in px; trails fan out from its centre. */
  width: number;
  /** y of the start line at the bottom of the walkable area, in container px. */
  startY: number;
  /** Lantern size multiplier, e.g. a little larger on desktop. */
  sizeScale?: number;
  /** Called once a "home" lantern has slipped into its window. */
  onArrive?: (id: string) => void;
  /** Makes lanterns tappable. */
  onSelect?: (id: string) => void;
}

const LANTERN_SIZE = 56;
/** From the top of a lantern block (p-1 padding) to the centre of its glass. */
const GLASS_OFFSET = 4 + LANTERN_SIZE * 1.25 * GLASS_CENTER_Y;
/** Perspective: full size at the start line, this small at the horizon. */
const NEAR = 1;
const FAR = 0.42;
/** How small a lantern gets as it slips into its window. */
const HOME_SCALE = 0.16;
/** Minimum horizontal room per traveller along the start line. */
const START_SLOT = 120;

const clamp01 = (n: number) => Math.min(1, Math.max(0, n));

/**
 * A gentle S-curve: swings to one side low down, back the other way near the horizon.
 * Every trail bends the same way (only the amount varies), and start points are in the
 * same left-to-right order as the houses, so neighbouring trails don't cross.
 */
export function journeyPath(from: Point, to: Point, bend: number, maxAmp = 150): string {
  const dy = from.y - to.y;
  const amp = bend * Math.min(maxAmp, dy * 0.28);
  return `M ${from.x} ${from.y} C ${from.x + amp} ${from.y - dy * 0.4}, ${to.x - amp * 0.45} ${to.y + dy * 0.45}, ${to.x} ${to.y}`;
}

export default function Journeys({ travellers, width, startY, sizeScale = 1, onArrive, onSelect }: JourneysProps) {
  // Start points are spaced evenly along the start line, in the same left-to-right order
  // as the houses, so no matter where the houses are, trails don't cross or bunch up.
  const order = [...travellers].sort((p, q) => p.home.x - q.home.x).map((t) => t.id);
  // On wide screens spread out with the street instead of bunching in the middle.
  const slot = Math.max(START_SLOT, (width * 0.7) / Math.max(1, order.length));
  const span = Math.min(width * 0.84, order.length * slot);
  const startX = (id: string) => width / 2 - span / 2 + (span * (order.indexOf(id) + 0.5)) / order.length;
  return (
    <div className="pointer-events-none absolute inset-0">
      {travellers.map((t, i) => (
        <Journey
          key={t.id}
          traveller={t}
          from={{ x: startX(t.id), y: startY }}
          bend={0.75 + ((i * 7) % 5) * 0.1}
          maxAmp={width * 0.09}
          sizeScale={sizeScale}
          onArrive={onArrive}
          onSelect={onSelect}
        />
      ))}
    </div>
  );
}

interface JourneyProps {
  traveller: Traveller;
  from: Point;
  bend: number;
  maxAmp: number;
  sizeScale: number;
  onArrive?: (id: string) => void;
  onSelect?: (id: string) => void;
}

function Journey({ traveller: t, from, bend, maxAmp, sizeScale, onArrive, onSelect }: JourneyProps) {
  const reduce = useReducedMotion() ?? false;
  const pathRef = useRef<SVGPathElement>(null);
  const onArriveRef = useRef(onArrive);
  useEffect(() => {
    onArriveRef.current = onArrive;
  }, [onArrive]);

  const home = t.status === "home";
  const target = home ? 1 : clamp01(t.progress);
  const d = journeyPath(from, t.home, bend, maxAmp);

  const progress = useMotionValue(target);
  const sink = useMotionValue(home ? 1 : 0); // 0 = on the path, 1 = inside the window
  const x = useMotionValue(from.x);
  const y = useMotionValue(from.y);
  const depth = useMotionValue(NEAR);
  const scale = useTransform(
    [depth, sink],
    ([dep, s]: number[]) => dep * sizeScale * (1 - s * (1 - HOME_SCALE / FAR)),
  );
  const opacity = useTransform(sink, [0, 0.6, 1], [1, 0.9, 0]);
  // Notes stay readable near the horizon: undo most of the perspective shrink.
  const noteScale = useTransform(scale, (s) => Math.max(0.9, 0.95 / Math.max(s, 0.01)));
  const zIndex = useTransform(y, (v) => Math.round(v)); // nearer lanterns in front

  // Place the lantern on the path whenever progress changes.
  useLayoutEffect(() => {
    const place = (v: number) => {
      const el = pathRef.current;
      if (!el) return;
      const pt = el.getPointAtLength(clamp01(v) * el.getTotalLength());
      x.set(pt.x);
      y.set(pt.y);
      const k = clamp01((from.y - pt.y) / Math.max(1, from.y - t.home.y));
      depth.set(NEAR + (FAR - NEAR) * k);
    };
    place(progress.get());
    return progress.on("change", place);
  }, [d, from.y, t.home.y, progress, x, y, depth]);

  // Walk to the new progress; for "home", walk to the end and then sink into the window.
  useEffect(() => {
    let sinking: AnimationPlaybackControls | undefined;
    const walk = animate(progress, target, {
      duration: reduce ? 0 : home ? 2.2 : 1.4,
      ease: [0.45, 0, 0.2, 1],
      onComplete: () => {
        if (!home) return;
        sinking = animate(sink, 1, {
          duration: reduce ? 0 : 0.8,
          ease: "easeIn",
          onComplete: () => onArriveRef.current?.(t.id),
        });
      },
    });
    if (!home) sinking = animate(sink, 0, { duration: reduce ? 0 : 0.4 });
    return () => {
      walk.stop();
      sinking?.stop();
    };
  }, [target, home, reduce, progress, sink, t.id]);

  const color = STATUS_COLOR[t.status];
  const strokeTransition = { transition: "stroke 0.8s ease" };
  const lantern = <Lantern name={t.name} status={t.status} progress={target} size={LANTERN_SIZE} />;

  return (
    <>
      <svg aria-hidden className="absolute inset-0 h-full w-full overflow-visible">
        {/* the way ahead: faint dotted footsteps */}
        <path
          ref={pathRef}
          d={d}
          fill="none"
          stroke="rgb(226 232 255 / 0.2)"
          strokeWidth="1.4"
          strokeDasharray="1 7"
          strokeLinecap="round"
        />
        {/* the way behind: a soft glowing line */}
        <motion.path
          d={d}
          fill="none"
          stroke={color}
          strokeWidth="9"
          strokeLinecap="round"
          opacity={home ? 0.04 : 0.08}
          style={{ pathLength: progress, ...strokeTransition }}
        />
        <motion.path
          d={d}
          fill="none"
          stroke={color}
          strokeWidth="1.8"
          strokeLinecap="round"
          opacity={home ? 0.3 : 0.6}
          style={{ pathLength: progress, ...strokeTransition }}
        />
      </svg>

      <motion.div
        className="absolute top-0 left-0"
        style={{ x, y, scale, opacity, zIndex, originX: 0, originY: 0, pointerEvents: home ? "none" : "auto" }}
      >
        {/* shift so the glass centre sits on the motion origin: scaling then happens around the glass */}
        <div style={{ transform: `translate(-50%, ${-GLASS_OFFSET}px)` }}>
          {onSelect ? (
            <button
              type="button"
              tabIndex={home ? -1 : 0}
              onClick={() => onSelect(t.id)}
              className="rounded-2xl p-1 outline-none focus-visible:ring-2 focus-visible:ring-lantern-soft/70"
            >
              {lantern}
            </button>
          ) : (
            <div className="p-1">{lantern}</div>
          )}
          {t.note && !home && <LanternNote note={t.note} scale={noteScale} />}
        </div>
      </motion.div>
    </>
  );
}

function LanternNote({ note, scale }: { note: TravellerNote; scale: MotionValue<number> }) {
  const alert = note.tone === "alert";
  return (
    <motion.p
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      transition={{ duration: 0.8 }}
      style={{ scale, originY: 0 }}
      title={note.detail}
      className={`mx-auto -mt-0.5 w-max max-w-[9.5rem] rounded-lg bg-night-950/85 px-2 py-1 text-center font-hand text-[15px] leading-[1.05] shadow-[0_0_14px_rgb(11_16_32/0.9)] [text-shadow:0_1px_6px_rgb(11_16_32/0.95)] md:max-w-[12rem] md:text-base ${
        alert ? "text-[#ff8f8f]" : "text-slate-50"
      }`}
    >
      {note.text}{" "}
      <span className="sr-only">(decided by </span>
      <span
        className={`ml-1 inline-block rounded-full border px-1.5 align-middle font-sans text-[9px] leading-[14px] tracking-wide uppercase ${
          alert ? "border-alert/60 text-alert" : "border-fog-strong text-slate-300/80"
        }`}
      >
        {note.tag}
      </span>
      <span className="sr-only">)</span>
      {note.detail && <span className="sr-only"> {note.detail}</span>}
    </motion.p>
  );
}
