"use client";
import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { api } from "./api";

export type ExperimentSummary = {
  id: string; code: string; name: string; mode: string; status: string; research_mode: string; n_runs: number;
  run_status: Record<string, number>; provenance: string[]; cost_usd: number; messages: number;
  protocol_locked: boolean; duration_days: number; conditions: string[]; model: string; population_generated: boolean;
  sim_days_completed: number; created_at: string;
};

type Ctx = {
  experiments: ExperimentSummary[]; current?: ExperimentSummary; setCurrentId: (id: string) => void;
  refresh: () => Promise<void>; loading: boolean; error?: string;
};
const ExperimentCtx = createContext<Ctx>({ experiments: [], setCurrentId: () => {}, refresh: async () => {}, loading: true });

export function ExperimentProvider({ children }: { children: React.ReactNode }) {
  const [experiments, setExperiments] = useState<ExperimentSummary[]>([]);
  const [currentId, setId] = useState<string | undefined>();
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string>();
  const refresh = useCallback(async () => {
    try {
      const list = await api<ExperimentSummary[]>("/experiments");
      setExperiments(list);
      setError(undefined);
      setId((prev) => {
        const stored = prev ?? (typeof window !== "undefined" ? localStorage.getItem("dyad.experiment") ?? undefined : undefined);
        return stored && list.some((e) => e.id === stored) ? stored : list[0]?.id;
      });
    } catch (e) {
      setError(e instanceof Error ? e.message : "API unreachable");
    } finally {
      setLoading(false);
    }
  }, []);
  useEffect(() => {
    refresh();
    const t = setInterval(refresh, 8000);
    return () => clearInterval(t);
  }, [refresh]);
  const setCurrentId = (id: string) => {
    setId(id);
    localStorage.setItem("dyad.experiment", id);
  };
  return (
    <ExperimentCtx.Provider value={{ experiments, current: experiments.find((e) => e.id === currentId), setCurrentId, refresh, loading, error }}>
      {children}
    </ExperimentCtx.Provider>
  );
}

export const useExperiment = () => useContext(ExperimentCtx);
