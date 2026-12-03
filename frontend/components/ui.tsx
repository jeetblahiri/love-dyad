"use client";
import { useState } from "react";
import { fmt } from "@/lib/format";

export function Card({ title, subtitle, actions, children, className = "" }: {
  title?: React.ReactNode; subtitle?: React.ReactNode; actions?: React.ReactNode; children: React.ReactNode; className?: string;
}) {
  return (
    <section className={`rounded-lg border border-line bg-surface ${className}`}>
      {(title || actions) && (
        <header className="flex items-start justify-between gap-3 border-b border-line px-4 py-3">
          <div>
            {title && <h2 className="text-[13px] font-semibold text-ink">{title}</h2>}
            {subtitle && <p className="mt-0.5 text-xs text-ink-2">{subtitle}</p>}
          </div>
          {actions && <div className="flex shrink-0 items-center gap-2">{actions}</div>}
        </header>
      )}
      <div className="p-4">{children}</div>
    </section>
  );
}

export function StatTile({ label, value, sub }: { label: string; value: React.ReactNode; sub?: React.ReactNode }) {
  return (
    <div className="rounded-lg border border-line bg-surface px-4 py-3">
      <div className="text-xs text-ink-2">{label}</div>
      <div className="mt-1 text-2xl font-semibold tabular text-ink">{value}</div>
      {sub && <div className="mt-0.5 text-xs text-muted">{sub}</div>}
    </div>
  );
}

const BADGE: Record<string, string> = {
  completed: "bg-[color-mix(in_srgb,var(--good)_15%,transparent)] text-ink",
  running: "bg-[color-mix(in_srgb,var(--accent)_18%,transparent)] text-ink",
  queued: "bg-[color-mix(in_srgb,var(--accent)_10%,transparent)] text-ink",
  failed: "bg-[color-mix(in_srgb,var(--critical)_18%,transparent)] text-ink",
  paused: "bg-[color-mix(in_srgb,var(--warning)_22%,transparent)] text-ink",
  paused_budget: "bg-[color-mix(in_srgb,var(--warning)_22%,transparent)] text-ink",
  paused_error: "bg-[color-mix(in_srgb,var(--serious)_22%,transparent)] text-ink",
  interrupted: "bg-[color-mix(in_srgb,var(--serious)_22%,transparent)] text-ink",
  stopped: "bg-surface-2 text-ink-2",
  created: "bg-surface-2 text-ink-2",
};
const STATUS_ICON: Record<string, string> = {
  completed: "✓", running: "●", queued: "…", failed: "✕", paused: "‖", paused_budget: "$", paused_error: "!",
  interrupted: "!", stopped: "■", created: "○",
};

export function StatusBadge({ status }: { status: string }) {
  return (
    <span className={`inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-[11px] font-medium ${BADGE[status] ?? "bg-surface-2 text-ink-2"}`}>
      <span aria-hidden>{STATUS_ICON[status] ?? "·"}</span>{status.replace("_", " ")}
    </span>
  );
}

export function Badge({ children, tone = "neutral" }: { children: React.ReactNode; tone?: "neutral" | "accent" | "warn" | "private" }) {
  const cls = {
    neutral: "bg-surface-2 text-ink-2",
    accent: "bg-[color-mix(in_srgb,var(--accent)_14%,transparent)] text-ink",
    warn: "bg-[color-mix(in_srgb,var(--warning)_25%,transparent)] text-ink",
    private: "bg-[color-mix(in_srgb,var(--s7)_16%,transparent)] text-ink",
  }[tone];
  return <span className={`inline-flex items-center rounded px-1.5 py-0.5 text-[11px] font-medium ${cls}`}>{children}</span>;
}

export function Swatch({ color, shape = "line" }: { color: string; shape?: "line" | "dot" | "square" }) {
  if (shape === "dot") return <span className="inline-block h-2.5 w-2.5 rounded-full" style={{ background: color }} />;
  if (shape === "square") return <span className="inline-block h-2.5 w-2.5 rounded-sm" style={{ background: color }} />;
  return <span className="inline-block h-0.5 w-4 rounded" style={{ background: color }} />;
}

export function Button({ children, onClick, variant = "secondary", disabled, type = "button", title }: {
  children: React.ReactNode; onClick?: () => void; variant?: "primary" | "secondary" | "danger" | "ghost";
  disabled?: boolean; type?: "button" | "submit"; title?: string;
}) {
  const cls = {
    primary: "bg-accent text-white hover:opacity-90",
    secondary: "border border-line bg-surface text-ink hover:bg-surface-2",
    danger: "border border-line bg-surface text-[var(--critical)] hover:bg-surface-2",
    ghost: "text-ink-2 hover:bg-surface-2",
  }[variant];
  return (
    <button type={type} title={title} disabled={disabled} onClick={onClick}
      className={`inline-flex items-center gap-1.5 rounded-md px-2.5 py-1.5 text-xs font-medium transition disabled:cursor-not-allowed disabled:opacity-40 ${cls}`}>
      {children}
    </button>
  );
}

export function Loading({ label = "Loading…" }: { label?: string }) {
  return <div className="py-8 text-center text-xs text-muted" role="status">{label}</div>;
}

