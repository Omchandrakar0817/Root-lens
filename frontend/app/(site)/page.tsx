
import Link from "next/link";
import { FeatureExplorer } from "@/components/marketing/FeatureExplorer";
import { HeroPreview } from "@/components/marketing/HeroPreview";
import { Stepper } from "@/components/marketing/Stepper";
import { LinkButton } from "@/components/ui";
import { benefits } from "@/lib/content";
import { PointerStage, Reveal } from "@/components/Spot";
import { Tape } from "@/components/marketing/Tape";
import { Bento } from "@/components/marketing/Bento";
import { AudienceSelector } from "@/components/marketing/AudienceSelector";

export default function HomePage() {
  return (
    <>
      <PointerStage>
        <div className="container-x relative grid items-center gap-12 py-16 lg:grid-cols-[1fr_1.05fr] lg:py-24">
          <div className="animate-rise">
            <h1 className="text-4xl font-bold leading-[1.05] sm:text-5xl lg:text-[3.5rem]">Know why your website broke, not just that it did.</h1>
            <p className="mt-5 max-w-xl text-lg text-slate-600 dark:text-slate-300">
              RootLens checks your websites and servers, confirms real incidents, and separates evidence from likely root causes. It is for developers and small teams that need a clear path from an alert to recovery.
            </p>
            <div className="mt-8 flex flex-wrap gap-3">
              <LinkButton href="/register" arrow>Start monitoring</LinkButton>
              <LinkButton href="/features" variant="secondary">Explore features</LinkButton>
            </div>
            <p className="muted mt-6 max-w-md">Monitor public websites and add host CPU, memory and disk telemetry by installing the downloadable agent on a server you control.</p>
          </div>
          <div className="animate-rise [animation-delay:150ms]"><HeroPreview /></div>
        </div>
      </PointerStage>
      <Tape />

      <section className="container-x py-12" aria-labelledby="audience-h">
        <h2 id="audience-h" className="max-w-2xl text-2xl font-bold">Choose the view that fits you</h2>
        <AudienceSelector />
      </section>

      <section className="rule" aria-labelledby="features-h">
        <div className="container-x py-16">
          <h2 id="features-h" className="max-w-2xl text-3xl font-bold">What it does, and what each part needs to run</h2>
          <p className="muted mt-2 max-w-2xl text-base">Pick a feature. Anything that depends on server configuration says so.</p>
          <div className="mt-8"><FeatureExplorer /></div>
          <div className="mt-8"><Link href="/features" className="text-sm font-semibold text-brand dark:text-indigo-300">Read the full feature list</Link></div>
        </div>
      </section>

      <section className="container-x py-16" aria-labelledby="coverage-h">
        <Reveal>
          <h2 id="coverage-h" className="max-w-2xl text-3xl font-bold">A complete picture from every available signal</h2>
          <p className="muted mt-2 max-w-2xl">Website checks, host telemetry and incident evidence stay separate, so every result is easy to interpret.</p>
        </Reveal>
        <div className="mt-8"><Bento /></div>
      </section>

      <section className="rule" aria-labelledby="how-h">
        <div className="container-x py-16">
          <h2 id="how-h" className="max-w-2xl text-3xl font-bold">From a URL to an explained incident</h2>
          <p className="muted mt-2 max-w-2xl text-base">Step through the workflow to see what is stored at each stage.</p>
          <div className="mt-8"><Stepper /></div>
          <div className="mt-8"><Link href="/how-it-works" className="text-sm font-semibold text-brand dark:text-indigo-300">Read the full walkthrough</Link></div>
        </div>
      </section>

      <section className="rule" aria-labelledby="benefits-h">
        <div className="container-x py-16">
          <h2 id="benefits-h" className="max-w-2xl text-3xl font-bold">Built for answers you can trust</h2>
          <dl className="mt-8 grid gap-x-10 gap-y-6 sm:grid-cols-2">
            {benefits.map((b) => (
              <div key={b.title} className="border-t-2 border-slate-900 pt-3 dark:border-white/80">
                <dt className="font-display text-lg font-semibold text-slate-900 dark:text-white">{b.title}</dt>
                <dd className="muted mt-1 text-[0.95rem]">{b.body}</dd>
              </div>
            ))}
          </dl>
        </div>
      </section>

      <section className="container-x py-16" aria-labelledby="faq-h">
        <h2 id="faq-h" className="max-w-2xl text-3xl font-bold">Common questions</h2>
        <div className="mt-6 divide-y divide-slate-200 border-y border-slate-200 dark:divide-white/10 dark:border-white/10">
          <details className="group py-4"><summary className="cursor-pointer text-base font-semibold">What happens after one failed check?</summary><p className="muted mt-2 max-w-3xl">The failure is recorded, but one transient timeout does not immediately open an incident. A second confirmation check is used before the website is marked with a confirmed problem.</p></details>
          <details className="group py-4"><summary className="cursor-pointer text-base font-semibold">Does URL monitoring report CPU or memory?</summary><p className="muted mt-2 max-w-3xl">No. URL checks collect website availability and response evidence. CPU, memory and disk metrics appear only when you install and connect the downloadable host agent.</p></details>
          <details className="group py-4"><summary className="cursor-pointer text-base font-semibold">How much history is needed for ML and forecasts?</summary><p className="muted mt-2 max-w-3xl">Isolation Forest is marked trained after at least 30 real observations. Linear forecasts require at least 20 real response-time observations for the selected metric.</p></details>
          <details className="group py-4"><summary className="cursor-pointer text-base font-semibold">Are Gemini and email delivery required?</summary><p className="muted mt-2 max-w-3xl">No. Incident analysis can fall back to rule-based explanations when Gemini is unavailable. Email notifications use configured Brevo or SMTP settings and remain separate from incident detection.</p></details>
        </div>
      </section>

      <section className="container-x pb-4 pt-4">
        <div className="relative overflow-hidden rounded-xl bg-ink p-10 text-white sm:p-14">
          <div aria-hidden className="dotgrid pointer-events-none absolute inset-0 opacity-40" />
          <div className="relative max-w-xl">
            <h2 className="text-3xl font-bold !text-white">Add your first website and run a scan</h2>
            <p className="mt-3 text-slate-300">Create an account, add a public URL, and run a scan to see real measurements.</p>
            <div className="mt-7 flex flex-wrap gap-3">
              <LinkButton href="/register" arrow className="!border-white !bg-white !text-brand-dark hover:!bg-indigo-50 [--btn-shadow:#A5B4FC]">Create account</LinkButton>
              <LinkButton href="/login" variant="secondary" className="!border-white/40 !text-white hover:!border-white hover:!text-white">Log in</LinkButton>
            </div>
          </div>
        </div>
      </section>
    </>
  );
}
