"use client";

import { Activity, Copy, Download, RefreshCw, Server, ShieldOff } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Badge, Button, ConfirmDialog, Dialog, Empty, ErrorState, PageHeader, PageSkeleton, fmtDate, useLoad, useToast } from "@/components/ui";
import { API_URL, api } from "@/lib/api";
import { chartAxis, chartTip } from "@/lib/chart";

type Agent = {
  id: string;
  name: string;
  website_id: string | null;
  website_name: string | null;
  status: "connected" | "stale" | "offline" | "not-connected" | "revoked";
  revoked: boolean;
  last_seen_at: string | null;
  latest_recorded_at: string | null;
  cpu_percent: number | null;
  memory_percent: number | null;
  disk_percent: number | null;
  uptime_seconds: number | null;
  network: { bytes_sent?: number; bytes_recv?: number };
};
type Point = {
  recorded_at: string;
  cpu_percent: number | null;
  memory_percent: number | null;
  disk_percent: number | null;
  uptime_seconds: number | null;
  network: { bytes_sent?: number; bytes_recv?: number };
};
type History = { agent: { id: string; name: string; status: string }; points: Point[] };
type MlPoint = { website_id: string; metric: string; value: number | null; score: number | null; evidence: { sample_count?: number; horizon_steps?: number } };
type MlData = { forecasts: MlPoint[]; anomalies: MlPoint[]; message: string };
type RotatedToken = { name: string; token: string };
const ranges = [[1, "1 hour"], [6, "6 hours"], [24, "24 hours"], [168, "7 days"]] as const;

function statusTone(status: Agent["status"]): "green" | "red" | "amber" | "slate" {
  if (status === "connected") return "green";
  if (status === "stale") return "amber";
  if (status === "offline") return "red";
  return "slate";
}

function formatUptime(seconds: number | null) {
  if (seconds == null) return "—";
  const days = Math.floor(seconds / 86400);
  const hours = Math.floor((seconds % 86400) / 3600);
  const minutes = Math.floor((seconds % 3600) / 60);
  return days ? `${days}d ${hours}h` : `${hours}h ${minutes}m`;
}

function formatRate(value: number | null) {
  if (value == null || !Number.isFinite(value)) return "—";
  if (value < 1024) return `${value.toFixed(0)} B/s`;
  if (value < 1024 * 1024) return `${(value / 1024).toFixed(1)} KB/s`;
  return `${(value / (1024 * 1024)).toFixed(2)} MB/s`;
}

function networkRates(points: Point[]) {
  if (points.length < 2) return { sent: null, received: null };
  const latest = points[points.length - 1];
  const previous = points[points.length - 2];
  const seconds = (new Date(latest.recorded_at).getTime() - new Date(previous.recorded_at).getTime()) / 1000;
  if (seconds <= 0 || latest.network.bytes_sent == null || previous.network.bytes_sent == null || latest.network.bytes_recv == null || previous.network.bytes_recv == null) {
    return { sent: null, received: null };
  }
  const sentDelta = latest.network.bytes_sent - previous.network.bytes_sent;
  const receivedDelta = latest.network.bytes_recv - previous.network.bytes_recv;
  return {
    sent: sentDelta >= 0 ? sentDelta / seconds : null,
    received: receivedDelta >= 0 ? receivedDelta / seconds : null,
  };
}

function MetricChart({ title, dataKey, color, points }: { title: string; dataKey: "cpu_percent" | "memory_percent" | "disk_percent"; color: string; points: Point[] }) {
  const data = points.filter((point) => point[dataKey] != null).map((point) => ({
    time: point.recorded_at,
    value: point[dataKey],
  }));
  return (
    <section className="card min-w-0 p-4">
      <h3 className="text-sm font-semibold">{title}</h3>
      {data.length < 2 ? <p className="muted mt-4 h-40">At least two real samples are needed for a trend.</p> : (
        <div className="mt-3 h-44" aria-label={`${title} history line graph`}>
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={data}>
              <CartesianGrid strokeDasharray="3 3" stroke="#94a3b8" strokeOpacity={0.2} vertical={false} />
              <XAxis dataKey="time" tickFormatter={(value: string) => new Date(value).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })} minTickGap={30} {...chartAxis} />
              <YAxis unit="%" domain={[0, 100]} width={42} {...chartAxis} />
              <Tooltip {...chartTip} labelFormatter={(value) => fmtDate(String(value))} formatter={(value) => [`${Number(value).toFixed(1)}%`, title]} />
              <Line type="monotone" dataKey="value" name={title} stroke={color} strokeWidth={2} dot={false} activeDot={{ r: 4 }} animationDuration={450} />
            </LineChart>
          </ResponsiveContainer>
        </div>
      )}
    </section>
  );
}

