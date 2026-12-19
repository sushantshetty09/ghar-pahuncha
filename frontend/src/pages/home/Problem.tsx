import { useRef } from "react";
import { motion, useTransform, type MotionValue } from "framer-motion";
import { EYEBROW, Stage, useStageProgress } from "./shared";

interface Message {
  from: string;
  text: string;
  time: string;
  mine?: boolean;
  /** Scroll progress at which it appears. */
  at: number;
}

const THREAD: Message[] = [
  { from: "Kabir", text: "reached ghar 👍", time: "11:48 PM", at: 0.02 },
  { from: "Ananya", text: "home! good night all", time: "11:53 PM", at: 0.1 },
  { from: "You", text: "Meher reached?", time: "12:06 AM", mine: true, at: 0.2 },
  { from: "You", text: "reached??", time: "12:24 AM", mine: true, at: 0.32 },
];

/** Minutes after midnight the clock starts from, and how far it runs. */
const CLOCK_FROM = 24;
const CLOCK_RUN = 43;

const clock = (minutes: number) => {
  const m = Math.round(minutes);
  const h = Math.floor(m / 60);
  return `${h === 0 ? 12 : h}:${String(m % 60).padStart(2, "0")} AM`;
};

export default function Problem() {
  const ref = useRef<HTMLElement>(null);
  const p = useStageProgress(ref);
  const silence = useTransform(p, [0.4, 0.46], [0, 1]);
  const now = useTransform(p, (v) => clock(CLOCK_FROM + CLOCK_RUN * Math.min(1, Math.max(0, (v - 0.42) / 0.3))));
  const lineOpacity = useTransform(p, [0.6, 0.7], [0, 1]);
  const lineY = useTransform(p, [0.6, 0.7], [18, 0]);
  const answerOpacity = useTransform(p, [0.78, 0.88], [0, 1]);
  const answerScale = useTransform(p, [0.78, 0.88], [0.96, 1]);

  return (
    <>
      <Stage ref={ref} height="300vh" labelledBy="problem-title">
        <div className="mx-auto grid w-full max-w-6xl items-center gap-8 px-6 md:grid-cols-[minmax(0,25rem)_minmax(0,1fr)] md:gap-20 md:px-[6vw]">
          <div className="story-scrim isolate">
            <p className={EYEBROW}>The problem</p>
            <ol aria-label="A group chat after the party" className="mt-4 flex flex-col gap-2.5">
              <li className="mb-1 flex items-center gap-2 text-xs text-slate-300/65">
                <span aria-hidden className="size-1.5 rounded-full bg-lantern/70" />
                Terrace party 🎶 · 5 people
              </li>
              {THREAD.map((m, i) => (
                <Bubble key={i} message={m} progress={p} />
              ))}
              <motion.li style={{ opacity: silence }} className="mt-2 flex items-baseline justify-between gap-4 text-sm">
                <span className="text-slate-300/75">
                  No reply from Meher <span className="text-slate-300/50">· last seen 11:31 PM</span>
                </span>
                <span className="font-hand text-xl whitespace-nowrap text-ember">
                  <span className="sr-only">It's now past 1 AM.</span>
                  <motion.span aria-hidden className="tabular-nums">
                    {now}
                  </motion.span>
                </span>
              </motion.li>
            </ol>
          </div>

          <div className="story-scrim isolate">
            <motion.h2
              id="problem-title"
              style={{ opacity: lineOpacity, y: lineY }}
              className="text-2xl leading-snug font-medium text-slate-100 md:text-[2.1rem] md:leading-tight"
            >
              “Reached ghar” only works if someone remembers to text, and someone stays awake to notice they didn't.
            </motion.h2>
            <motion.p
              style={{ opacity: answerOpacity, scale: answerScale, originX: 0 }}
              className="mt-6 font-hand text-4xl text-lantern-soft md:whitespace-nowrap [text-shadow:0_0_24px_rgb(255_181_71/0.45)] md:text-6xl"
            >
              Lit Home notices for you.
            </motion.p>
          </div>
        </div>
      </Stage>
    </>
  );
}

function Bubble({ message: m, progress }: { message: Message; progress: MotionValue<number> }) {
  const opacity = useTransform(progress, [m.at, m.at + 0.06], [0, 1]);
  const y = useTransform(progress, [m.at, m.at + 0.06], [14, 0]);
  return (
    <motion.li style={{ opacity, y }} className={`flex flex-col ${m.mine ? "items-end" : "items-start"}`}>
      <div
        className={`max-w-[80%] rounded-2xl px-3.5 py-2 text-[15px] leading-snug ${
          m.mine
            ? "rounded-br-md border border-lantern/30 bg-lantern/12 text-lantern-soft"
            : "rounded-bl-md border border-fog bg-night-800/75 text-slate-100"
        }`}
      >
        {!m.mine && <span className="block text-xs font-semibold text-slate-300/75">{m.from}</span>}
        {m.mine && <span className="sr-only">You: </span>}
        {m.text}
      </div>
      <span className="mt-0.5 px-1 text-[11px] text-slate-300/55">{m.time}</span>
    </motion.li>
  );
}
