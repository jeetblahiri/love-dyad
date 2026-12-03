"use client";
import { useMemo, useState } from "react";
import { SeriesLineChart } from "@/components/charts";
import { RunPicker, useQueryState, useRuns } from "@/components/pickers";
import { Card, ErrorBox, Loading, NoExperiment, PageHeader, Select, Table } from "@/components/ui";
import { useApi } from "@/lib/api";
import { ROLE_COLOR } from "@/lib/colors";
import { useExperiment } from "@/lib/experiment";
import { fmt, title } from "@/lib/format";

type Rel = { agents: Record<string, string>; series: Record<string, ({ day: number; window: number } & Record<string, number>)[]>; channels: Record<string, string> };

const DIMS = ["trust", "intimacy", "affection", "comfort", "reciprocity", "uncertainty", "stability", "satisfaction", "commitment",
  "perceived_closeness", "interest", "conflict", "resentment", "respect", "perceived_availability", "importance"];
const SELF_MAP: Record<string, string> = {
  trust: "relationship_evaluation.trust", affection: "relationship_evaluation.affection", uncertainty: "relationship_evaluation.uncertainty",
  satisfaction: "relationship_evaluation.satisfaction", commitment: "relationship_evaluation.commitment", perceived_closeness: "relationship_evaluation.closeness",
  conflict: "relationship_evaluation.conflict", importance: "relationship_evaluation.importance",
};
const OBS_MAP: Record<string, string> = { intimacy: "intimacy", conflict: "conflict", stability: "stability", reciprocity: "reciprocity", affection: "warmth" };
const SMALL = ["trust", "intimacy", "affection", "comfort", "uncertainty", "reciprocity", "stability", "satisfaction"];

export default function RelationshipsPage() {
  const { current } = useExperiment();
  const { data: runs } = useRuns();
  const [runId, setRunId] = useQueryState("run");
  const [dim, setDim] = useState("perceived_closeness");
  const { data, error, loading } = useApi<Rel>(runId ? `/runs/${runId}/relationship` : null);
  const run = runs?.find((r) => r.id === runId);
  const A = run?.agents.find((a) => a.role === "A");
  const B = run?.agents.find((a) => a.role === "B");

  const build = useMemo(() => (d: string) => {
    if (!data || !A || !B) return [] as Record<string, unknown>[];
    const rows = new Map<number, Record<string, unknown>>();
    const put = (day: number, k: string, v: number | undefined) => {
      if (v === undefined || v === null) return;
      const r = rows.get(day) ?? { day };
      r[k] = v;
      rows.set(day, r);
    };
    for (const x of data.series[`engine_subjective:${A.id}`] ?? []) if (x.day >= 1) put(x.day, "A", x[d]);
    for (const x of data.series[`engine_subjective:${B.id}`] ?? []) if (x.day >= 1) put(x.day, "B", x[d]);
    if (SELF_MAP[d]) {
      for (const x of data.series[`self_report:${A.id}`] ?? []) put(x.day, "A_self", x[SELF_MAP[d]]);
      for (const x of data.series[`self_report:${B.id}`] ?? []) put(x.day, "B_self", x[SELF_MAP[d]]);
    }
    if (OBS_MAP[d]) for (const x of data.series["observer:observer"] ?? []) put(x.day, "observer", x[OBS_MAP[d]]);
    for (const r of rows.values()) if (typeof r.A === "number" && typeof r.B === "number") r.divergence = Math.abs((r.A as number) - (r.B as number));
    return [...rows.values()].sort((a, b) => (a.day as number) - (b.day as number));
  }, [data, A, B]);

  if (!current) return <><PageHeader title="Relationship analytics" /><NoExperiment /></>;
  const rows = build(dim);
  const series = A && B ? [
    { key: "A", label: `${A.name} (engine-subjective)`, color: ROLE_COLOR.A },
    { key: "B", label: `${B.name} (engine-subjective)`, color: ROLE_COLOR.B },
    ...(SELF_MAP[dim] ? [{ key: "A_self", label: `${A.name} self-report`, color: ROLE_COLOR.A, dashed: true }, { key: "B_self", label: `${B.name} self-report`, color: ROLE_COLOR.B, dashed: true }] : []),
    ...(OBS_MAP[dim] ? [{ key: "observer", label: `Observer (${OBS_MAP[dim]}, Channel C)`, color: ROLE_COLOR.observer, dashed: true }] : []),
  ] : [];
  return (
    <div className="space-y-5">
      <PageHeader title="Relationship analytics" subtitle="Three representations stay strictly separate: each agent's engine-subjective model (process variable), non-reactive self-reports (Channel B, rescaled 0–1) and the blind observer's estimate from observable behaviour (Channel C)."
        actions={<><Select label="Dimension" value={dim} onChange={setDim} options={DIMS.map((d) => ({ value: d, label: title(d) }))} /><RunPicker value={runId} onChange={setRunId} /></>} />
      <ErrorBox error={error} />
      {loading && !data ? <Loading /> : data && A && B && (
        <>
          <div className="grid gap-4 xl:grid-cols-3">
            <Card title={`${title(dim)}: A vs B vs observer`} className="xl:col-span-2" subtitle="Solid lines: engine-subjective. Dashed: self-report and observer. All on one 0–1 axis.">
              <SeriesLineChart data={rows} domain={[0, 1]} series={series} height={300} />
            </Card>
            <Card title="Relationship divergence" subtitle={`|A − B| on ${title(dim)} (engine-subjective)`}>
              <SeriesLineChart data={rows} domain={[0, 1]} series={[{ key: "divergence", label: "|A − B|", color: "var(--s7)" }]} height={300} />
            </Card>
          </div>
          <Card title="Small multiples" subtitle="Engine-subjective trajectories for both agents across dimensions (one axis each, 0–1)">
            <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
              {SMALL.map((d) => (
                <div key={d}>
                  <div className="mb-1 text-xs font-medium text-ink-2">{title(d)}</div>
                  <SeriesLineChart height={150} domain={[0, 1]} data={build(d)} series={[{ key: "A", label: A.name, color: ROLE_COLOR.A }, { key: "B", label: B.name, color: ROLE_COLOR.B }]} />
                </div>
              ))}
            </div>
          </Card>
          <Card title="Table view" subtitle={`${title(dim)} by day (accessible alternative to the charts)`}>
            <Table maxHeight={300} columns={[{ key: "day", label: "Day", align: "right" }, ...series.map((s) => ({ key: s.key, label: s.label, align: "right" as const, render: (r: Record<string, unknown>) => fmt(r[s.key] as number, 3) })),
              { key: "divergence", label: "|A−B|", align: "right" as const, render: (r: Record<string, unknown>) => fmt(r.divergence as number, 3) }]} rows={rows} />
          </Card>
          <Card title="Channel definitions">
            <ul className="list-disc pl-4 text-xs text-ink-2">{Object.entries(data.channels).map(([k, v]) => <li key={k}><b>{k}</b>: {v}</li>)}</ul>
          </Card>
        </>
      )}
    </div>
  );
}
