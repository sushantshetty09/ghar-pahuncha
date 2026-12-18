import House from "./House";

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

export default function HouseRow({ houses, className = "" }: HouseRowProps) {
  return (
    <div className={`relative ${className}`}>
      <ul aria-label="Homes" className="flex items-end justify-center -space-x-1">
        {houses.map((house, i) => (
          <li
            key={house.id}
            className="relative flex flex-col items-center"
            style={{ transform: `translateY(${OFFSETS[i % OFFSETS.length]}px)` }}
          >
            <span
              aria-hidden
              className="pointer-events-none absolute -top-5 whitespace-nowrap font-hand text-lg leading-none text-window transition-opacity duration-1000"
              style={{ opacity: house.lit && house.label ? 1 : 0 }}
            >
              {house.label}
            </span>
            <House lit={house.lit} variant={i} size={SIZES[i % SIZES.length]} />
            <span className="sr-only">
              {house.label ? `${house.label}'s home` : "A home"}: {house.lit ? "lights on" : "dark"}
            </span>
          </li>
        ))}
      </ul>
      <div
        aria-hidden
        className="-mt-px h-4 bg-[linear-gradient(to_right,transparent,var(--color-silhouette)_15%,var(--color-silhouette)_85%,transparent)]"
      />
    </div>
  );
}
