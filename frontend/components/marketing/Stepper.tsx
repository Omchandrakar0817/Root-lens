"use client";

import { Pause, Play } from "lucide-react";
import { KeyboardEvent, useEffect, useRef, useState } from "react";
import { steps } from "@/lib/content";

/** Auto-playing pipeline: lights up each stage in turn while visible. Any click or key takes manual control. */
export function Stepper() {
  const n = steps.length;
  const [i, setI] = useState(0);
  const [play, setPlay] = useState(false);
  const [visible, setVisible] = useState(false);
  const box = useRef<HTMLDivElement>(null);

  useEffect(() => { setPlay(!matchMedia("(prefers-reduced-motion: reduce)").matches); }, []);
  useEffect(() => {
    const el = box.current;
    if (!el || !("IntersectionObserver" in window)) return;
    const io = new IntersectionObserver(([e]) => setVisible(e.isIntersecting), { threshold: 0.3 });
    io.observe(el);
    return () => io.disconnect();
  }, []);
  useEffect(() => {
    if (!play || !visible) return;
    const t = setInterval(() => setI((c) => (c + 1) % n), 2800);
    return () => clearInterval(t);
  }, [play, visible, n]);

  const go = (k: number) => { setPlay(false); setI(k); };
  function onKey(e: KeyboardEvent) {
    if (e.key === "ArrowRight" || e.key === "ArrowDown") { e.preventDefault(); go(Math.min(n - 1, i + 1)); }
    if (e.key === "ArrowLeft" || e.key === "ArrowUp") { e.preventDefault(); go(Math.max(0, i - 1)); }
  }
  const s = steps[i];

  return (
    <div ref={box}>
      <div aria-hidden className="relative mx-[calc(100%/12)] hidden h-1 rounded-full bg-slate-200 md:block dark:bg-white/10">
        <div className="h-full rounded-full bg-gradient-to-r from-brand to-pulse transition-[width] duration-500" style={{ width: `${(i / (n - 1)) * 100}%` }} />
        {steps.map((x, k) => <span key={x.title} className={`absolute top-1/2 h-3.5 w-3.5 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 transition ${k <= i ? "border-pulse bg-brand" : "border-slate-300 bg-mist dark:border-white/20 dark:bg-ink"} ${k === i ? "scale-125 shadow-[0_0_0_6px_rgb(34_211_238/.2)]" : ""}`} style={{ left: `${(k / (n - 1)) * 100}%` }} />)}
      </div>
      <div role="tablist" aria-label="Monitoring steps" onKeyDown={onKey} className="mt-4 grid grid-cols-2 gap-2 md:grid-cols-6 md:gap-0">
        {steps.map((x, k) => (
          <button key={x.title} role="tab" type="button" aria-selected={k === i} tabIndex={k === i ? 0 : -1} onClick={() => go(k)}
            className={`rounded-xl px-2 py-3 text-center text-sm font-semibold transition md:bg-transparent ${k === i ? "bg-brand/15 text-brand dark:text-white" : "bg-slate-100 text-slate-700 hover:text-slate-900 dark:bg-white/5 dark:text-slate-200 dark:hover:text-white md:dark:bg-transparent"}`}>
            <span className="block text-xs text-slate-600 dark:text-slate-300">0{k + 1}</span>{x.title}
          </button>
        ))}
      </div>
      <div key={i} role="tabpanel" className="card ticks ticks-on mt-6 animate-pop">
        <div className="flex items-start justify-between gap-3">
          <div><p className="muted">Step {i + 1} of {n}</p><h3 className="mt-1 text-2xl font-semibold">{s.title}</h3></div>
          <button type="button" className="btn-secondary !min-h-[36px] !px-3" aria-label={play ? "Pause the walkthrough" : "Play the walkthrough"} onClick={() => setPlay(!play)}>{play ? <Pause className="h-3.5 w-3.5" /> : <Play className="h-3.5 w-3.5" />}{play ? "Pause" : "Play"}</button>
        </div>
        <p className="mt-3 max-w-prose leading-relaxed text-slate-600 dark:text-slate-300">{s.body}</p>
        <div className="mt-5 border-l-2 border-pulse pl-4"><p className="text-sm font-semibold">Stored at this step</p><p className="muted mt-0.5">{s.stores}</p></div>
      </div>
    </div>
  );
}
