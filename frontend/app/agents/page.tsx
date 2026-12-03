"use client";
import { useEffect, useMemo, useState } from "react";
import { HBars, RadarProfile, SeriesLineChart } from "@/components/charts";
import { useQueryState, useRuns } from "@/components/pickers";
import { Badge, Card, Collapsible, ErrorBox, JsonBlock, Loading, NoExperiment, PageHeader, Pagination, Select, Table, Tabs } from "@/components/ui";
import { qs, useApi } from "@/lib/api";
import { useExperiment } from "@/lib/experiment";
import { fmt, title, WINDOWS } from "@/lib/format";

type AgentDetail = {
  id: string; name: string; role: string; age: number; gender: string; attachment_style: string; attachment_params: Record<string, number>;
  attachment_latent: Record<string, number>; personality: Record<string, number>; biography: Record<string, unknown>; biography_text: string;
  personality_descriptors: string[]; prompt_tendency_lines: string[]; attachment_channel: string; visibility_note: string;
  routine: { schedule_type: string; week: Record<string, Record<string, string>> }; goals: { short_term: { text: string }[]; long_term: { text: string }[] };
  dyad_code: string; condition_label: string; partner: { id: string; name: string } | null; attachment_prompt_variant: number;
};
type PageT<T> = { items: T[]; total: number; page: number; page_size: number };

const STATE_SERIES = [
  { key: "mood", label: "Mood", color: "var(--s1)" }, { key: "stress", label: "Stress", color: "var(--s2)" },
  { key: "social_energy", label: "Social energy", color: "var(--s3)" }, { key: "uncertainty", label: "Uncertainty", color: "var(--s4)" },
];
const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

function Paged<T>({ path, columns, render }: { path: string; columns?: unknown; render: (items: T[]) => React.ReactNode }) {
  const [page, setPage] = useState(1);
  const sep = path.includes("?") ? "&" : "?";
  const { data, error, loading } = useApi<PageT<T>>(`${path}${sep}page=${page}&page_size=25`);
  void columns;
  return (
    <div>
      <ErrorBox error={error} />
      {loading && !data ? <Loading /> : data && <>{render(data.items)}<Pagination page={page} pageSize={25} total={data.total} onPage={setPage} /></>}
    </div>
  );
}

