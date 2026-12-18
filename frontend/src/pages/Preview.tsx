import { useState } from "react";
import { FogScene, HoldToLight, HouseRow, Lantern, type HouseSpec, type LanternStatus } from "../components/scene";

interface Friend {
  id: string;
  name: string;
  status: LanternStatus;
  /** horizontal lane, % of width */
  lane: number;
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
  { id: "asha", name: "Asha", status: "travelling", lane: 16 },
  { id: "kabir", name: "Kabir", status: "late", lane: 39 },
  { id: "rohan", name: "Rohan", status: "stopped", lane: 62 },
  { id: "meher", name: "Meher", status: "alert", lane: 85 },
];

export default function Preview() {
  const [density, setDensity] = useState(0.6);
  const [friends, setFriends] = useState(INITIAL);
  const [youLit, setYouLit] = useState(false);
  const [holdKey, setHoldKey] = useState(0);

  const isHome = (id: string) => friends.find((f) => f.id === id)?.status === "home";
  const houses: HouseSpec[] = [
    { id: "zoya", label: "Zoya", lit: true },
    { id: "asha", label: "Asha", lit: isHome("asha") },
    { id: "kabir", label: "Kabir", lit: isHome("kabir") },
    { id: "you", label: "You", lit: youLit },
    { id: "rohan", label: "Rohan", lit: isHome("rohan") },
    { id: "meher", label: "Meher", lit: isHome("meher") },
  ];

  const cycle = (id: string) =>
    setFriends((fs) =>
      fs.map((f) => (f.id === id ? { ...f, status: ORDER[(ORDER.indexOf(f.status) + 1) % ORDER.length] } : f)),
    );

  return (
    <FogScene density={density}>
      <div className="mx-auto flex h-full max-w-md flex-col">
        <header className="px-6 pt-[max(env(safe-area-inset-top),1.25rem)]">
          <h1 className="font-hand text-4xl leading-none text-lantern-soft">Ghar Pahuncha</h1>
          <p className="mt-1 text-[11px] uppercase tracking-[0.2em] text-slate-300/60">
            preview · lanterns in the fog
          </p>
        </header>

        <div className="mt-8 px-3">
          <HouseRow houses={houses} />
        </div>

        <section aria-label="Friends on the way home" className="relative flex-1">
          {friends.map((f) => {
            const p = PROGRESS[f.status];
            return (
              <button
                key={f.id}
                type="button"
                onClick={() => cycle(f.id)}
                aria-label={`${f.name}: change status (preview)`}
                className="absolute -translate-x-1/2 rounded-2xl p-1 outline-none transition-[top,scale] duration-[1200ms] ease-in-out focus-visible:ring-2 focus-visible:ring-lantern-soft/70"
                style={{ left: `${f.lane}%`, top: `${6 + (1 - p) * 60}%`, scale: 0.68 + 0.32 * (1 - p) }}
              >
                <Lantern name={f.name} status={f.status} progress={p} />
              </button>
            );
          })}
          <p className="absolute inset-x-0 bottom-1 text-center text-[11px] text-slate-300/50">
            tap a lantern to change its status
          </p>
        </section>

        <footer className="bg-linear-to-t from-night-950 via-night-950/80 to-transparent px-6 pt-4 pb-[max(env(safe-area-inset-bottom),1.25rem)]">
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
              {youLit && (
                <button
                  type="button"
                  onClick={() => {
                    setYouLit(false);
                    setHoldKey((k) => k + 1);
                  }}
                  className="mt-2 text-sm text-slate-300/70 underline underline-offset-4"
                >
                  Put the lantern out
                </button>
              )}
            </div>
          </div>
        </footer>
      </div>
    </FogScene>
  );
}
