import { useCallback, useEffect, useRef, useState, type KeyboardEvent, type MouseEvent, type PointerEvent } from "react";
import {
  AnimatePresence,
  animate,
  motion,
  useMotionValue,
  useReducedMotion,
  useTransform,
  type AnimationPlaybackControls,
} from "framer-motion";
import LanternGlyph from "./LanternGlyph";

interface HoldToLightProps {
  onComplete: () => void;
  label?: string;
  litLabel?: string;
  /** How long to hold, in ms. */
  holdMs?: number;
  /** Button diameter in px. */
  size?: number;
  /** id of on-screen text the confirm button should be described by (e.g. tonight's fog). */
  confirmDescribedBy?: string;
}

/** A press shorter than this counts as a tap, which opens the confirm fallback. */
const TAP_MS = 250;

function vibrate(pattern: number | number[]) {
  if (typeof navigator !== "undefined" && "vibrate" in navigator) navigator.vibrate(pattern);
}

const AURA_MASK = "radial-gradient(circle, black 0%, rgb(0 0 0 / 0.35) 40%, transparent 70%)";

export default function HoldToLight({
  onComplete,
  label = "Hold to light",
  litLabel = "Lantern lit",
  holdMs = 1500,
  size = 148,
  confirmDescribedBy,
}: HoldToLightProps) {
  const reduce = useReducedMotion() ?? false;
  const progress = useMotionValue(0);
  const glassLit = useTransform(progress, [0, 1], [0.15, 1]);
  const auraOpacity = useTransform(progress, [0, 1], [0.06, 0.95]);
  const auraScale = useTransform(progress, [0, 1], [0.7, 1.15]);
  const ringOpacity = useTransform(progress, [0, 0.02], [0, 1]);

  const [lit, setLit] = useState(false);
  const [holding, setHolding] = useState(false);
  const [confirming, setConfirming] = useState(false);

  const holdingRef = useRef(false);
  const litRef = useRef(false);
  const pressedAt = useRef(0);
  const anim = useRef<AnimationPlaybackControls | null>(null);
  const onCompleteRef = useRef(onComplete);
  const buttonRef = useRef<HTMLButtonElement>(null);
  const confirmRef = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    onCompleteRef.current = onComplete;
  }, [onComplete]);

  useEffect(() => () => anim.current?.stop(), []);

  useEffect(() => {
    if (confirming) confirmRef.current?.focus();
  }, [confirming]);

  const ignite = useCallback(() => {
    if (litRef.current) return;
    litRef.current = true;
    holdingRef.current = false;
    anim.current?.stop();
    progress.set(1);
    setLit(true);
    setHolding(false);
    setConfirming(false);
    vibrate([25, 50, 70]);
    onCompleteRef.current();
  }, [progress]);

  const startHold = (e: PointerEvent<HTMLButtonElement>) => {
    if (litRef.current || (e.pointerType === "mouse" && e.button !== 0)) return;
    e.currentTarget.setPointerCapture(e.pointerId);
    pressedAt.current = performance.now();
    holdingRef.current = true;
    setHolding(true);
    setConfirming(false);
    vibrate(10);
    anim.current?.stop();
    const remaining = holdMs * (1 - progress.get());
    anim.current = animate(progress, 1, { duration: remaining / 1000, ease: "linear", onComplete: ignite });
  };

  const releaseHold = () => {
    if (!holdingRef.current || litRef.current) return;
    holdingRef.current = false;
    setHolding(false);
    anim.current?.stop();
    anim.current = animate(progress, 0, { duration: 0.35, ease: "easeOut" });
  };

  // Keyboard activation (detail 0) and quick taps (including screen reader double-tap) open the confirm step.
  const handleClick = (e: MouseEvent<HTMLButtonElement>) => {
    if (litRef.current) return;
    if (e.detail === 0 || performance.now() - pressedAt.current < TAP_MS) setConfirming(true);
  };

  const cancelConfirm = () => {
    setConfirming(false);
    buttonRef.current?.focus();
  };

  const onConfirmKey = (e: KeyboardEvent) => {
    if (e.key === "Escape") cancelConfirm();
  };

  const caption = lit ? litLabel : holding ? "keep holding…" : label;

  return (
    <div className="flex flex-col items-center" style={{ width: size }}>
      <button
        ref={buttonRef}
        type="button"
        aria-label={lit ? litLabel : `${label}. Press and hold, or press once to confirm.`}
        aria-disabled={lit}
        className="relative grid touch-none select-none place-items-center rounded-full outline-none [-webkit-touch-callout:none] focus-visible:ring-2 focus-visible:ring-lantern-soft focus-visible:ring-offset-4 focus-visible:ring-offset-night-950"
        style={{ width: size, height: size }}
        onPointerDown={startHold}
        onPointerUp={releaseHold}
        onPointerCancel={releaseHold}
        onClick={handleClick}
        onContextMenu={(e) => e.preventDefault()}
      >
        <motion.span
          aria-hidden
          className="pointer-events-none absolute -inset-[35%]"
          style={{
            opacity: auraOpacity,
            scale: auraScale,
            backgroundColor: "var(--color-lantern)",
            maskImage: AURA_MASK,
            WebkitMaskImage: AURA_MASK,
            mixBlendMode: "screen",
          }}
        />
        <svg aria-hidden viewBox="0 0 100 100" className="absolute inset-0 -rotate-90">
          <circle cx="50" cy="50" r="46" fill="rgb(11 16 32 / 0.55)" stroke="var(--color-fog-strong)" strokeWidth="2" />
          <motion.circle
            cx="50"
            cy="50"
            r="46"
            fill="none"
            stroke="var(--color-lantern)"
            strokeWidth="3.5"
            strokeLinecap="round"
            style={{ pathLength: progress, opacity: ringOpacity }}
          />
        </svg>
        <span className="relative">
          <LanternGlyph
            size={size * 0.36}
            lit={glassLit}
            bloom={lit ? 1 : 0.3}
            flame={
              lit && !reduce
                ? { animate: { scaleY: [1, 1.08, 0.96, 1] }, transition: { duration: 1.3, repeat: Infinity } }
                : undefined
            }
          />
        </span>
        <AnimatePresence>
          {lit && !reduce && (
            <motion.span
              aria-hidden
              className="pointer-events-none absolute inset-0 rounded-full border-2 border-lantern-soft"
              initial={{ scale: 0.7, opacity: 0.9 }}
              animate={{ scale: 1.9, opacity: 0 }}
              transition={{ duration: 0.9, ease: "easeOut" }}
            />
          )}
        </AnimatePresence>
      </button>

      <span aria-hidden className="mt-2 whitespace-nowrap font-hand text-2xl leading-none text-lantern-soft">
        {caption}
      </span>

      <AnimatePresence>
        {confirming && !lit && (
          <motion.div
            role="group"
            aria-label="Confirm lighting your lantern"
            className="mt-2 flex w-full flex-col gap-1.5"
            initial={{ opacity: 0, y: -4 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0 }}
            onKeyDown={onConfirmKey}
          >
            <button
              ref={confirmRef}
              type="button"
              aria-describedby={confirmDescribedBy}
              onClick={ignite}
              className="min-h-11 rounded-full bg-lantern px-3 py-2 text-sm font-semibold text-night-950 outline-none focus-visible:ring-2 focus-visible:ring-window"
            >
              Light it
            </button>
            <button
              type="button"
              onClick={cancelConfirm}
              className="min-h-11 rounded-full px-3 py-1.5 text-sm text-slate-300/80 outline-none focus-visible:ring-2 focus-visible:ring-fog-strong"
            >
              Not yet
            </button>
          </motion.div>
        )}
      </AnimatePresence>

      <span aria-live="polite" className="sr-only">
        {lit ? litLabel : ""}
      </span>
    </div>
  );
}
