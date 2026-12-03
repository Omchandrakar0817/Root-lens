"use client";

import { Download, FileText } from "lucide-react";
import { useState, type ReactNode } from "react";
import { Badge, Button, ErrorState, PageHeader, PageSkeleton, StatusBadge, fmtDate, useLoad, useToast } from "@/components/ui";
import { api, apiBlob } from "@/lib/api";

type Report = { id: string; title: string; created_at: string };
type AvailabilitySample = {
  checked_at?: string | null;
  is_up?: boolean | null;
  confirmed_failure?: boolean;
  http_status?: number | null;
  response_time_ms?: number | null;
  dns_ok?: boolean | null;
  tls_valid?: boolean | null;
  error_type?: string | null;
};
type SecurityCheck = {
  checked_at?: string | null;
  https_available?: boolean | null;
  redirects_to_https?: boolean | null;
  cert_valid?: boolean | null;
  cert_expires_at?: string | null;
  days_until_expiry?: number | null;
  headers?: Record<string, string | null>;
  findings?: unknown[];
};
type PageSpeedResult = {
  fetched_at?: string | null;
  strategy?: string;
  available?: boolean;
  error_message?: string | null;
  performance_score?: number | null;
  accessibility_score?: number | null;
  seo_score?: number | null;
  best_practices_score?: number | null;
  lcp_ms?: number | null;
  cls?: number | null;
  inp_ms?: number | null;
  fcp_ms?: number | null;
  tbt_ms?: number | null;
};
type Incident = {
  public_id: string;
  title: string;
  category?: string;
  severity?: string;
  status?: string;
  detected_at?: string | null;
  symptoms?: unknown[];
  evidence?: unknown;
  simulated?: boolean;
};
type RcaRecord = {
  incident: string;
  observed_problem?: string;
  hypotheses?: unknown[];
  verification_steps?: unknown[];
  recommended_actions?: unknown[];
  preventive_measures?: unknown[];
};
type Insight = { incident: string; source?: string; content: Record<string, unknown> };
type MetricRecord = {
  metric?: string;
  is_anomaly?: boolean;
  value?: number | string | null;
  baseline?: number | string | null;
  method?: string;
  model_trained?: boolean;
  detected_at?: string | null;
  evidence?: unknown;
};
type AgentMetric = {
  agent_name?: string | null;
  recorded_at?: string | null;
  cpu_percent?: number | null;
  memory_percent?: number | null;
  disk_percent?: number | null;
  uptime_seconds?: number | null;
};
type ReportSection = {
  kind?: "website" | "server";
  website: string;
  url?: string | null;
  status: string;
  latest_checked_at?: string | null;
  samples: number;
  uptime_percent: number | null;
  availability_samples?: AvailabilitySample[];
  security_checks?: SecurityCheck[];
  pagespeed_results?: PageSpeedResult[];
  seo_results?: Record<string, unknown>[];
  incidents: Incident[];
  recent_scans?: { status: string; trigger: string; created_at: string | null; simulated: boolean }[];
  rca?: RcaRecord[];
  ai_insights?: Insight[];
  ml_anomalies?: MetricRecord[];
  forecasts?: MetricRecord[];
  host_telemetry?: {
    sample_count: number;
    agents?: { name: string }[];
    metrics?: AgentMetric[];
    latest: Record<string, number | string | null>;
    resource_anomalies: unknown[];
    forecasts: unknown[];
  };
};
type FullReport = Report & {
  content: {
    generated_at?: string;
    reporting_period?: { start?: string | null; end?: string | null };
    sections: ReportSection[];
  };
};

function display(value: unknown, fallback = "Unavailable"): string {
  if (value === null || value === undefined || value === "") return fallback;
  if (typeof value === "boolean") return value ? "Yes" : "No";
  if (typeof value === "number") return Number.isFinite(value) ? String(value) : fallback;
  if (typeof value === "string") return value;
  if (Array.isArray(value)) return value.map((item) => display(item, "")).filter(Boolean).join("; ") || fallback;
  try {
    return JSON.stringify(value) || fallback;
  } catch {
    return fallback;
  }
}

