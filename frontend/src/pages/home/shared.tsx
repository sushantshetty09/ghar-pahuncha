import { useEffect, useRef, useState, type ReactNode, type RefObject } from "react";
import { motion, useInView, useMotionValue, useReducedMotion, useScroll, type MotionValue } from "framer-motion";

/** Linear interpolation through [x, y] points (any order), clamped at both ends. */
export function sample(x: number, points: [number, number][]): number {
  const pts = [...points].sort((a, b) => a[0] - b[0]);
  if (!pts.length) return 0;
  if (x <= pts[0][0]) return pts[0][1];
  for (let i = 1; i < pts.length; i++) {
    const [x1, y1] = pts[i];
    if (x <= x1) {
      const [x0, y0] = pts[i - 1];
      return x1 === x0 ? y1 : y0 + ((x - x0) / (x1 - x0)) * (y1 - y0);
    }
  }
  return pts[pts.length - 1][1];
}

/** Clamped 0..1 position of `v` between `from` and `to`. */
export const between = (v: number, from: number, to: number) => Math.min(1, Math.max(0, (v - from) / (to - from)));

export function useIsDesktop(): boolean {
  const query = "(min-width: 768px)";
  const [desktop, setDesktop] = useState(() => typeof window !== "undefined" && window.matchMedia(query).matches);
  useEffect(() => {
    const mq = window.matchMedia(query);
    const on = () => setDesktop(mq.matches);
    mq.addEventListener("change", on);
    return () => mq.removeEventListener("change", on);
  }, []);
  return desktop;
}

/**
 * How far through a pinned section the reader is (0 when it pins, 1 when it unpins).
 * With reduced motion it is always 1, so every section shows its finished state.
 */
export function useStageProgress(ref: RefObject<HTMLElement | null>): MotionValue<number> {
  const reduce = useReducedMotion() ?? false;
  const { scrollYProgress } = useScroll({ target: ref, offset: ["start start", "end end"] });
  const done = useMotionValue(1);
  return reduce ? done : scrollYProgress;
}

interface StageProps {
  /** Scroll length of the section; the panel stays pinned for (height - 100vh). */
  height: string;
  children: ReactNode;
  className?: string;
  labelledBy?: string;
  ref?: RefObject<HTMLElement | null>;
  /** Marks the section for the page's scroll-driven background. */
  story?: string;
}

/** A section whose panel stays pinned while the reader scrolls through it. Without motion, it's a plain section. */
export function Stage({ height, children, className = "", labelledBy, ref, story }: StageProps) {
  const reduce = useReducedMotion() ?? false;
  return (
    <section ref={ref} data-story={story} aria-labelledby={labelledBy} className="relative" style={{ height: reduce ? "auto" : height }}>
      <div className={`${reduce ? "min-h-dvh py-20" : "sticky top-0 h-dvh overflow-hidden"} flex ${className.includes("items-") ? "" : "items-center"} ${className}`}>
        {children}
      </div>
    </section>
  );
}

/** Fades up the first time it scrolls into view. Static with reduced motion. */
export function Reveal({
  children,
  delay = 0,
  className = "",
  as = "div",
}: {
  children: ReactNode;
  delay?: number;
  className?: string;
  as?: "div" | "li" | "p";
}) {
  const reduce = useReducedMotion() ?? false;
  if (reduce) {
    const Tag = as;
    return <Tag className={className}>{children}</Tag>;
  }
  const Tag = motion[as];
  return (
    <Tag
      className={className}
      initial={{ opacity: 0, y: 24 }}
      whileInView={{ opacity: 1, y: 0 }}
      viewport={{ once: true, amount: 0.35 }}
      transition={{ duration: 0.9, delay, ease: [0.2, 0.7, 0.2, 1] }}
    >
      {children}
    </Tag>
  );
}

/**
 * Mounts its children only near the viewport, so looping lantern animations elsewhere on
 * the page don't cost frames. Keeps the space with a placeholder of the same size.
 */
export function WhenNear({ children, minHeight, className = "" }: { children: ReactNode; minHeight: number; className?: string }) {
  const ref = useRef<HTMLDivElement>(null);
  const near = useInView(ref, { margin: "200px 0px" });
  return (
    <div ref={ref} className={className} style={{ minHeight }}>
      {near ? children : null}
    </div>
  );
}

/**
 * Watches the frame rate and turns true, for good, once the median frame over a
 * second's worth of frames is slower than ~45 fps. The page then drops its costliest
 * decorative effects rather than stutter.
 */
export function useLowEffects(): boolean {
  const [low, setLow] = useState(false);
  useEffect(() => {
    if (low) return;
    const frames: number[] = [];
    let last = performance.now();
    let raf = 0;
    const tick = (now: number) => {
      const dt = now - last;
      last = now;
      if (dt < 200) frames.push(dt); // ignore gaps from a background tab
      if (frames.length >= 60) {
        const median = [...frames].sort((a, b) => a - b)[30];
        frames.length = 0;
        if (median > 22) {
          setLow(true);
          return;
        }
      }
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [low]);
  return low;
}

export const EYEBROW = "font-sans text-xs font-semibold tracking-[0.22em] text-lantern-soft/80 uppercase";
