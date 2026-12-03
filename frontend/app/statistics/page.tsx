"use client";
import { useState } from "react";
import { SeriesLineChart } from "@/components/charts";
import { Badge, Button, Card, Collapsible, Empty, ErrorBox, JsonBlock, Loading, NoExperiment, PageHeader, Select, Table, Tabs } from "@/components/ui";
import { api, useApi } from "@/lib/api";
import { CONDITION_COLOR, CONDITION_SHORT, sortConditions } from "@/lib/colors";
import { useExperiment } from "@/lib/experiment";
import { fmt } from "@/lib/format";

type Coef = { term: string; estimate: number; se: number | null; ci95: [number, number]; p: number | null; effect_type?: string };
type Model = { available: boolean; reason?: string; model?: string; formula?: string; coefficients?: Coef[]; converged?: boolean; n_agents?: number;
  n_dyad_runs?: number; n_obs?: number; n_groups?: number; icc_dyad?: number | null; warnings?: string[]; interpretation?: string; reference_condition?: string };
type Analysis = {
  tier: string; provenance: string[]; n_by_condition: Record<string, number>; n_runs: number; design: string; warnings: string[];
  descriptives: Record<string, Record<string, { n: number; mean?: number; median?: number; sd?: number | null; iqr?: number; ci95_t?: number[] | null; ci95_bootstrap?: number[] | null }>>;
  contrasts: { outcome: string; contrast: string; estimate?: number; ci95?: number[] | null; available: boolean; design?: string; hedges_g?: { g: number | null; ci95: number[] | null };
    cliffs_delta?: number | null; p_unadjusted: number | null; p_adjusted: number | null; adjustment: string }[];
  apim: Record<string, Model>; gee: Record<string, Model>; longitudinal: Record<string, Model>;
  time_to_event: Record<string, { events: number; n: number; kaplan_meier: Record<string, { time: number; survival: number }[]>; logrank: { available: boolean; chi2?: number; df?: number; p?: number }; cox: Model & { coefficients?: { term: string; hr: number; hr_ci95: number[]; p: number }[] } }>;
  trajectory_classification: { labels: Record<string, { condition: string; dyad_code: string; label: string; flags: string[]; confidence: number }> };
  power_planning: { note: string; curves: Record<string, { n_per_condition: number; power: number; expected_ci_halfwidth_sd_units: number | null }[]> };
};
type Stored = { id: string; created_at: string; tier: string; warnings: string[]; results: Analysis };

const TIER_TEXT: Record<string, string> = {
  descriptive: "Descriptive only: too few dyads per condition for inference.",
  exploratory: "Exploratory: estimates with uncertainty, not confirmatory evidence.",
  inferential: "Inferential: adequately sized but not pre-registered.",
  confirmatory: "Confirmatory: locked protocol and adequate sample size.",
};

function CoefTable({ m }: { m?: Model }) {
  if (!m) return null;
  if (!m.available) return <p className="text-xs text-ink-2">Not estimable: {m.reason}</p>;
  return (
    <div className="space-y-2">
      <p className="font-mono text-[11px] text-ink-2">{m.model} · {m.formula}</p>
      <div className="flex flex-wrap gap-2 text-[11px]">
        {m.converged !== undefined && <Badge tone={m.converged ? "neutral" : "warn"}>converged: {String(m.converged)}</Badge>}
        {m.n_agents !== undefined && <Badge>agents {m.n_agents} · dyad runs {m.n_dyad_runs}</Badge>}
        {m.n_obs !== undefined && <Badge>obs {m.n_obs} · groups {m.n_groups}</Badge>}
        {m.icc_dyad !== undefined && m.icc_dyad !== null && <Badge>ICC(dyad) {fmt(m.icc_dyad, 3)}</Badge>}
        {m.interpretation && <Badge>{m.interpretation}</Badge>}
      </div>
      <Table columns={[{ key: "term", label: "Term", render: (r) => <span className="font-mono text-[11px]">{String(r.term)}</span> },
        ...(m.coefficients?.[0]?.effect_type ? [{ key: "effect_type", label: "Effect" }] : []),
        { key: "estimate", label: "Estimate", align: "right" as const, render: (r: Record<string, unknown>) => fmt(r.estimate as number, 3) },
        { key: "ci95", label: "95% CI", align: "right" as const, render: (r: Record<string, unknown>) => { const c = r.ci95 as number[]; return `[${fmt(c[0], 3)}, ${fmt(c[1], 3)}]`; } },
        { key: "p", label: "p", align: "right" as const, render: (r: Record<string, unknown>) => fmt(r.p as number, 3) }]} rows={(m.coefficients ?? []) as unknown as Record<string, unknown>[]} />
      {!!m.warnings?.length && <Collapsible label={`${m.warnings.length} estimation warning(s)`}><JsonBlock value={m.warnings} max={140} /></Collapsible>}
    </div>
  );
}

