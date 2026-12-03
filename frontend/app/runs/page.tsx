"use client";
import { useState } from "react";
import { SeriesLineChart } from "@/components/charts";
import { RunSummary, useRuns } from "@/components/pickers";
import { Button, Card, ErrorBox, JsonBlock, Loading, NoExperiment, PageHeader, StatTile, StatusBadge, Table } from "@/components/ui";
import { api, qs, useApi } from "@/lib/api";
import { CONDITION_SHORT } from "@/lib/colors";
import { useExperiment } from "@/lib/experiment";
import { fmt, pct, short, usd } from "@/lib/format";

type Costs = {
  total_usd: number; calls: number; failed_calls: number; failed_cost_usd: number; tokens: { input: number; output: number };
  by_run: Record<string, number>; by_purpose: Record<string, number>; by_model: Record<string, number>; by_sim_day: Record<string, number>;
  calls_by_purpose: Record<string, number>; mean_latency_ms: number | null; budget_usd?: number; budget_used_share?: number | null;
  cost_per_dyad_day?: number | null; estimated_remaining_usd?: number | null;
};

function RunDetail({ run, onChange }: { run: RunSummary; onChange: () => void }) {
  const { data: cps, reload } = useApi<{ id: string; sim_day: number; sim_window: number; last_event_seq: number; created_at: string }[]>(`/runs/${run.id}/checkpoints`);
  const [verify, setVerify] = useState<unknown>();
  const [err, setErr] = useState<string>();
  const [override, setOverride] = useState("");
  const act = async (fn: () => Promise<unknown>) => {
    setErr(undefined);
    try { const r = await fn(); if (r) setVerify(r); onChange(); reload(); } catch (e) { setErr(e instanceof Error ? e.message : String(e)); }
  };
  return (
    <Card title={`${run.dyad_code}${run.twin_index ? ` · twin ${run.twin_index}` : ""}`} subtitle={`run ${run.id} · seed ${run.seed}`}
      actions={<>
        <Button variant="primary" onClick={() => act(() => api(`/runs/${run.id}/control/resume`, { method: "POST" }))}>Start / resume</Button>
        <Button onClick={() => act(() => api(`/runs/${run.id}/control/pause`, { method: "POST" }))}>Pause</Button>
        <Button variant="danger" onClick={() => act(() => api(`/runs/${run.id}/control/stop`, { method: "POST" }))}>Stop</Button>
        <Button onClick={() => { if (confirm("Restart discards (archives) all simulated data after the baseline. Continue?")) act(() => api(`/runs/${run.id}/control/restart`, { method: "POST" })); }}>Restart</Button>
        <Button disabled={run.status !== "completed"} onClick={() => act(() => api(`/runs/${run.id}/replay`, { method: "POST" }))} title="Re-execute from the recorded LLM outputs (no new generation)">Replay</Button>
        <Button onClick={() => act(() => api(`/runs/${run.id}/twin`, { method: "POST" }))} title="Same dyad, same events, independent sampling">New twin</Button>
        <Button onClick={() => act(() => api(`/runs/${run.id}/verify`))}>Verify integrity</Button>
      </>}>
      <ErrorBox error={err ?? run.error ?? undefined} />
      {verify !== undefined && <div className="mb-3"><JsonBlock value={verify} max={160} /></div>}
      <div className="grid gap-4 lg:grid-cols-2">
        <div>
          <div className="mb-2 text-xs font-medium text-ink-2">Checkpoints (one per simulated window; restore archives later data)</div>
          <Table maxHeight={260} columns={[
            { key: "sim_day", label: "Day", align: "right" }, { key: "sim_window", label: "Win", align: "right" },
            { key: "last_event_seq", label: "Event seq", align: "right" },
            { key: "id", label: "", render: (r) => <Button variant="ghost" onClick={() => { if (confirm(`Restore to day ${r.sim_day} window ${r.sim_window}?`)) act(() => api(`/runs/${run.id}/checkpoints/${r.id}/restore`, { method: "POST" })); }}>Restore</Button> },
          ]} rows={(cps ?? []) as unknown as Record<string, unknown>[]} />
        </div>
        <div className="space-y-2 text-xs">
          <div>Status: <StatusBadge status={run.status} /> · day {run.current_day} / {run.duration_days} · {pct(run.progress)}</div>
          <div>Provenance: <b>{run.data_provenance}</b> · mode {run.mode}</div>
          <div>Agents: {run.agents.map((a) => `${a.role}: ${a.name} (${a.style})`).join(" · ")}</div>
          <div className="flex items-center gap-2 pt-2">
            <span>Manual budget override (USD)</span>
            <input value={override} onChange={(e) => setOverride(e.target.value)} className="w-24 rounded-md border border-line bg-surface px-2 py-1" />
            <Button onClick={() => act(() => api(`/runs/${run.id}/budget-override`, { method: "PUT", json: { usd: override === "" ? null : Number(override) } }))}>Set</Button>
          </div>
        </div>
      </div>
    </Card>
  );
}

