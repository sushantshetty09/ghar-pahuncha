import { useLayoutEffect, useRef, useState } from "react";
import House, { houseWindowCenter } from "./House";

export interface HouseSpec {
  id: string;
  lit: boolean;
  /** Whose home it is. Shown above a lit window and read to screen readers. */
  label?: string;
}

interface HouseRowProps {
  houses: HouseSpec[];
  className?: string;
}

const SIZES = [52, 58, 48, 56, 50, 54];
const OFFSETS = [0, 4, 1, 6, 2, 3];
/** Distant streetlights between the houses: [left %, height above ground px, size px]. */
const STREETLIGHTS: [number, number, number][] = [
  [4, 7, 2.5],
  [13, 5, 2],
  [24, 8, 2.5],
  [37, 4, 1.5],
  [49, 6, 2],
  [58, 4, 1.5],
  [71, 7, 2.5],
  [82, 5, 2],
  [93, 6, 2],
];

const homeName = (label?: string) =>
  !label ? "A home" : label.toLowerCase() === "you" ? "Your home" : `${label}'s home`;

/**
 * Houses spread across the full width (and grow a little on wide screens). Each house
 * carries a zero-size `[data-house-anchor="<id>"]` marker at its window centre, so a
 * parent can measure where a journey path ends.
 */
export default function HouseRow({ houses, className = "" }: HouseRowProps) {
  const ref = useRef<HTMLDivElement>(null);
  const [scale, setScale] = useState(1);

  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    const ro = new ResizeObserver(([entry]) => {
      setScale(Math.min(1.45, Math.max(1, entry.contentRect.width / 480)));
    });
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  return (
    <div ref={ref} className={`relative w-full ${className}`}>
      {/* streetlights sit behind the houses, on the ground line */}
      <div aria-hidden className="pointer-events-none absolute inset-x-0 bottom-4">
        {STREETLIGHTS.map(([left, lift, size], i) => (
          <span
            key={i}
            className="absolute rounded-full"
            style={{
              left: `${left}%`,
              bottom: lift * scale,
              width: size * scale,
              height: size * scale,
              background: "var(--color-lantern-soft)",
              boxShadow: `0 0 ${5 * scale}px ${1.5 * scale}px rgb(255 181 71 / 0.45)`,
              opacity: 0.75,
            }}
          />
        ))}
      </div>

      <ul aria-label="Homes" className="relative flex items-end justify-evenly px-[2%]">
        {houses.map((house, i) => {
          const size = Math.round(SIZES[i % SIZES.length] * scale);
          const win = houseWindowCenter(i);
          return (
            <li
              key={house.id}
              className="relative flex flex-col items-center"
              style={{ transform: `translateY(${OFFSETS[i % OFFSETS.length] * scale}px)` }}
            >
              <span
                aria-hidden
                className="pointer-events-none absolute -top-5 whitespace-nowrap font-hand text-lg leading-none text-window transition-opacity duration-1000"
                style={{ opacity: house.lit && house.label ? 1 : 0 }}
              >
                {house.label}
              </span>
              <House lit={house.lit} variant={i} size={size} />
              <span
                aria-hidden
                data-house-anchor={house.id}
                className="pointer-events-none absolute size-0"
                style={{ left: (win.x / 60) * size, top: (win.y / 60) * size }}
              />
              <span className="sr-only">
                {homeName(house.label)}: {house.lit ? "lights on" : "dark"}
              </span>
            </li>
          );
        })}
      </ul>
      <div
        aria-hidden
        className="-mt-px h-4 bg-[linear-gradient(to_right,transparent,var(--color-silhouette)_8%,var(--color-silhouette)_92%,transparent)]"
      />
    </div>
  );
}
