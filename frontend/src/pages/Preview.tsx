import { useLayoutEffect, useRef, useState } from "react";
import { motion } from "framer-motion";
import {
  FogScene,
  GLASS_CENTER_Y,
  HoldToLight,
  HouseRow,
  Lantern,
  type HouseSpec,
  type LanternStatus,
} from "../components/scene";

interface Friend {
  id: string;
  name: string;
  status: LanternStatus;
  /** horizontal lane, % of width */
  lane: number;
  /** bumped when a friend is sent back out, so their lantern remounts in the field */
  epoch: number;
}

interface Point {
  x: number;
  y: number;
}

interface Layout {
  field: { x: number; y: number; w: number; h: number };
  anchors: Record<string, Point>;
}

const ORDER: LanternStatus[] = ["idle", "travelling", "late", "stopped", "alert", "home"];
const PROGRESS: Record<LanternStatus, number> = {
  idle: 0,
  travelling: 0.6,
  late: 0.4,
  stopped: 0.48,
  alert: 0.22,
  home: 1,
};

const INITIAL: Friend[] = [
  { id: "asha", name: "Asha", status: "travelling", lane: 16, epoch: 0 },
  { id: "kabir", name: "Kabir", status: "late", lane: 39, epoch: 0 },
  { id: "rohan", name: "Rohan", status: "stopped", lane: 62, epoch: 0 },
  { id: "meher", name: "Meher", status: "alert", lane: 85, epoch: 0 },
];

const LANTERN_SIZE = 56;
/** Distance from the top of a lantern button to the centre of its glass (p-1 padding + glass). */
const GLASS_OFFSET = 4 + LANTERN_SIZE * 1.25 * GLASS_CENTER_Y;
/** How small a lantern gets as it slips into a window. */
const HOME_SCALE = 0.16;

