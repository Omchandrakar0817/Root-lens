"use client";

import { useState } from "react";

type P = { checked_at: string; is_up: boolean; http_status: number | null; response_time_ms: number | null };

/** One tick per stored check, oldest on the left. Empty slots mean no data, never a pass. */
export function UptimeStrip({ points, slots = 60 }: { points: P[]; slots?: number }) {
  const chronological = [...points]
    .filter((point) => !Number.isNaN(new Date(point.checked_at).getTime()))
    .sort((a, b) => new Date(a.checked_at).getTime() - new Date(b.checked_at).getTime());
  const recent = chronological.slice(-slots);
  const empty = Math.max(0, slots - recent.length);
  const [hover, setHover] = useState<P | null>(null);
  const shown = hover ?? recent[recent.length - 1];
  return (
    <div>
      <div role="group" aria-label={`Last ${recent.length} stored checks`} className="flex h-9 items-stretch gap-[3px]" onMouseLeave={() => setHover(null)}>
        {Array.from({ length: empty }).map((_, k) => <span key={`e${k}`} aria-hidden className="flex-1 rounded-[3px] bg-slate-200 dark:bg-white/10" />)}
        {recent.map((p, k) => (
          <button key={p.checked_at + k} type="button" aria-label={`${new Date(p.checked_at).toLocaleString()}: ${p.is_up ? "up" : "not up"}`}
            onMouseEnter={() => setHover(p)} onFocus={() => setHover(p)} onBlur={() => setHover(null)}
            className={`flex-1 rounded-[3px] transition hover:-translate-y-0.5 hover:brightness-110 ${p.is_up ? "bg-emerald-500" : "bg-red-500"}`} />
        ))}
      </div>
      <div className="mt-2 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-500">
        <span>Oldest</span>
        <span role="status" className="font-medium text-slate-700 dark:text-slate-300">
          {shown ? `${new Date(shown.checked_at).toLocaleString()} · ${shown.is_up ? "up" : "not up"} · HTTP ${shown.http_status ?? "—"} · ${shown.response_time_ms ?? "—"} ms` : "No stored checks yet"}
        </span>
        <span>Latest</span>
      </div>
    </div>
  );
}