export default function StatisticsPage() {
  const { current } = useExperiment();
  const { data: stored, error, loading, reload } = useApi<Stored>(current ? `/experiments/${current.id}/analysis` : null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string>();
  const [tab, setTab] = useState<"desc" | "apim" | "long" | "tte" | "traj" | "power">("desc");
  const [outcome, setOutcome] = useState("initiation_asymmetry");
  const [tteKey, setTte] = useState("first_contact");
  const r = stored?.results;
  if (!current) return <><PageHeader title="Statistical analysis" /><NoExperiment /></>;
  const runAnalysis = async () => {
    setBusy(true); setErr(undefined);
    try { await api(`/experiments/${current.id}/analysis`, { method: "POST", json: {} }); await reload(); }
    catch (e) { setErr(e instanceof Error ? e.message : String(e)); } finally { setBusy(false); }
  };
  const noAnalysis = error && "status" in error && (error as { status: number }).status === 404;
  return (
    <div className="space-y-5">
      <PageHeader title="Statistical analysis" subtitle="Dyad-level bootstrap (blocks resampled in the blocked design), effect sizes with CIs, APIM mixed models, GEE, longitudinal MLM, time-to-event and multiplicity correction. The experimental unit is the dyad run. Messages are never treated as independent."
        actions={<Button variant="primary" disabled={busy} onClick={runAnalysis}>{busy ? "Running…" : "Run analysis"}</Button>} />
      <ErrorBox error={err ?? (noAnalysis ? undefined : error)} />
      {noAnalysis && <Empty>No analysis has been run yet for this experiment. Click <b>Run analysis</b>.</Empty>}
      {loading && !stored && !noAnalysis && <Loading />}
      {r && (
        <>
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <Badge tone={r.tier === "descriptive" ? "warn" : "accent"}>tier: {r.tier}</Badge>
            <span className="text-ink-2">{TIER_TEXT[r.tier]}</span>
            <span className="text-ink-2">· design {r.design} · {r.n_runs} runs · n/condition {JSON.stringify(r.n_by_condition)} · {stored!.created_at.slice(0, 16)}</span>
          </div>
          {r.warnings.map((w) => <ErrorBox key={w} error={`⚠ ${w}`} />)}
          <Card>
            <Tabs value={tab} onChange={setTab} tabs={[{ id: "desc", label: "Descriptives & contrasts" }, { id: "apim", label: "APIM (actor/partner)" },
              { id: "long", label: "Longitudinal & counts" }, { id: "tte", label: "Time-to-event" }, { id: "traj", label: "Trajectories (exploratory)" }, { id: "power", label: "Power planning" }]} />
            <div className="mt-4 space-y-4">
              {tab === "desc" && (
                <>
                  <Select label="Outcome" value={outcome} onChange={setOutcome} options={Object.keys(r.descriptives).map((o) => ({ value: o, label: o }))} />
                  <Table columns={[{ key: "cond", label: "Condition", render: (x) => CONDITION_SHORT[x.cond as string] ?? String(x.cond) }, { key: "n", label: "n", align: "right" },
                    { key: "mean", label: "Mean", align: "right" }, { key: "median", label: "Median", align: "right" }, { key: "sd", label: "SD", align: "right" }, { key: "iqr", label: "IQR", align: "right" },
                    { key: "boot", label: "95% CI (bootstrap)", align: "right", render: (x) => (x.boot ? `[${fmt((x.boot as number[])[0])}, ${fmt((x.boot as number[])[1])}]` : "—") }]}
                    rows={sortConditions(Object.keys(r.descriptives[outcome] ?? {})).map((c) => { const d = r.descriptives[outcome][c]; return { id: c, cond: c, n: d.n, mean: d.mean ?? null, median: d.median ?? null, sd: d.sd ?? null, iqr: d.iqr ?? null, boot: d.ci95_bootstrap }; })} />
                  <div className="text-xs font-medium text-ink-2">Contrasts vs reference (adjustment: {r.contrasts[0]?.adjustment})</div>
                  <Table maxHeight={380} columns={[{ key: "outcome", label: "Outcome" }, { key: "contrast", label: "Contrast" },
                    { key: "estimate", label: "Δ", align: "right", render: (x) => fmt(x.estimate as number, 3) },
                    { key: "ci95", label: "95% CI", align: "right", render: (x) => (x.ci95 ? `[${fmt((x.ci95 as number[])[0], 3)}, ${fmt((x.ci95 as number[])[1], 3)}]` : "—") },
                    { key: "g", label: "Hedges g [CI]", align: "right", render: (x) => { const g = x.hedges_g as { g: number | null; ci95: number[] | null } | undefined; return g?.g === null || !g ? "—" : `${fmt(g.g)} [${fmt(g.ci95?.[0])}, ${fmt(g.ci95?.[1])}]`; } },
                    { key: "cliffs_delta", label: "Cliff δ", align: "right", render: (x) => fmt(x.cliffs_delta as number) },
                    { key: "p_adjusted", label: "p adj.", align: "right", render: (x) => fmt(x.p_adjusted as number, 3) }, { key: "design", label: "Design" }]}
                    rows={r.contrasts.filter((c) => c.outcome === outcome || outcome === "") as unknown as Record<string, unknown>[]} />
                </>
              )}
              {tab === "apim" && (
                <>
                  <p className="text-xs text-ink-2">Actor–Partner Interdependence Model (Kenny, Kashy &amp; Cook, 2006): agent-level outcome ~ actor configuration + partner configuration (+ interaction when cells allow) + personality covariates + role, with a random intercept per dyad run. The neutral control is analysed separately.</p>
                  {Object.entries(r.apim).map(([o, m]) => <Card key={o} title={o}><CoefTable m={m} /></Card>)}
                </>
              )}
              {tab === "long" && (
                <>
                  {Object.entries(r.longitudinal).map(([o, m]) => <Card key={o} title={`Longitudinal MLM · ${o}`}><CoefTable m={m} /></Card>)}
                  {Object.entries(r.gee).map(([o, m]) => <Card key={o} title={`GEE · ${o}`}><CoefTable m={m} /></Card>)}
                </>
              )}
              {tab === "tte" && (() => {
                const t = r.time_to_event[tteKey];
                const kmConds = sortConditions(Object.keys(t?.kaplan_meier ?? {}));
                const days = new Map<number, Record<string, unknown>>();
                for (const c of kmConds) {
                  let last = 1;
                  const steps = t.kaplan_meier[c];
                  for (let d = 0; d <= current.duration_days; d++) {
                    for (const s of steps) if (s.time <= d) last = s.survival;
                    const row = days.get(d) ?? { day: d }; row[c] = last; days.set(d, row);
                    last = 1;
                  }
                }
                return (
                  <>
                    <Select label="Event" value={tteKey} onChange={setTte} options={Object.keys(r.time_to_event).map((k) => ({ value: k, label: `${k} (${r.time_to_event[k].events}/${r.time_to_event[k].n})` }))} />
                    <SeriesLineChart step data={[...days.values()]} domain={[0, 1]} yLabel="P(no event yet)" series={kmConds.map((c) => ({ key: c, label: CONDITION_SHORT[c], color: CONDITION_COLOR[c] }))} />
                    <p className="text-xs text-ink-2">Kaplan–Meier curves, right-censored at the run end. Log-rank: {t.logrank.available ? `χ²=${fmt(t.logrank.chi2)}, df=${t.logrank.df}, p=${fmt(t.logrank.p, 3)}` : "not available"}.</p>
                    <Card title="Cox proportional hazards">{t.cox.available ? <Table columns={[{ key: "term", label: "Condition vs ref" }, { key: "hr", label: "HR", align: "right" },
                      { key: "hr_ci95", label: "95% CI", align: "right", render: (x) => `[${fmt((x.hr_ci95 as number[])[0])}, ${fmt((x.hr_ci95 as number[])[1])}]` }, { key: "p", label: "p", align: "right", render: (x) => fmt(x.p as number, 3) }]}
                      rows={(t.cox.coefficients ?? []) as unknown as Record<string, unknown>[]} /> : <p className="text-xs text-ink-2">Not estimable: {t.cox.reason}</p>}</Card>
                  </>
                );
              })()}
              {tab === "traj" && (
                <>
                  <p className="text-xs text-ink-2">Rule-based descriptive labels (v1). They are exploratory, never targets, and never fed back to agents. Confidence is the distance of the deciding statistic from its threshold.</p>
                  <Table columns={[{ key: "dyad_code", label: "Dyad" }, { key: "condition", label: "Condition", render: (x) => CONDITION_SHORT[x.condition as string] },
                    { key: "label", label: "Label" }, { key: "flags", label: "Flags", render: (x) => (x.flags as string[]).join(", ") || "—" }, { key: "confidence", label: "Confidence", align: "right" }]}
                    rows={Object.entries(r.trajectory_classification.labels).map(([id, v]) => ({ id, ...v }))} />
                </>
              )}
              {tab === "power" && (
                <>
                  <p className="text-xs text-ink-2">{r.power_planning.note} Use pilot variance estimates to choose the number of blocks for the confirmatory study.</p>
                  <SeriesLineChart x="n" xLabel="n per condition" domain={[0, 1]} yLabel="power"
                    data={(r.power_planning.curves["d=0.5"] ?? []).map((p, i) => ({ n: p.n_per_condition, "d=0.5": p.power, "d=0.8": r.power_planning.curves["d=0.8"]?.[i]?.power }))}
                    series={[{ key: "d=0.5", label: "d = 0.5", color: "var(--s1)" }, { key: "d=0.8", label: "d = 0.8", color: "var(--s2)" }]} />
                </>
              )}
            </div>
          </Card>
        </>
      )}
    </div>
  );
}
