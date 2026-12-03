"use client";
import { useRouter } from "next/navigation";
import { useMemo } from "react";
import { DotIntervalPlot, Heatmap, SeriesLineChart } from "@/components/charts";
import { Card, ErrorBox, Loading, NoExperiment, PageHeader, StatTile, StatusBadge, Table } from "@/components/ui";
import { useApi } from "@/lib/api";
import { CONDITION_COLOR, CONDITION_SHORT, sortConditions } from "@/lib/colors";
import { useExperiment } from "@/lib/experiment";
import { fmt, usd } from "@/lib/format";

type Overview = {
  experiment: { code: string; name: string; mode: string; status: string };
  totals: { runs: number; dyads: number; completed: number; active: number; sim_days: number; interactions: number; messages: number; cost_usd: number };
  provenance: string[]; condition_distribution: Record<string, number>; run_status: Record<string, number>;
  activity_by_day: Record<string, number>[]; cost_by_day: { day: number; cost_usd: number }[];
  initiation_asymmetry: Record<string, { value: number | null; condition: string }>; heatmap: Record<string, Record<string, number>>;
};

export default function OverviewPage() {
  const { current, experiments } = useExperiment();
  const router = useRouter();
  const { data, error, loading } = useApi<Overview>(current ? `/experiments/${current.id}/overview` : null, { poll: 5000 });
  const conds = useMemo(() => sortConditions(Object.keys(data?.condition_distribution ?? {})), [data]);
  if (!current) return <><PageHeader title="Research overview" /><NoExperiment /></>;
  return (
    <div className="space-y-5">
      <PageHeader title="Research overview" subtitle={`${current.code} · ${current.name}. Cross-experiment summary and live status of the selected experiment. Click a heatmap cell or dot to drill into its dyad.`} />
      <ErrorBox error={error} />
      {loading && !data && <Loading />}
      {data && (
        <>
          <div className="grid grid-cols-2 gap-3 md:grid-cols-4 xl:grid-cols-8">
            <StatTile label="Experiments" value={experiments.length} sub={`${experiments.filter((e) => e.status === "running").length} running`} />
            <StatTile label="Dyads" value={data.totals.dyads} sub={`${data.totals.runs} runs`} />
            <StatTile label="Completed runs" value={data.totals.completed} sub={`${data.totals.active} active`} />
            <StatTile label="Simulated days" value={fmt(data.totals.sim_days)} />
            <StatTile label="Interactions" value={fmt(data.totals.interactions)} sub="episodes with ≥1 message" />
            <StatTile label="Messages" value={fmt(data.totals.messages)} />
            <StatTile label="LLM cost" value={usd(data.totals.cost_usd)} />
            <StatTile label="Provenance" value={<span className="text-sm">{data.provenance.join(", ") || "—"}</span>} />
          </div>
          <div className="grid gap-4 xl:grid-cols-2">
            <Card title="Interaction activity over time" subtitle="Mean messages per dyad per day, by condition">
              <SeriesLineChart data={data.activity_by_day} yLabel="messages / dyad"
                series={conds.map((c) => ({ key: c, label: CONDITION_SHORT[c] ?? c, color: CONDITION_COLOR[c] }))} />
            </Card>
            <Card title="Initiation asymmetry by dyad" subtitle="|init_A − init_B| / (init_A + init_B). 0 = balanced, 1 = one-sided. Dots are dyads; black is the condition mean ± 95% CI.">
              <DotIntervalPlot yLabel="initiation asymmetry"
                groups={conds.map((c) => ({
                  key: c, label: CONDITION_SHORT[c] ?? c, color: CONDITION_COLOR[c],
                  points: Object.entries(data.initiation_asymmetry).filter(([, v]) => v.condition === c && v.value !== null)
                    .map(([code, v]) => ({ id: code, label: code, value: v.value as number })),
                }))}
                onPointClick={(code) => router.push(`/dyads?code=${encodeURIComponent(code)}`)} />
            </Card>
          </div>
          <Card title="Activity heatmap" subtitle="Messages per day for every dyad run (single-hue sequential scale)">
            <Heatmap days={current.duration_days}
              rows={Object.entries(data.heatmap).sort(([a], [b]) => a.localeCompare(b)).map(([k, v]) => ({ key: k, label: k, values: v }))}
              onCellClick={(row, day) => router.push(`/timeline?code=${encodeURIComponent(row.split("·")[0])}&day=${day}`)} />
          </Card>
          <div className="grid gap-4 xl:grid-cols-2">
            <Card title="Cost over simulated time" subtitle="LLM spend per simulated day (all runs)">
              <SeriesLineChart data={data.cost_by_day} series={[{ key: "cost_usd", label: "Cost (USD)", color: "var(--s1)" }]} digits={4} yLabel="USD" />
            </Card>
            <Card title="Condition distribution & run status">
              <Table columns={[
                { key: "condition", label: "Condition", render: (r) => CONDITION_SHORT[r.condition as string] ?? String(r.condition) },
                { key: "runs", label: "Runs", align: "right" },
              ]} rows={conds.map((c) => ({ id: c, condition: c, runs: data.condition_distribution[c] }))} />
              <div className="mt-3 flex flex-wrap gap-2">
                {Object.entries(data.run_status).map(([s, n]) => <span key={s} className="text-xs"><StatusBadge status={s} /> {n}</span>)}
              </div>
            </Card>
          </div>
        </>
      )}
    </div>
  );
}
