"use client";
import { useEffect, useState } from "react";
import { Badge, Button, Card, ErrorBox, JsonBlock, Loading, NoExperiment, PageHeader, Table } from "@/components/ui";
import { api, useApi } from "@/lib/api";
import { useExperiment } from "@/lib/experiment";

type Protocol = {
  id: string; content: Record<string, unknown>; locked: boolean; locked_at: string | null; lock_hash: string | null;
  lock_snapshot: Record<string, unknown> | null; deviations: { at: string; author: string; description: string }[];
};
type Hypo = { id: string; text: string; primary?: boolean };

const TEXT_FIELDS: [string, string][] = [
  ["research_question", "Research question"], ["sample_size", "Sample size & justification"],
  ["statistical_analysis_plan", "Statistical analysis plan"], ["randomization_plan", "Randomization plan"],
];
const LIST_FIELDS: [string, string][] = [
  ["primary_outcomes", "Primary outcomes (metric names, one per line)"], ["secondary_outcomes", "Secondary outcomes"],
  ["exclusion_criteria", "Exclusion criteria"],
];

export default function ProtocolPage() {
  const { current, refresh } = useExperiment();
  const { data, error, loading, reload } = useApi<Protocol>(current ? `/experiments/${current.id}/protocol` : null);
  const { data: verify, reload: reloadVerify } = useApi<Record<string, unknown>>(current ? `/experiments/${current.id}/protocol/verify` : null);
  const [content, setContent] = useState<Record<string, unknown>>();
  const [dev, setDev] = useState("");
  const [err, setErr] = useState<string>();
  const [msg, setMsg] = useState<string>();
  useEffect(() => { if (data) setContent(data.content); }, [data]);
  if (!current) return <><PageHeader title="Protocol & pre-registration" /><NoExperiment /></>;
  const locked = data?.locked;
  const hyps = (content?.hypotheses as Hypo[] | undefined) ?? [];
  const run = async (fn: () => Promise<unknown>, ok: string) => {
    setErr(undefined); setMsg(undefined);
    try { await fn(); setMsg(ok); reload(); reloadVerify(); refresh(); } catch (e) { setErr(e instanceof Error ? e.message : String(e)); }
  };
  return (
    <div className="space-y-5">
      <PageHeader title="Protocol & pre-registration"
        subtitle="Record hypotheses, outcomes, exclusions, sample size and analysis plan. Locking freezes the protocol together with the configuration, prompt templates, model and code hash. Confirmatory runs require a locked protocol."
        actions={<>
          {locked ? <Badge tone="accent">🔒 locked {data?.locked_at?.slice(0, 16)}</Badge> : <Badge>unlocked</Badge>}
          {!locked && <Button onClick={() => run(() => api(`/experiments/${current.id}/protocol`, { method: "PUT", json: { content } }), "Protocol saved")}>Save draft</Button>}
          {!locked && <Button variant="primary" onClick={() => { if (confirm("Lock the protocol? This cannot be undone. Later changes must be recorded as deviations.")) run(async () => { await api(`/experiments/${current.id}/protocol`, { method: "PUT", json: { content } }); await api(`/experiments/${current.id}/protocol/lock`, { method: "POST" }); }, "Protocol locked"); }}>Lock protocol</Button>}
        </>} />
      <ErrorBox error={error ?? err} />
      {msg && <p className="text-xs text-ink-2">✓ {msg}</p>}
      {loading && !data && <Loading />}
      {content && (
        <div className="grid gap-4 xl:grid-cols-3">
          <div className="space-y-4 xl:col-span-2">
            <Card title="Hypotheses" subtitle="Mark at most five as primary to limit the garden of forking paths.">
              <div className="space-y-2">
                {hyps.map((h, i) => (
                  <div key={i} className="flex items-start gap-2">
                    <input disabled={locked} className="w-14 rounded-md border border-line bg-surface px-2 py-1 text-xs" value={h.id}
                      onChange={(e) => setContent({ ...content, hypotheses: hyps.map((x, j) => (j === i ? { ...x, id: e.target.value } : x)) })} />
                    <textarea disabled={locked} rows={2} className="flex-1 rounded-md border border-line bg-surface px-2 py-1 text-xs" value={h.text}
                      onChange={(e) => setContent({ ...content, hypotheses: hyps.map((x, j) => (j === i ? { ...x, text: e.target.value } : x)) })} />
                    <label className="flex items-center gap-1 text-[11px] text-ink-2"><input type="checkbox" disabled={locked} checked={!!h.primary}
                      onChange={(e) => setContent({ ...content, hypotheses: hyps.map((x, j) => (j === i ? { ...x, primary: e.target.checked } : x)) })} />primary</label>
                    {!locked && <Button variant="ghost" onClick={() => setContent({ ...content, hypotheses: hyps.filter((_, j) => j !== i) })}>✕</Button>}
                  </div>
                ))}
                {!locked && <Button onClick={() => setContent({ ...content, hypotheses: [...hyps, { id: `H${hyps.length + 1}`, text: "", primary: false }] })}>+ Add hypothesis</Button>}
                {hyps.filter((h) => h.primary).length > 5 && <ErrorBox error="More than five primary hypotheses: consider demoting some to secondary." />}
              </div>
            </Card>
            <Card title="Plan">
              <div className="space-y-3">
                {TEXT_FIELDS.map(([k, label]) => (
                  <label key={k} className="block text-xs"><span className="mb-1 block font-medium text-ink-2">{label}</span>
                    <textarea disabled={locked} rows={2} className="w-full rounded-md border border-line bg-surface px-2 py-1.5 text-xs"
                      value={String(content[k] ?? "")} onChange={(e) => setContent({ ...content, [k]: e.target.value })} /></label>
                ))}
                {LIST_FIELDS.map(([k, label]) => (
                  <label key={k} className="block text-xs"><span className="mb-1 block font-medium text-ink-2">{label}</span>
                    <textarea disabled={locked} rows={3} className="w-full rounded-md border border-line bg-surface px-2 py-1.5 font-mono text-[11px]"
                      value={((content[k] as string[] | undefined) ?? []).join("\n")}
                      onChange={(e) => setContent({ ...content, [k]: e.target.value.split("\n").filter(Boolean) })} /></label>
                ))}
              </div>
            </Card>
          </div>
          <div className="space-y-4">
            <Card title="Lock integrity" subtitle="Detects drift of config, prompts or code since locking">
              {verify ? <JsonBlock value={verify} /> : <Loading />}
              {data?.lock_hash && <p className="mt-2 font-mono text-[11px] text-ink-2">lock hash {data.lock_hash}</p>}
            </Card>
            <Card title="Deviations log" subtitle="Append-only record of departures from the protocol">
              <Table columns={[{ key: "at", label: "When", render: (r) => String(r.at).slice(0, 16) }, { key: "author", label: "Author" },
                { key: "description", label: "Description" }]} rows={(data?.deviations ?? []) as unknown as Record<string, unknown>[]} empty="No deviations recorded" />
              <div className="mt-3 flex gap-2">
                <input value={dev} onChange={(e) => setDev(e.target.value)} placeholder="Describe a deviation…" className="flex-1 rounded-md border border-line bg-surface px-2 py-1 text-xs" />
                <Button disabled={!dev} onClick={() => run(async () => { await api(`/experiments/${current.id}/protocol/deviations`, { method: "POST", json: { description: dev } }); setDev(""); }, "Deviation recorded")}>Record</Button>
              </div>
            </Card>
          </div>
        </div>
      )}
    </div>
  );
}
