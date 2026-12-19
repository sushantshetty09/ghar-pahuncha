import { useEffect, useId, useRef, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import LanternGlyph, { type LanternTone } from "../scene/LanternGlyph";

const LINES: [LanternTone, string][] = [
  ["warm", "Hold your lantern when you leave. Your ETA stretches with tonight's fog."],
  ["ember", "Running late? Only you get a gentle check-in first."],
  ["cold", "No reply in 8 minutes, and your friends are asked to check on you. They never see where you are."],
];

/** The board's "?": three lines on how a night works, in the scene's voice. */
export default function HelpButton() {
  const [open, setOpen] = useState(false);
  const id = useId();
  const box = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setOpen(false);
        button.current?.focus();
      }
    };
    const onDown = (e: PointerEvent) => {
      if (!box.current?.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("keydown", onKey);
    document.addEventListener("pointerdown", onDown);
    return () => {
      document.removeEventListener("keydown", onKey);
      document.removeEventListener("pointerdown", onDown);
    };
  }, [open]);

  return (
    <div ref={box} className="relative">
      <button
        ref={button}
        type="button"
        aria-expanded={open}
        aria-controls={id}
        aria-label="How Lit Home works"
        onClick={() => setOpen((o) => !o)}
        className="grid size-11 place-items-center rounded-full border border-fog-strong bg-night-950/50 font-hand text-2xl leading-none text-lantern-soft outline-none transition hover:border-lantern-soft/70 focus-visible:ring-2 focus-visible:ring-lantern-soft"
      >
        ?
      </button>
      <AnimatePresence>
        {open && (
          <motion.div
            id={id}
            role="dialog"
            aria-label="How Lit Home works"
            initial={{ opacity: 0, y: -6 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -6 }}
            transition={{ duration: 0.25 }}
            className="absolute top-full right-0 z-40 mt-2 w-[min(19rem,calc(100vw-2rem))] rounded-2xl border border-fog-strong bg-night-950/92 p-4 shadow-[0_0_40px_rgb(11_16_32/0.9)]"
          >
            <p className="font-hand text-2xl leading-none text-lantern-soft">How a night works</p>
            <ol className="mt-3 flex flex-col gap-2.5">
              {LINES.map(([tone, text]) => (
                <li key={tone} className="flex items-start gap-2.5 text-sm leading-snug text-slate-100/90">
                  <span aria-hidden className="mt-0.5 shrink-0">
                    <LanternGlyph size={16} tone={tone} bloom={0.6} />
                  </span>
                  {text}
                </li>
              ))}
            </ol>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