export default function ServerMonitoringPage() {
  const toast = useToast();
  const [selectedId, setSelectedId] = useState("");
  const [hours, setHours] = useState(24);
  const [revokeTarget, setRevokeTarget] = useState<Agent | null>(null);
  const [rotatedToken, setRotatedToken] = useState<RotatedToken | null>(null);
  const { data: agents, error, loading, reload } = useLoad(() => api<Agent[]>("/agents"));
  const { data: history, loading: historyLoading, reload: reloadHistory } = useLoad<History>(
    () => selectedId ? api<History>(`/agents/${selectedId}/metrics?hours=${hours}&limit=500`) : Promise.resolve({ agent: { id: "", name: "", status: "not-connected" }, points: [] }),
    [selectedId, hours],
  );
  const { data: ml } = useLoad<MlData>(() => api<MlData>("/analytics"));
  const selected = agents?.find((agent) => agent.id === selectedId) ?? null;

  useEffect(() => {
    if (agents?.length && !agents.some((agent) => agent.id === selectedId)) setSelectedId(agents[0].id);
    if (agents?.length === 0) setSelectedId("");
  }, [agents, selectedId]);

  useEffect(() => {
    const timer = window.setInterval(() => { void reload(); }, 30000);
    return () => window.clearInterval(timer);
  }, [reload]);

  useEffect(() => {
    if (!selectedId) return;
    const timer = window.setInterval(() => { void reloadHistory(); }, 30000);
    return () => window.clearInterval(timer);
  }, [selectedId, hours, reloadHistory]);

  async function rotate(agent: Agent) {
    try {
      const result = await api<{ token: string }>(`/agents/${agent.id}/rotate`, { method: "POST" });
      setRotatedToken({ name: agent.name, token: result.token });
      toast("success", "Agent token rotated. Restart that host with the new token.");
      await reload();
    } catch (err) {
      toast("error", err instanceof Error ? err.message : "Could not rotate token");
    }
  }

  async function revoke() {
    if (!revokeTarget) return;
    try {
      await api(`/agents/${revokeTarget.id}/revoke`, { method: "POST" });
      toast("success", `${revokeTarget.name} has been disconnected.`);
      setRevokeTarget(null);
      await reload();
    } catch (err) {
      toast("error", err instanceof Error ? err.message : "Could not revoke agent");
    }
  }

  async function copyToken() {
    if (!rotatedToken) return;
    try {
      await navigator.clipboard.writeText(rotatedToken.token);
      toast("success", "Agent token copied.");
    } catch {
      toast("error", "Clipboard access was unavailable. Select and copy the token.");
    }
  }

  if (loading && !agents) return <PageSkeleton rows={2} />;
  if (error) return <ErrorState message={error} onRetry={reload} />;

  const points = history?.points ?? [];
  const traffic = networkRates(points);
  const apiBase = typeof window === "undefined" ? API_URL : new URL(API_URL, window.location.origin).toString().replace(/\/$/, "");
  const ingestUrl = `${apiBase}/agents/ingest`;
  const counts = {
    connected: agents?.filter((agent) => agent.status === "connected").length ?? 0,
    stale: agents?.filter((agent) => agent.status === "stale").length ?? 0,
    offline: agents?.filter((agent) => agent.status === "offline").length ?? 0,
    waiting: agents?.filter((agent) => agent.status === "not-connected").length ?? 0,
  };

  return (
    <div className="space-y-6">
      <PageHeader title="Server monitoring" description="Live host telemetry from your installed agents. Public website checks continue independently." actions={<a className="btn-secondary" href={`${API_URL}/agents/download`} download><Download className="h-4 w-4" /> Download agent</a>} />
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        {[["Connected", counts.connected, "green"], ["Stale", counts.stale, "amber"], ["Offline", counts.offline, "red"], ["Not connected", counts.waiting, "slate"]].map(([label, count, tone]) => (
          <div key={String(label)} className="card p-4"><p className="muted">{label}</p><p className="mt-1 font-display text-2xl font-bold">{count}</p><Badge tone={tone as "green" | "amber" | "red" | "slate"}>{label}</Badge></div>
        ))}
      </div>

      {!agents?.length ? (
        <Empty icon={<Server className="h-6 w-6" />} title="No server agents yet" body="Download and register an agent from one of your websites to see host measurements here." action={<Link className="btn-secondary" href="/websites">Open websites</Link>} />
      ) : (
        <div className="grid gap-5 lg:grid-cols-[270px_minmax(0,1fr)]">
          <section className="card h-fit p-3">
            <div className="flex items-center justify-between px-2 py-1"><h2 className="font-semibold">Hosts</h2><button className="btn-ghost !min-h-8 !px-2" title="Refresh host status" aria-label="Refresh host status" onClick={() => void reload()}><RefreshCw className="h-4 w-4" /></button></div>
            <ul className="mt-2 space-y-1">
              {agents.map((agent) => (
                <li key={agent.id}>
                  <button type="button" aria-pressed={selectedId === agent.id} onClick={() => setSelectedId(agent.id)} className={`w-full rounded-lg border p-3 text-left transition ${selectedId === agent.id ? "border-brand/50 bg-brand-soft/60 dark:bg-brand/15" : "border-transparent hover:bg-slate-50 dark:hover:bg-white/5"}`}>
                    <span className="flex items-center justify-between gap-2"><span className="truncate text-sm font-semibold">{agent.name}</span><Badge tone={statusTone(agent.status)}>{agent.status}</Badge></span>
                    <span className="muted mt-1 block truncate text-xs">{agent.website_name || "Unlinked agent"}</span>
                    <span className="muted mt-1 block text-xs">Last received: {fmtDate(agent.last_seen_at)}</span>
                  </button>
                </li>
              ))}
            </ul>
          </section>

          <div className="min-w-0 space-y-4">
            {selected && <>
              <section className="card">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="min-w-0"><div className="flex flex-wrap items-center gap-2"><h2 className="text-xl font-semibold">{selected.name}</h2><Badge tone={statusTone(selected.status)}>{selected.status}</Badge></div><p className="muted mt-1">{selected.website_name || "Unlinked agent"}{selected.website_id && <> · <Link className="text-brand" href={`/websites/${selected.website_id}`}>View website</Link></>}</p><p className="muted mt-1">Last telemetry received {fmtDate(selected.last_seen_at)}{selected.latest_recorded_at && ` · sample ${fmtDate(selected.latest_recorded_at)}`}</p></div>
                  <div className="flex flex-wrap gap-2"><Button variant="secondary" onClick={() => void rotate(selected)}><RefreshCw className="h-4 w-4" /> Rotate token</Button>{!selected.revoked && <Button variant="danger" onClick={() => setRevokeTarget(selected)}><ShieldOff className="h-4 w-4" /> Revoke</Button>}</div>
                </div>
                <dl className="mt-5 grid grid-cols-2 gap-3 sm:grid-cols-3 xl:grid-cols-5">
                  {[["CPU", selected.cpu_percent == null ? "—" : `${selected.cpu_percent.toFixed(1)}%`], ["RAM", selected.memory_percent == null ? "—" : `${selected.memory_percent.toFixed(1)}%`], ["Disk", selected.disk_percent == null ? "—" : `${selected.disk_percent.toFixed(1)}%`], ["Server uptime", formatUptime(selected.uptime_seconds)], ["Network", `↑ ${formatRate(traffic.sent)} · ↓ ${formatRate(traffic.received)}`]].map(([label, value]) => <div key={label} className="min-w-0 rounded-lg bg-slate-50 p-3 dark:bg-white/5"><dt className="muted text-xs">{label}</dt><dd className="mt-1 break-words text-sm font-semibold">{value}</dd></div>)}
                </dl>
                {historyLoading && points.length === 0 && <p className="muted mt-3" role="status">Loading telemetry history…</p>}
                {!historyLoading && points.length === 0 && <p className="muted mt-3">No telemetry samples are stored for this host yet. CPU, RAM, disk, network, and uptime remain blank until real measurements arrive.</p>}
              </section>

              <div className="flex flex-wrap items-center justify-between gap-3">
                <h2 className="font-semibold">Resource history</h2>
                <div className="flex gap-1 rounded-lg bg-slate-100 p-1 dark:bg-white/5" role="group" aria-label="History time range">
                  {ranges.map(([value, label]) => <button key={value} type="button" aria-pressed={hours === value} onClick={() => setHours(value)} className={`rounded-md px-2.5 py-1.5 text-xs font-medium ${hours === value ? "bg-white text-brand shadow-sm dark:bg-slate-800 dark:text-white" : "text-slate-600 dark:text-slate-300"}`}>{label}</button>)}
                </div>
              </div>
              <div className="grid gap-4 xl:grid-cols-3">
                <MetricChart title="CPU usage" dataKey="cpu_percent" color="#e4572e" points={points} />
                <MetricChart title="RAM usage" dataKey="memory_percent" color="#178f83" points={points} />
                <MetricChart title="Disk usage" dataKey="disk_percent" color="#4f46e5" points={points} />
              </div>
              {selected.website_id && (() => {
                const forecasts = ml?.forecasts.filter((row) => row.website_id === selected.website_id && ["cpu_percent", "memory_percent", "disk_percent"].includes(row.metric)) || [];
                if (forecasts.length === 0) return <section className="card"><h2 className="font-semibold">Host ML forecasts</h2><p className="muted mt-2">Insufficient real host samples. CPU, RAM, and disk forecasts appear after at least 20 linked samples per metric.</p></section>;
                return <section className="card"><h2 className="font-semibold">Host actual vs. forecast</h2><div className="mt-3 grid gap-3 md:grid-cols-3">{forecasts.map((row) => {
                  const actualKey = row.metric as "cpu_percent" | "memory_percent" | "disk_percent";
                  const actual = points.filter((point) => point[actualKey] != null).slice(-12).map((point, index) => ({ step: `Actual ${index + 1}`, actual: point[actualKey] as number }));
                  const projected = row.value;
                  const chart = [...actual, { step: "Forecast", actual: projected as number }];
                  return <div key={row.metric}><p className="text-sm font-medium">{row.metric.replace("_percent", "").toUpperCase()}</p><p className="muted text-xs">{row.evidence?.sample_count ?? 0} real samples · predicted {projected?.toFixed(1)}%</p><div className="mt-2 h-44"><ResponsiveContainer width="100%" height="100%"><LineChart data={chart}><CartesianGrid strokeDasharray="3 3" stroke="#94a3b8" strokeOpacity={0.2} vertical={false}/><XAxis dataKey="step" minTickGap={20} {...chartAxis}/><YAxis unit="%" domain={[0, 100]} width={42} {...chartAxis}/><Tooltip {...chartTip}/><Line type="monotone" dataKey="actual" name="Actual / forecast" stroke="#4f46e5" strokeWidth={2} dot={{ r: 2 }}/></LineChart></ResponsiveContainer></div></div>;
                })}</div></section>;
              })()}
              <section className="card">
                <div className="flex items-center gap-2"><Activity className="h-4 w-4 text-brand" /><h2 className="font-semibold">Connection instructions</h2></div>
                <p className="muted mt-2">Run the downloaded file on this host. It prompts for the token without echoing it and sends a snapshot every 60 seconds. Use a distinct agent name for every host.</p>
                <p className="muted mt-2">Telemetry endpoint</p><code className="mt-1 block break-all rounded-lg bg-slate-100 p-2 text-xs dark:bg-white/5">{ingestUrl}</code>
                <div className="mt-3 grid gap-3 md:grid-cols-2"><pre className="overflow-x-auto rounded-lg bg-slate-950 p-3 text-xs text-slate-100">{`py -m pip install --user psutil httpx\n$env:ROOTLENS_API_URL = '${ingestUrl}'\npy .\\rootlens_monitoring_agent.py`}</pre><pre className="overflow-x-auto rounded-lg bg-slate-950 p-3 text-xs text-slate-100">{`python3 -m pip install --user psutil httpx\nexport ROOTLENS_API_URL='${ingestUrl}'\npython3 ./rootlens_monitoring_agent.py`}</pre></div>
                <p className="muted mt-2 text-xs">Telemetry history follows the backend retention setting. Website availability checks do not depend on an agent.</p>
              </section>
            </>}
          </div>
        </div>
      )}

      <Dialog open={!!rotatedToken} title="New agent token" onClose={() => setRotatedToken(null)}>
        {rotatedToken && <div className="space-y-4"><p className="muted">The previous token is no longer valid. Restart {rotatedToken.name} and enter this token at its hidden prompt. It will not be shown again.</p><code className="block break-all rounded-lg border border-amber-300 bg-amber-50 p-3 text-sm dark:border-amber-500/30 dark:bg-amber-500/10">{rotatedToken.token}</code><div className="flex justify-end gap-2"><Button variant="secondary" onClick={copyToken}><Copy className="h-4 w-4" /> Copy token</Button><Button onClick={() => setRotatedToken(null)}>Done</Button></div></div>}
      </Dialog>
      <ConfirmDialog open={!!revokeTarget} title="Revoke server agent?" body={revokeTarget ? `${revokeTarget.name} will no longer be able to submit telemetry. Stored history remains available to you.` : ""} confirmLabel="Revoke agent" onConfirm={revoke} onCancel={() => setRevokeTarget(null)} />
    </div>
  );
}