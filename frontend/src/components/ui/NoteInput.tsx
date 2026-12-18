import { forwardRef, useId, type InputHTMLAttributes, type ReactNode } from "react";

interface NoteInputProps extends Omit<InputHTMLAttributes<HTMLInputElement>, "className"> {
  label: string;
  hint?: ReactNode;
  error?: string | null;
  /** Extra classes for the input text (e.g. tracking for codes). */
  inputClassName?: string;
}

/** A handwritten line on the night: Caveat text over a softly glowing underline. */
const NoteInput = forwardRef<HTMLInputElement, NoteInputProps>(function NoteInput(
  { label, hint, error, inputClassName = "", id, ...rest },
  ref,
) {
  const autoId = useId();
  const inputId = id ?? autoId;
  const hintId = `${inputId}-hint`;
  return (
    <div className="group">
      <label htmlFor={inputId} className="font-hand text-xl leading-none text-lantern-soft/85">
        {label}
      </label>
      <input
        ref={ref}
        id={inputId}
        aria-describedby={hint || error ? hintId : undefined}
        aria-invalid={error ? true : undefined}
        className={`mt-1 w-full bg-transparent font-hand text-3xl leading-tight text-window caret-lantern outline-none select-text placeholder:text-slate-400/35 ${inputClassName}`}
        {...rest}
      />
      <span
        aria-hidden
        className={`block h-[2px] rounded-full transition-all duration-500 ${
          error
            ? "bg-alert/80 shadow-[0_0_10px_1px_rgb(255_107_107/0.5)]"
            : "bg-fog-strong group-focus-within:bg-lantern group-focus-within:shadow-[0_0_14px_2px_rgb(255_181_71/0.55)]"
        }`}
      />
      {(error || hint) && (
        <p id={hintId} className={`mt-1.5 text-xs leading-snug ${error ? "text-alert" : "text-slate-300/65"}`}>
          {error ?? hint}
        </p>
      )}
    </div>
  );
});

export default NoteInput;