export default function Preview() {
  const [density, setDensity] = useState(0.6);
  const [friends, setFriends] = useState(INITIAL);
  const [arrived, setArrived] = useState<ReadonlySet<string>>(new Set());
  const [youLit, setYouLit] = useState(false);
  const [holdKey, setHoldKey] = useState(0);
  const [layout, setLayout] = useState<Layout | null>(null);
  const stageRef = useRef<HTMLDivElement>(null);
  const fieldRef = useRef<HTMLElement>(null);

  // Measure the field and every window, relative to the stage, so lanterns can fly between them.
  useLayoutEffect(() => {
    const stage = stageRef.current;
    const field = fieldRef.current;
    if (!stage || !field) return;
    const measure = () => {
      const s = stage.getBoundingClientRect();
      const f = field.getBoundingClientRect();
      const anchors: Record<string, Point> = {};
      stage.querySelectorAll<HTMLElement>("[data-house-anchor]").forEach((el) => {
        const r = el.getBoundingClientRect();
        anchors[el.dataset.houseAnchor!] = { x: r.left - s.left, y: r.top - s.top };
      });
      setLayout({ field: { x: f.left - s.left, y: f.top - s.top, w: f.width, h: f.height }, anchors });
    };
    measure();
    const ro = new ResizeObserver(measure);
    ro.observe(stage);
    ro.observe(field);
    document.fonts?.ready.then(measure);
    return () => ro.disconnect();
  }, []);

  const houses: HouseSpec[] = [
    { id: "zoya", label: "Zoya", lit: true },
    { id: "asha", label: "Asha", lit: arrived.has("asha") },
    { id: "kabir", label: "Kabir", lit: arrived.has("kabir") },
    { id: "you", label: "You", lit: youLit },
    { id: "rohan", label: "Rohan", lit: arrived.has("rohan") },
    { id: "meher", label: "Meher", lit: arrived.has("meher") },
  ];

  const cycle = (id: string) =>
    setFriends((fs) =>
      fs.map((f) => (f.id === id ? { ...f, status: ORDER[(ORDER.indexOf(f.status) + 1) % ORDER.length] } : f)),
    );

  const markArrived = (id: string) => setArrived((a) => (a.has(id) ? a : new Set(a).add(id)));

  const sendEveryoneBack = () => {
    setArrived(new Set());
    setFriends((fs) =>
      fs.map((f) => {
        const initial = INITIAL.find((i) => i.id === f.id)!;
        return { ...f, status: initial.status, epoch: f.status === "home" ? f.epoch + 1 : f.epoch };
      }),
    );
  };

  /** Where a lantern's glass centre should be, and how big the lantern is. */
  const targetFor = (f: Friend, l: Layout): Point & { scale: number } => {
    if (f.status === "home") {
      const a = l.anchors[f.id];
      if (a) return { ...a, scale: HOME_SCALE };
    }
    const p = PROGRESS[f.status];
    const scale = 0.68 + 0.32 * (1 - p);
    return {
      x: l.field.x + (f.lane / 100) * l.field.w,
      y: l.field.y + (0.06 + (1 - p) * 0.6) * l.field.h + GLASS_OFFSET * scale,
      scale,
    };
  };

  const anyHome = friends.some((f) => f.status === "home");

  return (
    <FogScene density={density}>
      <div ref={stageRef} className="relative mx-auto flex h-full max-w-md flex-col">
        <header className="px-6 pt-[max(env(safe-area-inset-top),1.25rem)]">
          <h1 className="font-hand text-4xl leading-none text-lantern-soft">Ghar Pahuncha</h1>
          <p className="mt-1 text-[11px] uppercase tracking-[0.2em] text-slate-300/60">
            preview · lanterns in the fog
          </p>
        </header>

        <div className="mt-8 px-3">
          <HouseRow houses={houses} />
        </div>

        <section ref={fieldRef} aria-label="Friends on the way home" className="relative flex-1">
          <p className="absolute inset-x-0 bottom-1 text-center text-[11px] text-slate-300/50">
            tap a lantern to change its status
          </p>
        </section>

        {/* Lanterns live on the stage, not in the field, so they can fly up to the horizon. */}
        {layout &&
          friends.map((f) => {
            const t = targetFor(f, layout);
            const home = f.status === "home";
            return (
              <motion.div
                key={`${f.id}-${f.epoch}`}
                className="absolute top-0 left-0"
                style={{ originX: 0, originY: 0, pointerEvents: home ? "none" : "auto" }}
                initial={{ x: t.x, y: t.y, scale: t.scale, opacity: 0 }}
                animate={{ x: t.x, y: t.y, scale: t.scale, opacity: home ? [1, 1, 0] : 1 }}
                transition={
                  home
                    ? { duration: 2.2, ease: [0.45, 0, 0.2, 1], opacity: { duration: 2.2, times: [0, 0.82, 1] } }
                    : { duration: 1.2, ease: "easeInOut" }
                }
                onAnimationComplete={() => home && markArrived(f.id)}
              >
                {/* shift so the glass centre sits on the motion origin: scaling then shrinks into the window */}
                <div style={{ transform: `translate(-50%, ${-GLASS_OFFSET}px)` }}>
                  <button
                    type="button"
                    tabIndex={home ? -1 : 0}
                    onClick={() => cycle(f.id)}
                    aria-label={`${f.name}: change status (preview)`}
                    className="rounded-2xl p-1 outline-none focus-visible:ring-2 focus-visible:ring-lantern-soft/70"
                  >
                    <Lantern name={f.name} status={f.status} progress={PROGRESS[f.status]} size={LANTERN_SIZE} />
                  </button>
                </div>
              </motion.div>
            );
          })}

        <footer className="relative bg-linear-to-t from-night-950 via-night-950/80 to-transparent px-6 pt-4 pb-[max(env(safe-area-inset-bottom),1.25rem)]">
          <div className="flex items-start gap-6">
            <HoldToLight key={holdKey} size={120} onComplete={() => setYouLit(true)} />
            <div className="flex-1 pt-8">
              <label htmlFor="density" className="flex items-baseline justify-between">
                <span className="font-hand text-2xl text-lantern-soft">Fog</span>
                <span className="text-xs text-slate-300/60">{Math.round(density * 100)}%</span>
              </label>
              <input
                id="density"
                type="range"
                min={0}
                max={1}
                step={0.01}
                value={density}
                onChange={(e) => setDensity(Number(e.target.value))}
                className="h-8 w-full accent-lantern"
              />
              <div className="mt-2 flex flex-col items-start gap-1 text-sm text-slate-300/70">
                {youLit && (
                  <button
                    type="button"
                    onClick={() => {
                      setYouLit(false);
                      setHoldKey((k) => k + 1);
                    }}
                    className="underline underline-offset-4"
                  >
                    Put the lantern out
                  </button>
                )}
                {anyHome && (
                  <button type="button" onClick={sendEveryoneBack} className="underline underline-offset-4">
                    Send everyone back out
                  </button>
                )}
              </div>
            </div>
          </div>
        </footer>
      </div>
    </FogScene>
  );
}
