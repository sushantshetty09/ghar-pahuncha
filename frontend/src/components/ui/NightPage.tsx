import type { ReactNode } from "react";
import { Link } from "react-router";
import { FogScene, HouseRow, type HouseSpec } from "../scene";

const DEFAULT_HOUSES: HouseSpec[] = Array.from({ length: 6 }, (_, i) => ({ id: `h${i}`, lit: i === 1 || i === 4 }));

interface NightPageProps {
  /** Shown in the sky, above the houses. */
  sky: ReactNode;
  /** Shown below the horizon. */
  children: ReactNode;
  density?: number;
  houses?: HouseSpec[];
  backLink?: boolean;
}

/** A form page on the night scene: sky content, the horizon, then the content below it. */
export default function NightPage({ sky, children, density = 0.45, houses = DEFAULT_HOUSES, backLink = true }: NightPageProps) {
  return (
    <FogScene
      density={density}
      hud={
        <div className="pointer-events-auto absolute inset-0 overflow-y-auto">
          <div className="mx-auto flex min-h-full max-w-md flex-col px-6 pb-10">
            <div className="flex flex-col pt-[max(env(safe-area-inset-top),1.25rem)]" style={{ height: "calc(var(--horizon) - 4.5rem)" }}>
              {backLink && (
                <Link to="/" className="-my-2 inline-flex min-h-11 w-fit items-center font-hand text-lg text-slate-300/70 outline-none hover:text-lantern-soft focus-visible:text-lantern-soft">
                  ← Lit Home
                </Link>
              )}
              {sky}
            </div>
            <div style={{ height: "4.5rem" }} aria-hidden />
            <div className="mt-8 flex-1">{children}</div>
          </div>
        </div>
      }
    >
      <div className="absolute inset-x-0" style={{ bottom: "calc(100% - var(--horizon))" }}>
        <HouseRow houses={houses} />
      </div>
    </FogScene>
  );
}
