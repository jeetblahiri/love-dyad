"use client";
import { useEffect, useMemo, useRef, useState } from "react";
import {
  Area, Bar, BarChart, CartesianGrid, ComposedChart, Line, PolarAngleAxis, PolarGrid, PolarRadiusAxis, Radar,
  RadarChart, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";
import { fmt } from "@/lib/format";
import { Swatch } from "./ui";

export type Series = { key: string; label: string; color: string; dashed?: boolean };

/** Track an element's width so SVG charts fit their card instead of overflowing it. */
function useWidth<T extends HTMLElement>(fallback = 600): [React.RefObject<T | null>, number] {
  const ref = useRef<T | null>(null);
  const [w, setW] = useState(fallback);
  useEffect(() => {
    if (!ref.current) return;
    const ro = new ResizeObserver((e) => setW(Math.max(280, Math.floor(e[0].contentRect.width))));
    ro.observe(ref.current);
    return () => ro.disconnect();
  }, []);
  return [ref, w];
}

export function Legend({ series, shape = "line" }: { series: Series[]; shape?: "line" | "dot" | "square" }) {
  if (series.length < 2) return null;
  return (
    <div className="mb-2 flex flex-wrap gap-x-4 gap-y-1 text-[11px] text-ink-2" aria-label="legend">
      {series.map((s) => (
        <span key={s.key} className="inline-flex items-center gap-1.5"><Swatch color={s.color} shape={shape} />{s.label}</span>
      ))}
    </div>
  );
}

function TooltipBox({ active, payload, label, xLabel, digits }: {
  active?: boolean; payload?: { name: string; value: unknown; color: string; dataKey: string }[];
  label?: unknown; xLabel: string; digits: number;
}) {
  if (!active || !payload?.length) return null;
  const rows = payload.filter((p) => !String(p.dataKey).endsWith("__band"));
  return (
    <div className="rounded-md border border-line bg-surface px-2.5 py-2 text-[11px] shadow-sm">
      <div className="mb-1 font-medium text-ink">{xLabel} {String(label)}</div>
      {rows.map((p) => (
        <div key={p.dataKey} className="flex items-center gap-2 text-ink-2">
          <Swatch color={p.color} /> <span className="flex-1">{p.name}</span>
          <span className="tabular text-ink">{fmt(p.value as number, digits)}</span>
        </div>
      ))}
    </div>
  );
}

/** Multi-series line chart on one axis (never dual axis). Optional CI bands: `${key}__band` = [lo, hi]. */
export function SeriesLineChart({ data, series, x = "day", xLabel = "Day", yLabel, height = 240, domain, digits = 2,
  step = false, onPointClick }: {
  data: Record<string, unknown>[]; series: Series[]; x?: string; xLabel?: string; yLabel?: string; height?: number;
  domain?: [number, number]; digits?: number; step?: boolean; onPointClick?: (xValue: unknown) => void;
}) {
  return (
    <div>
      <Legend series={series} />
      <ResponsiveContainer width="100%" height={height}>
        <ComposedChart data={data} margin={{ top: 6, right: 12, bottom: 4, left: 0 }}
          onClick={(e: unknown) => {
            const st = e as { activeLabel?: unknown } | null;
            if (onPointClick && st?.activeLabel !== undefined) onPointClick(st.activeLabel);
          }}>
          <CartesianGrid vertical={false} />
          <XAxis dataKey={x} tickLine={false} axisLine={{ stroke: "var(--axis)" }} />
          <YAxis domain={domain ?? ["auto", "auto"]} tickLine={false} axisLine={false} width={44}
            label={yLabel ? { value: yLabel, angle: -90, position: "insideLeft", style: { fill: "var(--ink-muted)", fontSize: 11 } } : undefined} />
          <Tooltip content={<TooltipBox xLabel={xLabel} digits={digits} />} cursor={{ stroke: "var(--axis)", strokeWidth: 1 }} />
          {series.map((s) => data.some((d) => d[`${s.key}__band`] !== undefined) && (
            <Area key={`${s.key}__band`} dataKey={`${s.key}__band`} stroke="none" fill={s.color} fillOpacity={0.12}
              isAnimationActive={false} legendType="none" connectNulls />
          ))}
          {series.map((s) => (
            <Line key={s.key} dataKey={s.key} name={s.label} stroke={s.color} strokeWidth={2} dot={false}
              type={step ? "stepAfter" : "monotone"} strokeDasharray={s.dashed ? "5 4" : undefined}
              activeDot={{ r: 4, stroke: "var(--surface)", strokeWidth: 2 }} connectNulls isAnimationActive={false} />
          ))}
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  );
}

/** Dot-and-interval plot: every dyad as a dot, mean ± 95% CI per category. Distribution, not just means. */
export function DotIntervalPlot({ groups, height = 260, yLabel, onPointClick }: {
  groups: { key: string; label: string; color: string; points: { value: number; id: string; label: string }[] }[];
  height?: number; yLabel?: string; onPointClick?: (id: string) => void;
}) {
  const [hover, setHover] = useState<{ x: number; y: number; text: string } | null>(null);
  const [ref, width] = useWidth<HTMLDivElement>();
  const all = groups.flatMap((g) => g.points.map((p) => p.value)).filter((v) => Number.isFinite(v));
  const W = Math.max(width, groups.length * 64);
  const H = height, padL = 48, padB = 46, padT = 10;
  const lo = all.length ? Math.min(0, ...all) : 0;
  const hi = all.length ? Math.max(...all) : 1;
  const span = hi - lo || 1;
  const y = (v: number) => padT + (H - padT - padB) * (1 - (v - lo) / span);
  const ticks = Array.from({ length: 5 }, (_, i) => lo + (span * i) / 4);
  const bw = (W - padL) / Math.max(1, groups.length);
  return (
    <div ref={ref} className="relative overflow-x-auto">
      <svg width={W} height={H} role="img" aria-label={yLabel ?? "distribution by condition"}>
        {ticks.map((t) => (
          <g key={t}>
            <line x1={padL} x2={W} y1={y(t)} y2={y(t)} stroke="var(--grid)" />
            <text x={padL - 6} y={y(t) + 3} textAnchor="end" fontSize={11} fill="var(--ink-muted)">{fmt(t, 2)}</text>
          </g>
        ))}
        {yLabel && <text x={12} y={H / 2} transform={`rotate(-90 12 ${H / 2})`} textAnchor="middle" fontSize={11} fill="var(--ink-muted)">{yLabel}</text>}
        {groups.map((g, gi) => {
          const cx = padL + bw * gi + bw / 2;
          const vals = g.points.map((p) => p.value).filter(Number.isFinite);
          const mean = vals.length ? vals.reduce((a, b) => a + b, 0) / vals.length : NaN;
          const sd = vals.length > 1 ? Math.sqrt(vals.reduce((a, b) => a + (b - mean) ** 2, 0) / (vals.length - 1)) : 0;
          const half = vals.length > 1 ? (1.96 * sd) / Math.sqrt(vals.length) : 0;
          return (
            <g key={g.key}>
              {g.points.map((p, i) => {
                const jitter = ((i * 37) % 11) / 11 - 0.5;
                const px = cx - Math.min(14, bw / 5) + jitter * Math.min(18, bw / 4);
                return (
                  <circle key={p.id + i} cx={px} cy={y(p.value)} r={4.5} fill={g.color} fillOpacity={0.75}
                    stroke="var(--surface)" strokeWidth={2} className={onPointClick ? "cursor-pointer" : ""}
                    onMouseEnter={() => setHover({ x: px, y: y(p.value), text: `${p.label}: ${fmt(p.value, 3)}` })}
                    onMouseLeave={() => setHover(null)} onClick={() => onPointClick?.(p.id)} />
                );
              })}
              {Number.isFinite(mean) && (
                <g>
                  {half > 0 && <line x1={cx + Math.min(14, bw / 5)} x2={cx + Math.min(14, bw / 5)} y1={y(mean - half)} y2={y(mean + half)} stroke="var(--ink-2)" strokeWidth={2} strokeLinecap="round" />}
                  <circle cx={cx + Math.min(14, bw / 5)} cy={y(mean)} r={5} fill="var(--ink)" stroke="var(--surface)" strokeWidth={2}
                    onMouseEnter={() => setHover({ x: cx + Math.min(14, bw / 5), y: y(mean), text: `${g.label} mean ${fmt(mean, 3)}${half ? ` ± ${fmt(half, 3)} (95% CI, n=${vals.length})` : ` (n=${vals.length})`}` })}
                    onMouseLeave={() => setHover(null)} />
                </g>
              )}
              <text x={cx} y={H - padB + 16} textAnchor="middle" fontSize={11} fill="var(--ink-2)">{g.label}</text>
              <text x={cx} y={H - padB + 30} textAnchor="middle" fontSize={10} fill="var(--ink-muted)">n={vals.length}</text>
            </g>
          );
        })}
        <line x1={padL} x2={W} y1={H - padB} y2={H - padB} stroke="var(--axis)" />
      </svg>
      {hover && (
        <div className="pointer-events-none absolute rounded-md border border-line bg-surface px-2 py-1 text-[11px] text-ink shadow-sm"
          style={{ left: hover.x + 10, top: hover.y - 10 }}>{hover.text}</div>
      )}
    </div>
  );
}

const SEQ = ["var(--surface-2)", "var(--seq-100)", "var(--seq-200)", "var(--seq-300)", "var(--seq-400)", "var(--seq-500)", "var(--seq-600)", "var(--seq-700)"];

/** Calendar-style heatmap (rows × days), single-hue sequential ramp with a scale legend. */
export function Heatmap({ rows, days, onCellClick, unit = "messages" }: {
  rows: { key: string; label: string; values: Record<string, number> }[]; days: number;
  onCellClick?: (row: string, day: number) => void; unit?: string;
}) {
  const [hover, setHover] = useState<string | null>(null);
  const max = Math.max(1, ...rows.flatMap((r) => Object.values(r.values)));
  const bin = (v: number) => (v <= 0 ? 0 : Math.min(SEQ.length - 1, 1 + Math.floor(((v / max) * (SEQ.length - 1)) - 1e-9)));
  const cell = 14;
  return (
    <div className="overflow-x-auto">
      <div className="mb-2 flex items-center gap-2 text-[11px] text-ink-2">
        <span>0</span>{SEQ.map((c, i) => <span key={i} className="inline-block h-2.5 w-4 rounded-sm" style={{ background: c }} />)}<span>{max} {unit}/day</span>
        {hover && <span className="ml-4 text-ink">{hover}</span>}
      </div>
      <table className="border-separate" style={{ borderSpacing: 2 }}>
        <tbody>
          <tr><td />{Array.from({ length: days }, (_, i) => (
            <td key={i} className="text-center text-[9px] text-muted" style={{ width: cell }}>{(i + 1) % 5 === 0 || i === 0 ? i + 1 : ""}</td>))}</tr>
          {rows.map((r) => (
            <tr key={r.key}>
              <td className="whitespace-nowrap pr-2 text-[11px] text-ink-2">{r.label}</td>
              {Array.from({ length: days }, (_, i) => {
                const v = r.values[String(i + 1)] ?? 0;
                return (
                  <td key={i} title={`${r.label} · day ${i + 1}: ${v} ${unit}`}
                    onMouseEnter={() => setHover(`${r.label} · day ${i + 1}: ${v} ${unit}`)} onMouseLeave={() => setHover(null)}
                    onClick={() => onCellClick?.(r.key, i + 1)}
                    className={onCellClick ? "cursor-pointer" : ""}
                    style={{ width: cell, height: cell, background: SEQ[bin(v)], borderRadius: 3 }} />
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function RadarProfile({ data, series, height = 280 }: {
  data: { trait: string; [k: string]: number | string }[]; series: Series[]; height?: number;
}) {
  return (
    <div>
      <Legend series={series} />
      <ResponsiveContainer width="100%" height={height}>
        <RadarChart data={data} outerRadius="72%">
          <PolarGrid stroke="var(--grid)" />
          <PolarAngleAxis dataKey="trait" tick={{ fontSize: 10, fill: "var(--ink-2)" }} />
          <PolarRadiusAxis domain={[0, 1]} tick={{ fontSize: 9, fill: "var(--ink-muted)" }} tickCount={3} />
          {series.map((s) => (
            <Radar key={s.key} dataKey={s.key} name={s.label} stroke={s.color} fill={s.color} fillOpacity={0.12} strokeWidth={2} isAnimationActive={false} />
          ))}
          <Tooltip contentStyle={{ background: "var(--surface)", border: "1px solid var(--border)", fontSize: 11 }} />
        </RadarChart>
      </ResponsiveContainer>
    </div>
  );
}

/** Horizontal grouped bars on one 0–1 scale (e.g. attachment parameters A vs B). */
export function HBars({ data, series, height }: { data: { name: string; [k: string]: number | string }[]; series: Series[]; height?: number }) {
  const h = height ?? Math.max(160, data.length * (series.length * 9 + 10));
  return (
    <div>
      <Legend series={series} shape="square" />
      <ResponsiveContainer width="100%" height={h}>
        <BarChart data={data} layout="vertical" margin={{ left: 8, right: 16 }} barGap={2} barCategoryGap={6}>
          <CartesianGrid horizontal={false} />
          <XAxis type="number" domain={[0, 1]} tickLine={false} axisLine={{ stroke: "var(--axis)" }} />
          <YAxis type="category" dataKey="name" width={190} tickLine={false} axisLine={false} tick={{ fontSize: 10, fill: "var(--ink-2)" }} />
          <Tooltip cursor={{ fill: "var(--surface-2)" }} contentStyle={{ background: "var(--surface)", border: "1px solid var(--border)", fontSize: 11 }}
            formatter={(v: unknown) => fmt(v as number, 3)} />
          {series.map((s) => <Bar key={s.key} dataKey={s.key} name={s.label} fill={s.color} barSize={7} radius={[0, 4, 4, 0]} isAnimationActive={false} />)}
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

export function useSeriesRows<T extends { day: number }>(byKey: Record<string, T[]>, valueKey: keyof T, bandKey?: keyof T) {
  return useMemo(() => {
    const days = new Map<number, Record<string, unknown>>();
    for (const [k, rows] of Object.entries(byKey)) {
      for (const r of rows) {
        const row = days.get(r.day) ?? { day: r.day };
        row[k] = r[valueKey];
        if (bandKey && r[bandKey] !== null && r[bandKey] !== undefined) {
          const m = Number(r[valueKey]);
          const h = Number(r[bandKey]);
          row[`${k}__band`] = [m - h, m + h];
        }
        days.set(r.day, row);
      }
    }
    return [...days.values()].sort((a, b) => (a.day as number) - (b.day as number));
  }, [byKey, valueKey, bandKey]);
}
