import type { ButtonHTMLAttributes, ReactNode } from "react";
import { Link, type LinkProps } from "react-router";

type Variant = "primary" | "secondary" | "quiet";

const BASE =
  "inline-flex min-h-11 items-center justify-center gap-2 rounded-full font-hand leading-none outline-none transition duration-300 select-none focus-visible:ring-2 focus-visible:ring-window focus-visible:ring-offset-2 focus-visible:ring-offset-night-950 disabled:cursor-not-allowed disabled:opacity-45";
const VARIANTS: Record<Variant, string> = {
  // a lit lantern: warm fill and glow
  primary:
    "bg-lantern px-7 py-3.5 text-2xl text-night-950 shadow-[0_0_24px_4px_rgb(255_181_71/0.35)] hover:shadow-[0_0_32px_8px_rgb(255_181_71/0.45)] active:scale-[0.98]",
  // an unlit lantern: glowing outline
  secondary:
    "border border-lantern-soft/60 bg-night-950/40 px-7 py-3.5 text-2xl text-lantern-soft shadow-[0_0_16px_1px_rgb(255_216_138/0.15)] hover:border-lantern-soft hover:shadow-[0_0_22px_3px_rgb(255_216_138/0.25)] active:scale-[0.98]",
  quiet: "px-2 py-1 text-xl text-slate-300/75 underline decoration-fog-strong underline-offset-4 hover:text-lantern-soft",
};

interface GlowButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: Variant;
  children: ReactNode;
}

export function GlowButton({ variant = "primary", className = "", type = "button", ...rest }: GlowButtonProps) {
  return <button type={type} className={`${BASE} ${VARIANTS[variant]} ${className}`} {...rest} />;
}

interface GlowLinkProps extends LinkProps {
  variant?: Variant;
}

export function GlowLink({ variant = "primary", className = "", ...rest }: GlowLinkProps) {
  return <Link className={`${BASE} ${VARIANTS[variant]} ${className}`} {...rest} />;
}
