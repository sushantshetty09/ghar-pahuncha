import { useSvgId } from "./useSvgId";

interface Shape {
  path: string;
  /** window x, y, width, height */
  win: [number, number, number, number];
}

const SHAPES: Shape[] = [
  { path: "M5 31 L30 10 L55 31 L50 31 L50 60 L10 60 L10 31 Z", win: [24, 37, 12, 10] },
  { path: "M10 25 L30 6 L38 13.5 L38 8 L44 8 L44 19 L50 25 L46 25 L46 60 L14 60 L14 25 Z", win: [25, 31, 10, 12] },
  { path: "M2 37 L30 22 L58 37 L56 37 L56 60 L4 60 L4 37 Z", win: [24, 41, 12, 9] },
  { path: "M12 39 L30 24 L48 39 L44 39 L44 60 L16 60 L16 39 Z", win: [25, 44, 10, 9] },
];

/** Centre of the window for a variant, in the 0..60 viewBox. */
export function houseWindowCenter(variant: number): { x: number; y: number } {
  const [x, y, w, h] = SHAPES[Math.abs(variant) % SHAPES.length].win;
  return { x: x + w / 2, y: y + h / 2 };
}

interface HouseProps {
  lit: boolean;
  /** Picks one of the silhouette shapes. */
  variant?: number;
  size?: number;
}

export default function House({ lit, variant = 0, size = 56 }: HouseProps) {
  const id = useSvgId("house");
  const shape = SHAPES[Math.abs(variant) % SHAPES.length];
  const [x, y, w, h] = shape.win;
  const cx = x + w / 2;
  const cy = y + h / 2;

  return (
    <svg aria-hidden width={size} height={size} viewBox="0 0 60 60" className="overflow-visible">
      <defs>
        <radialGradient id={`${id}-glow`}>
          <stop offset="0%" stopColor="var(--color-window)" stopOpacity="0.55" />
          <stop offset="40%" stopColor="var(--color-lantern)" stopOpacity="0.22" />
          <stop offset="100%" stopColor="var(--color-lantern)" stopOpacity="0" />
        </radialGradient>
      </defs>

      <path d={shape.path} fill="var(--color-silhouette)" />
      <rect
        x={x}
        y={y}
        width={w}
        height={h}
        rx="1"
        style={{ fill: lit ? "var(--color-window)" : "#141a30", transition: "fill 1.4s ease" }}
      />
      <line x1={cx} y1={y} x2={cx} y2={y + h} stroke="var(--color-silhouette)" strokeWidth="1" />
      <line x1={x} y1={cy} x2={x + w} y2={cy} stroke="var(--color-silhouette)" strokeWidth="1" />
      <circle
        cx={cx}
        cy={cy}
        r="24"
        fill={`url(#${id}-glow)`}
        style={{ opacity: lit ? 1 : 0, transition: "opacity 1.8s ease", mixBlendMode: "screen" }}
      />
    </svg>
  );
}
