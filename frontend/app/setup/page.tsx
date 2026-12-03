"use client";
import { useEffect, useState } from "react";
import { Badge, Button, Card, ErrorBox, JsonBlock, Loading, PageHeader, StatTile, Table, Tabs } from "@/components/ui";
import { api, useApi } from "@/lib/api";
import { CONDITION_ORDER, CONDITION_SHORT } from "@/lib/colors";
import { useExperiment } from "@/lib/experiment";
import { fmt, usd } from "@/lib/format";

type Cfg = { conditions: string[]; [section: string]: unknown };
type Validation = { valid: boolean; n_dyads: number; n_runs: number; config_hash: string; yaml: string; config: Cfg;
  cost_estimate: { estimated_usd: number | null; basis: string; dyad_days: number; warning?: string; estimated_calls?: number } };
type Check = { check: string; ok: boolean; detail: string; severity: string };

function get(c: Cfg, path: string): unknown {
  return path.split(".").reduce<unknown>((o, k) => (o as Record<string, unknown> | undefined)?.[k], c);
}
function set(c: Cfg, path: string, v: unknown): Cfg {
  const copy = structuredClone(c);
  const keys = path.split(".");
  let o = copy as Record<string, unknown>;
  for (const k of keys.slice(0, -1)) o = (o[k] ??= {}) as Record<string, unknown>;
  o[keys[keys.length - 1]] = v;
  return copy;
}

function Field({ label, children, hint }: { label: string; children: React.ReactNode; hint?: string }) {
  return (
    <label className="block text-xs">
      <span className="mb-1 block font-medium text-ink-2">{label}</span>
      {children}
      {hint && <span className="mt-0.5 block text-[11px] text-muted">{hint}</span>}
    </label>
  );
}
const inputCls = "w-full rounded-md border border-line bg-surface px-2 py-1.5 text-xs text-ink";

