"use client";

import { Activity, BellRing, Database, Gauge, Globe2, Server, ShieldCheck, Stethoscope } from "lucide-react";
import { Reveal, SpotCard } from "@/components/Spot";

export function Bento() {
  return (
    <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
      <Reveal><SpotCard className="h-full"><Globe2 className="h-5 w-5 text-brand" /><h3 className="mt-4 text-lg font-semibold">Website health</h3><p className="muted mt-1.5">Availability, response time, TLS, security headers and PageSpeed results from real checks.</p></SpotCard></Reveal>
      <Reveal delay={70}><SpotCard className="h-full"><Server className="h-5 w-5 text-brand" /><h3 className="mt-4 text-lg font-semibold">Host resources</h3><p className="muted mt-1.5">CPU, memory and disk telemetry reported by agents installed on servers you control.</p></SpotCard></Reveal>
      <Reveal delay={140}><SpotCard className="h-full"><Database className="h-5 w-5 text-brand" /><h3 className="mt-4 text-lg font-semibold">Stored evidence</h3><p className="muted mt-1.5">Measurements, timestamps, anomaly results and incident timelines are kept as inspectable records.</p></SpotCard></Reveal>
      <Reveal><SpotCard className="h-full"><Activity className="h-5 w-5 text-brand" /><h3 className="mt-4 text-lg font-semibold">Anomaly analysis</h3><p className="muted mt-1.5">Statistical checks during cold start and Isolation Forest results when enough real history exists.</p></SpotCard></Reveal>
      <Reveal delay={70}><SpotCard className="h-full"><Stethoscope className="h-5 w-5 text-brand" /><h3 className="mt-4 text-lg font-semibold">Root cause workspaces</h3><p className="muted mt-1.5">Observed facts and ranked hypotheses stay distinct, with actionable verification steps.</p></SpotCard></Reveal>
      <Reveal delay={140}><SpotCard className="h-full"><BellRing className="h-5 w-5 text-brand" /><h3 className="mt-4 text-lg font-semibold">Recovery and alerts</h3><p className="muted mt-1.5">Incident status, recovery timelines and configured Brevo notifications support ongoing operations.</p></SpotCard></Reveal>
      <Reveal className="md:col-span-2 lg:col-span-3"><SpotCard className="flex flex-wrap items-center gap-3"><Gauge className="h-5 w-5 text-brand" /><h3 className="text-lg font-semibold">Honest forecasts</h3><p className="muted flex-1 md:min-w-80">Predictions appear only after sufficient stored measurements, without inventing missing data.</p><ShieldCheck className="h-5 w-5 text-emerald-500" /></SpotCard></Reveal>
    </div>
  );
}
