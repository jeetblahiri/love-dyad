"use client";
import { useEffect } from "react";
import { useApi, qs } from "@/lib/api";
import { CONDITION_SHORT } from "@/lib/colors";
import { useExperiment } from "@/lib/experiment";

export type RunSummary = {
  id: string; status: string; dyad_code: string; condition: string; condition_label: string; orientation: string; block: number;
  twin_index: number; agents: { id: string; role: string; name: string; style: string }[]; messages: number; cost_usd: number;
  progress: number; current_day: number; current_window: number; duration_days: number; data_provenance: string; error?: string;
  dyad_id: string; mode: string; seed: number;
};

export function useRuns(poll?: number) {
  const { current } = useExperiment();
  return useApi<RunSummary[]>(current ? `/runs${qs({ experiment_id: current.id })}` : null, { poll });
}

/** Picks a run (dyad execution) of the current experiment; syncs to ?run= in the URL. */
export function RunPicker({ value, onChange, onlyCompleted = false }: { value?: string; onChange: (id: string) => void; onlyCompleted?: boolean }) {
  const { data } = useRuns();
  const runs = (data ?? []).filter((r) => !onlyCompleted || r.status === "completed" || r.messages > 0);
  useEffect(() => {
    if (!value && runs.length) onChange(runs[0].id);
    if (value && runs.length && !runs.some((r) => r.id === value)) onChange(runs[0].id);
  }, [value, runs, onChange]);
  return (
    <label className="inline-flex items-center gap-2 text-xs text-ink-2">
      Dyad run
      <select value={value ?? ""} onChange={(e) => onChange(e.target.value)} className="max-w-[420px] rounded-md border border-line bg-surface px-2 py-1 text-xs text-ink">
        {runs.map((r) => (
          <option key={r.id} value={r.id}>
            {r.dyad_code}{r.twin_index ? ` · twin ${r.twin_index}` : ""} · {CONDITION_SHORT[r.condition] ?? r.condition} · {r.agents.map((a) => a.name.split(" ")[0]).join(" & ")} · {r.status}
          </option>
        ))}
      </select>
    </label>
  );
}

export function useQueryState(key: string): [string | undefined, (v: string) => void] {
  const get = () => (typeof window === "undefined" ? undefined : new URLSearchParams(window.location.search).get(key) ?? undefined);
  const set = (v: string) => {
    const u = new URL(window.location.href);
    u.searchParams.set(key, v);
    window.history.replaceState(null, "", u.toString());
    window.dispatchEvent(new Event("dyad:qs"));
  };
  return [useQs(get), set];
}

import { useState } from "react";
function useQs(get: () => string | undefined) {
  const [v, setV] = useState<string | undefined>(undefined);
  useEffect(() => {
    setV(get());
    const h = () => setV(get());
    window.addEventListener("dyad:qs", h);
    window.addEventListener("popstate", h);
    return () => { window.removeEventListener("dyad:qs", h); window.removeEventListener("popstate", h); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  return v;
}