export default function RunsPage() {
  const { current } = useExperiment();
  const { data: runs, error, loading, reload } = useRuns(4000);
  const { data: costs } = useApi<Costs>(current ? `/costs${qs({ experiment_id: current.id })}` : null, { poll: 6000 });
  const [sel, setSel] = useState<string>();
  if (!current) return <><PageHeader title="Runs & costs" /><NoExperiment /></>;
  const selected = runs?.find((r) => r.id === sel);
  return (
    <div className="space-y-5">
      <PageHeader title="Runs & costs" subtitle="Monitoring never alters agent behaviour. Runs pause automatically at budget ceilings and on circuit-breaker trips. Resuming continues from the last window checkpoint." />
      <ErrorBox error={error} />
      {costs && (
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4 xl:grid-cols-7">
          <StatTile label="Total cost" value={usd(costs.total_usd)} sub={costs.budget_usd !== undefined ? `of ${usd(costs.budget_usd)} (${pct(costs.budget_used_share)})` : undefined} />
          <StatTile label="Cost / dyad-day" value={usd(costs.cost_per_dyad_day)} />
          <StatTile label="Est. remaining" value={usd(costs.estimated_remaining_usd)} />
          <StatTile label="LLM calls" value={fmt(costs.calls)} sub={`${costs.failed_calls} failed`} />
          <StatTile label="Failed-call cost" value={usd(costs.failed_cost_usd)} />
          <StatTile label="Tokens in / out" value={<span className="text-base">{fmt(costs.tokens.input)} / {fmt(costs.tokens.output)}</span>} />
          <StatTile label="Mean latency" value={`${fmt(costs.mean_latency_ms, 1)} ms`} />
        </div>
      )}
      <Card title="Dyad runs" subtitle="Click a run for controls, checkpoints and integrity verification">
        {loading && !runs ? <Loading /> : (
          <Table maxHeight={420} onRowClick={(r) => setSel(r.id as string)} columns={[
            { key: "dyad_code", label: "Dyad", render: (r) => <span className={r.id === sel ? "font-semibold" : ""}>{String(r.dyad_code)}{r.twin_index ? ` · t${r.twin_index}` : ""}</span> },
            { key: "condition", label: "Condition", render: (r) => CONDITION_SHORT[r.condition as string] },
            { key: "orientation", label: "Orient." },
            { key: "status", label: "Status", render: (r) => <StatusBadge status={r.status as string} /> },
            { key: "progress", label: "Progress", render: (r) => (
              <div className="flex items-center gap-2"><div className="h-1.5 w-24 rounded bg-surface-2"><div className="h-1.5 rounded bg-accent" style={{ width: pct(r.progress as number) }} /></div><span className="tabular">{pct(r.progress as number)}</span></div>) },
            { key: "messages", label: "Messages", align: "right" },
            { key: "cost_usd", label: "Cost", align: "right", render: (r) => usd(r.cost_usd as number) },
            { key: "id", label: "Run", render: (r) => <span className="font-mono text-muted">{short(r.id as string)}</span> },
          ]} rows={(runs ?? []) as unknown as Record<string, unknown>[]} />
        )}
      </Card>
      {selected && <RunDetail run={selected} onChange={reload} />}
      {costs && (
        <div className="grid gap-4 xl:grid-cols-3">
          <Card title="Cost by simulated day">
            <SeriesLineChart digits={4} data={Object.entries(costs.by_sim_day).map(([d, v]) => ({ day: Number(d), cost: v })).filter((r) => r.day >= 0).sort((a, b) => a.day - b.day)}
              series={[{ key: "cost", label: "USD", color: "var(--s1)" }]} />
          </Card>
          <Card title="Cost & calls by task">
            <Table columns={[{ key: "purpose", label: "Task" }, { key: "calls", label: "Calls", align: "right" }, { key: "cost", label: "Cost", align: "right", render: (r) => usd(r.cost as number) }]}
              rows={Object.entries(costs.calls_by_purpose).map(([k, n]) => ({ id: k, purpose: k, calls: n, cost: costs.by_purpose[k] ?? 0 }))} />
          </Card>
          <Card title="Cost by model">
            <Table columns={[{ key: "model", label: "Model" }, { key: "cost", label: "Cost", align: "right", render: (r) => usd(r.cost as number) }]}
              rows={Object.entries(costs.by_model).map(([k, v]) => ({ id: k, model: k, cost: v }))} />
          </Card>
        </div>
      )}
    </div>
  );
}