function ConfigForm({ cfg, onChange }: { cfg: Cfg; onChange: (c: Cfg) => void }) {
  const num = (path: string) => (
    <input type="number" className={inputCls} value={String(get(cfg, path) ?? "")}
      onChange={(e) => onChange(set(cfg, path, e.target.value === "" ? null : Number(e.target.value)))} />
  );
  const sel = (path: string, opts: string[]) => (
    <select className={inputCls} value={String(get(cfg, path) ?? "")} onChange={(e) => onChange(set(cfg, path, e.target.value))}>
      {opts.map((o) => <option key={o} value={o}>{o}</option>)}
    </select>
  );
  const bool = (path: string, label: string) => (
    <label className="flex items-center gap-2 text-xs text-ink">
      <input type="checkbox" checked={Boolean(get(cfg, path))} onChange={(e) => onChange(set(cfg, path, e.target.checked))} /> {label}
    </label>
  );
  return (
    <div className="space-y-5">
      <div className="grid gap-3 md:grid-cols-4">
        <Field label="Experiment name"><input className={inputCls} value={String(get(cfg, "experiment.name") ?? "")}
          onChange={(e) => onChange(set(cfg, "experiment.name", e.target.value))} /></Field>
        <Field label="Simulation mode">{sel("experiment.mode", ["mock", "llm"])}</Field>
        <Field label="Research mode" hint="Confirmatory requires a locked protocol">{sel("experiment.research_mode", ["development", "exploratory", "confirmatory"])}</Field>
        <Field label="Duration (simulated days)">{num("experiment.duration_days")}</Field>
        <Field label="Master seed">{num("experiment.seed")}</Field>
        <Field label="Assignment design" hint="blocked_persona = same persona pair across all conditions of a block">{sel("assignment.design", ["blocked_persona", "independent"])}</Field>
        <Field label="Blocks (replications / condition)">{num("assignment.blocks")}</Field>
        <Field label="Twin runs per dyad">{num("assignment.twin_runs")}</Field>
      </div>
      <div>
        <div className="mb-1.5 text-xs font-medium text-ink-2">Conditions</div>
        <div className="flex flex-wrap gap-3">
          {CONDITION_ORDER.map((c) => (
            <label key={c} className="flex items-center gap-1.5 text-xs">
              <input type="checkbox" checked={cfg.conditions.includes(c)}
                onChange={(e) => onChange({ ...cfg, conditions: e.target.checked ? [...cfg.conditions, c] : cfg.conditions.filter((x) => x !== c) })} />
              {CONDITION_SHORT[c]}
            </label>
          ))}
        </div>
        <div className="mt-2 flex flex-wrap gap-4">{bool("assignment.role_reversal_for_mixed_pairs", "Role reversal for mixed pairs")}
          {bool("experiment.matched_events", "Matched events")}{bool("simulation.probes.separation_reunion.enabled", "Separation–reunion probe")}</div>
      </div>
      <div className="grid gap-3 md:grid-cols-4">
        <Field label="Attachment channel" hint="prompt = LLM-only; engine = mechanism ablation">{sel("attachment.channel", ["prompt", "engine", "both", "none"])}</Field>
        <Field label="Attachment prompt style">{sel("attachment.prompt_style", ["behavioral", "explicit_label"])}</Field>
        <Field label="Paraphrase sets">{num("attachment.paraphrase_sets")}</Field>
        <Field label="Memory mode" hint="none = memory ablation (RQ4)">{sel("memory.mode", ["full", "none"])}</Field>
        <Field label="Selection temperature τ">{num("simulation.selection_temperature")}</Field>
        <Field label="Max turns per episode">{num("simulation.max_turns_per_episode")}</Field>
        <Field label="Topic pool">{sel("agents.topic_pool", ["broad", "forum_core"])}</Field>
        <Field label="Personality sampling">{sel("agents.gender_mode", ["stratified", "randomized"])}</Field>
      </div>
      <div className="grid gap-3 md:grid-cols-4">
        <Field label="LLM provider">{sel("llm.provider", ["mock", "anthropic", "openai", "codex"])}</Field>
        <Field label="Model id" hint="frozen provider model id"><input className={inputCls} value={String(get(cfg, "llm.model") ?? "")}
          onChange={(e) => onChange(set(cfg, "llm.model", e.target.value))} /></Field>
        <Field label="Effort" hint="temperature is not settable on current Claude models">{sel("llm.effort", ["low", "medium", "high", "xhigh", "max"])}</Field>
        {get(cfg, "llm.provider") !== "codex" && <Field label="Max output tokens">{num("llm.max_output_tokens")}</Field>}
        <Field label="Budget ceiling (USD)">{num("budget.max_total_usd")}</Field>
        <Field label="Per-run budget (USD)">{num("budget.per_run_usd")}</Field>
        <Field label="Warning threshold">{num("budget.warning_threshold")}</Field>
        <div className="flex items-end gap-4">{bool("budget.pause_at_limit", "Pause at limit")}{bool("instruments.enabled", "Instruments")}</div>
      </div>
    </div>
  );
}

