import { useEffect, useRef, type ReactNode } from "react";
import { useReducedMotion } from "framer-motion";

interface FogSceneProps {
  /** 0 = clear night, 1 = thick fog. */
  density?: number;
  children?: ReactNode;
  className?: string;
}

const clamp01 = (n: number) => Math.min(1, Math.max(0, n));

export default function FogScene({ density = 0.5, children, className = "" }: FogSceneProps) {
  const d = clamp01(density);
  const reduce = useReducedMotion() ?? false;

  return (
    <div className={`relative isolate h-dvh w-full overflow-hidden bg-night-950 ${className}`}>
      <div aria-hidden className="pointer-events-none absolute inset-0">
        <div className="fog-sky absolute inset-0" />
        <div className="fog-layer fog-layer--far" style={{ opacity: 0.25 + d * 0.6 }} />
        <FogParticles density={d} reduce={reduce} />
        <div className="fog-layer fog-layer--mid" style={{ opacity: 0.15 + d * 0.7 }} />
        <div className="fog-layer fog-layer--near" style={{ opacity: 0.1 + d * 0.8 }} />
      </div>
      <div className="relative z-10 h-full">{children}</div>
    </div>
  );
}

/* ---- canvas particles ------------------------------------------------ */

interface Particle {
  x: number;
  y: number;
  r: number;
  vx: number;
  vy: number;
  a: number;
  phase: number;
}

const MAX_PARTICLES = 36;
const MIN_PARTICLES = 6;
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

function FogParticles({ density, reduce }: { density: number; reduce: boolean }) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const densityRef = useRef(density);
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

    const seed = () => {
      for (let i = 0; i < MAX_PARTICLES; i++) {
        const dir = Math.random() < 0.8 ? 1 : -1;
        particles.push({
          x: Math.random() * w,
          y: Math.random() * h,
          r: (40 + Math.random() * 110) * RENDER_SCALE,
          // canvas px per ms (6-20 css px per second)
          vx: (dir * (6 + Math.random() * 14) * RENDER_SCALE) / 1000,
          vy: ((Math.random() - 0.5) * 3 * RENDER_SCALE) / 1000,
          a: 0.05 + Math.random() * 0.1,
          phase: Math.random() * Math.PI * 2,
        });
      }
    };

    const draw = (t: number) => {
      const dens = densityRef.current;
      const count = Math.round(MIN_PARTICLES + dens * (MAX_PARTICLES - MIN_PARTICLES));
      const strength = 0.35 + dens * 0.65;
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
      for (const p of particles) {
        p.x += p.vx * dt;
        p.y += p.vy * dt;
        const rx = p.r * 1.4;
        if (p.x - rx > w) p.x = -rx;
        else if (p.x + rx < 0) p.x = w + rx;
        if (p.y - p.r > h) p.y = -p.r;
        else if (p.y + p.r < 0) p.y = h + p.r;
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
  }, [reduce]);

  useEffect(() => {
    densityRef.current = density;
    redrawRef.current();
  }, [density]);

  return <canvas ref={canvasRef} className="absolute inset-0 h-full w-full" />;
}
