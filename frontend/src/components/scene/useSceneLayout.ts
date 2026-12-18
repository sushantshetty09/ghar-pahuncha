import { useCallback, useLayoutEffect, useRef, useState } from "react";
import type { Point } from "./Journeys";

/** Room below a lantern at the start line for its base, name and caption. */
const LANTERN_CLEARANCE = 96;

export interface SceneLayout {
  width: number;
  /** Where journey paths start: far enough above the controls that a lantern there stays clear of them. */
  startY: number;
  /** Window centres by house id. */
  anchors: Record<string, Point>;
}

/**
 * Measures, relative to the stage, every `[data-house-anchor]` window and the top of the
 * controls. Re-measures on resize, after fonts load, and whenever `houseKey` changes
 * (e.g. someone joins and a house gets a new id).
 */
export function useSceneLayout(houseKey: string) {
  const stageRef = useRef<HTMLDivElement>(null);
  const horizonRef = useRef<HTMLDivElement>(null);
  const controlsRef = useRef<HTMLDivElement>(null);
  const [layout, setLayout] = useState<SceneLayout | null>(null);

  const measure = useCallback(() => {
    const stage = stageRef.current;
    const controls = controlsRef.current;
    if (!stage || !controls) return;
    const s = stage.getBoundingClientRect();
    const anchors: Record<string, Point> = {};
    stage.querySelectorAll<HTMLElement>("[data-house-anchor]").forEach((el) => {
      const r = el.getBoundingClientRect();
      anchors[el.dataset.houseAnchor!] = { x: r.left - s.left, y: r.top - s.top };
    });
    const startY = controls.getBoundingClientRect().top - s.top - LANTERN_CLEARANCE;
    setLayout((prev) => {
      const next = { width: s.width, startY, anchors };
      return prev && JSON.stringify(prev) === JSON.stringify(next) ? prev : next;
    });
  }, []);

  useLayoutEffect(() => {
    const els = [stageRef.current, horizonRef.current, controlsRef.current].filter(Boolean) as Element[];
    measure();
    const ro = new ResizeObserver(measure);
    els.forEach((el) => ro.observe(el));
    document.fonts?.ready.then(measure);
    return () => ro.disconnect();
  }, [measure]);

  useLayoutEffect(measure, [houseKey, measure]);

  return { stageRef, horizonRef, controlsRef, layout };
}
