"use client";

import { useState } from "react";

const audiences = {
  student: {
    title: "Student projects",
    benefits: ["Demonstrate a complete monitoring workflow", "Keep AI and inferred causes clearly labeled", "Export stored incident evidence for a report"],
  },
  developer: {
    title: "Developers",
    benefits: ["Confirm failures before opening incidents", "Inspect response, SSL and PageSpeed evidence", "Use per-site anomaly history instead of one global baseline"],
  },
  team: {
    title: "Small teams",
    benefits: ["Share a clear incident investigation path", "Track host telemetry separately from website checks", "Resolve incidents and keep Brevo notifications configured"],
  },
};

export function AudienceSelector() {
  const [audience, setAudience] = useState<keyof typeof audiences>("developer");
  const selected = audiences[audience];
  return (
    <div className="mt-8">
      <div role="group" aria-label="Who is RootLens for" className="flex flex-wrap gap-2">
        {(Object.keys(audiences) as (keyof typeof audiences)[]).map((key) => (
          <button key={key} type="button" aria-pressed={audience === key} onClick={() => setAudience(key)}
            className={`rounded-full px-4 py-2 text-sm font-semibold transition ${audience === key ? "bg-brand text-white" : "border border-slate-300 text-slate-600 hover:border-brand dark:border-white/20 dark:text-slate-300"}`}>
            {audiences[key].title}
          </button>
        ))}
      </div>
      <div key={audience} className="card mt-4 animate-pop">
        <h3 className="text-lg font-semibold">{selected.title}</h3>
        <ul className="mt-3 grid gap-2 text-sm sm:grid-cols-3">
          {selected.benefits.map((benefit) => <li key={benefit} className="border-l-2 border-pulse pl-3">{benefit}</li>)}
        </ul>
      </div>
    </div>
  );
}
