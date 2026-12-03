"use client";
import { useRouter } from "next/navigation";
import { useMemo, useState } from "react";
import { DotIntervalPlot, SeriesLineChart } from "@/components/charts";
import { Card, ErrorBox, Loading, NoExperiment, PageHeader, Select, Table } from "@/components/ui";
import { qs, useApi } from "@/lib/api";
import { CONDITION_COLOR, CONDITION_SHORT, STYLE_COLOR, sortConditions } from "@/lib/colors";
import { useExperiment } from "@/lib/experiment";
import { fmt } from "@/lib/format";

type MetricDef = { name: string; category: string; level: string; window: string; definition: string; formula: string; unit: string; source: string; limitations: string; missing_policy: string };
type Compare = { metric: MetricDef; points: { run_id: string; dyad_code: string; condition: string; value: number | null; actor_style?: string; partner_style?: string; role?: string }[] };
type Daily = { by_condition: Record<string, { day: number; mean: number; sd: number | null; n: number }[]> };

const DAILY_FOR: Record<string, string> = { messages: "messages", episodes: "episodes", initiations: "initiations", disclosures: "disclosures",
  support_offers: "support_offers", independent_actions: "independent_actions", messages_sent: "messages_sent" };

export default function ComparePage() {
  const { current } = useExperiment();
  const router = useRouter();
  const { data: dict } = useApi<MetricDef[]>("/metrics/dictionary");
  const [metric, setMetric] = useState("initiation_asymmetry");
  const def = dict?.find((d) => d.name === metric);
  const agentLevel = def?.level === "agent";
  const { data, error, loading } = useApi<Compare>(current ? `/experiments/${current.id}/compare${qs({ metric, agent_level: agentLevel || undefined })}` : null);
  const dailyMetric = DAILY_FOR[metric] ?? (metric.startsWith("rel_") && metric.endsWith("_final") ? metric.replace("_final", "") : undefined);
  const { data: daily } = useApi<Daily>(current && dailyMetric ? `/experiments/${current.id}/daily${qs({ metric: dailyMetric })}` : null);
  const [groupBy, setGroupBy] = useState<"condition" | "actor" | "partner">("condition");
  const runMetrics = (dict ?? []).filter((d) => d.window !== "daily");
  const groups = useMemo(() => {
    if (!data) return [];
    const pts = data.points.filter((p) => p.value !== null);
    if (agentLevel && groupBy !== "condition") {
      const key = groupBy === "actor" ? "actor_style" : "partner_style";
      return ["secure", "anxious", "avoidant", "neutral"].map((s) => ({ key: s, label: `${groupBy} ${s}`, color: STYLE_COLOR[s],
        points: pts.filter((p) => p[key] === s).map((p) => ({ id: p.run_id, label: `${p.dyad_code} ${p.role ?? ""}`, value: p.value as number })) }))
        .filter((g) => g.points.length);
    }
    return sortConditions([...new Set(pts.map((p) => p.condition))]).map((c) => ({ key: c, label: CONDITION_SHORT[c] ?? c, color: CONDITION_COLOR[c],
      points: pts.filter((p) => p.condition === c).map((p) => ({ id: p.run_id, label: `${p.dyad_code}${p.role ? ` · ${p.role}` : ""}`, value: p.value as number })) }));
  }, [data, agentLevel, groupBy]);
  const trajRows = useMemo(() => {
    if (!daily) return [];
    const rows = new Map<number, Record<string, unknown>>();
    for (const [c, arr] of Object.entries(daily.by_condition)) for (const r of arr) {
      const row = rows.get(r.day) ?? { day: r.day };
      row[c] = r.mean;
      if (r.sd !== null && r.n > 1) { const h = (1.96 * r.sd) / Math.sqrt(r.n); row[`${c}__band`] = [r.mean - h, r.mean + h]; }
      rows.set(r.day, row);
    }
    return [...rows.values()].sort((a, b) => (a.day as number) - (b.day as number));
  }, [daily]);
  if (!current) return <><PageHeader title="Condition comparison" /><NoExperiment /></>;
  const conds = sortConditions(Object.keys(daily?.by_condition ?? {}));
  return (
    <div className="space-y-5">
      <PageHeader title="Condition comparison" subtitle="Distributions, not just means. Each dot is a dyad (or an agent, for agent-level metrics). Black marks show the mean ± 95% CI across dyads. Click a dot to open its dyad."
        actions={<>
          <Select label="Metric" value={metric} onChange={setMetric} options={runMetrics.map((d) => ({ value: d.name, label: `${d.category} · ${d.name}` }))} />
          {agentLevel && <Select label="Group by" value={groupBy} onChange={(v) => setGroupBy(v as typeof groupBy)} options={[{ value: "condition", label: "condition" }, { value: "actor", label: "actor style (APIM)" }, { value: "partner", label: "partner style (APIM)" }]} />}
        </>} />
      <ErrorBox error={error} />
      {def && (
        <Card title={def.name} subtitle={`${def.level}-level · ${def.unit} · source: ${def.source}`}>
          <p className="text-xs text-ink">{def.definition}</p>
          <p className="mt-1 font-mono text-[11px] text-ink-2">{def.formula}</p>
          {def.limitations && <p className="mt-1 text-[11px] text-ink-2">Limitation: {def.limitations}</p>}
          <p className="mt-1 text-[11px] text-muted">Missing data: {def.missing_policy}</p>
        </Card>
      )}
      <div className="grid gap-4 xl:grid-cols-2">
        <Card title="Distribution by group">
          {loading && !data ? <Loading /> : <DotIntervalPlot groups={groups} yLabel={metric} onPointClick={(rid) => router.push(`/dyads?run=${rid}`)} />}
        </Card>
        <Card title="Trajectory by condition" subtitle={dailyMetric ? `Daily ${dailyMetric}: condition mean with 95% band across dyads` : "No daily series for this metric"}>
          {dailyMetric ? <SeriesLineChart data={trajRows} series={conds.map((c) => ({ key: c, label: CONDITION_SHORT[c], color: CONDITION_COLOR[c] }))} /> : <p className="text-xs text-muted">Pick a count or relationship metric to see its daily trajectory.</p>}
        </Card>
      </div>
      <Card title="Table view">
        <Table maxHeight={360} columns={[{ key: "label", label: "Group" }, { key: "n", label: "n", align: "right" }, { key: "mean", label: "Mean", align: "right" },
          { key: "median", label: "Median", align: "right" }, { key: "sd", label: "SD", align: "right" }, { key: "min", label: "Min", align: "right" }, { key: "max", label: "Max", align: "right" }]}
          rows={groups.map((g) => {
            const v = g.points.map((p) => p.value).sort((a, b) => a - b);
            const mean = v.reduce((a, b) => a + b, 0) / (v.length || 1);
            const sd = v.length > 1 ? Math.sqrt(v.reduce((a, b) => a + (b - mean) ** 2, 0) / (v.length - 1)) : null;
            return { id: g.key, label: g.label, n: v.length, mean: v.length ? mean : null, median: v.length ? v[Math.floor(v.length / 2)] : null, sd, min: v[0] ?? null, max: v[v.length - 1] ?? null };
          })} />
        <p className="mt-2 text-[11px] text-muted">Values: {fmt(data?.points.length ?? 0)} observations. Pilot-scale comparisons are descriptive. See Statistical analysis for uncertainty, tiers and multiplicity.</p>
      </Card>
    </div>
  );
}
