import type { Metadata } from "next";
import { LinkButton } from "@/components/ui";
import { features } from "@/lib/content";

export const metadata: Metadata = { title: "Features" };

export default function FeaturesPage() {
  return (
    <div className="container-x py-16">
      <h1 className="max-w-2xl text-4xl font-bold">Features</h1>
      <p className="muted mt-3 max-w-2xl text-base">What each part of the platform does, and what it needs to run.</p>
      <div className="mt-10 border-t-2 border-slate-900 dark:border-white/80">
        {features.map((f) => (
          <article key={f.title} className="rule grid gap-2 py-6 first:border-t-0 md:grid-cols-[260px_1fr] md:gap-10">
            <h2 className="flex items-start gap-2.5 text-lg font-semibold"><f.icon className="mt-1 h-4 w-4 flex-none text-brand" aria-hidden />{f.title}</h2>
            <div>
              <p className="max-w-prose leading-relaxed text-slate-600 dark:text-slate-300">{f.detail}</p>
              <p className="mt-2 text-sm"><span className="font-semibold">Requires:</span> <span className="muted">{f.needs}</span></p>
            </div>
          </article>
        ))}
      </div>
      <section className="mt-10 grid gap-6 md:grid-cols-3" aria-label="Also included">
        <div><h2 className="text-base font-semibold">AI explanations</h2><p className="muted mt-1">Gemini is used only when a key is configured and quota is available. Otherwise a rule-based explanation is generated and labeled.</p></div>
        <div><h2 className="text-base font-semibold">Email notifications</h2><p className="muted mt-1">Brevo email delivery is used for configured incident notifications and delivery status is handled independently of detection.</p></div>
        <div><h2 className="text-base font-semibold">Incident recovery</h2><p className="muted mt-1">Acknowledge, resolve or reopen real incidents, with status changes preserved in their timelines and reports.</p></div>
      </section>
      <div className="mt-10"><LinkButton href="/register" arrow>Start monitoring</LinkButton></div>
    </div>
  );
}
