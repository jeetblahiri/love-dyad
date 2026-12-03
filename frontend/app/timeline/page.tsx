"use client";
import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { RunPicker, useQueryState, useRuns } from "@/components/pickers";
import { Badge, Button, Card, ErrorBox, JsonBlock, Loading, NoExperiment, PageHeader } from "@/components/ui";
import { useApi } from "@/lib/api";
import { ROLE_COLOR } from "@/lib/colors";
import { useExperiment } from "@/lib/experiment";
import { WINDOWS } from "@/lib/format";

type Item = { kind: string; day: number; window: number; id: string; label: string; agent_id?: string | null; end_day?: number | null;
  synchronous?: boolean; status?: string; basis?: string; confidence?: number; event_ids?: string[]; category?: string };
type TL = { run_id: string; duration_days: number; agents: Record<string, string>; items: Item[] };

const LANES: { key: string; label: string; match: (i: Item, a: string, b: string) => boolean; color: string; shape: "dot" | "bar" | "diamond" | "span" }[] = [
  { key: "convA", label: "Conversations started by A", match: (i, a) => i.kind === "conversation" && i.agent_id === a, color: ROLE_COLOR.A, shape: "dot" },
  { key: "convB", label: "Conversations started by B", match: (i, _a, b) => i.kind === "conversation" && i.agent_id === b, color: ROLE_COLOR.B, shape: "dot" },
  { key: "activity", label: "Shared activities", match: (i) => i.kind === "activity", color: "var(--s3)", shape: "bar" },
  { key: "milestone", label: "Milestones", match: (i) => i.kind === "milestone", color: "var(--s7)", shape: "diamond" },
  { key: "conflict", label: "Conflict & repair", match: (i) => i.kind === "conflict" || i.kind === "repair", color: "var(--s8)", shape: "span" },
  { key: "gap", label: "Extended gaps (≥3 days)", match: (i) => i.kind === "gap", color: "var(--neutral-series)", shape: "span" },
  { key: "probe", label: "Probe (separation)", match: (i) => i.kind === "probe", color: "var(--s4)", shape: "bar" },
  { key: "lifeA", label: "Life events: A", match: (i, a) => i.kind === "life_event" && i.agent_id === a, color: ROLE_COLOR.A, shape: "bar" },
  { key: "lifeB", label: "Life events: B", match: (i, _a, b) => i.kind === "life_event" && i.agent_id === b, color: ROLE_COLOR.B, shape: "bar" },
  { key: "indA", label: "Independent activity: A", match: (i, a) => i.kind === "independent" && i.agent_id === a, color: ROLE_COLOR.A, shape: "bar" },
  { key: "indB", label: "Independent activity: B", match: (i, _a, b) => i.kind === "independent" && i.agent_id === b, color: ROLE_COLOR.B, shape: "bar" },
  { key: "world", label: "Community events", match: (i) => i.kind === "world_event", color: "var(--s5)", shape: "bar" },
  { key: "termination", label: "Termination decisions", match: (i) => i.kind === "termination", color: "var(--critical)", shape: "diamond" },
];

