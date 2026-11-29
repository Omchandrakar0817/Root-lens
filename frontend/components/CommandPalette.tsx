"use client";

import { CornerDownLeft, Search } from "lucide-react";
import { useRouter } from "next/navigation";
import { KeyboardEvent, useEffect, useMemo, useRef, useState } from "react";

const pages: [string, string][] = [["/dashboard", "Overview"], ["/websites", "Websites"], ["/server-monitoring", "Server monitoring"], ["/incidents", "Incidents"], ["/rca", "Root cause"], ["/insights", "AI insights"], ["/analytics", "ML analytics"], ["/reports", "Reports"], ["/settings", "Settings"]];
type Item = { id: string; label: string; hint: string; run: () => void };

export function CommandPalette({ open, onClose, onLogout }: { open: boolean; onClose: () => void; onLogout: () => void }) {
  const router = useRouter();
  const dlg = useRef<HTMLDialogElement>(null);
  const input = useRef<HTMLInputElement>(null);
  const [q, setQ] = useState("");
  const [active, setActive] = useState(0);

  const items: Item[] = useMemo(() => [
      ...pages.map(([href, label]) => ({ id: href, label: `Go to ${label}`, hint: "Page", run: () => router.push(href) })),
    { id: "add", label: "Add a website", hint: "Action", run: () => router.push("/websites") },
    { id: "theme", label: "Toggle light and dark theme", hint: "Action", run: () => { const d = document.documentElement.classList.toggle("dark"); localStorage.setItem("theme", d ? "dark" : "light"); } },
    { id: "site", label: "Open the public site", hint: "Page", run: () => router.push("/") },
    { id: "out", label: "Log out", hint: "Action", run: onLogout },
  ], [router, onLogout]);
  const results = items.filter((it) => q.toLowerCase().split(/\s+/).every((w) => it.label.toLowerCase().includes(w)));

  useEffect(() => {
    const el = dlg.current;
    if (!el) return;
    if (open && !el.open) { setQ(""); setActive(0); el.showModal(); setTimeout(() => input.current?.focus(), 0); }
    if (!open && el.open) el.close();
  }, [open]);
  useEffect(() => { document.getElementById(`cmd-${active}`)?.scrollIntoView({ block: "nearest" }); }, [active]);

  function choose(it?: Item) { if (!it) return; onClose(); it.run(); }
  function onKey(e: KeyboardEvent) {
    if (e.key === "ArrowDown") { e.preventDefault(); setActive((a) => Math.min(results.length - 1, a + 1)); }
    if (e.key === "ArrowUp") { e.preventDefault(); setActive((a) => Math.max(0, a - 1)); }
    if (e.key === "Enter") { e.preventDefault(); choose(results[active]); }
  }

  return (
    <dialog ref={dlg} onClose={onClose} onClick={(e) => e.target === dlg.current && onClose()} aria-label="Command palette"
      className="mx-auto mt-[12vh] w-[calc(100vw-2rem)] max-w-lg rounded-xl border border-slate-300 bg-white p-0 text-slate-800 shadow-2xl backdrop:bg-ink/50 dark:border-white/15 dark:bg-slate-900 dark:text-slate-100">
      <div className="flex items-center gap-3 border-b border-slate-200 px-4 dark:border-white/10">
        <Search className="h-4 w-4 text-slate-400" aria-hidden />
        <input ref={input} value={q} onChange={(e) => { setQ(e.target.value); setActive(0); }} onKeyDown={onKey} role="combobox" aria-expanded aria-controls="cmd-list" aria-activedescendant={results[active] ? `cmd-${active}` : undefined}
          placeholder="Jump to a page or run an action" aria-label="Search commands" className="h-12 flex-1 bg-transparent text-sm outline-none placeholder:text-slate-400" />
        <kbd>Esc</kbd>
      </div>
      <ul id="cmd-list" role="listbox" className="max-h-72 overflow-y-auto p-1.5">
        {results.length === 0 && <li className="px-3 py-6 text-center text-sm text-slate-500">No match for “{q}”.</li>}
        {results.map((it, k) => (
          <li key={it.id} id={`cmd-${k}`} role="option" aria-selected={k === active} onMouseMove={() => setActive(k)} onClick={() => choose(it)}
            className={`flex cursor-pointer items-center justify-between rounded-lg px-3 py-2 text-sm ${k === active ? "bg-brand text-white" : ""}`}>
            <span>{it.label}</span>
            <span className={`flex items-center gap-1.5 text-xs ${k === active ? "text-indigo-100" : "text-slate-400"}`}>{it.hint}{k === active && <CornerDownLeft className="h-3 w-3" aria-hidden />}</span>
          </li>
        ))}
      </ul>
    </dialog>
  );
}
