"use client";

import { Activity, Globe2, BellRing, ScanSearch, Stethoscope } from "lucide-react";
import { useState } from "react";

const stages = [
  { label: "Sources", icon: Globe2, title: "Websites and servers", text: "Public checks and installed agents provide separate sources of evidence." },
  { label: "Collection", icon: ScanSearch, title: "Scheduled collection", text: "Checks and host telemetry are stored only as measurements from the configured monitoring services." },
  { label: "Detection", icon: Activity, title: "Status and anomaly detection", text: "Availability and resource trends are compared against confirmed observations and learned site history." },
  { label: "RCA", icon: Stethoscope, title: "Evidence-based RCA", text: "Confirmed facts and ranked hypotheses remain clearly separated in the investigation workspace." },
  { label: "Recovery", icon: BellRing, title: "Actions and notifications", text: "Incident recovery state, reports and configured Brevo notifications keep teams aligned." },
];

export function HeroPreview() {
  const [active, setActive] = useState(0);
  const stage = stages[active];
  const Icon = stage.icon;
  return (
    <div className="card ticks ticks-on !p-0" aria-label="Interactive RootLens monitoring architecture">
      <div className="flex items-center justify-between border-b border-slate-300/70 px-4 py-2.5 dark:border-white/10">
        <div className="flex items-center gap-2 text-sm font-semibold"><Activity className="h-4 w-4 text-brand" /> Monitoring architecture</div>
        <span className="badge bg-brand-soft text-brand-dark dark:bg-brand/15 dark:text-indigo-300">Architecture</span>
      </div>
      <div className="p-4">
        <div role="tablist" aria-label="Architecture stages" className="grid grid-cols-5 gap-1">
          {stages.map((item, index) => (
            <button key={item.label} type="button" role="tab" aria-selected={active === index} onClick={() => setActive(index)}
              className={`rounded-lg px-1 py-2 text-[11px] font-semibold transition ${active === index ? "bg-brand text-white" : "bg-slate-100 text-slate-500 hover:text-slate-900 dark:bg-white/5 dark:text-slate-300"}`}>
              {item.label}
            </button>
          ))}
        </div>
        <div key={active} className="mt-4 min-h-[170px] rounded-xl border border-slate-200 bg-slate-50 p-5 animate-pop dark:border-white/10 dark:bg-white/[0.03]">
          <Icon className="h-6 w-6 text-brand dark:text-pulse" />
          <h3 className="mt-3 text-lg font-semibold">{stage.title}</h3>
          <p className="muted mt-1 max-w-md">{stage.text}</p>
        </div>
        <div className="mt-3 flex items-center gap-2 text-xs text-slate-400" aria-hidden>
          {stages.map((_, index) => <span key={index} className={`h-1 flex-1 rounded-full ${index <= active ? "bg-brand" : "bg-slate-200 dark:bg-white/10"}`} />)}
        </div>
      </div>
    </div>
  );
}

