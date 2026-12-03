"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { useApi } from "@/lib/api";
import { useExperiment } from "@/lib/experiment";
import { usd } from "@/lib/format";

const NAV: { section: string; items: { href: string; label: string }[] }[] = [
  { section: "Experiment", items: [
    { href: "/", label: "Research overview" }, { href: "/setup", label: "Experimental setup" },
    { href: "/protocol", label: "Protocol & pre-registration" }, { href: "/runs", label: "Runs & costs" },
  ] },
  { section: "Explore", items: [
    { href: "/conditions", label: "Conditions" }, { href: "/dyads", label: "Dyad explorer" },
    { href: "/agents", label: "Agent explorer" }, { href: "/conversations", label: "Conversations" },
    { href: "/timeline", label: "Timeline" },
  ] },
  { section: "Analyze", items: [
    { href: "/relationships", label: "Relationship analytics" }, { href: "/compare", label: "Condition comparison" },
    { href: "/statistics", label: "Statistical analysis" }, { href: "/benchmark", label: "Model benchmark" },
    { href: "/exports", label: "Research export" },
  ] },
];

type System = { credentials: { anthropic: boolean; openai: boolean }; active_runs: string[]; database: string; code_hash: string };

export function Shell({ children }: { children: React.ReactNode }) {
  const path = usePathname();
  const { experiments, current, setCurrentId, error } = useExperiment();
  const { data: sys } = useApi<System>("/system", { poll: 10000 });
  const [notes, setNotes] = useState<string[]>([]);
  const [showNotes, setShowNotes] = useState(false);
  useEffect(() => {
    if (!current) return;
    const n: string[] = [];
    if (current.run_status.failed) n.push(`${current.run_status.failed} run(s) failed. Open Runs & costs to inspect and resume.`);
    if (current.run_status.paused_budget) n.push(`${current.run_status.paused_budget} run(s) paused at the budget limit.`);
    if (current.run_status.interrupted) n.push(`${current.run_status.interrupted} run(s) interrupted by a restart (resumable).`);
    if (current.provenance.includes("synthetic_mock")) n.push("This experiment uses synthetic mock agents. Its results are not research data.");
    setNotes(n);
  }, [current]);
  const synthetic = current?.provenance.includes("synthetic_mock");
  return (
    <div className="flex min-h-screen">
      <aside className="sticky top-0 hidden h-screen w-60 shrink-0 flex-col border-r border-line bg-surface md:flex">
        <div className="border-b border-line px-4 py-4">
          <div className="text-sm font-semibold tracking-tight">Project DYAD</div>
          <div className="text-[11px] text-ink-2">Attachment-conditioned dyadic dynamics</div>
        </div>
        <nav className="flex-1 overflow-y-auto px-2 py-3">
          {NAV.map((g) => (
            <div key={g.section} className="mb-4">
              <div className="px-2 pb-1 text-[10px] font-semibold uppercase tracking-wider text-muted">{g.section}</div>
              {g.items.map((it) => {
                const active = it.href === "/" ? path === "/" : path.startsWith(it.href);
                return (
                  <Link key={it.href} href={it.href}
                    className={`block rounded-md px-2 py-1.5 text-[13px] ${active ? "bg-surface-2 font-medium text-ink" : "text-ink-2 hover:bg-surface-2 hover:text-ink"}`}>
                    {it.label}
                  </Link>
                );
              })}
            </div>
          ))}
        </nav>
        <div className="border-t border-line px-4 py-3 text-[11px] text-ink-2">
          <div>DB: {sys?.database ?? "…"} · code {sys?.code_hash?.slice(0, 8) ?? "…"}</div>
          <div>Anthropic key: {sys ? (sys.credentials.anthropic ? "present" : "absent") : "…"}</div>
        </div>
      </aside>
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-10 flex flex-wrap items-center gap-3 border-b border-line bg-surface/95 px-5 py-2.5 backdrop-blur">
          <label className="flex items-center gap-2 text-xs text-ink-2">
            Experiment
            <select value={current?.id ?? ""} onChange={(e) => setCurrentId(e.target.value)}
              className="max-w-[320px] rounded-md border border-line bg-surface px-2 py-1 text-xs text-ink">
              {experiments.length === 0 && <option value="">none</option>}
              {experiments.map((e) => <option key={e.id} value={e.id}>{e.code} · {e.name}</option>)}
            </select>
          </label>
          {current && (
            <div className="flex flex-wrap items-center gap-3 text-[11px] text-ink-2">
              <span>Mode <b className="text-ink">{current.mode}</b> · {current.research_mode}</span>
              <span>Model <b className="text-ink">{current.model}</b></span>
              <span>Runs {Object.entries(current.run_status).map(([k, v]) => `${v} ${k}`).join(", ") || "none"}</span>
              <span>Sim days done <b className="text-ink tabular">{current.sim_days_completed}</b></span>
              <span>Cost <b className="text-ink tabular">{usd(current.cost_usd)}</b></span>
              {current.protocol_locked && <span className="rounded bg-surface-2 px-1.5 py-0.5">🔒 protocol locked</span>}
            </div>
          )}
          <div className="ml-auto flex items-center gap-2">
            {sys && sys.active_runs.length > 0 && <span className="text-[11px] text-ink-2">● {sys.active_runs.length} active</span>}
            <button onClick={() => setShowNotes(!showNotes)} className="relative rounded-md border border-line px-2 py-1 text-xs" aria-label="notifications">
              Notices{notes.length > 0 && <span className="ml-1 rounded bg-[var(--serious)] px-1 text-[10px] text-white">{notes.length}</span>}
            </button>
          </div>
          {showNotes && (
            <div className="absolute right-5 top-12 w-80 rounded-md border border-line bg-surface p-3 text-xs shadow-lg">
              {notes.length ? notes.map((n, i) => <p key={i} className="mb-1.5 text-ink-2">• {n}</p>) : <p className="text-ink-2">No notices.</p>}
            </div>
          )}
        </header>
        {error && <div className="border-b border-line bg-[color-mix(in_srgb,var(--critical)_10%,transparent)] px-5 py-2 text-xs">Backend unreachable ({error}). Start it with <code>make backend</code>.</div>}
        {synthetic && (
          <div className="border-b border-line bg-[color-mix(in_srgb,var(--warning)_18%,transparent)] px-5 py-1.5 text-xs text-ink">
            <b>SYNTHETIC MOCK DATA</b>: parametric synthetic agents with planted effects, for pipeline validation and UI demonstration only. These are not research findings.
          </div>
        )}
        <main className="mx-auto w-full max-w-[1400px] flex-1 px-5 py-6">{children}</main>
      </div>
    </div>
  );
}
