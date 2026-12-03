"""Generate docs/metrics_dictionary.md from the versioned metric registry (single source of truth)."""
from pathlib import Path

from dyad.metrics.registry import metric_dictionary
from dyad.versions import METRIC_VERSION

out = Path(__file__).resolve().parents[1] / "docs" / "metrics_dictionary.md"
rows = metric_dictionary()
lines = [f"# Metrics dictionary (metric version {METRIC_VERSION})", "",
         "Generated from `backend/dyad/metrics/registry.py` by `scripts/gen_metrics_doc.py`. Do not edit by hand.", "",
         "Missing-data policy (all ratios): NULL when the denominator is 0. A NULL is never coerced to 0.",
         "Interpretation guard-rails (brief §20.10): frequency ≠ closeness, disclosure ≠ intimacy, sentiment ≠ trust, "
         "duration ≠ success, equal counts ≠ reciprocity, negative sentiment ≠ conflict.", ""]
cat = None
for r in sorted(rows, key=lambda r: (r["category"], r["name"])):
    if r["category"] != cat:
        cat = r["category"]
        lines += [f"## {cat.replace('_', ' ').title()}", "", "| Metric | Level | Window | Definition | Formula | Unit | Source | Limitations |",
                  "|---|---|---|---|---|---|---|---|"]
    lines.append(f"| `{r['name']}` | {r['level']} | {r['window']} | {r['definition']} | {r['formula']} | {r['unit']} | "
                 f"{r['source']} | {r['limitations'] or '—'} |")
out.write_text("\n".join(lines) + "\n")
print(f"wrote {out} ({len(rows)} metrics)")
