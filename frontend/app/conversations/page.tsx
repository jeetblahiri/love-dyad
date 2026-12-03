"use client";
import { useMemo, useState } from "react";
import { useQueryState, useRuns } from "@/components/pickers";
import { Badge, Button, Card, Collapsible, Empty, ErrorBox, Loading, NoExperiment, PageHeader, Pagination, Select } from "@/components/ui";
import { qs, useApi } from "@/lib/api";
import { CONDITION_SHORT, ROLE_COLOR } from "@/lib/colors";
import { useExperiment } from "@/lib/experiment";
import { WINDOWS } from "@/lib/format";

type ConvRow = { id: string; run_id: string; sim_day: number; sim_window: number; n_turns: number; initiation_type: string; termination_reason: string;
  initiator_name: string; responder_name: string; preview: string; condition: string; dyad_code: string; synchronous: boolean; activity_id: string | null; initiator_agent_id: string };
type ConvDetail = ConvRow & {
  messages: { id: string; sender_name: string; sender_agent_id: string; text: string; sim_timestamp: string; self_tags: string[]; latency_windows: number | null;
    observer_codes: { acts: string[]; disclosure_depth: number; support_type: string; responsiveness: number; warmth: number; therapeutic_tone: boolean; generic: boolean } | null }[];
  observer: { summary: string; conflict_present: boolean; model: string } | null;
  retrieved_memories: { agent_name: string; query: string; memories: { id: string; type: string; content: string }[] }[];
  context_events: { id: string; event_type: string; payload: Record<string, unknown>; visibility: string }[];
  context: { intent?: string };
};

function Detail({ id }: { id: string }) {
  const { data: c, error, loading } = useApi<ConvDetail>(`/conversations/${id}`);
  if (loading && !c) return <Loading />;
  if (error) return <ErrorBox error={error} />;
  if (!c) return null;
  const roleOf = (aid: string) => (aid === c.initiator_agent_id ? "A" : "B");
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap gap-2 text-[11px]">
        <Badge tone="accent">day {c.sim_day} · {WINDOWS[c.sim_window]}</Badge>
        <Badge>initiated by {c.initiator_name} ({c.initiation_type.replace(/_/g, " ")})</Badge>
        <Badge>{c.synchronous ? "synchronous" : "asynchronous"}</Badge>
        <Badge>ended: {c.termination_reason?.replace(/_/g, " ")}</Badge>
        {c.activity_id && <Badge tone="accent">shared activity</Badge>}
      </div>
      <div className="space-y-2">
        {c.messages.map((m) => (
          <div key={m.id} className="rounded-md border border-line p-2.5">
            <div className="mb-1 flex items-center gap-2 text-[11px] text-ink-2">
              <span className="inline-block h-2 w-2 rounded-full" style={{ background: ROLE_COLOR[roleOf(m.sender_agent_id) as "A" | "B"] }} />
              <b className="text-ink">{m.sender_name}</b> · {m.sim_timestamp}{m.latency_windows ? ` · replied after ${m.latency_windows} window(s)` : ""}
            </div>
            <p className="whitespace-pre-wrap text-[13px] leading-relaxed text-ink">{m.text}</p>
            <div className="mt-1.5 flex flex-wrap gap-1 text-[10px]">
              {m.self_tags.map((t) => <Badge key={t}>self: {t}</Badge>)}
            </div>
            {m.observer_codes && (
              <div className="mt-1 text-[10px] text-ink-2">observer · depth {m.observer_codes.disclosure_depth} · support {m.observer_codes.support_type} · responsiveness {m.observer_codes.responsiveness?.toFixed(2)} · warmth {m.observer_codes.warmth?.toFixed(2)}{m.observer_codes.therapeutic_tone ? " · therapeutic tone" : ""}{m.observer_codes.generic ? " · generic" : ""}</div>
            )}
          </div>
        ))}
      </div>
      {c.observer && <div className="rounded-md bg-surface-2 p-2 text-[11px] text-ink-2"><b>Observer (Channel A, blind, {c.observer.model}):</b> {c.observer.summary}{c.observer.conflict_present ? " · conflict present" : ""}</div>}
      <Collapsible label={`Memories retrieved for this window (${c.retrieved_memories.reduce((n, r) => n + r.memories.length, 0)}). Agent-private.`}>
        {c.retrieved_memories.map((r, i) => (
          <div key={i} className="mb-2 text-[11px]"><b>{r.agent_name}</b>
            <ul className="list-disc pl-4 text-ink-2">{r.memories.map((m) => <li key={m.id}>[{m.type}] {m.content}</li>)}</ul></div>
        ))}
      </Collapsible>
      <Collapsible label={`Context events that day (${c.context_events.length})`}>
        <ul className="list-disc pl-4 text-[11px] text-ink-2">{c.context_events.map((e) => <li key={e.id}><Badge tone={e.visibility === "public" ? "neutral" : "private"}>{e.visibility}</Badge> {e.event_type}: {String(e.payload.title ?? e.payload.response ?? e.payload.kind ?? "")}</li>)}</ul>
      </Collapsible>
    </div>
  );
}

