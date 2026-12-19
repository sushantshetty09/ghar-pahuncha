import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { useMotionValue, useMotionValueEvent, useReducedMotion, useScroll } from "framer-motion";
import type { HouseSpec } from "../components/scene";
import { loadSession } from "../lib/session";
import Backdrop, { HERO_HOUSE } from "./home/Backdrop";
import { Finale, Hero } from "./home/Bookends";
import { BuiltOnAws, HardPart, Privacy } from "./home/Details";
import HowItWorks from "./home/HowItWorks";
import Problem from "./home/Problem";
import { between, sample, useLowEffects, useStageProgress } from "./home/shared";

const NAMES = ["Aarav", "Ananya", "Kabir", "Zoya", "Meher", "Rohan"];
/** The order the windows light in the finale. Meher's (the hero's) is already lit. */
const LIGHT_ORDER = ["h4", "h0", "h2", "h5", "h1", "h3"];

/** A point on the page: `vh` viewport heights after the section's top, plus `frac` of its pinned scroll. */
type Key = [section: string, vh: number, frac: number, value: number];

const DENSITY: Key[] = [
  ["hero", 0, 0, 0.5],
  ["problem", 0, 0, 0.62],
  ["problem", 0, 1, 0.62],
  ["eta", 0, 0.1, 0.5],
  ["eta", 0, 0.8, 0.92],
  ["eta", 0.6, 1, 0.82],
  ["hard", -0.3, 0, 0.6],
  ["privacy", 0, 0, 0.46],
  ["aws", -0.4, 0, 0.34],
  ["finale", -0.5, 0, 0.3],
  ["finale", 0, 1, 0.08],
];
const STREET_OPACITY: Key[] = [
  ["hero", 0, 0, 1],
  ["hero", 0.6, 0, 0.14],
  ["finale", -0.8, 0, 0.14],
  ["finale", 0, 0, 1],
];
const STREET_Y: Key[] = [
  ["hero", 0, 0, 0],
  ["hero", 1, 0, -6],
  ["finale", -0.8, 0, -6],
  ["finale", 0, 0, 0],
];
const TRAIL: Key[] = [
  ["hero", 0, 0, 1],
  ["hero", 0.4, 0, 0],
];

interface Metric {
  top: number;
  height: number;
}

export default function Home() {
  const session = loadSession();
  const reduce = useReducedMotion() ?? false;
  const lowEffects = useLowEffects();
  const { scrollY } = useScroll();
  const metrics = useRef<Record<string, Metric>>({});
  const finaleRef = useRef<HTMLElement>(null);
  const heroRef = useRef<HTMLElement>(null);
  const finale = useStageProgress(finaleRef);

  const density = useMotionValue(0.5);
  const streetOpacity = useMotionValue(1);
  const streetY = useMotionValue("0vh");
  const trailOpacity = useMotionValue(1);

  const update = useCallback(
    (y: number) => {
      const vh = window.innerHeight;
      const points = (keys: Key[]) =>
        keys
          .filter(([id]) => metrics.current[id])
          .map(([id, k, frac, value]): [number, number] => {
            const m = metrics.current[id];
            return [m.top + k * vh + frac * Math.max(0, m.height - vh), value];
          });
      // Rounded, so the fog layers only restyle when the change is visible, not on every scrolled pixel.
      const step = (v: number, q: number) => Math.round(v / q) * q;
      density.set(reduce ? 0.45 : step(sample(y, points(DENSITY)), 0.02));
      streetOpacity.set(step(sample(y, points(STREET_OPACITY)), 0.02));
      streetY.set(reduce ? "0vh" : `${step(sample(y, points(STREET_Y)), 0.25)}vh`);
      trailOpacity.set(step(sample(y, points(TRAIL)), 0.02));
    },
    [reduce, density, streetOpacity, streetY, trailOpacity],
  );

  useLayoutEffect(() => {
    const measure = () => {
      document.querySelectorAll<HTMLElement>("[data-story]").forEach((el) => {
        const r = el.getBoundingClientRect();
        metrics.current[el.dataset.story!] = { top: r.top + window.scrollY, height: r.height };
      });
      update(window.scrollY);
    };
    measure();
    const ro = new ResizeObserver(measure);
    ro.observe(document.body);
    document.fonts?.ready.then(measure);
    return () => ro.disconnect();
  }, [update]);

  useMotionValueEvent(scrollY, "change", update);

  // The hero lantern sets off shortly after the page loads.
  const [heroHome, setHeroHome] = useState(reduce);
  const [heroLit, setHeroLit] = useState(reduce);
  useEffect(() => {
    if (heroHome) return;
    const t = window.setTimeout(() => setHeroHome(true), 900);
    return () => window.clearTimeout(t);
  }, [heroHome]);

  // Finale: windows light one by one as the reader nears the bottom.
  const litCountAt = (p: number) => 1 + Math.floor(between(p, 0.05, 0.6) * (LIGHT_ORDER.length - 1) + 0.0001);
  const [litCount, setLitCount] = useState(() => litCountAt(finale.get()));
  useMotionValueEvent(finale, "change", (p) => setLitCount(litCountAt(p)));

  const finaleLit = new Set(LIGHT_ORDER.slice(0, litCount > 1 ? litCount : 0));
  const houses: HouseSpec[] = NAMES.map((name, i) => {
    const id = `h${i}`;
    const lit = finaleLit.has(id) || (id === HERO_HOUSE && heroLit);
    return { id, lit, label: name };
  });

  return (
    <div className={lowEffects ? "story-lowfx" : undefined}>
      <Backdrop
        density={density}
        streetOpacity={streetOpacity}
        streetY={streetY}
        trailOpacity={trailOpacity}
        houses={houses}
        heroHome={heroHome}
        onHeroArrive={() => setHeroLit(true)}
      />
      <main className="relative z-10 overflow-x-clip">
        <div data-story="hero">
          <Hero sectionRef={heroRef} backTo={session ? `/g/${session.groupId}` : undefined} />
        </div>
        <div data-story="problem" id="problem">
          <Problem />
        </div>
        <div data-story="how">
          <HowItWorks />
        </div>
        <div data-story="hard">
          <HardPart />
        </div>
        <div data-story="privacy">
          <Privacy />
        </div>
        <div data-story="aws">
          <BuiltOnAws />
        </div>
        <div data-story="finale">
          <Finale sectionRef={finaleRef} progress={finale} />
        </div>
      </main>
    </div>
  );
}
