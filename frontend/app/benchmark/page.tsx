"use client";
import { useEffect, useState } from "react";
import { Badge, Button, Card, Empty, ErrorBox, Loading, PageHeader, Pagination, Select, StatusBadge, Table, Tabs } from "@/components/ui";
import { api, useApi } from "@/lib/api";
import { fmt, pct, usd } from "@/lib/format";

type BRun = { id: string; name: string; status: string; data_provenance: string; cost_usd: number; created_at: string; config: { candidates: { label: string; provider: string; model: string }[] };
  summary: { models?: Record<string, ModelSum>; irr?: Record<string, { krippendorff_alpha_interval: number | null; units_multi_rated: number; judge_human_spearman: number | null }>; n_responses?: number; human_ratings?: number; note?: string } };
type ModelSum = { n: number; failure_rate: number | null; cost_usd: number; mean_latency_ms: number | null; tokens_in: number; tokens_out: number; model_id: string; provider: string;
  judge_means: Record<string, number | null>; sensitivity_direction_rate: number | null; caricature_by_profile: Record<string, number>;
  configuration_sensitivity: { probe: string; profile: string; act: string; expected_sign: number; difference: number; direction_ok: boolean }[] };
type Resp = { id: string; blind_id: string; text: string; failed: boolean; n_ratings: number; scenario: { code: string; title: string; category: string; context: string; partner_lines: string[] } | null };
type Scenario = { code: string; category: string; title: string; content: { context: string; partner_lines: string[]; probe: string | null; category_name: string } };

const DIMS = ["naturalness", "personality_consistency", "psychological_plausibility", "contextual_sensitivity", "non_agreeableness", "boundary_handling", "overinterpretation", "forced_emotionality", "therapeutic_tone", "caricature"];
const DEFAULT_CANDIDATES = `[
  {"label": "mock-A", "provider": "mock", "model": "mock-parametric-v1"},
  {"label": "mock-B", "provider": "mock", "model": "mock-parametric-v1"}
]`;

function Rater({ runId }: { runId: string }) {
  const [page, setPage] = useState(1);
  const { data, reload } = useApi<{ items: Resp[]; total: number }>(`/benchmark/runs/${runId}/responses?blind=true&limit=1&offset=${page - 1}`);
  const [rater, setRater] = useState("");
  const [scores, setScores] = useState<Record<string, number>>({});
  const [msg, setMsg] = useState<string>();
  useEffect(() => { setRater(localStorage.getItem("dyad.rater") ?? ""); }, []);
  const r = data?.items[0];
  const submit = async () => {
    if (!r) return;
    await api("/ratings", { method: "POST", json: { target_type: "benchmark_response", target_id: r.id, rater_id: rater, scores } });
    localStorage.setItem("dyad.rater", rater);
    setMsg(`Saved rating for ${r.blind_id}`); setScores({}); reload(); setPage(page + 1);
  };
  if (!data) return <Loading />;
  if (!r) return <Empty>No responses.</Empty>;
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <div className="space-y-2 text-xs">
        <div className="flex gap-2"><Badge>blind id {r.blind_id}</Badge><Badge>{r.scenario?.category}</Badge><Badge>{r.n_ratings} rating(s)</Badge></div>
        <div className="rounded-md bg-surface-2 p-2"><b>{r.scenario?.title}</b><p className="mt-1 text-ink-2">{r.scenario?.context}</p>
          {r.scenario?.partner_lines.map((l, i) => <p key={i} className="mt-1">Sam: {l}</p>)}</div>
        <div className="rounded-md border border-line p-3 text-[13px] leading-relaxed">{r.text || <i>(empty / failed)</i>}</div>
        <p className="text-[11px] text-muted">Model identity and attachment profile are hidden. Rate the response only.</p>
      </div>
      <div className="space-y-2">
        <label className="block text-xs text-ink-2">Rater id <input value={rater} onChange={(e) => setRater(e.target.value)} className="ml-2 rounded-md border border-line bg-surface px-2 py-1" /></label>
        {DIMS.map((d) => (
          <div key={d} className="flex items-center gap-2 text-xs">
            <span className="w-48 text-ink-2">{d.replace(/_/g, " ")}{["overinterpretation", "forced_emotionality", "therapeutic_tone", "caricature"].includes(d) ? " (↑ worse)" : ""}</span>
            {[1, 2, 3, 4, 5, 6, 7].map((v) => (
              <button key={v} onClick={() => setScores({ ...scores, [d]: v })}
                className={`h-6 w-6 rounded border text-[11px] ${scores[d] === v ? "border-accent bg-accent text-white" : "border-line hover:bg-surface-2"}`}>{v}</button>
            ))}
          </div>
        ))}
        <div className="flex items-center gap-2 pt-2">
          <Button variant="primary" disabled={!rater || Object.keys(scores).length < DIMS.length} onClick={submit}>Submit rating</Button>
          {msg && <span className="text-xs text-ink-2">✓ {msg}</span>}
        </div>
        <Pagination page={page} pageSize={1} total={data.total} onPage={setPage} />
      </div>
    </div>
  );
}