function NewExperiment({ onCreated }: { onCreated: (id: string) => void }) {
  const { data: def } = useApi<{ config: Cfg; yaml: string }>("/config/default");
  const [cfg, setCfg] = useState<Cfg>();
  const [yaml, setYaml] = useState("");
  const [tab, setTab] = useState<"form" | "yaml">("form");
  const [val, setVal] = useState<Validation>();
  const [err, setErr] = useState<string>();
  const [busy, setBusy] = useState(false);
  useEffect(() => { if (def && !cfg) { setCfg(def.config); setYaml(def.yaml); } }, [def, cfg]);
  const payload = () => (tab === "yaml" ? { config: yaml } : { config: cfg });
  const validate = async () => {
    setErr(undefined);
    try { const v = await api<Validation>("/config/validate", { method: "POST", json: payload() }); setVal(v); return v; }
    catch (e) { setVal(undefined); setErr(e instanceof Error ? e.message : String(e)); }
  };
  const switchTab = async (t: "form" | "yaml") => {
    const v = await validate();
    if (v) { setCfg(v.config); setYaml(v.yaml); setTab(t); }
  };
  const create = async (populate: boolean) => {
    setBusy(true); setErr(undefined);
    try { const r = await api<{ id: string }>("/experiments", { method: "POST", json: { ...payload(), generate_population: populate } }); onCreated(r.id); }
    catch (e) { setErr(e instanceof Error ? e.message : String(e)); }
    finally { setBusy(false); }
  };
  if (!cfg) return <Loading />;
  return (
    <Card title="New experiment" subtitle="Defaults load from experiments/pilot_config.yaml. Validation runs server-side against the same schema that guards the protocol."
      actions={<><Button onClick={validate}>Validate</Button><Button onClick={() => create(false)} disabled={busy}>Create</Button>
        <Button variant="primary" onClick={() => create(true)} disabled={busy}>Create + generate population</Button></>}>
      <Tabs tabs={[{ id: "form", label: "Form" }, { id: "yaml", label: "Advanced (YAML)" }]} value={tab} onChange={switchTab} />
      <div className="mt-4">
        {tab === "form" ? <ConfigForm cfg={cfg} onChange={(c) => { setCfg(c); setVal(undefined); }} /> : (
          <textarea value={yaml} onChange={(e) => { setYaml(e.target.value); setVal(undefined); }} spellCheck={false}
            className="h-[460px] w-full rounded-md border border-line bg-surface-2 p-3 font-mono text-[11px] text-ink" />
        )}
      </div>
      <div className="mt-4 space-y-2">
        <ErrorBox error={err} />
        {val && (
          <div className="grid gap-3 md:grid-cols-4">
            <StatTile label="Dyads" value={val.n_dyads} sub={`${val.n_runs} runs`} />
            <StatTile label="Dyad-days" value={fmt(val.cost_estimate.dyad_days)} />
            <StatTile label="Estimated cost" value={usd(val.cost_estimate.estimated_usd)} sub={`${val.cost_estimate.basis} basis`} />
            <StatTile label="Config hash" value={<span className="font-mono text-sm">{val.config_hash.slice(0, 12)}</span>} />
            {val.cost_estimate.warning && <div className="md:col-span-4"><ErrorBox error={`⚠ ${val.cost_estimate.warning}`} /></div>}
          </div>
        )}
      </div>
    </Card>
  );
}

