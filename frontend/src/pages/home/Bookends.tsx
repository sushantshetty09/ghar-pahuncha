import type { RefObject } from "react";
import { motion, useReducedMotion, useScroll, useTransform, type MotionValue } from "framer-motion";
import { GlowLink } from "../../components/ui/GlowButton";
import { Stage } from "./shared";

export const REPO_URL = "https://github.com/themaheshrm/lit-home";

/** Text block that starts just below the horizon, where the street is. */
const BELOW_HORIZON = "pt-[calc(var(--horizon)+3.5rem)] md:pt-[calc(var(--horizon)+5rem)]";

export function Hero({ sectionRef, backTo }: { sectionRef: RefObject<HTMLElement | null>; backTo?: string }) {
  const reduce = useReducedMotion() ?? false;
  const { scrollY } = useScroll();
  const hint = useTransform(scrollY, [0, 160], [1, 0]);
  const enter = (delay: number) =>
    reduce
      ? {}
      : {
          initial: { opacity: 0, y: 14 },
          animate: { opacity: 1, y: 0 },
          transition: { duration: 1.1, delay, ease: [0.2, 0.7, 0.2, 1] as const },
        };

  return (
    <section ref={sectionRef} aria-labelledby="hero-title" className="relative h-dvh min-h-[560px]">
      <div className={`mx-auto flex h-full max-w-6xl flex-col px-6 md:px-[6vw] ${BELOW_HORIZON}`}>
        <div className="story-scrim isolate mx-auto w-full max-w-md text-center md:mx-0 md:max-w-xl md:text-left">
          <motion.h1
            id="hero-title"
            {...enter(0.2)}
            className="font-hand text-[5.5rem] leading-[0.85] text-lantern-soft [text-shadow:0_0_32px_rgb(255_181_71/0.5)] md:text-[8.5rem]"
          >
            Lit Home
          </motion.h1>
          <motion.p {...enter(0.5)} className="mt-3 font-hand text-3xl text-slate-100/90 md:text-[2.6rem]">
            No friend lost in the fog.
          </motion.p>
          <motion.p {...enter(0.8)} className="mx-auto mt-4 max-w-sm text-[15px] leading-relaxed text-slate-200/80 md:mx-0 md:max-w-md md:text-base">
            Leaving a winter night party? Hold your lantern as you head out. If you're not home in time, Lit Home checks
            on you gently first, and only then tells your friends.
          </motion.p>
          <motion.div {...enter(1.1)} className="mt-7 flex flex-col items-center gap-4 sm:flex-row sm:justify-center md:justify-start">
            <GlowLink to="/start" className="w-full max-w-xs sm:w-auto">
              Start a party
            </GlowLink>
            <GlowLink to="/join" variant="secondary" className="w-full max-w-xs sm:w-auto">
              Join with code
            </GlowLink>
          </motion.div>
          {backTo && (
            <GlowLink to={backTo} variant="quiet" className="mt-4">
              Back to your night →
            </GlowLink>
          )}
        </div>

        <motion.a
          href="#problem"
          style={{ opacity: hint }}
          className="mt-auto mb-[max(env(safe-area-inset-bottom),1.25rem)] flex flex-col items-center self-center font-hand text-xl text-slate-300/70 outline-none hover:text-lantern-soft focus-visible:text-lantern-soft"
        >
          scroll
          <span aria-hidden className="scroll-hint mt-1 block h-6 w-px bg-gradient-to-b from-lantern-soft/80 to-transparent" />
        </motion.a>
      </div>
    </section>
  );
}

interface FinaleProps {
  sectionRef: RefObject<HTMLElement | null>;
  progress: MotionValue<number>;
}

export function Finale({ sectionRef, progress }: FinaleProps) {
  const textOpacity = useTransform(progress, [0.62, 0.78], [0, 1]);
  const textY = useTransform(progress, [0.62, 0.78], [16, 0]);

  return (
    <Stage ref={sectionRef} height="260vh" labelledBy="finale-title" className="items-stretch">
      <div className="flex w-full flex-col">
        <div className={`mx-auto w-full max-w-6xl px-6 md:px-[6vw] ${BELOW_HORIZON}`}>
          <motion.div
            style={{ opacity: textOpacity, y: textY }}
            className="story-scrim isolate mx-auto max-w-md text-center md:mx-0 md:max-w-3xl md:text-left"
          >
            <h2
              id="finale-title"
              className="font-hand text-6xl leading-none text-window [text-shadow:0_0_30px_rgb(255_233_168/0.55)] md:text-8xl md:whitespace-nowrap"
            >
              Everyone's home <span aria-hidden className="inline-block align-[0.08em] text-[0.62em]">🏮</span>
            </h2>
            <p className="mt-4 max-w-md text-[15px] leading-relaxed text-slate-200/80 md:text-base">
              Every window lit, nobody had to stay up refreshing the group chat. Start one for tonight.
            </p>
            <div className="mt-7 flex flex-col items-center gap-4 sm:flex-row sm:justify-center md:justify-start">
              <GlowLink to="/start" className="w-full max-w-xs sm:w-auto">
                Start a party
              </GlowLink>
              <GlowLink to="/join" variant="secondary" className="w-full max-w-xs sm:w-auto">
                Join with code
              </GlowLink>
            </div>
          </motion.div>
        </div>

        <footer className="mt-auto flex flex-col items-center gap-1 px-6 pb-[max(env(safe-area-inset-bottom),1.25rem)] text-center text-xs text-slate-300/70 sm:flex-row sm:justify-center sm:gap-3">
          <span>Built for WeMakeDevs × AWS Winter Hacks</span>
          <span aria-hidden className="hidden sm:inline">·</span>
          <a href={REPO_URL} className="underline decoration-fog-strong underline-offset-4 outline-none hover:text-lantern-soft focus-visible:text-lantern-soft">
            Source on GitHub
          </a>
        </footer>
      </div>
    </Stage>
  );
}
