"use client";
import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { HBars, RadarProfile, SeriesLineChart } from "@/components/charts";
import { RunPicker, useQueryState, useRuns } from "@/components/pickers";
import { Badge, Card, ErrorBox, Loading, NoExperiment, PageHeader, Select, StatusBadge, Table } from "@/components/ui";
import { useApi } from "@/lib/api";
import { CONDITION_SHORT, ROLE_COLOR } from "@/lib/colors";
import { useExperiment } from "@/lib/experiment";
import { fmt, title, WINDOWS } from "@/lib/format";

type DyadDetail = {
  id: string; code: string; condition_code: string; condition_label: string; orientation: string; block_index: number;
  persona_pair_id: string; gender_composition: string; probe_target_role: string | null;
  agents: { id: string; role: string; name: string; age: number; gender: string; attachment_style: string;
    attachment_latent: Record<string, number>; attachment_params: Record<string, number>; personality: Record<string, number>; occupation: string }[];
};
type Metrics = { dyad: Record<string, number | null>; agents: Record<string, Record<string, number | null>> };
type TL = { items: { kind: string; day: number; window: number; label: string; id: string; agent_id?: string; status?: string; basis?: string }[]; agents: Record<string, string> };
type RelSeries = { series: Record<string, Record<string, number>[]>; agents: Record<string, string> };

const BIG5 = ["openness", "conscientiousness", "extraversion", "agreeableness", "neuroticism", "empathy", "humor", "curiosity", "disclosure_tendency", "independence"];
const KEY_METRICS: [string, string][] = [["episodes", "Episodes"], ["messages", "Messages"], ["sync_episodes", "Synchronous episodes"],
  ["active_days", "Active days"], ["longest_gap_days", "Longest gap (days)"], ["initiation_asymmetry", "Initiation asymmetry"],
  ["reciprocity_index", "Reciprocity index"], ["conflict_count", "Conflicts"], ["repair_rate", "Repair rate"],
  ["activities_completed", "Activities completed"], ["reunion_latency_windows", "Reunion latency (windows)"], ["lsm", "Language style matching"]];

