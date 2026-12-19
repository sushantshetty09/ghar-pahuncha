import { motion, type MotionValue } from "framer-motion";
import { FogScene, HouseRow, Journeys, useSceneLayout, type HouseSpec, type Traveller } from "../../components/scene";
import { useIsDesktop } from "./shared";

export const HERO_HOUSE = "h4";

interface BackdropProps {
  density: MotionValue<number>;
  /** The street (houses + hero journey): faded into the fog in the middle of the story. */
  streetOpacity: MotionValue<number>;
  streetY: MotionValue<string>;
  trailOpacity: MotionValue<number>;
  houses: HouseSpec[];
  /** The hero lantern has been sent home. */
  heroHome: boolean;
  onHeroArrive: () => void;
}

/**
 * The single fog scene behind the whole page: sky, horizon, and the hero lantern's walk
 * home. Fixed in place; scroll only changes its fog and how visible the street is.
 */
export default function Backdrop({ density, streetOpacity, streetY, trailOpacity, houses, heroHome, onHeroArrive }: BackdropProps) {
  const desktop = useIsDesktop();
  const { stageRef, horizonRef, controlsRef, layout } = useSceneLayout(houses.map((h) => h.id).join());
  // The walk happens on the right: clear of the hero text on wide screens, beside the title on phones.
  const offset = desktop ? 0.4 : 0.55;
  const anchor = layout?.anchors[HERO_HOUSE];
  const traveller: Traveller | null = anchor
    ? {
        id: "meher",
        name: "Meher",
        status: heroHome ? "home" : "travelling",
        progress: 0,
        home: { x: anchor.x - layout.width * offset, y: anchor.y },
      }
    : null;

  return (
    <div aria-hidden className="story-backdrop pointer-events-none fixed inset-0 z-0">
      <FogScene density={density}>
        <motion.div ref={stageRef} className="absolute inset-0" style={{ opacity: streetOpacity, y: streetY }}>
          <div ref={horizonRef} className="absolute inset-x-0" style={{ bottom: "calc(100% - var(--horizon))" }}>
            <HouseRow houses={houses} />
          </div>
          {layout && traveller && (
            <motion.div
              className="absolute inset-y-0"
              style={{ left: `${offset * 100}%`, width: `${(1 - offset) * 100}%`, opacity: trailOpacity }}
            >
              <Journeys
                travellers={[traveller]}
                width={layout.width * (1 - offset)}
                startY={layout.startY}
                sizeScale={desktop ? 1.15 : 1}
                onArrive={onHeroArrive}
              />
            </motion.div>
          )}
          <div ref={controlsRef} className="absolute inset-x-0 bottom-0 h-[5vh]" />
        </motion.div>
      </FogScene>
    </div>
  );
}
