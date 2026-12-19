import { useEffect, useMemo, useRef, useState, type CSSProperties, type ReactNode } from "react";
import { isMotionValue, motion, useMotionValue, useReducedMotion, useTransform, type MotionValue } from "framer-motion";

interface FogSceneProps {
  /** 0 = clear night, 1 = thick fog. A MotionValue (e.g. driven by scroll) updates the fog without re-rendering. */
  density?: number | MotionValue<number>;
  /** How long a density change takes to settle, in ms. */
  transitionMs?: number;
  /** The scene itself (horizon, paths, lanterns). Foreground fog drifts in front of it. */
  children?: ReactNode;
  /** Controls and text drawn above all fog, so actions stay crisp. */
  hud?: ReactNode;
  className?: string;
}

const clamp01 = (n: number) => Math.min(1, Math.max(0, n));

export default function FogScene({ density = 0.5, transitionMs = 2500, children, hud, className = "" }: FogSceneProps) {
  const reduce = useReducedMotion() ?? false;
  const driven = isMotionValue(density) ? density : null;
  // Fog rolls in and lifts gradually instead of snapping when the weather changes.
  const eased = useEased(driven ? 0 : clamp01(density as number), reduce ? 0 : transitionMs);
  const own = useMotionValue(eased);
  useEffect(() => own.set(eased), [own, eased]);
  const d = driven ?? own;
  const dc = useTransform(d, clamp01);
  // Foreground fog ramps up faster than linear: a light haze at 0.1, a real veil from ~0.6.
  const front = useTransform(dc, (v) => v ** 1.3);
  const far = useTransform(dc, (v) => 0.12 + v * 0.75);
  const mid = useTransform(dc, (v) => 0.08 + v * 0.85);
  const near = useTransform(dc, (v) => 0.05 + v * 0.9);
  const frontLayer = useTransform(front, (v) => 0.06 + v * 0.94);

  return (
    <div className={`relative isolate h-dvh w-full select-none overflow-hidden bg-night-950 ${className}`}>
      {/* behind the scene */}
      <div aria-hidden className="pointer-events-none absolute inset-0">
        <div className="fog-sky absolute inset-0" />
        <NightSky />
        <motion.div className="fog-layer fog-layer--far" style={{ opacity: far }} />
        <FogParticles density={dc} reduce={reduce} config={BACK} />
        <motion.div className="fog-layer fog-layer--mid" style={{ opacity: mid }} />
        <motion.div className="fog-layer fog-layer--near" style={{ opacity: near }} />
      </div>

      <div className="absolute inset-0 z-10">{children}</div>

      {/* in front of the scene */}
      <div aria-hidden className="pointer-events-none absolute inset-0 z-20">
        <motion.div className="fog-veil" style={{ opacity: front }} />
        <motion.div className="fog-layer fog-layer--front" style={{ opacity: frontLayer }} />
        <FogParticles density={d} reduce={reduce} config={FRONT} />
      </div>

      {hud && <div className="pointer-events-none absolute inset-0 z-30">{hud}</div>}
    </div>
  );
}

/** Follows `target` with an ease-in-out over `ms` (immediately when ms is 0). */
function useEased(target: number, ms: number): number {
  const [value, setValue] = useState(target);
  const valueRef = useRef(target);
  useEffect(() => {
    const from = valueRef.current;
    if (ms <= 0 || Math.abs(target - from) < 0.002) {
      valueRef.current = target;
      setValue(target);
      return;
    }
    const start = performance.now();
    let frame = 0;
    const step = (t: number) => {
      const k = Math.min(1, (t - start) / ms);
      const eased = k < 0.5 ? 2 * k * k : 1 - (-2 * k + 2) ** 2 / 2;
      valueRef.current = from + (target - from) * eased;
      setValue(valueRef.current);
      if (k < 1) frame = requestAnimationFrame(step);
    };
    frame = requestAnimationFrame(step);
    return () => cancelAnimationFrame(frame);
  }, [target, ms]);
  return value;
}

/* ---- sky ------------------------------------------------------------- */