export default function TimelinePage() {
  const { current } = useExperiment();
  const { data: runs } = useRuns();
  const [runId, setRunId] = useQueryState("run");
  const { data, error, loading } = useApi<TL>(runId ? `/runs/${runId}/timeline` : null);
  const [range, setRange] = useState<[number, number]>([1, 30]);
  const [hidden, setHidden] = useState<Set<string>>(new Set(["indA", "indB"]));
  const [hover, setHover] = useState<{ x: number; y: number; item: Item } | null>(null);
  const [sel, setSel] = useState<Item | null>(null);
  useEffect(() => {
    if (!runs?.length || runId) return;
    const code = new URLSearchParams(window.location.search).get("code");
    const m = runs.find((r) => r.dyad_code === code);
    if (m) setRunId(m.id);
  }, [runs, runId, setRunId]);
  useEffect(() => {
    if (!data) return;
    const d = Number(new URLSearchParams(window.location.search).get("day"));
    if (d) setRange([Math.max(1, d - 3), Math.min(data.duration_days, d + 3)]);
    else setRange([1, data.duration_days]);
  }, [data]);
  const run = runs?.find((r) => r.id === runId);
  const a = run?.agents.find((x) => x.role === "A")?.id ?? "";
  const b = run?.agents.find((x) => x.role === "B")?.id ?? "";
  const lanes = useMemo(() => LANES.filter((l) => !hidden.has(l.key)), [hidden]);
  if (!current) return <><PageHeader title="Timeline" /><NoExperiment /></>;
  const W = 1100, laneH = 26, padL = 190, padT = 24;
  const [d0, d1] = range;
  const span = Math.max(1, d1 - d0 + 1);
  const x = (day: number, w = 0) => padL + ((day - d0 + w / 4) / span) * (W - padL - 10);
  const H = padT + lanes.length * laneH + 10;
  const zoom = (f: number) => {
    const mid = (d0 + d1) / 2; const half = Math.max(1, (span * f) / 2);
    setRange([Math.max(1, Math.round(mid - half)), Math.min(data?.duration_days ?? 30, Math.round(mid + half))]);
  };
  return (
    <div className="space-y-5">
      <PageHeader title="Timeline" subtitle="Longitudinal view of conversations, activities, independent life, life events, milestones, conflict and repair, gaps and probes. Zoom with the controls; click any mark for details." actions={<RunPicker value={runId} onChange={setRunId} />} />
      <ErrorBox error={error} />
      {loading && !data ? <Loading /> : data && (
        <>
          <Card actions={<>
            <Button onClick={() => zoom(0.5)}>Zoom in</Button><Button onClick={() => zoom(2)}>Zoom out</Button>
            <Button onClick={() => setRange([1, data.duration_days])}>Full run</Button>
            <label className="text-xs text-ink-2">Days <input type="number" className="w-14 rounded-md border border-line bg-surface px-1" value={d0} min={1} onChange={(e) => setRange([Number(e.target.value), d1])} />–<input type="number" className="w-14 rounded-md border border-line bg-surface px-1" value={d1} max={data.duration_days} onChange={(e) => setRange([d0, Number(e.target.value)])} /></label>
          </>} title="Lanes">
            <div className="mb-3 flex flex-wrap gap-2">
              {LANES.map((l) => (
                <label key={l.key} className="flex items-center gap-1 text-[11px] text-ink-2">
                  <input type="checkbox" checked={!hidden.has(l.key)} onChange={(e) => { const n = new Set(hidden); if (e.target.checked) n.delete(l.key); else n.add(l.key); setHidden(n); }} />
                  <span className="inline-block h-2 w-2 rounded-full" style={{ background: l.color }} />{l.label}
                </label>
              ))}
            </div>
            <div className="relative overflow-x-auto">
              <svg width={W} height={H} role="img" aria-label="dyad timeline">
                {Array.from({ length: span + 1 }, (_, i) => d0 + i).map((day) => (
                  <g key={day}>
                    <line x1={x(day)} x2={x(day)} y1={padT - 6} y2={H - 6} stroke="var(--grid)" />
                    {(span <= 31 || day % 5 === 0) && <text x={x(day) + 2} y={padT - 10} fontSize={10} fill="var(--ink-muted)">{day}</text>}
                  </g>
                ))}
                {lanes.map((l, li) => {
                  const y = padT + li * laneH + laneH / 2;
                  const items = data.items.filter((i) => l.match(i, a, b) && i.day <= d1 && (i.end_day ?? i.day) >= d0);
                  return (
                    <g key={l.key}>
                      <text x={8} y={y + 3} fontSize={11} fill="var(--ink-2)">{l.label}</text>
                      <line x1={padL} x2={W - 10} y1={y} y2={y} stroke="var(--grid)" />
                      {items.map((it) => {
                        const cx = x(it.day, it.window);
                        const common = { onMouseEnter: () => setHover({ x: cx, y, item: it }), onMouseLeave: () => setHover(null), onClick: () => setSel(it), className: "cursor-pointer" };
                        if (l.shape === "span") {
                          const ex = x((it.end_day ?? it.day) + 1);
                          return <rect key={it.id} x={cx} y={y - 5} width={Math.max(4, ex - cx)} height={10} rx={4} fill={l.color} fillOpacity={0.35} {...common} />;
                        }
                        if (l.shape === "diamond") return <rect key={it.id} x={cx - 5} y={y - 5} width={10} height={10} transform={`rotate(45 ${cx} ${y})`} fill={l.color} stroke="var(--surface)" strokeWidth={2} {...common} />;
                        if (l.shape === "bar") return <rect key={it.id} x={cx - 3} y={y - 7} width={6} height={14} rx={3} fill={l.color} fillOpacity={0.8} {...common} />;
                        return <circle key={it.id} cx={cx} cy={y} r={it.synchronous ? 6 : 4} fill={l.color} fillOpacity={it.synchronous ? 0.9 : 0.5} stroke="var(--surface)" strokeWidth={2} {...common} />;
                      })}
                    </g>
                  );
                })}
              </svg>
              {hover && (
                <div className="pointer-events-none absolute rounded-md border border-line bg-surface px-2 py-1 text-[11px] text-ink shadow-sm" style={{ left: Math.min(hover.x + 10, W - 260), top: hover.y + 8 }}>
                  day {hover.item.day} · {WINDOWS[hover.item.window]}: {hover.item.label}
                </div>
              )}
            </div>
            <p className="mt-2 text-[11px] text-muted">Large dots are synchronous conversations; small dots are asynchronous (unanswered at the time).</p>
          </Card>
          {sel && (
            <Card title={`${sel.kind} · day ${sel.day} ${WINDOWS[sel.window]}`} actions={<Button variant="ghost" onClick={() => setSel(null)}>Close</Button>}>
              <p className="mb-2 text-xs text-ink">{sel.label}</p>
              {sel.kind === "conversation" && <Link className="text-xs text-accent hover:underline" href={`/conversations?conversation=${sel.id}`}>Open conversation →</Link>}
              {sel.basis && <div className="mb-2 flex gap-2"><Badge>{sel.basis}</Badge><Badge>confidence {sel.confidence}</Badge></div>}
              <JsonBlock value={sel} max={200} />
            </Card>
          )}
        </>
      )}
    </div>
  );
}
