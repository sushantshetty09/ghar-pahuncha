import type { ReactNode } from "react";
import { LanternGlyph } from "../scene";

/** Loading, empty and error states, told by a lantern in the fog. */
export default function FogMessage({
  title,
  children,
  tone = "warm",
  busy = false,
}: {
  title: string;
  children?: ReactNode;
  tone?: "warm" | "cold";
  busy?: boolean;
}) {
  return (
    <div role="status" className="flex flex-col items-center text-center">
      <div className={busy ? "animate-pulse" : ""}>
        <LanternGlyph size={40} tone={tone} lit={busy ? 0.6 : 0.9} bloom={0.8} />
      </div>
      <p className={`mt-3 font-hand text-3xl leading-tight ${tone === "cold" ? "text-cold" : "text-lantern-soft"}`}>{title}</p>
      {children && <div className="mt-2 max-w-xs text-sm text-slate-300/75">{children}</div>}
    </div>
  );
}