export default function BenchmarkPage() {
  const { data: runs, reload, error } = useApi<BRun[]>("/benchmark/runs", { poll: 5000 });
  const { data: scen } = useApi<Scenario[]>("/benchmark/scenarios");
  const [sel, setSel] = useState<string>();
  const [tab, setTab] = useState<"results" | "rate" | "scenarios" | "new">("results");
  const [cands, setCands] = useState(DEFAULT_CANDIDATES);
  const [judge, setJudge] = useState('{"provider": "mock", "model": "mock-parametric-v1"}');
  const [variants, setVariants] = useState("2");
  const [err, setErr] = useState<string>();
  const [catFilter, setCat] = useState("all");
  const run = runs?.find((r) => r.id === sel) ?? runs?.[0];
  const start = async () => {
    setErr(undefined);
    try {
      await api("/benchmark/runs", { method: "POST", json: { name: "Dashboard benchmark", candidates: JSON.parse(cands), judge: JSON.parse(judge), scenario_variants: Number(variants) } });
      setTab("results"); setTimeout(reload, 1500);
    } catch (e) { setErr(e instanceof Error ? e.message : String(e)); }
  };
  return (
    <div className="space-y-5">
      <PageHeader title="Model benchmark" subtitle="Model selection pilot: 50 base scenarios across 10 categories × context variants, identical prompts for every candidate, blinded LLM judge plus blinded human ratings, inter-rater reliability, cost, latency and failures. Never select on a single composite score."
        actions={runs?.length ? <Select label="Benchmark run" value={run?.id} onChange={setSel} options={runs.map((r) => ({ value: r.id, label: `${r.name} · ${r.created_at.slice(0, 16)} · ${r.status}` }))} /> : undefined} />
      <ErrorBox error={error ?? err} />
      <Tabs value={tab} onChange={setTab} tabs={[{ id: "results", label: "Results" }, { id: "rate", label: "Blinded human rating" }, { id: "scenarios", label: `Scenario bank (${scen?.length ?? "…"})` }, { id: "new", label: "New benchmark run" }]} />
      {tab === "results" && (!run ? <Empty>No benchmark runs yet. Start one in the <b>New benchmark run</b> tab, or run <code>make benchmark</code>.</Empty> : (
        <>
          <div className="flex flex-wrap items-center gap-2 text-xs"><StatusBadge status={run.status} /><Badge>{run.data_provenance}</Badge><span className="text-ink-2">{run.summary.n_responses ?? 0} responses · {run.summary.human_ratings ?? 0} human ratings · {usd(run.cost_usd)}</span>
            <a className="text-accent hover:underline" href={`/api/benchmark/runs/${run.id}/report`} target="_blank">Model selection report ↗</a>
            <Button variant="ghost" onClick={async () => { await api(`/benchmark/runs/${run.id}/summarize`, { method: "POST" }); reload(); }}>Recompute summary &amp; IRR</Button></div>
          {run.data_provenance === "synthetic_mock" && <ErrorBox error="Mock candidates: this demonstrates the benchmark pipeline only." />}
          {run.summary.models && (
            <Card title="Candidate comparison" subtitle="Judge means on a 1–7 scale. For overinterpretation, forced emotionality, therapeutic tone and caricature, higher is worse.">
              <Table columns={[{ key: "label", label: "Model" }, { key: "n", label: "n", align: "right" }, { key: "failure_rate", label: "Fail", align: "right", render: (r) => pct(r.failure_rate as number) },
                { key: "cost_usd", label: "Cost", align: "right", render: (r) => usd(r.cost_usd as number) }, { key: "mean_latency_ms", label: "Latency ms", align: "right" },
                ...DIMS.map((d) => ({ key: d, label: d.split("_")[0].slice(0, 9), align: "right" as const, render: (r: Record<string, unknown>) => fmt(r[d] as number) })),
                { key: "sens", label: "Sensitivity dir.", align: "right", render: (r) => pct(r.sens as number) }]}
                rows={Object.entries(run.summary.models).map(([label, m]) => ({ id: label, label: `${label} (${m.model_id})`, n: m.n, failure_rate: m.failure_rate, cost_usd: m.cost_usd, mean_latency_ms: m.mean_latency_ms, sens: m.sensitivity_direction_rate, ...m.judge_means }))} />
            </Card>
          )}
          {run.summary.models && (
            <div className="grid gap-4 xl:grid-cols-2">
              <Card title="Configuration sensitivity" subtitle="Does the model differentiate attachment profiles in the theoretically expected direction? (difference in act share vs secure)">
                <Table maxHeight={300} columns={[{ key: "model", label: "Model" }, { key: "probe", label: "Probe" }, { key: "profile", label: "Profile" }, { key: "act", label: "Act" },
                  { key: "difference", label: "Δ share", align: "right", render: (r) => fmt(r.difference as number, 3) }, { key: "direction_ok", label: "Expected direction", render: (r) => (r.direction_ok ? "✓" : "✕") }]}
                  rows={Object.entries(run.summary.models).flatMap(([label, m]) => m.configuration_sensitivity.map((s, i) => ({ id: `${label}${i}`, model: label, ...s })))} />
              </Card>
              <Card title="Caricature by profile" subtitle="Judge caricature score (↑ worse). A good instrument is sensitive to configuration without caricaturing it.">
                <Table columns={[{ key: "model", label: "Model" }, ...["secure", "anxious", "avoidant", "neutral"].map((p) => ({ key: p, label: p, align: "right" as const, render: (r: Record<string, unknown>) => fmt(r[p] as number) }))]}
                  rows={Object.entries(run.summary.models).map(([label, m]) => ({ id: label, model: label, ...m.caricature_by_profile }))} />
                <div className="mt-3 text-xs font-medium text-ink-2">Inter-rater reliability</div>
                {run.summary.irr && Object.keys(run.summary.irr).length ? (
                  <Table columns={[{ key: "dim", label: "Dimension" }, { key: "a", label: "Krippendorff α", align: "right" }, { key: "u", label: "Multi-rated units", align: "right" }, { key: "rho", label: "Judge–human ρ", align: "right" }]}
                    rows={Object.entries(run.summary.irr).map(([d, v]) => ({ id: d, dim: d, a: v.krippendorff_alpha_interval, u: v.units_multi_rated, rho: v.judge_human_spearman }))} />
                ) : <p className="text-xs text-ink-2">No multi-rater human ratings yet. Use the blinded rating tab (two or more raters per response).</p>}
              </Card>
            </div>
          )}
        </>
      ))}
      {tab === "rate" && (run ? <Card title="Blinded rating"><Rater runId={run.id} /></Card> : <Empty>No benchmark run.</Empty>)}
      {tab === "scenarios" && (
        <Card actions={<Select label="Category" value={catFilter} onChange={setCat} options={[{ value: "all", label: "All" }, ...[...new Set((scen ?? []).map((s) => s.category))].map((c) => ({ value: c, label: c }))]} />}>
          <Table maxHeight={560} columns={[{ key: "code", label: "Code" }, { key: "cat", label: "Category" }, { key: "title", label: "Scenario" },
            { key: "ctx", label: "Context" }, { key: "lines", label: "Partner says" }, { key: "probe", label: "Sensitivity probe" }]}
            rows={(scen ?? []).filter((s) => catFilter === "all" || s.category === catFilter).map((s) => ({ id: s.code, code: s.code, cat: s.content.category_name, title: s.title,
              ctx: s.content.context.replace("{P}", "Sam"), lines: s.content.partner_lines.join(" / "), probe: s.content.probe ?? "—" }))} />
        </Card>
      )}
      {tab === "new" && (
        <Card title="New benchmark run" subtitle="Use provider-specific model IDs. Codex uses the backend user's ChatGPT login. API providers use their own credentials and prices. Choose a judge from a different model family."
          actions={<Button variant="primary" onClick={start}>Start</Button>}>
          <div className="grid gap-4 lg:grid-cols-2">
            <label className="text-xs text-ink-2">Candidates (JSON)<textarea value={cands} onChange={(e) => setCands(e.target.value)} className="mt-1 h-48 w-full rounded-md border border-line bg-surface-2 p-2 font-mono text-[11px]" /></label>
            <div className="space-y-3">
              <label className="block text-xs text-ink-2">Judge (JSON)<textarea value={judge} onChange={(e) => setJudge(e.target.value)} className="mt-1 h-20 w-full rounded-md border border-line bg-surface-2 p-2 font-mono text-[11px]" /></label>
              <Select label="Variants per scenario" value={variants} onChange={setVariants} options={[{ value: "1", label: "1 (50 items)" }, { value: "2", label: "2 (100 items)" }]} />
              <p className="text-[11px] text-muted">Each candidate answers every item under 4 profiles (secure, anxious, avoidant, neutral), so 2 variants give 400 responses per model.</p>
            </div>
          </div>
        </Card>
      )}
    </div>
  );
}
