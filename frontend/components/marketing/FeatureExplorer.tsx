"use client";

import { ArrowRight } from "lucide-react";
import Link from "next/link";
import { KeyboardEvent, useState } from "react";
import { features } from "@/lib/content";

export function FeatureExplorer() {
  const [i, setI] = useState(0);
  const f = features[i];
  function onKey(e: KeyboardEvent) {
    if (e.key === "ArrowDown" || e.key === "ArrowRight") { e.preventDefault(); setI((i + 1) % features.length); }
    if (e.key === "ArrowUp" || e.key === "ArrowLeft") { e.preventDefault(); setI((i - 1 + features.length) % features.length); }
  }
  return (
    <div className="grid gap-6 md:grid-cols-[280px_1fr]">
      <div role="tablist" aria-orientation="vertical" aria-label="Features" onKeyDown={onKey} className="grid grid-cols-2 gap-1 md:block md:space-y-px md:border-l md:border-slate-300/70 md:dark:border-white/10">
        {features.map((x, n) => (
          <button key={x.title} role="tab" type="button" aria-selected={n === i} tabIndex={n === i ? 0 : -1} onClick={() => setI(n)}
            className={`flex w-full items-center gap-2.5 rounded-md px-3 py-2 text-left text-sm font-medium transition md:-ml-px md:rounded-none md:border-l-2 ${n === i ? "bg-brand/10 text-brand md:border-brand dark:text-indigo-200" : "border-transparent text-slate-600 hover:text-slate-900 dark:text-slate-200 dark:hover:text-white"}`}>
            <x.icon className="h-4 w-4 flex-none" aria-hidden /> <span className="truncate">{x.title}</span>
          </button>
        ))}
      </div>
      <div key={i} role="tabpanel" className="card ticks ticks-on min-h-[260px] animate-pop">
        <h3 className="text-xl font-semibold">{f.title}</h3>
        <p className="mt-3 max-w-prose text-[0.97rem] leading-relaxed text-slate-600 dark:text-slate-300">{f.detail}</p>
        <dl className="mt-5 border-t border-dashed border-slate-300 pt-4 text-sm dark:border-white/15">
          <dt className="font-semibold">Requires</dt>
          <dd className="muted mt-0.5">{f.needs}</dd>
        </dl>
        <Link href={f.where} className="mt-5 inline-flex items-center gap-1.5 text-sm font-semibold text-brand no-underline hover:underline dark:text-indigo-300">Open in the dashboard <ArrowRight className="h-3.5 w-3.5" /></Link>
      </div>
    </div>
  );
}
