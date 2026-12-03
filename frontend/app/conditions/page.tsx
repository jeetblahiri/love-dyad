"use client";
import Link from "next/link";
import { SeriesLineChart } from "@/components/charts";
import { Card, ErrorBox, Loading, NoExperiment, PageHeader, StatusBadge, Swatch } from "@/components/ui";
import { useApi } from "@/lib/api";
import { CONDITION_COLOR } from "@/lib/colors";
import { useExperiment } from "@/lib/experiment";

type Cond = {
  condition: string; label: string; styles: [string, string]; replications: number; dyads: number; runs: number; active_runs: number;
  status: Record<string, number>; interactions: number; messages: number; avg_trajectory: { day: number; messages: number }[];
  dyad_ids: string[];
};

export default function ConditionsPage() {
  const { current } = useExperiment();
  const { data, error, loading } = useApi<Cond[]>(current ? `/experiments/${current.id}/conditions` : null, { poll: 6000 });
  if (!current) return <><PageHeader title="Conditions" /><NoExperiment /></>;
  return (
    <div className="space-y-5">
      <PageHeader title="Conditions" subtitle="Six attachment pairings plus the neutral control (C0). Mixed pairs run in both A/B orientations. Each card's trajectory is the mean daily message count across its dyads." />
      <ErrorBox error={error} />
      {loading && !data && <Loading />}
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {data?.map((c) => (
          <Card key={c.condition} title={<span className="inline-flex items-center gap-2"><Swatch color={CONDITION_COLOR[c.condition]} shape="square" />{c.label}</span>}
            subtitle={`Agent A ${c.styles[0]} × Agent B ${c.styles[1]}`}
            actions={<Link className="text-xs text-accent hover:underline" href={`/dyads?condition=${c.condition}`}>Drill down →</Link>}>
            <div className="mb-3 grid grid-cols-4 gap-2 text-center text-xs">
              <div><div className="text-lg font-semibold tabular">{c.replications}</div><div className="text-ink-2">replications</div></div>
              <div><div className="text-lg font-semibold tabular">{c.dyads}</div><div className="text-ink-2">dyads</div></div>
              <div><div className="text-lg font-semibold tabular">{c.interactions}</div><div className="text-ink-2">interactions</div></div>
              <div><div className="text-lg font-semibold tabular">{c.messages}</div><div className="text-ink-2">messages</div></div>
            </div>
            <SeriesLineChart height={140} data={c.avg_trajectory} series={[{ key: "messages", label: "messages / dyad", color: CONDITION_COLOR[c.condition] }]} yLabel="msg" />
            <div className="mt-2 flex flex-wrap gap-2 text-xs">
              {Object.entries(c.status).map(([s, n]) => <span key={s}><StatusBadge status={s} /> {n}</span>)}
              {c.active_runs > 0 && <span className="text-ink-2">● {c.active_runs} active</span>}
            </div>
          </Card>
        ))}
      </div>
      <p className="text-xs text-muted">Pilot scale (1 block per condition) supports descriptive, feasibility-level inspection only. It is not evidence about condition effects.</p>
    </div>
  );
}
