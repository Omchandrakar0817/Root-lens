const items = ["HTTP status", "Response time", "DNS resolution", "TLS certificate", "Security headers", "SEO checks", "Accessibility", "Core Web Vitals", "Isolation Forest", "Root cause hypotheses", "Incident timeline", "JSON reports"];

export function Tape() {
  return (
    <div className="tape rule border-y bg-slate-900/[0.03] py-4 dark:bg-white/[0.03]" aria-label="What every scan covers" role="region">
      <div className="overflow-hidden">
        <ul className="tape-track flex w-max animate-marquee gap-10 whitespace-nowrap font-display text-lg font-semibold uppercase tracking-wide text-slate-600 dark:text-slate-300">
          {[...items, ...items].map((t, i) => (
            <li key={i} aria-hidden={i >= items.length} className="flex items-center gap-10">{t}<span aria-hidden className="text-brand">/</span></li>
          ))}
        </ul>
      </div>
    </div>
  );
}