/** Small deterministic PRNG so the stars don't jump around between renders. */
function mulberry32(seed: number) {
  return () => {
    seed |= 0;
    seed = (seed + 0x6d2b79f5) | 0;
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

const STAR_COUNT = 40;

function NightSky() {
  const stars = useMemo(() => {
    const rand = mulberry32(20261220);
    return Array.from({ length: STAR_COUNT }, () => ({
      left: rand() * 100,
      top: rand() * 92,
      size: rand() < 0.15 ? 2 : rand() < 0.5 ? 1.5 : 1,
      opacity: 0.35 + rand() * 0.55,
      duration: 2.5 + rand() * 4,
      delay: -rand() * 6,
    }));
  }, []);

  return (
    <div className="night-sky">
      {stars.map((s, i) => (
        <span
          key={i}
          className="star"
          style={
            {
              left: `${s.left}%`,
              top: `${s.top}%`,
              width: s.size,
              height: s.size,
              "--o": s.opacity,
              "--d": `${s.duration}s`,
              "--delay": `${s.delay}s`,
            } as CSSProperties
          }
        />
      ))}
      <div className="moon-halo" />
      <div className="moon" />
    </div>
  );
}

/* ---- canvas particles ------------------------------------------------ */

interface ParticleConfig {
  max: number;
  min: number;
  /** vertical band the particles live in, as fractions of the height */
  band: [number, number];
  /** radius range in css px */
  radius: [number, number];
  alpha: [number, number];
  /** how strong the layer is at density 0 */
  base: number;
}

const BACK: ParticleConfig = { max: 36, min: 6, band: [0, 1], radius: [40, 150], alpha: [0.05, 0.15], base: 0.2 };
const FRONT: ParticleConfig = { max: 14, min: 1, band: [0.22, 0.72], radius: [80, 190], alpha: [0.08, 0.2], base: 0 };

interface Particle {
  x: number;
  y: number;
  r: number;
  vx: number;
  vy: number;
  a: number;
  phase: number;
}

/** Fog is soft anyway: draw at half resolution and let CSS upscale it. */
const RENDER_SCALE = 0.5;

function makeSprite(): HTMLCanvasElement {
  const s = document.createElement("canvas");
  s.width = s.height = 128;
  const g = s.getContext("2d")!;
  const grad = g.createRadialGradient(64, 64, 0, 64, 64, 64);
  grad.addColorStop(0, "rgba(226,232,255,1)");
  grad.addColorStop(0.5, "rgba(226,232,255,0.45)");
  grad.addColorStop(1, "rgba(226,232,255,0)");
  g.fillStyle = grad;
  g.fillRect(0, 0, 128, 128);
  return s;
}

const between = ([lo, hi]: [number, number]) => lo + Math.random() * (hi - lo);

function FogParticles({
  density,
  reduce,
  config,
}: {
  density: MotionValue<number>;
  reduce: boolean;
  config: ParticleConfig;
}) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const redrawRef = useRef<() => void>(() => {});

  useEffect(() => {
    const canvas = canvasRef.current;
    const ctx = canvas?.getContext("2d");
    if (!canvas || !ctx) return;

    const sprite = makeSprite();
    const particles: Particle[] = [];
    let w = 1;
    let h = 1;
    let raf = 0;
    const bandTop = () => config.band[0] * h;
    const bandBottom = () => config.band[1] * h;

    const seed = () => {
      for (let i = 0; i < config.max; i++) {
        const dir = Math.random() < 0.8 ? 1 : -1;
        particles.push({
          x: Math.random() * w,
          y: bandTop() + Math.random() * (bandBottom() - bandTop()),
          r: between(config.radius) * RENDER_SCALE,
          // canvas px per ms (6-20 css px per second)
          vx: (dir * (6 + Math.random() * 14) * RENDER_SCALE) / 1000,
          vy: ((Math.random() - 0.5) * 3 * RENDER_SCALE) / 1000,
          a: between(config.alpha),
          phase: Math.random() * Math.PI * 2,
        });
      }
    };

    const draw = (t: number) => {
      const dens = density.get();
      const count = Math.round(config.min + dens * (config.max - config.min));
      const strength = config.base + dens * (1 - config.base);
      ctx.clearRect(0, 0, w, h);
      for (let i = 0; i < count; i++) {
        const p = particles[i];
        const breathe = 0.75 + 0.25 * Math.sin(t * 0.0004 + p.phase);
        ctx.globalAlpha = p.a * breathe * strength;
        // wider than tall, like drifting fog banks
        ctx.drawImage(sprite, p.x - p.r * 1.4, p.y - p.r * 0.7, p.r * 2.8, p.r * 1.4);
      }
      ctx.globalAlpha = 1;
    };

    const step = (dt: number) => {
      const top = bandTop();
      const bottom = bandBottom();
      for (const p of particles) {
        p.x += p.vx * dt;
        p.y += p.vy * dt;
        const rx = p.r * 1.4;
        if (p.x - rx > w) p.x = -rx;
        else if (p.x + rx < 0) p.x = w + rx;
        if (p.y > bottom) p.y = top;
        else if (p.y < top) p.y = bottom;
      }
    };

    const resize = () => {
      const rect = canvas.getBoundingClientRect();
      w = Math.max(1, Math.round(rect.width * RENDER_SCALE));
      h = Math.max(1, Math.round(rect.height * RENDER_SCALE));
      canvas.width = w;
      canvas.height = h;
      if (!particles.length) seed();
      draw(performance.now());
    };

    const ro = new ResizeObserver(resize);
    ro.observe(canvas);
    resize();

    if (reduce) {
      redrawRef.current = () => draw(0);
    } else {
      redrawRef.current = () => {};
      let last = performance.now();
      const frame = (now: number) => {
        const dt = Math.min(now - last, 50); // avoid jumps after a background tab
        last = now;
        step(dt);
        draw(now);
        raf = requestAnimationFrame(frame);
      };
      raf = requestAnimationFrame(frame);
    }

    return () => {
      cancelAnimationFrame(raf);
      ro.disconnect();
    };
  }, [reduce, config, density]);

  // With reduced motion there is no animation loop, so redraw when the density changes.
  useEffect(() => density.on("change", () => redrawRef.current()), [density]);

  return <canvas ref={canvasRef} className="absolute inset-0 h-full w-full" />;
}
