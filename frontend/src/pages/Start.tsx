import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router";
import AreaPicker from "../components/ui/AreaPicker";
import { GlowButton } from "../components/ui/GlowButton";
import NightPage from "../components/ui/NightPage";
import NoteInput from "../components/ui/NoteInput";
import { ApiError, createGroup, type GroupInfo } from "../lib/api";
import type { Area } from "../lib/areas";

export default function Start() {
  const [name, setName] = useState("");
  const [place, setPlace] = useState("");
  const [area, setArea] = useState<Area | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [group, setGroup] = useState<GroupInfo | null>(null);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!name.trim() || !area) return;
    setBusy(true);
    setError(null);
    try {
      setGroup(
        await createGroup({
          name: name.trim(),
          partyLabel: place.trim() ? `${place.trim()}, ${area.label}` : area.label,
          partyLat: area.lat,
          partyLng: area.lng,
        }),
      );
    } catch (err) {
      setError(
        err instanceof ApiError && err.kind === "network"
          ? "Can't reach Lit Home right now. Check your connection and try again."
          : err instanceof Error
            ? err.message
            : "Something went wrong.",
      );
    } finally {
      setBusy(false);
    }
  };

  if (group) return <Created group={group} />;

  return (
    <NightPage
      sky={
        <div className="mt-3">
          <h1 className="font-hand text-5xl leading-none text-lantern-soft md:text-6xl">Start a party</h1>
          <p className="mt-1 text-sm text-slate-300/70">You'll get a 6-letter code. Friends join with it.</p>
        </div>
      }
    >
      <form onSubmit={submit} className="flex flex-col gap-7" noValidate>
        <NoteInput
          label="What's the party called?"
          placeholder="Rahul's winter night"
          value={name}
          maxLength={60}
          required
          onChange={(e) => setName(e.target.value)}
        />
        <NoteInput
          label="The place (optional)"
          placeholder="the terrace"
          value={place}
          maxLength={40}
          onChange={(e) => setPlace(e.target.value)}
        />
        <AreaPicker
          label="Which area is it in?"
          placeholder="Indiranagar"
          precision={3}
          value={area}
          onChange={setArea}
          hint="We check tonight's fog here, and time everyone's ride home from it."
        />
        {error && (
          <p role="alert" className="text-sm text-alert">
            {error}
          </p>
        )}
        <GlowButton type="submit" disabled={busy || !name.trim() || !area}>
          {busy ? "Lighting it up…" : "Create party & get code"}
        </GlowButton>
      </form>
    </NightPage>
  );
}

function Created({ group }: { group: GroupInfo }) {
  const navigate = useNavigate();
  const [copied, setCopied] = useState(false);
  const url = `${window.location.origin}/join?code=${group.joinCode}`;
  const canShare = typeof navigator.share === "function";

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(group.joinCode);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      setCopied(false);
    }
  };

  const share = async () => {
    try {
      await navigator.share({ title: "Lit Home", text: `Join "${group.name}" on Lit Home with code ${group.joinCode}`, url });
    } catch {
      // cancelled
    }
  };

  return (
    <NightPage
      density={0.4}
      sky={
        <div className="mt-3">
          <p className="font-hand text-xl leading-none text-slate-300/75">Your party is lit</p>
          <h1 className="mt-1 line-clamp-2 font-hand text-4xl leading-[0.95] text-lantern-soft md:text-6xl">{group.name}</h1>
        </div>
      }
    >
      <div className="flex flex-col items-center text-center">
        <p className="mb-4 text-sm text-slate-300/70">Everyone at the party joins with this code. You too.</p>
        <p className="font-hand text-xl text-lantern-soft/80">Join code</p>
        <p
          aria-label={`Join code ${group.joinCode.split("").join(" ")}`}
          className="mt-1 font-sans text-6xl font-semibold tracking-[0.18em] text-window [text-shadow:0_0_18px_rgb(255_181_71/0.75),0_0_48px_rgb(255_181_71/0.4)] select-text md:text-7xl"
        >
          {group.joinCode}
        </p>
        <div className="mt-6 flex gap-3">
          <GlowButton variant="secondary" onClick={copy} className="!px-5 !py-2.5 !text-xl">
            {copied ? "Copied!" : "Copy code"}
          </GlowButton>
          {canShare && (
            <GlowButton variant="secondary" onClick={share} className="!px-5 !py-2.5 !text-xl">
              Share
            </GlowButton>
          )}
        </div>
        <span aria-live="polite" className="sr-only">
          {copied ? "Code copied" : ""}
        </span>
        <GlowButton className="mt-10 w-full" onClick={() => navigate(`/join?code=${group.joinCode}`)}>
          Join your party
        </GlowButton>
      </div>
    </NightPage>
  );
}
