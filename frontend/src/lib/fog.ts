import type { DemoSettings, FogInfo, FogLevel } from "./api";

/** How thick the scene's fog is drawn for each real fog level. */
export const FOG_DENSITY: Record<FogLevel, number> = {
  clear: 0.1,
  haze: 0.25,
  mist: 0.4,
  fog: 0.6,
  dense: 0.85,
};

/** While the board is still loading. */
export const DEFAULT_DENSITY = 0.4;

const LEVEL_WORDS: Record<FogLevel, string> = {
  clear: "Clear night",
  haze: "A little haze tonight",
  mist: "Misty tonight",
  fog: "Foggy tonight",
  dense: "Dense fog tonight",
};

const BADGE_WORDS: Record<FogLevel, string> = {
  clear: "Clear",
  haze: "Haze",
  mist: "Mist",
  fog: "Fog",
  dense: "Dense fog",
};

/** "~150 m", "~1.5 km", "10+ km" */
export function formatVisibility(m: number): string {
  if (m >= 10_000) return "10+ km";
  if (m >= 1000) return `~${(Math.round(m / 100) / 10).toString()} km`;
  return `~${Math.max(10, Math.round(m / 10) * 10)} m`;
}

/** "Dense fog tonight (visibility ~150 m)." */
export function describeFog(fog: Pick<FogInfo, "fogLevel" | "visibilityM">): string {
  const words = LEVEL_WORDS[fog.fogLevel];
  return fog.visibilityM == null ? `${words}.` : `${words} (visibility ${formatVisibility(fog.visibilityM)}).`;
}

/** "Your ride home: ~18 min → ~33 min." Minutes are real-world ones, even in demo mode. */
export function describeRide(baseMinutes: number, fogFactor: number): string {
  const withFog = Math.round(baseMinutes * fogFactor);
  if (withFog <= baseMinutes) return `Your ride home: ~${baseMinutes} min.`;
  return `Your ride home: ~${baseMinutes} min → ~${withFog} min.`;
}

/** The whole reason line, or null when the weather is unknown (we don't pretend). */
export function fogReason(
  fog: Pick<FogInfo, "fogLevel" | "visibilityM"> & { fogFactor: number },
  baseMinutes: number | undefined,
  known = true,
): string | null {
  if (!known) return baseMinutes ? describeRide(baseMinutes, 1) : null;
  const ride = baseMinutes ? ` ${describeRide(baseMinutes, fog.fogFactor)}` : "";
  return `${describeFog(fog)}${ride}`;
}

/** "Dense fog · ~150 m" for the badge by the moon. */
export function fogBadge(fog: FogInfo): string {
  const level = BADGE_WORDS[fog.fogLevel];
  return fog.visibilityM == null ? level : `${level} · ${formatVisibility(fog.visibilityM)}`;
}

/** "Demo · fog sim · ×20", for narrow screens (the full label goes to screen readers). */
export function demoLabelShort(demo: DemoSettings | undefined): string {
  const parts = ["Demo"];
  if (demo?.fogOverride) parts.push("fog sim");
  if (demo && demo.timeScale > 1) parts.push(`×${Number(demo.timeScale.toFixed(1))}`);
  return parts.join(" · ");
}

/** "Demo mode · fog simulated · time ×20" */
export function demoLabel(demo: DemoSettings | undefined): string {
  const parts = ["Demo mode"];
  if (demo?.fogOverride) parts.push("fog simulated");
  if (demo && demo.timeScale > 1) parts.push(`time ×${Number(demo.timeScale.toFixed(1))}`);
  return parts.join(" · ");
}