export function ErrorBox({ error }: { error?: Error | string }) {
  if (!error) return null;
  const msg = typeof error === "string" ? error : error.message;
  return (
    <div role="alert" className="rounded-md border border-line bg-[color-mix(in_srgb,var(--critical)_8%,transparent)] px-3 py-2 text-xs text-ink">
      <span aria-hidden>✕ </span>{msg}
    </div>
  );
}

export function Empty({ children }: { children: React.ReactNode }) {
  return <div className="rounded-md border border-dashed border-line px-4 py-8 text-center text-xs text-ink-2">{children}</div>;
}

export function Select<T extends string>({ value, onChange, options, label, className = "" }: {
  value: T | undefined; onChange: (v: T) => void; options: { value: T; label: string }[]; label?: string; className?: string;
}) {
  return (
    <label className={`inline-flex items-center gap-2 text-xs text-ink-2 ${className}`}>
      {label && <span>{label}</span>}
      <select value={value ?? ""} onChange={(e) => onChange(e.target.value as T)}
        className="rounded-md border border-line bg-surface px-2 py-1 text-xs text-ink">
        {options.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
      </select>
    </label>
  );
}

export function Tabs<T extends string>({ tabs, value, onChange }: { tabs: { id: T; label: string }[]; value: T; onChange: (t: T) => void }) {
  return (
    <div className="flex gap-1 border-b border-line" role="tablist">
      {tabs.map((t) => (
        <button key={t.id} role="tab" aria-selected={value === t.id} onClick={() => onChange(t.id)}
          className={`-mb-px border-b-2 px-3 py-2 text-xs font-medium ${value === t.id ? "border-accent text-ink" : "border-transparent text-ink-2 hover:text-ink"}`}>
          {t.label}
        </button>
      ))}
    </div>
  );
}

export function Table({ columns, rows, empty = "No rows", onRowClick, maxHeight }: {
  columns: { key: string; label: string; render?: (r: Record<string, unknown>) => React.ReactNode; align?: "right" | "left" }[];
  rows: Record<string, unknown>[]; empty?: string; onRowClick?: (r: Record<string, unknown>) => void; maxHeight?: number;
}) {
  if (!rows.length) return <Empty>{empty}</Empty>;
  return (
    <div className="overflow-auto" style={maxHeight ? { maxHeight } : undefined}>
      <table className="w-full border-collapse text-xs">
        <thead className="sticky top-0 bg-surface">
          <tr className="border-b border-line text-left text-ink-2">
            {columns.map((c) => <th key={c.key} className={`px-2 py-1.5 font-medium ${c.align === "right" ? "text-right" : ""}`}>{c.label}</th>)}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={(r.id as string) ?? i} onClick={onRowClick ? () => onRowClick(r) : undefined}
              className={`border-b border-line last:border-0 ${onRowClick ? "cursor-pointer hover:bg-surface-2" : ""}`}>
              {columns.map((c) => (
                <td key={c.key} className={`px-2 py-1.5 align-top ${c.align === "right" ? "text-right tabular" : ""}`}>
                  {c.render ? c.render(r) : fmt(r[c.key])}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function Pagination({ page, pageSize, total, onPage }: { page: number; pageSize: number; total: number; onPage: (p: number) => void }) {
  const pages = Math.max(1, Math.ceil(total / pageSize));
  return (
    <div className="flex items-center justify-between pt-3 text-xs text-ink-2">
      <span className="tabular">{total.toLocaleString()} items · page {page} / {pages}</span>
      <div className="flex gap-1">
        <Button variant="ghost" disabled={page <= 1} onClick={() => onPage(page - 1)}>← Prev</Button>
        <Button variant="ghost" disabled={page >= pages} onClick={() => onPage(page + 1)}>Next →</Button>
      </div>
    </div>
  );
}

export function JsonBlock({ value, max = 320 }: { value: unknown; max?: number }) {
  return (
    <pre className="overflow-auto rounded-md bg-surface-2 p-2 text-[11px] leading-snug text-ink-2" style={{ maxHeight: max }}>
      {JSON.stringify(value, null, 2)}
    </pre>
  );
}

export function Collapsible({ label, children, defaultOpen = false }: { label: React.ReactNode; children: React.ReactNode; defaultOpen?: boolean }) {
  const [open, setOpen] = useState(defaultOpen);
  return (
    <div>
      <button onClick={() => setOpen(!open)} className="text-xs font-medium text-ink-2 hover:text-ink" aria-expanded={open}>
        {open ? "▾" : "▸"} {label}
      </button>
      {open && <div className="mt-2">{children}</div>}
    </div>
  );
}

export function PageHeader({ title, subtitle, actions }: { title: string; subtitle?: React.ReactNode; actions?: React.ReactNode }) {
  return (
    <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="text-lg font-semibold text-ink">{title}</h1>
        {subtitle && <p className="mt-1 max-w-3xl text-xs text-ink-2">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}

export function NoExperiment() {
  return <Empty>No experiment selected. Create one on the <a className="text-accent underline" href="/setup">Experimental setup</a> page.</Empty>;
}
