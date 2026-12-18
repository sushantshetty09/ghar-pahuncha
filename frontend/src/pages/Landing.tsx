import { GlowLink } from "../components/ui/GlowButton";
import NightPage from "../components/ui/NightPage";
import { loadSession } from "../lib/session";

export default function Landing() {
  const session = loadSession();
  return (
    <NightPage
      backLink={false}
      density={0.55}
      sky={
        <div className="mt-[3vh] md:mt-[6vh]">
          <h1 className="font-hand text-7xl leading-[0.9] text-lantern-soft [text-shadow:0_0_28px_rgb(255_181_71/0.45)] md:text-8xl">
            Lit Home
          </h1>
          <p className="mt-2 font-hand text-2xl text-slate-200/85 md:text-3xl">No friend lost in the fog.</p>
        </div>
      }
    >
      <p className="text-sm leading-relaxed text-slate-300/75">
        Leaving a winter night party? Tap when you leave. If someone hasn't reached home in time, Lit Home checks
        on them gently, before it worries anyone else.
      </p>
      <div className="mt-8 flex flex-col gap-4">
        <GlowLink to="/start">Start a party</GlowLink>
        <GlowLink to="/join" variant="secondary">
          Join with code
        </GlowLink>
        {session && (
          <GlowLink to={`/g/${session.groupId}`} variant="quiet" className="self-center">
            Back to your night →
          </GlowLink>
        )}
      </div>
    </NightPage>
  );
}