export default function ConversationsPage() {
  const { current } = useExperiment();
  const { data: runs } = useRuns();
  const [convId, setConvId] = useQueryState("conversation");
  const [f, setF] = useState({ condition: "", run_id: "", day_from: "", day_to: "", min_turns: "1", has_conflict: false, has_milestone: false, activity_only: false });
  const [page, setPage] = useState(1);
  const path = current ? `/conversations${qs({ experiment_id: current.id, condition: f.condition, run_id: f.run_id, day_from: f.day_from, day_to: f.day_to,
    min_turns: f.min_turns, has_conflict: f.has_conflict || undefined, has_milestone: f.has_milestone || undefined, activity_only: f.activity_only || undefined, page, page_size: 30 })}` : null;
  const { data, error, loading } = useApi<{ items: ConvRow[]; total: number }>(path);
  const grouped = useMemo(() => {
    const g = new Map<string, ConvRow[]>();
    for (const c of data?.items ?? []) { const k = `Day ${c.sim_day}`; g.set(k, [...(g.get(k) ?? []), c]); }
    return [...g.entries()];
  }, [data]);
  if (!current) return <><PageHeader title="Conversation viewer" /><NoExperiment /></>;
  const upd = (patch: Partial<typeof f>) => { setF({ ...f, ...patch }); setPage(1); };
  return (
    <div className="space-y-5">
      <PageHeader title="Conversation viewer" subtitle="Verbatim and unedited messages, grouped by day and episode. Agent self-tags and blind observer codes are shown separately." />
      <Card>
        <div className="flex flex-wrap items-center gap-3">
          <Select label="Condition" value={f.condition} onChange={(v) => upd({ condition: v })} options={[{ value: "", label: "All" }, ...current.conditions.map((c) => ({ value: c, label: CONDITION_SHORT[c] }))]} />
          <Select label="Dyad" value={f.run_id} onChange={(v) => upd({ run_id: v })} options={[{ value: "", label: "All" }, ...(runs ?? []).map((r) => ({ value: r.id, label: `${r.dyad_code}${r.twin_index ? ` t${r.twin_index}` : ""}` }))]} />
          <label className="text-xs text-ink-2">Days <input className="w-14 rounded-md border border-line bg-surface px-1.5 py-1" value={f.day_from} onChange={(e) => upd({ day_from: e.target.value })} placeholder="from" />–<input className="w-14 rounded-md border border-line bg-surface px-1.5 py-1" value={f.day_to} onChange={(e) => upd({ day_to: e.target.value })} placeholder="to" /></label>
          <Select label="Min messages" value={f.min_turns} onChange={(v) => upd({ min_turns: v })} options={["1", "2", "4", "8"].map((v) => ({ value: v, label: v }))} />
          {([["has_conflict", "Conflict days"], ["has_milestone", "Milestone days"], ["activity_only", "Shared activities"]] as const).map(([k, l]) => (
            <label key={k} className="flex items-center gap-1 text-xs"><input type="checkbox" checked={f[k]} onChange={(e) => upd({ [k]: e.target.checked } as Partial<typeof f>)} />{l}</label>
          ))}
        </div>
      </Card>
      <div className="grid gap-4 xl:grid-cols-[minmax(0,420px)_1fr]">
        <Card title="Episodes">
          <ErrorBox error={error} />
          {loading && !data ? <Loading /> : !data?.items.length ? <Empty>No conversations match these filters.</Empty> : (
            <div className="space-y-3">
              {grouped.map(([day, rows]) => (
                <div key={day}>
                  <div className="mb-1 text-[11px] font-semibold text-ink-2">{day}</div>
                  {rows.map((c) => (
                    <button key={c.id} onClick={() => setConvId(c.id)}
                      className={`mb-1 block w-full rounded-md border px-2.5 py-2 text-left text-xs ${convId === c.id ? "border-accent bg-surface-2" : "border-line hover:bg-surface-2"}`}>
                      <div className="flex justify-between text-[11px] text-ink-2"><span>{c.dyad_code} · {WINDOWS[c.sim_window]}</span><span>{c.n_turns} msg</span></div>
                      <div className="text-ink"><b>{c.initiator_name.split(" ")[0]}</b> → {c.responder_name.split(" ")[0]} · {c.initiation_type.replace(/_/g, " ")}</div>
                      <div className="truncate text-ink-2">{c.preview}</div>
                    </button>
                  ))}
                </div>
              ))}
              <Pagination page={page} pageSize={30} total={data.total} onPage={setPage} />
            </div>
          )}
        </Card>
        <Card title="Episode" actions={convId && <Button variant="ghost" onClick={() => setConvId("")}>Close</Button>}>
          {convId ? <Detail id={convId} /> : <Empty>Select an episode to read the full exchange, its context and the observer's codes.</Empty>}
        </Card>
      </div>
    </div>
  );
}