export default function DyadExplorer() {
  const { current } = useExperiment();
  const { data: runs } = useRuns();
  const [runId, setRunId] = useQueryState("run");
  const [condFilter, setCond] = useState<string>("all");
  useEffect(() => {
    if (!runs?.length || runId) return;
    const p = new URLSearchParams(window.location.search);
    const code = p.get("code"); const cond = p.get("condition");
    if (cond) setCond(cond);
    const m = runs.find((r) => (code && r.dyad_code === code) || (cond && r.condition === cond));
    if (m) setRunId(m.id);
  }, [runs, runId, setRunId]);
  const run = runs?.find((r) => r.id === runId);
  const { data: dyad, error } = useApi<DyadDetail>(run ? `/dyads/${run.dyad_id}` : null);
  const { data: metrics } = useApi<Metrics>(runId ? `/runs/${runId}/metrics` : null);
  const { data: tl } = useApi<TL>(runId ? `/runs/${runId}/timeline` : null);
  const { data: rel } = useApi<RelSeries>(runId ? `/runs/${runId}/relationship` : null);
  const { data: daily } = useApi<{ day: number; agent_id: string | null; value: number; metric: string }[]>(runId ? `/runs/${runId}/daily-metrics?metric=messages_sent,messages` : null);
  const { data: retr } = useApi<{ total: number }>(run ? `/agents/${run.agents[0].id}/retrievals?run_id=${runId}&page_size=1` : null);

  const [A, B] = dyad?.agents ?? [];
  const activity = useMemo(() => {
    if (!daily || !A || !B) return [];
    const by = new Map<number, Record<string, number>>();
    for (const d of daily) {
      if (d.metric !== "messages_sent") continue;
      const row = by.get(d.day) ?? { day: d.day };
      row[d.agent_id === A.id ? "A" : "B"] = d.value;
      by.set(d.day, row);
    }
    return [...by.values()].sort((a, b) => a.day - b.day);
  }, [daily, A, B]);
  const relRows = useMemo(() => {
    if (!rel || !A || !B) return [];
    const a = rel.series[`engine_subjective:${A.id}`] ?? [];
    const b = rel.series[`engine_subjective:${B.id}`] ?? [];
    const bDay = new Map(b.map((x) => [x.day, x]));
    return a.filter((x) => x.day >= 1).map((x) => ({ day: x.day, A: x.perceived_closeness, B: bDay.get(x.day)?.perceived_closeness }));
  }, [rel, A, B]);

  if (!current) return <><PageHeader title="Dyad explorer" /><NoExperiment /></>;
  const filtered = (runs ?? []).filter((r) => condFilter === "all" || r.condition === condFilter);
  return (
    <div className="space-y-5">
      <PageHeader title="Dyad explorer" subtitle="Profiles, configuration, timeline, interaction activity, relationship trajectories, memory activity, milestones, conflicts and activities for one dyad run."
        actions={<>
          <Select label="Condition" value={condFilter} onChange={setCond} options={[{ value: "all", label: "All" }, ...current.conditions.map((c) => ({ value: c, label: CONDITION_SHORT[c] }))]} />
          <RunPicker value={runId} onChange={setRunId} />
        </>} />
      <Card title="Dyads in this experiment">
        <Table maxHeight={200} onRowClick={(r) => setRunId(r.id as string)} columns={[
          { key: "dyad_code", label: "Dyad", render: (r) => <span className={r.id === runId ? "font-semibold" : ""}>{String(r.dyad_code)}</span> },
          { key: "condition", label: "Condition", render: (r) => CONDITION_SHORT[r.condition as string] },
          { key: "agents", label: "Agents", render: (r) => (r.agents as { name: string; style: string }[]).map((a) => `${a.name} (${a.style})`).join(" · ") },
          { key: "status", label: "Status", render: (r) => <StatusBadge status={r.status as string} /> },
          { key: "messages", label: "Msgs", align: "right" },
        ]} rows={filtered as unknown as Record<string, unknown>[]} />
      </Card>
      <ErrorBox error={error} />
      {!dyad ? <Loading /> : (
        <>
          <div className="grid gap-4 lg:grid-cols-2">
            {[A, B].map((ag) => ag && (
              <Card key={ag.id} title={<span>{ag.role === "A" ? "Agent A" : "Agent B"} · {ag.name}</span>}
                subtitle={`${ag.age}, ${ag.gender} · ${ag.occupation}`} actions={<Link href={`/agents?id=${ag.id}&run=${runId}`} className="text-xs text-accent hover:underline">Agent explorer →</Link>}>
                <div className="flex flex-wrap gap-2 text-xs">
                  <Badge tone="accent">configuration: {ag.attachment_style}</Badge>
                  {ag.attachment_latent?.anxiety !== undefined && <Badge>anxiety {fmt(ag.attachment_latent.anxiety)} · avoidance {fmt(ag.attachment_latent.avoidance)}</Badge>}
                  {dyad.probe_target_role === ag.role && <Badge tone="warn">separation probe target</Badge>}
                </div>
              </Card>
            ))}
          </div>
          <div className="grid gap-4 xl:grid-cols-2">
            <Card title="Personality comparison" subtitle="Independently sampled; identical across conditions within a persona block">
              <RadarProfile data={BIG5.map((t) => ({ trait: title(t), A: A.personality[t], B: B.personality[t] }))}
                series={[{ key: "A", label: A.name, color: ROLE_COLOR.A }, { key: "B", label: B.name, color: ROLE_COLOR.B }]} />
            </Card>
            <Card title="Attachment parameters" subtitle="Research view only. Agents see behavioural descriptions, never these numbers.">
              <HBars data={Object.keys(A.attachment_params).map((k) => ({ name: k.replace(/_/g, " "), A: A.attachment_params[k], B: B.attachment_params[k] }))}
                series={[{ key: "A", label: A.name, color: ROLE_COLOR.A }, { key: "B", label: B.name, color: ROLE_COLOR.B }]} />
            </Card>
          </div>
          <div className="grid gap-4 xl:grid-cols-2">
            <Card title="Interaction activity" subtitle="Messages sent per day by each agent">
              <SeriesLineChart data={activity} series={[{ key: "A", label: A.name, color: ROLE_COLOR.A }, { key: "B", label: B.name, color: ROLE_COLOR.B }]} yLabel="messages" />
            </Card>
            <Card title="Perceived closeness (engine-subjective)" subtitle="Each agent's private model of the relationship. Process variable, not an outcome." actions={<Link href={`/relationships?run=${runId}`} className="text-xs text-accent hover:underline">All dimensions →</Link>}>
              <SeriesLineChart data={relRows} domain={[0, 1]} series={[{ key: "A", label: A.name, color: ROLE_COLOR.A }, { key: "B", label: B.name, color: ROLE_COLOR.B }]} />
            </Card>
          </div>
          <div className="grid gap-4 xl:grid-cols-3">
            <Card title="Key dyad metrics">
              <Table columns={[{ key: "label", label: "Metric" }, { key: "value", label: "Value", align: "right" }]}
                rows={KEY_METRICS.map(([k, l]) => ({ id: k, label: l, value: metrics?.dyad[k] ?? null }))} />
              <p className="mt-2 text-[11px] text-muted">Memory retrievals logged ({A.name}): {retr?.total ?? "…"}</p>
            </Card>
            <Card title="Milestones" subtitle="Behavioural or observer-coded, evidence-linked">
              <Table maxHeight={320} columns={[{ key: "day", label: "Day", align: "right" }, { key: "label", label: "Milestone" }, { key: "basis", label: "Basis" }]}
                rows={(tl?.items ?? []).filter((i) => i.kind === "milestone") as unknown as Record<string, unknown>[]} empty="No milestones detected" />
            </Card>
            <Card title="Conflict, activities & independent life">
              <Table maxHeight={320} columns={[{ key: "day", label: "Day", align: "right" }, { key: "window", label: "When", render: (r) => WINDOWS[r.window as number] },
                { key: "kind", label: "Kind" }, { key: "label", label: "Detail" }]}
                rows={(tl?.items ?? []).filter((i) => ["conflict", "repair", "activity", "independent", "life_event", "probe"].includes(i.kind)).slice(0, 200) as unknown as Record<string, unknown>[]} />
            </Card>
          </div>
          <Card title="Timeline" actions={<Link href={`/timeline?run=${runId}`} className="text-xs text-accent hover:underline">Interactive timeline →</Link>}>
            <Table maxHeight={300} columns={[{ key: "day", label: "Day", align: "right" }, { key: "window", label: "When", render: (r) => WINDOWS[r.window as number] },
              { key: "kind", label: "Kind" }, { key: "label", label: "Event", render: (r) => r.kind === "conversation"
                ? <Link className="text-accent hover:underline" href={`/conversations?conversation=${r.id}`}>{String(r.label)}</Link> : String(r.label) }]}
              rows={(tl?.items ?? []).filter((i) => i.kind !== "independent") as unknown as Record<string, unknown>[]} />
          </Card>
        </>
      )}
    </div>
  );
}