function dateLabel(value?: string | null): string {
  if (!value) return "Unavailable";
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? "Unavailable" : fmtDate(parsed.toISOString());
}

function numberValue(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

function percentage(value: unknown): string {
  const number = numberValue(value);
  return number === null ? "Unavailable" : `${number.toFixed(1)}%`;
}

function score(value: unknown): string {
  const number = numberValue(value);
  if (number === null) return "Unavailable";
  return `${(number >= 0 && number <= 1 ? number * 100 : number).toFixed(0)}/100`;
}

function severityTone(value?: string): "red" | "amber" | "orange" | "slate" {
  const severity = value?.toLowerCase();
  if (severity === "critical" || severity === "high") return "red";
  if (severity === "medium") return "amber";
  if (severity === "low") return "orange";
  return "slate";
}

function ResponseChart({ samples }: { samples: AvailabilitySample[] }) {
  const points = samples
    .map((sample) => ({ time: sample.checked_at, value: numberValue(sample.response_time_ms) }))
    .filter((point): point is { time: string | null | undefined; value: number } => point.value !== null);
  if (!points.length) {
    return <p className="muted rounded-xl bg-slate-50 p-4 text-sm dark:bg-white/5">No saved response-time measurements are available.</p>;
  }
  const width = 640;
  const height = 170;
  const left = 38;
  const right = width - 12;
  const top = 14;
  const bottom = height - 31;
  const ceiling = Math.max(...points.map((point) => point.value), 1);
  const path = points.map((point, index) => {
    const x = left + ((right - left) * index) / Math.max(points.length - 1, 1);
    const y = bottom - (point.value / (ceiling * 1.12)) * (bottom - top);
    return `${index === 0 ? "M" : "L"}${x.toFixed(1)},${y.toFixed(1)}`;
  }).join(" ");
  return (
    <figure className="rounded-xl border border-slate-200 bg-white p-3 dark:border-white/10 dark:bg-slate-950/30">
      <svg viewBox={`0 0 ${width} ${height}`} className="h-44 w-full" role="img" aria-label="Response time measurements in milliseconds">
        {[0, 0.33, 0.66, 1].map((fraction) => {
          const y = bottom - fraction * (bottom - top);
          return <g key={fraction}><line x1={left} x2={right} y1={y} y2={y} stroke="currentColor" className="text-slate-200 dark:text-white/10" /><text x={left - 7} y={y + 3} textAnchor="end" className="fill-slate-500 text-[10px]">{Math.round(ceiling * fraction)}</text></g>;
        })}
        <path d={path} fill="none" stroke="#4352CD" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" />
        {points.map((point, index) => {
          const x = left + ((right - left) * index) / Math.max(points.length - 1, 1);
          const y = bottom - (point.value / (ceiling * 1.12)) * (bottom - top);
          return <circle key={`${point.time ?? "sample"}-${index}`} cx={x} cy={y} r="3" fill="#06B6D4" />;
        })}
        <text x={left} y={height - 7} className="fill-slate-500 text-[10px]">{dateLabel(points[0].time)}</text>
        <text x={right} y={height - 7} textAnchor="end" className="fill-slate-500 text-[10px]">{dateLabel(points[points.length - 1].time)}</text>
      </svg>
      <figcaption className="muted mt-1 text-xs">Response time (ms), from stored availability checks</figcaption>
    </figure>
  );
}

function KpiCard({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-xl border border-slate-200 bg-slate-50 px-3 py-3 dark:border-white/10 dark:bg-white/[0.03]">
      <p className="muted text-[11px] font-semibold uppercase tracking-wide">{label}</p>
      <p className="mt-1 break-words text-lg font-bold text-slate-900 dark:text-white">{value}</p>
    </div>
  );
}

function TableFrame({ children }: { children: ReactNode }) {
  return <div className="overflow-x-auto rounded-xl border border-slate-200 dark:border-white/10">{children}</div>;
}

function TableHeader({ children }: { children: ReactNode }) {
  return <th className="whitespace-nowrap bg-slate-50 px-3 py-2 text-left text-xs font-semibold text-slate-600 dark:bg-white/5 dark:text-slate-300">{children}</th>;
}

function TableCell({ children }: { children: ReactNode }) {
  return <td className="px-3 py-2 align-top text-sm">{children}</td>;
}

function ReportPreview({ report }: { report: FullReport }) {
  const sections = report.content.sections || [];
  const incidents = sections.flatMap((section) => section.incidents.filter((item) => !item.simulated));
  const samples = sections.reduce((total, section) => total + (section.samples || 0), 0);
  const agentSamples = sections.reduce((total, section) => total + (section.host_telemetry?.sample_count || 0), 0);
  const period = report.content.reporting_period;
  return (
    <div className="space-y-5">
      <div className="rounded-2xl bg-gradient-to-br from-indigo-50 to-cyan-50 p-5 dark:from-indigo-500/10 dark:to-cyan-500/10">
        <p className="text-xs font-semibold uppercase tracking-[0.16em] text-brand dark:text-indigo-200">RootLens report preview</p>
        <h2 className="mt-2 text-2xl font-bold">{report.title}</h2>
        <p className="muted mt-2 text-sm">
          Reporting period: {dateLabel(period?.start)} to {dateLabel(period?.end)}
          <span className="mx-2">·</span>
          Generated {dateLabel(report.created_at)}
        </p>
        <p className="muted mt-4 max-w-3xl">
          Summary of {sections.length} monitored website/server section(s), {samples} stored availability check(s), {incidents.length} recorded incident(s), and {agentSamples} agent sample(s). The report reflects saved data only; missing values are shown as unavailable.
        </p>
      </div>

      {sections.length === 0 ? (
        <div className="card"><p className="muted">No monitored websites or servers were saved in this report.</p></div>
      ) : sections.map((section) => {
        const availability = section.availability_samples || [];
        const openIncidents = section.incidents.filter((item) => !item.simulated && ["open", "acknowledged"].includes(item.status || ""));
        const responseValues = availability.map((item) => numberValue(item.response_time_ms)).filter((item): item is number => item !== null);
        const meanResponse = responseValues.length ? `${(responseValues.reduce((sum, item) => sum + item, 0) / responseValues.length).toFixed(0)} ms` : "Unavailable";
        const liveIncidents = section.incidents.filter((item) => !item.simulated);
        return (
          <article key={`${report.id}-${section.kind || "website"}-${section.url || section.website}`} className="card space-y-5">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div className="min-w-0">
                <h3 className="text-lg font-semibold">{section.website || "Monitored website/server"}</h3>
                <p className="muted mt-1 break-all text-sm">{section.url || "Standalone server telemetry"}</p>
              </div>
              <StatusBadge status={section.kind === "server" ? "Agent metrics" : section.status || "unknown"} />
            </div>

            <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-5">
              <KpiCard label="Recorded uptime" value={percentage(section.uptime_percent)} />
              <KpiCard label="Mean response" value={meanResponse} />
              <KpiCard label="Stored checks" value={String(section.samples ?? 0)} />
              <KpiCard label="Incidents" value={String(liveIncidents.length)} />
              <KpiCard label="Open incidents" value={String(openIncidents.length)} />
            </div>

            <section>
              <h4 className="mb-2 font-semibold">Availability and response time</h4>
              <ResponseChart samples={availability} />
              {availability.length > 0 ? (
                <TableFrame>
                  <table className="min-w-[700px] w-full">
                    <thead><tr><TableHeader>Checked</TableHeader><TableHeader>Availability</TableHeader><TableHeader>HTTP</TableHeader><TableHeader>DNS</TableHeader><TableHeader>TLS</TableHeader><TableHeader>Response</TableHeader></tr></thead>
                    <tbody>{availability.slice(-8).reverse().map((sample, index) => (
                      <tr key={`${sample.checked_at}-${index}`} className="border-t border-slate-200 dark:border-white/10">
                        <TableCell>{dateLabel(sample.checked_at)}</TableCell>
                        <TableCell>{sample.is_up === true ? "Up" : sample.is_up === false ? "Down" : "Unavailable"}</TableCell>
                        <TableCell>{display(sample.http_status)}</TableCell>
                        <TableCell>{display(sample.dns_ok)}</TableCell>
                        <TableCell>{display(sample.tls_valid)}</TableCell>
                        <TableCell>{numberValue(sample.response_time_ms) === null ? "Unavailable" : `${sample.response_time_ms} ms`}</TableCell>
                      </tr>
                    ))}</tbody>
                  </table>
                </TableFrame>
              ) : <p className="muted mt-2 text-sm">No stored checks; availability and response time are unavailable.</p>}
            </section>

            <section>
              <h4 className="mb-2 font-semibold">DNS, SSL and security checks</h4>
              {(section.security_checks || []).length ? (
                <TableFrame>
                  <table className="min-w-[650px] w-full">
                    <thead><tr><TableHeader>Checked</TableHeader><TableHeader>HTTPS</TableHeader><TableHeader>Redirect</TableHeader><TableHeader>Certificate</TableHeader><TableHeader>Expiry</TableHeader></tr></thead>
                    <tbody>{section.security_checks!.slice(0, 6).map((check, index) => (
                      <tr key={`${check.checked_at}-${index}`} className="border-t border-slate-200 dark:border-white/10">
                        <TableCell>{dateLabel(check.checked_at)}</TableCell>
                        <TableCell>{display(check.https_available)}</TableCell>
                        <TableCell>{display(check.redirects_to_https)}</TableCell>
                        <TableCell>{display(check.cert_valid)}</TableCell>
                        <TableCell>{check.days_until_expiry == null ? "Unavailable" : `${check.days_until_expiry} days`}</TableCell>
                      </tr>
                    ))}</tbody>
                  </table>
                </TableFrame>
              ) : <p className="muted text-sm">No saved SSL/security results. DNS results are shown with availability checks.</p>}
              {(section.security_checks || []).flatMap((check) => check.findings || []).length > 0 && (
                <p className="muted mt-2 text-sm">Findings: {(section.security_checks || []).flatMap((check) => check.findings || []).map((item) => display(item)).join(" · ")}</p>
              )}
              {Object.keys(section.security_checks?.[0]?.headers || {}).length > 0 && (
                <div className="mt-3 flex flex-wrap gap-2">
                  {Object.entries(section.security_checks?.[0]?.headers || {}).map(([header, observed]) => (
                    <Badge key={header} tone={observed ? "green" : "amber"}>{header}: {observed ? "present" : "missing"}</Badge>
                  ))}
                </div>
              )}
            </section>

            <section>
              <h4 className="mb-2 font-semibold">PageSpeed results</h4>
              {(section.pagespeed_results || []).length ? (
                <TableFrame>
                  <table className="min-w-[800px] w-full">
                    <thead><tr><TableHeader>Date</TableHeader><TableHeader>Device</TableHeader><TableHeader>Performance</TableHeader><TableHeader>Accessibility</TableHeader><TableHeader>SEO</TableHeader><TableHeader>Best practices</TableHeader><TableHeader>LCP / CLS / INP</TableHeader></tr></thead>
                    <tbody>{section.pagespeed_results!.slice(0, 8).map((result, index) => (
                      <tr key={`${result.fetched_at}-${index}`} className="border-t border-slate-200 dark:border-white/10">
                        <TableCell>{dateLabel(result.fetched_at)}</TableCell>
                        <TableCell>{display(result.strategy)}</TableCell>
                        <TableCell>{result.available ? score(result.performance_score) : "Unavailable"}</TableCell>
                        <TableCell>{result.available ? score(result.accessibility_score) : "Unavailable"}</TableCell>
                        <TableCell>{result.available ? score(result.seo_score) : "Unavailable"}</TableCell>
                        <TableCell>{result.available ? score(result.best_practices_score) : "Unavailable"}</TableCell>
                        <TableCell>{display(result.lcp_ms)} / {display(result.cls)} / {display(result.inp_ms)}</TableCell>
                      </tr>
                    ))}</tbody>
                  </table>
                </TableFrame>
              ) : <p className="muted text-sm">No saved PageSpeed results for this reporting period.</p>}
              {(section.pagespeed_results || []).some((result) => !result.available && result.error_message) && (
                <p className="muted mt-2 text-sm">Unavailable result: {(section.pagespeed_results || []).find((result) => !result.available && result.error_message)?.error_message}</p>
              )}
            </section>

            {(section.seo_results || []).length > 0 && (
              <section>
                <h4 className="mb-2 font-semibold">SEO and page findings</h4>
                <p className="muted text-sm">
                  Latest saved page: {display(section.seo_results![0].title)} · H1 count {display(section.seo_results![0].h1_count)} · robots {display(section.seo_results![0].robots_txt_present)} · sitemap {display(section.seo_results![0].sitemap_present)}
                </p>
              </section>
            )}

            <section>
              <h4 className="mb-2 font-semibold">Incident history and recorded evidence</h4>
              {liveIncidents.length ? (
                <div className="space-y-3">
                  {liveIncidents.map((incident) => (
                    <div key={incident.public_id} className="rounded-xl border border-slate-200 p-3 dark:border-white/10">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-medium">{incident.public_id}: {incident.title}</span>
                        <Badge tone={severityTone(incident.severity)}>{incident.severity || "severity unavailable"}</Badge>
                        <span className="muted text-xs">{incident.status || "status unavailable"} · {dateLabel(incident.detected_at)}</span>
                      </div>
                      {incident.symptoms?.length ? <p className="muted mt-2 text-sm">Recorded symptoms: {incident.symptoms.map((item) => display(item)).join("; ")}</p> : null}
                      {incident.evidence ? <p className="muted mt-1 break-words text-sm">Recorded evidence: {display(incident.evidence)}</p> : null}
                      {(section.rca || []).filter((item) => item.incident === incident.public_id).map((rca, index) => (
                        <div key={`${incident.public_id}-rca-${index}`} className="mt-3 rounded-lg bg-amber-50 p-3 dark:bg-amber-500/10">
                          <p className="text-sm font-semibold">RCA hypothesis — not confirmed</p>
                          <p className="muted mt-1 text-sm">Observed problem: {display(rca.observed_problem)}</p>
                          {rca.hypotheses?.length ? <p className="muted mt-1 text-sm">Unverified hypotheses: {rca.hypotheses.map((item) => display(item)).join("; ")}</p> : null}
                          {rca.verification_steps?.length ? <p className="muted mt-1 text-sm">Verification steps: {rca.verification_steps.map((item) => display(item)).join("; ")}</p> : null}
                          {[...(rca.recommended_actions || []), ...(rca.preventive_measures || [])].length > 0 && <p className="muted mt-1 text-sm">Suggested actions: {[...(rca.recommended_actions || []), ...(rca.preventive_measures || [])].map((item) => display(item)).join("; ")}</p>}
                        </div>
                      ))}
                      {(section.ai_insights || []).filter((item) => item.incident === incident.public_id).map((insight, index) => (
                        <div key={`${incident.public_id}-ai-${index}`} className="mt-3 rounded-lg bg-indigo-50 p-3 dark:bg-indigo-500/10">
                          <p className="text-sm font-semibold">Advisory recommendations · {insight.source || "stored source unavailable"}</p>
                          <p className="muted mt-1 break-words text-sm">{display(insight.content)}</p>
                          <p className="muted mt-1 text-xs">AI or rule-based guidance is not measurement evidence.</p>
                        </div>
                      ))}
                    </div>
                  ))}
                </div>
              ) : <p className="muted text-sm">No recorded incidents for this section.</p>}
            </section>

            <section>
              <h4 className="mb-2 font-semibold">ML anomalies and forecasts</h4>
              {(section.ml_anomalies || []).length ? (
                <TableFrame>
                  <table className="min-w-[700px] w-full">
                    <thead><tr><TableHeader>Detected</TableHeader><TableHeader>Metric</TableHeader><TableHeader>Result</TableHeader><TableHeader>Value / baseline</TableHeader><TableHeader>Method</TableHeader></tr></thead>
                    <tbody>{section.ml_anomalies!.slice(0, 12).map((item, index) => (
                      <tr key={`${item.metric}-${item.detected_at}-${index}`} className="border-t border-slate-200 dark:border-white/10">
                        <TableCell>{dateLabel(item.detected_at)}</TableCell>
                        <TableCell>{display(item.metric)}</TableCell>
                        <TableCell>{item.is_anomaly ? "Anomaly" : "No anomaly"}</TableCell>
                        <TableCell>{display(item.value)} / {display(item.baseline)}</TableCell>
                        <TableCell>{display(item.method)} · model trained: {display(item.model_trained)}</TableCell>
                      </tr>
                    ))}</tbody>
                  </table>
                </TableFrame>
              ) : <p className="muted text-sm">No saved anomaly records.</p>}
              {(section.forecasts || []).length ? (
                <div className="mt-3 space-y-2">
                  <p className="muted text-xs">Forecasts are predictions, not observed measurements.</p>
                  {section.forecasts!.slice(0, 10).map((item, index) => <p key={`forecast-${index}`} className="muted text-sm">{dateLabel(item.detected_at)} · {display(item.metric)}: {display(item.value)} · {display(item.evidence)}</p>)}
                </div>
              ) : <p className="muted mt-2 text-sm">No saved forecasts.</p>}
            </section>

            <section>
              <h4 className="mb-2 font-semibold">Monitoring-agent resource metrics</h4>
              {(section.host_telemetry?.agents || []).length > 0 && <p className="muted mb-2 text-sm">Linked agents: {section.host_telemetry?.agents?.map((agent) => agent.name).join(", ")}</p>}
              {(section.host_telemetry?.metrics || []).length ? (
                <TableFrame>
                  <table className="min-w-[680px] w-full">
                    <thead><tr><TableHeader>Recorded</TableHeader><TableHeader>Agent</TableHeader><TableHeader>CPU</TableHeader><TableHeader>Memory</TableHeader><TableHeader>Disk</TableHeader><TableHeader>Uptime</TableHeader></tr></thead>
                    <tbody>{section.host_telemetry!.metrics!.slice(-10).reverse().map((metric, index) => (
                      <tr key={`${metric.recorded_at}-${index}`} className="border-t border-slate-200 dark:border-white/10">
                        <TableCell>{dateLabel(metric.recorded_at)}</TableCell>
                        <TableCell>{display(metric.agent_name)}</TableCell>
                        <TableCell>{percentage(metric.cpu_percent)}</TableCell>
                        <TableCell>{percentage(metric.memory_percent)}</TableCell>
                        <TableCell>{percentage(metric.disk_percent)}</TableCell>
                        <TableCell>{metric.uptime_seconds == null ? "Unavailable" : `${metric.uptime_seconds} s`}</TableCell>
                      </tr>
                    ))}</tbody>
                  </table>
                </TableFrame>
              ) : <p className="muted text-sm">No stored agent resource samples for this website/server.</p>}
            </section>
          </article>
        );
      })}
      <p className="muted px-1 text-xs">Generated from this saved report snapshot. No new monitoring, PageSpeed, or Gemini requests are made for previews or exports.</p>
    </div>
  );
}

export default function ReportsPage() {
  const toast = useToast();
  const { data: rows, error, loading, reload } = useLoad(() => api<Report[]>("/reports"));
  const [current, setCurrent] = useState<FullReport | null>(null);
  const [creating, setCreating] = useState(false);
  const [opening, setOpening] = useState("");
  const [downloading, setDownloading] = useState("");

  async function create() {
    setCreating(true);
    try {
      setCurrent(await api<FullReport>("/reports", { method: "POST", body: JSON.stringify({ title: "Website health report" }) }));
      toast("success", "Report generated from stored data.");
      await reload();
    } catch (e) {
      toast("error", e instanceof Error ? e.message : "Could not generate report");
    } finally {
      setCreating(false);
    }
  }

  async function open(id: string) {
    setOpening(id);
    try {
      setCurrent(await api<FullReport>(`/reports/${id}`));
    } catch (e) {
      toast("error", e instanceof Error ? e.message : "Could not open report");
    } finally {
      setOpening("");
    }
  }

  async function downloadFile(extension: "pdf" | "csv") {
    if (!current) return;
    setDownloading(extension);
    try {
      const blob = await apiBlob(`/reports/${current.id}/${extension}`);
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      const slug = current.title.trim().toLowerCase().replace(/[^a-z0-9._-]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 100) || "rootlens-report";
      anchor.href = url;
      anchor.download = `${slug}.${extension}`;
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
      toast("success", `${extension.toUpperCase()} report downloaded.`);
    } catch (e) {
      toast("error", e instanceof Error ? e.message : `Could not download ${extension.toUpperCase()}`);
    } finally {
      setDownloading("");
    }
  }

  function downloadJson() {
    if (!current) return;
    const content = {
      ...current.content,
      sections: current.content.sections.map((section) => ({
        ...section,
        incidents: section.incidents.filter((incident) => !incident.simulated),
        recent_scans: (section.recent_scans || []).filter((scan) => !scan.simulated),
      })),
    };
    const url = URL.createObjectURL(new Blob([JSON.stringify(content, null, 2)], { type: "application/json" }));
    const anchor = document.createElement("a");
    const slug = current.title.trim().toLowerCase().replace(/[^a-z0-9._-]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 100) || "rootlens-report";
    anchor.href = url;
    anchor.download = `${slug}.json`;
    document.body.appendChild(anchor);
    anchor.click();
    anchor.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  if (loading && !rows) return <PageSkeleton rows={1} />;
  if (error || !rows) return <ErrorState message={error || "No data"} onRetry={reload} />;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Reports"
        description="Professional reports built from saved monitoring data. Exports never trigger new scans or AI analysis."
        actions={<Button loading={creating} onClick={create}><FileText className="h-4 w-4" /> Generate from stored data</Button>}
      />
      <div className="grid gap-4 xl:grid-cols-[270px_minmax(0,1fr)]">
        <aside className="card !p-2" aria-label="Saved reports">
          {rows.length === 0 ? <p className="muted p-3">No reports yet.</p> : rows.map((report) => (
            <button
              key={report.id}
              type="button"
              disabled={opening === report.id}
              onClick={() => open(report.id)}
              className={`block w-full rounded-xl px-3 py-2.5 text-left text-sm transition hover:bg-slate-100 dark:hover:bg-white/10 ${current?.id === report.id ? "bg-brand-soft dark:bg-brand/15" : ""}`}
            >
              {report.title}<span className="muted block">{fmtDate(report.created_at)}</span>
            </button>
          ))}
        </aside>
        <section className="min-w-0 space-y-4">
          {!current ? (
            <div className="card"><p className="muted">Generate a report from stored data or open a saved report to preview and export it.</p></div>
          ) : (
            <>
              <div className="card flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h2 className="font-semibold">{current.title}</h2>
                  <p className="muted mt-1 text-xs">Generated {fmtDate(current.created_at)}</p>
                </div>
                <div className="flex flex-wrap gap-2">
                  <Button loading={downloading === "pdf"} disabled={Boolean(downloading)} onClick={() => downloadFile("pdf")}>
                    <Download className="h-4 w-4" /> Download PDF
                  </Button>
                  <Button variant="secondary" disabled={Boolean(downloading)} onClick={downloadJson}>
                    <Download className="h-4 w-4" /> JSON
                  </Button>
                  <Button variant="secondary" loading={downloading === "csv"} disabled={Boolean(downloading)} onClick={() => downloadFile("csv")}>
                    <Download className="h-4 w-4" /> CSV
                  </Button>
                </div>
              </div>
              <ReportPreview report={current} />
            </>
          )}
        </section>
      </div>
    </div>
  );
}