export default function AgentExplorer() {
  const { current } = useExperiment();
  const { data: runs } = useRuns();
  const [agentId, setAgentId] = useQueryState("id");
  const [runId, setRunId] = useQueryState("run");
  const [tab, setTab] = useState<"state" | "memory" | "decisions" | "activities">("state");
  const [memType, setMemType] = useState("all");
  const [auditVar, setAuditVar] = useState("all");
  const options = useMemo(() => (runs ?? []).flatMap((r) => r.agents.map((a) => ({ value: `${a.id}|${r.id}`, label: `${a.name} · ${a.style} · ${r.dyad_code}${r.twin_index ? ` t${r.twin_index}` : ""}` }))), [runs]);
  useEffect(() => {
    if (runs?.length && !agentId) { setAgentId(runs[0].agents[0].id); setRunId(runs[0].id); }
  }, [runs, agentId, setAgentId, setRunId]);
  const { data: ag, error } = useApi<AgentDetail>(agentId ? `/agents/${agentId}` : null);
  const { data: states } = useApi<Record<string, number>[]>(agentId && runId ? `/agents/${agentId}/states?run_id=${runId}` : null);
  const stateRows = useMemo(() => (states ?? []).filter((s) => s.window === 3 || s.day === 0), [states]);
  const last = states?.[states.length - 1];

  if (!current) return <><PageHeader title="Agent explorer" /><NoExperiment /></>;
  return (
    <div className="space-y-5">
      <PageHeader title="Agent explorer" subtitle="Biography, personality, attachment configuration, routine, goals, internal state and its audit trail, memory, decisions and independent life. Private data is labelled."
        actions={<Select label="Agent" value={agentId && runId ? `${agentId}|${runId}` : undefined} onChange={(v) => { const [a, r] = v.split("|"); setAgentId(a); setRunId(r); }} options={options} />} />
      <ErrorBox error={error} />
      {!ag ? <Loading /> : (
        <>
          <div className="grid gap-4 xl:grid-cols-3">
            <Card title={`${ag.name} (Agent ${ag.role})`} subtitle={`${ag.dyad_code} · ${ag.condition_label} · partner ${ag.partner?.name ?? "—"}`} className="xl:col-span-2">
              <p className="whitespace-pre-line text-xs leading-relaxed text-ink">{ag.biography_text}</p>
              <div className="mt-3 rounded-md bg-surface-2 p-2 text-[11px] text-ink-2">{ag.visibility_note}</div>
            </Card>
            <Card title="Goals & routine">
              <div className="text-xs"><b>Short-term:</b> {ag.goals.short_term.map((g) => g.text).join("; ")}</div>
              <div className="mt-1 text-xs"><b>Long-term:</b> {ag.goals.long_term.map((g) => g.text).join("; ")}</div>
              <table className="mt-3 w-full text-[10px]">
                <thead><tr><th />{WINDOWS.map((w) => <th key={w} className="font-medium text-ink-2">{w.slice(0, 3)}</th>)}</tr></thead>
                <tbody>{DAYS.map((d, i) => (
                  <tr key={d}><td className="pr-1 text-ink-2">{d}</td>{WINDOWS.map((w) => {
                    const v = ag.routine.week[String(i)][w];
                    return <td key={w} className="px-0.5 py-0.5"><span className={`block rounded px-1 text-center ${v === "work" ? "bg-[color-mix(in_srgb,var(--s1)_20%,transparent)]" : v === "free" ? "bg-surface-2" : "bg-[color-mix(in_srgb,var(--s3)_18%,transparent)]"}`}>{v}</span></td>;
                  })}</tr>))}</tbody>
              </table>
              <p className="mt-1 text-[10px] text-muted">schedule: {ag.routine.schedule_type}</p>
            </Card>
          </div>
          <div className="grid gap-4 xl:grid-cols-3">
            <Card title="Personality" subtitle="Continuous 0–1 traits (Big Five + behavioural)">
              <RadarProfile data={["openness", "conscientiousness", "extraversion", "agreeableness", "neuroticism", "curiosity", "empathy", "assertiveness"].map((t) => ({ trait: title(t), v: ag.personality[t] }))}
                series={[{ key: "v", label: ag.name, color: "var(--s1)" }]} height={240} />
              <Collapsible label="All traits"><JsonBlock value={ag.personality} max={200} /></Collapsible>
            </Card>
            <Card title="Attachment configuration" subtitle={`${ag.attachment_style}${ag.attachment_latent?.anxiety !== undefined ? ` · anxiety ${fmt(ag.attachment_latent.anxiety)} · avoidance ${fmt(ag.attachment_latent.avoidance)}` : " · neutral control (no manipulation)"}`}>
              <HBars data={Object.entries(ag.attachment_params).map(([k, v]) => ({ name: k.replace(/_/g, " "), v }))} series={[{ key: "v", label: "value", color: "var(--s1)" }]} />
            </Card>
            <Card title="What the agent sees" subtitle={<span><Badge tone="private">agent prompt</Badge> channel: {ag.attachment_channel} · paraphrase set {ag.attachment_prompt_variant + 1}</span>}>
              <div className="mb-2 text-[11px] font-medium text-ink-2">Personality descriptors</div>
              <ul className="mb-3 list-disc pl-4 text-[11px] text-ink">{ag.personality_descriptors.map((l) => <li key={l}>{l}</li>)}</ul>
              <div className="mb-2 text-[11px] font-medium text-ink-2">Relational tendencies {ag.prompt_tendency_lines.length === 0 && "(none rendered)"}</div>
              <ul className="list-disc pl-4 text-[11px] text-ink">{ag.prompt_tendency_lines.map((l) => <li key={l}>{l}</li>)}</ul>
            </Card>
          </div>
          <Card>
            <Tabs value={tab} onChange={setTab} tabs={[{ id: "state", label: "Internal state & audit" }, { id: "memory", label: "Memory" }, { id: "decisions", label: "Decisions" }, { id: "activities", label: "Independent life" }]} />
            <div className="mt-4">
              {tab === "state" && (
                <div className="space-y-4">
                  <div className="text-[11px] text-ink-2"><Badge tone="private">agent-private</Badge> Simulated state computed by the deterministic engine from LLM appraisal signals. These are computational representations, not emotions.</div>
                  <SeriesLineChart data={stateRows} domain={[0, 1]} series={STATE_SERIES} />
                  {last && <div className="flex flex-wrap gap-2 text-[11px]">{Object.entries(last).filter(([k]) => !["day", "window"].includes(k)).map(([k, v]) => <Badge key={k}>{k.replace(/_/g, " ")} {fmt(v)}</Badge>)}</div>}
                  <div className="flex items-center gap-3">
                    <span className="text-xs font-medium text-ink-2">State-change audit</span>
                    <Select value={auditVar} onChange={setAuditVar} options={[{ value: "all", label: "all variables" }, ...["mood", "stress", "social_energy", "uncertainty", "frustration", "reassurance_need", "interaction_motivation", "trust", "intimacy", "affection", "perceived_closeness"].map((v) => ({ value: v, label: v }))]} />
                  </div>
                  <Paged<Record<string, unknown>> path={`/agents/${ag.id}/state-updates${qs({ run_id: runId, variable: auditVar === "all" ? undefined : auditVar })}`}
                    render={(items) => <Table columns={[{ key: "sim_day", label: "Day", align: "right" }, { key: "sim_window", label: "Win", align: "right" },
                      { key: "target", label: "Model" }, { key: "variable", label: "Variable" }, { key: "previous", label: "Prev", align: "right" },
                      { key: "proposed_signal", label: "Signal", align: "right" }, { key: "engine_delta", label: "Δ engine", align: "right" },
                      { key: "new_value", label: "New", align: "right" }, { key: "rule_id", label: "Rule" },
                      { key: "interpretation", label: "Agent interpretation", render: (r) => <span className="text-ink-2">{String(r.interpretation ?? "").slice(0, 90)}</span> }]} rows={items} />} />
                </div>
              )}
              {tab === "memory" && (
                <div className="space-y-3">
                  <div className="flex items-center gap-3 text-[11px] text-ink-2"><Badge tone="private">agent-private</Badge>
                    <Select value={memType} onChange={setMemType} options={["all", "episodic", "semantic", "relationship", "self", "prospective"].map((v) => ({ value: v, label: v }))} />
                    Forgetting lowers accessibility. Archived memories are never deleted.</div>
                  <Paged<Record<string, unknown>> path={`/agents/${ag.id}/memories${qs({ run_id: runId, memory_type: memType === "all" ? undefined : memType })}`}
                    render={(items) => <Table columns={[{ key: "sim_day", label: "Day", align: "right" }, { key: "memory_type", label: "Type" },
                      { key: "content", label: "Content" }, { key: "importance", label: "Imp.", align: "right" },
                      { key: "accessibility", label: "Access.", align: "right" }, { key: "recall_count", label: "Recalls", align: "right" },
                      { key: "accessible", label: "", render: (r) => (r.accessible ? "" : <Badge>forgotten</Badge>) }]} rows={items} />} />
                  <Collapsible label="Retrieval log (query, candidates, scores, injected ids)">
                    <Paged<Record<string, unknown>> path={`/agents/${ag.id}/retrievals?run_id=${runId}`}
                      render={(items) => <Table columns={[{ key: "sim_day", label: "Day", align: "right" }, { key: "purpose", label: "Purpose" },
                        { key: "query", label: "Query", render: (r) => String(r.query).slice(0, 100) },
                        { key: "retrieved_ids", label: "Injected", render: (r) => (r.retrieved_ids as string[]).length },
                        { key: "candidates", label: "Top score", render: (r) => fmt((r.candidates as { score: number }[])[0]?.score) }]} rows={items} />} />
                  </Collapsible>
                </div>
              )}
              {tab === "decisions" && (
                <Paged<Record<string, unknown>> path={`/agents/${ag.id}/decisions?run_id=${runId}`}
                  render={(items) => <Table columns={[{ key: "sim_day", label: "Day", align: "right" }, { key: "sim_window", label: "When", render: (r) => WINDOWS[r.sim_window as number] },
                    { key: "trigger", label: "Trigger" }, { key: "selected_action", label: "Engine-selected", render: (r) => <b>{String(r.selected_action)}</b> },
                    { key: "selection_source", label: "Source" },
                    { key: "candidates", label: "LLM ratings (desirability)", render: (r) => <span className="text-ink-2">{(r.candidates as { action: string; desirability: number }[]).map((c) => `${c.action} ${fmt(c.desirability)}`).join(" · ")}</span> },
                    { key: "probabilities", label: "P(selected)", align: "right", render: (r) => fmt((r.probabilities as Record<string, number>)[r.selected_action as string], 3) }]} rows={items} />} />
              )}
              {tab === "activities" && (
                <Paged<Record<string, unknown>> path={`/agents/${ag.id}/activities?run_id=${runId}`}
                  render={(items) => <Table columns={[{ key: "sim_day", label: "Day", align: "right" }, { key: "sim_window", label: "When", render: (r) => WINDOWS[r.sim_window as number] },
                    { key: "event_type", label: "Type" }, { key: "visibility", label: "Visibility", render: (r) => <Badge tone={r.visibility === "public" ? "neutral" : "private"}>{String(r.visibility)}</Badge> },
                    { key: "payload", label: "Detail", render: (r) => { const p = r.payload as Record<string, unknown>; return <span className="text-ink-2">{String(p.detail ?? p.description ?? p.reason ?? (p.plan ? (p.plan as { plan_summary: string }).plan_summary : "") ?? p.relationship_view ?? "").slice(0, 160)}</span>; } }]} rows={items} />} />
              )}
            </div>
          </Card>
        </>
      )}
    </div>
  );
}