function CurrentExperiment() {
  const { current, refresh } = useExperiment();
  const { data, reload } = useApi<{ config: Cfg; config_yaml: string; population_generated: boolean; protocol_locked: boolean }>(
    current ? `/experiments/${current.id}` : null);
  const { data: versions, reload: reloadV } = useApi<{ version: number; config_hash: string; note: string; created_at: string }[]>(
    current ? `/experiments/${current.id}/config/versions` : null);
  const [checks, setChecks] = useState<{ ready: boolean; checks: Check[] }>();
  const [msg, setMsg] = useState<string>();
  const [err, setErr] = useState<string>();
  const [edit, setEdit] = useState<Cfg | null>(null);
  if (!current) return null;
  const act = async (fn: () => Promise<unknown>, ok: string) => {
    setErr(undefined); setMsg(undefined);
    try { const r = await fn(); setMsg(`${ok}${r && typeof r === "object" && "runs_affected" in r ? ` (${(r as { runs_affected: number }).runs_affected} runs)` : ""}`); await refresh(); reload(); reloadV(); }
    catch (e) { setErr(e instanceof Error ? e.message : String(e)); }
  };
  const editable = data && !data.population_generated && !data.protocol_locked;
  return (
    <Card title={`${current.code} · ${current.name}`} subtitle="Pre-launch validation, population generation and experiment-level control (runs execute in the background worker)."
      actions={<>
        <Button onClick={() => act(async () => setChecks(await api(`/experiments/${current.id}/validate`, { method: "POST" })), "Validation complete")}>Validate</Button>
        <Button disabled={current.population_generated} onClick={() => act(() => api(`/experiments/${current.id}/population`, { method: "POST" }), "Population generated")}>Generate population</Button>
        <Button variant="primary" disabled={!current.population_generated} onClick={() => act(() => api(`/experiments/${current.id}/control/start`, { method: "POST" }), "Started")}>Start / resume</Button>
        <Button onClick={() => act(() => api(`/experiments/${current.id}/control/pause`, { method: "POST" }), "Pause requested")}>Pause</Button>
        <Button variant="danger" onClick={() => act(() => api(`/experiments/${current.id}/control/stop`, { method: "POST" }), "Stop requested")}>Stop</Button>
      </>}>
      {msg && <p className="mb-2 text-xs text-ink-2">✓ {msg}</p>}
      <ErrorBox error={err} />
      {checks && (
        <div className="mb-4">
          <div className="mb-2 text-xs">Readiness: {checks.ready ? <Badge tone="accent">✓ ready</Badge> : <Badge tone="warn">✕ blocking issues</Badge>}</div>
          <Table columns={[
            { key: "ok", label: "", render: (r) => (r.ok ? "✓" : r.severity === "warning" ? "⚠" : "✕") },
            { key: "check", label: "Check" }, { key: "detail", label: "Detail" },
          ]} rows={checks.checks as unknown as Record<string, unknown>[]} />
        </div>
      )}
      <div className="grid gap-4 lg:grid-cols-3">
        <div className="lg:col-span-2">
          <div className="mb-2 flex items-center justify-between text-xs font-medium text-ink-2">
            <span>Configuration (versioned)</span>
            {editable && !edit && <Button variant="ghost" onClick={() => setEdit(data!.config)}>Edit</Button>}
            {!editable && <span className="text-[11px] text-muted">{data?.protocol_locked ? "locked by protocol" : "frozen after population generation"}</span>}
          </div>
          {edit ? (
            <div className="space-y-3">
              <ConfigForm cfg={edit} onChange={setEdit} />
              <div className="flex gap-2">
                <Button variant="primary" onClick={() => act(async () => { await api(`/experiments/${current.id}/config`, { method: "PUT", json: { config: edit, note: "edited in dashboard" } }); setEdit(null); }, "Configuration saved as new version")}>Save new version</Button>
                <Button onClick={() => setEdit(null)}>Cancel</Button>
              </div>
            </div>
          ) : <pre className="max-h-[420px] overflow-auto rounded-md bg-surface-2 p-3 font-mono text-[11px] text-ink-2">{data?.config_yaml}</pre>}
        </div>
        <div>
          <div className="mb-2 text-xs font-medium text-ink-2">Version history</div>
          <Table columns={[{ key: "version", label: "v" }, { key: "config_hash", label: "hash", render: (r) => <span className="font-mono">{String(r.config_hash).slice(0, 10)}</span> },
            { key: "note", label: "note" }]} rows={(versions ?? []) as unknown as Record<string, unknown>[]} />
        </div>
      </div>
    </Card>
  );
}

export default function SetupPage() {
  const { refresh, setCurrentId } = useExperiment();
  return (
    <div className="space-y-5">
      <PageHeader title="Experimental setup" subtitle="Configure conditions, replication, model, generation settings, attachment operationalization, memory, event schedule, probes and budget. Forced outcomes are rejected by schema." />
      <CurrentExperiment />
      <NewExperiment onCreated={async (id) => { await refresh(); setCurrentId(id); window.scrollTo({ top: 0, behavior: "smooth" }); }} />
      <Card title="Generation settings note">
        <JsonBlock value={{
          temperature: "Rejected (HTTP 400) by Claude Opus 5.5 / Sonnet 5.5 / Haiku 5.5. Use effort.",
          equal_settings_across_providers: "Equal nominal values do not guarantee equal randomness. Each run's manifest records the settings.",
          refusal_fallback: "Off by default: it would silently switch models.",
        }} />
      </Card>
    </div>
  );
}
