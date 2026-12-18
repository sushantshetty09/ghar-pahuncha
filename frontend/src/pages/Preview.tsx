import { useLayoutEffect, useRef, useState } from "react";
import {
  FogScene,
  HoldToLight,
  HouseRow,
  Journeys,
  type HouseSpec,
  type LanternStatus,
  type Point,
  type Traveller,
} from "../components/scene";

interface Friend {
  id: string;
  name: string;
  status: LanternStatus;
  progress: number;
  /** Which house on the horizon is theirs (0-5). */
  houseIndex: number;
}

interface Layout {
  width: number;
  startY: number;
  anchors: Record<string, Point>;
}

const HOUSES = [
  { id: "zoya", label: "Zoya" },
  { id: "asha", label: "Asha" },
  { id: "kabir", label: "Kabir" },
  { id: "you", label: "You" },
  { id: "rohan", label: "Rohan" },
  { id: "meher", label: "Meher" },
];

const INITIAL: Friend[] = [
  { id: "zoya", name: "Zoya", status: "home", progress: 1, houseIndex: 0 },
  { id: "asha", name: "Asha", status: "travelling", progress: 0.58, houseIndex: 1 },
  { id: "kabir", name: "Kabir", status: "late", progress: 0.3, houseIndex: 2 },
  { id: "rohan", name: "Rohan", status: "stopped", progress: 0.45, houseIndex: 4 },
  { id: "meher", name: "Meher", status: "alert", progress: 0.72, houseIndex: 5 },
];
const INITIALLY_HOME = new Set(INITIAL.filter((f) => f.status === "home").map((f) => f.id));

const ORDER: LanternStatus[] = ["travelling", "late", "stopped", "alert", "home"];

export default function Preview() {
  const [density, setDensity] = useState(0.6);
  const [friends, setFriends] = useState(INITIAL);
  const [arrived, setArrived] = useState<ReadonlySet<string>>(INITIALLY_HOME);
  const [youLit, setYouLit] = useState(false);
  const [holdKey, setHoldKey] = useState(0);
  const [layout, setLayout] = useState<Layout | null>(null);
  const stageRef = useRef<HTMLDivElement>(null);
  const horizonRef = useRef<HTMLDivElement>(null);
  const controlsRef = useRef<HTMLDivElement>(null);

  // Measure every window and the top of the controls, relative to the stage.
  useLayoutEffect(() => {
    const stage = stageRef.current;
    const horizon = horizonRef.current;
    const controls = controlsRef.current;
    if (!stage || !horizon || !controls) return;
    const measure = () => {
      const s = stage.getBoundingClientRect();
      const anchors: Record<string, Point> = {};
      stage.querySelectorAll<HTMLElement>("[data-house-anchor]").forEach((el) => {
        const r = el.getBoundingClientRect();
        anchors[el.dataset.houseAnchor!] = { x: r.left - s.left, y: r.top - s.top };
      });
      const startY = controls.getBoundingClientRect().top - s.top - 8;
      setLayout({ width: s.width, startY, anchors });
    };
    measure();
    const ro = new ResizeObserver(measure);
    [stage, horizon, controls].forEach((el) => ro.observe(el));
    document.fonts?.ready.then(measure);
    return () => ro.disconnect();
  }, []);

  const houses: HouseSpec[] = HOUSES.map((h) => ({
    ...h,
    lit: h.id === "you" ? youLit : arrived.has(h.id),
  }));

  const travellers: Traveller[] = layout
    ? friends.flatMap((f) => {
        const home = layout.anchors[HOUSES[f.houseIndex].id];
        return home ? [{ ...f, home }] : [];
      })
    : [];

  const cycle = (id: string) =>
    setFriends((fs) =>
      fs.map((f) => (f.id === id ? { ...f, status: ORDER[(ORDER.indexOf(f.status) + 1) % ORDER.length] } : f)),
    );

  const markArrived = (id: string) => setArrived((a) => (a.has(id) ? a : new Set(a).add(id)));

  const sendEveryoneBack = () => {
    setArrived(INITIALLY_HOME);
    setFriends(INITIAL);
  };

  const anyNewlyHome = friends.some((f) => f.status === "home" && !INITIALLY_HOME.has(f.id));
  const sizeScale = layout ? Math.min(1.3, Math.max(1, layout.width / 480)) : 1;

  const hud = (
    <>
      <header className="absolute top-0 left-0 px-6 pt-[max(env(safe-area-inset-top),1.25rem)] md:px-10 md:pt-8">
        <h1 className="font-hand text-4xl leading-none text-lantern-soft md:text-5xl">Lit Home</h1>
        <p className="mt-1 text-[11px] tracking-[0.2em] text-slate-300/60 uppercase">preview · lanterns in the fog</p>
      </header>

      <footer className="absolute inset-x-0 bottom-0 bg-linear-to-t from-night-950 via-night-950/85 to-transparent pt-10 pb-[max(env(safe-area-inset-bottom),1.25rem)]">
        <div ref={controlsRef} className="pointer-events-auto mx-auto max-w-md px-6">
          <p className="mb-3 text-center text-[11px] text-slate-300/50">tap a lantern to change its status</p>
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
                {anyNewlyHome && (
                  <button type="button" onClick={sendEveryoneBack} className="underline underline-offset-4">
                    Send everyone back out
                  </button>
                )}
              </div>
            </div>
          </div>
        </div>
      </footer>
    </>
  );

  return (
    <FogScene density={density} hud={hud}>
      <div ref={stageRef} className="absolute inset-0">
        {/* the ground line of the houses sits exactly on the horizon */}
        <div ref={horizonRef} className="absolute inset-x-0" style={{ bottom: "calc(100% - var(--horizon))" }}>
          <HouseRow houses={houses} />
        </div>
        {layout && (
          <Journeys
            travellers={travellers}
            width={layout.width}
            startY={layout.startY}
            sizeScale={sizeScale}
            onArrive={markArrived}
            onSelect={cycle}
          />
        )}
      </div>
    </FogScene>
  );
}
