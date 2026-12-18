import { motion, useReducedMotion } from "framer-motion";

export default function ChaiCup({ size = 24, className = "" }: { size?: number; className?: string }) {
  const reduce = useReducedMotion();
  const steam = (delay: number) =>
    reduce
      ? { animate: { opacity: 0.5, y: 0 } }
      : {
          animate: { opacity: [0, 0.8, 0], y: [2, -4] },
          transition: { duration: 2.4, repeat: Infinity, ease: "easeOut" as const, delay },
        };

  return (
    <svg aria-hidden width={size} height={size} viewBox="0 0 24 24" className={`overflow-visible ${className}`}>
      <motion.path d="M9 7 C8 5.5 10 4.5 9 3" fill="none" stroke="var(--color-fog-strong)" strokeWidth="1.2" strokeLinecap="round" {...steam(0)} />
      <motion.path d="M13 7 C12 5.5 14 4.5 13 3" fill="none" stroke="var(--color-fog-strong)" strokeWidth="1.2" strokeLinecap="round" {...steam(1.2)} />
      <path d="M5 9 H17 L15.5 18 A2 2 0 0 1 13.5 19.5 H8.5 A2 2 0 0 1 6.5 18 Z" fill="var(--color-night-800)" stroke="var(--color-lantern-soft)" strokeWidth="1.3" strokeLinejoin="round" />
      <path d="M16.8 11 H18 A2.2 2.2 0 0 1 18 15.4 H16.2" fill="none" stroke="var(--color-lantern-soft)" strokeWidth="1.3" />
      <path d="M6 11.5 H16" stroke="#c98a4b" strokeWidth="1.6" />
      <path d="M3.5 21 H18.5" stroke="var(--color-lantern-soft)" strokeWidth="1.3" strokeLinecap="round" />
    </svg>
  );
}
