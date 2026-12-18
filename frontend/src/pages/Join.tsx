import { useState, type FormEvent } from "react";
import { useNavigate, useSearchParams } from "react-router";
import AreaPicker from "../components/ui/AreaPicker";
import { GlowButton } from "../components/ui/GlowButton";
import NightPage from "../components/ui/NightPage";
import NoteInput from "../components/ui/NoteInput";
import { ApiError, joinGroup } from "../lib/api";
import type { Area } from "../lib/areas";
import { saveSession } from "../lib/session";

// Same alphabet the server uses: no 0/O or 1/I.
const CODE_CHARS = /[^ABCDEFGHJKLMNPQRSTUVWXYZ23456789]/g;
const cleanCode = (s: string) => s.toUpperCase().replace(CODE_CHARS, "").slice(0, 6);

export default function Join() {
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const [code, setCode] = useState(cleanCode(params.get("code") ?? ""));
  const [name, setName] = useState("");
  const [area, setArea] = useState<Area | null>(null);
  const [email, setEmail] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<{ field: "code" | "form"; message: string } | null>(null);
  const ready = code.length === 6 && name.trim() && area;

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!ready) return;
    setBusy(true);
    setError(null);
    try {
      const res = await joinGroup({
        joinCode: code,
        displayName: name.trim(),
        homeLabel: area.label,
        homeLat: area.lat,
        homeLng: area.lng,
        ...(email.trim() ? { contactEmail: email.trim() } : {}),
      });
      saveSession({ groupId: res.groupId, memberId: res.member.memberId, memberToken: res.memberToken });
      navigate(`/g/${res.groupId}`);
    } catch (err) {
      if (err instanceof ApiError && err.code === "unknown_code") {
        setError({ field: "code", message: "No party with that code. Check the letters?" });
      } else if (err instanceof ApiError && err.code === "party_full") {
        setError({ field: "form", message: "This party already has six lanterns on the street." });
      } else if (err instanceof ApiError && err.code === "invalid_request" && email.trim()) {
        setError({ field: "form", message: "That email doesn't look right. Fix it, or leave it empty." });
      } else if (err instanceof ApiError && err.kind === "network") {
        setError({ field: "form", message: "The fog is too thick to reach the server. Try again in a moment." });
      } else {
        setError({ field: "form", message: err instanceof Error ? err.message : "Something went wrong." });
      }
    } finally {
      setBusy(false);
    }
  };

  return (
    <NightPage
      sky={
        <div className="mt-3">
          <h1 className="font-hand text-5xl leading-none text-lantern-soft md:text-6xl">Join the party</h1>
          <p className="mt-1 text-sm text-slate-300/70">Your lantern joins the street.</p>
        </div>
      }
    >
      <form onSubmit={submit} className="flex flex-col gap-7" noValidate>
        <NoteInput
          label="Join code"
          placeholder="ABC234"
          value={code}
          inputMode="text"
          autoCapitalize="characters"
          autoComplete="off"
          spellCheck={false}
          inputClassName="font-sans !text-3xl font-semibold tracking-[0.3em] uppercase"
          error={error?.field === "code" ? error.message : null}
          onChange={(e) => setCode(cleanCode(e.target.value))}
        />
        <NoteInput
          label="Your name"
          placeholder="Asha"
          value={name}
          maxLength={40}
          autoComplete="given-name"
          onChange={(e) => setName(e.target.value)}
        />
        <AreaPicker
          label="Your home area"
          placeholder="Jayanagar"
          precision={2}
          value={area}
          onChange={setArea}
          hint="Only your area, never your live location. It's how we guess your way home."
        />
        <NoteInput
          label="Email (optional)"
          placeholder="you@example.com"
          type="email"
          inputMode="email"
          autoComplete="email"
          maxLength={254}
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          hint="Only if you're running late, or a friend is. You'll confirm it once."
        />
        {error?.field === "form" && (
          <p role="alert" className="text-sm text-alert">
            {error.message}
          </p>
        )}
        <GlowButton type="submit" disabled={busy || !ready}>
          {busy ? "Lighting your lantern…" : "Join"}
        </GlowButton>
      </form>
    </NightPage>
  );
}
