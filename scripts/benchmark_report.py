"""Render a Markdown report from saved benchmark evidence files.

Usage:
  # one run -> per-model summary with 95% CIs, failures, Pareto
  python scripts/benchmark_report.py benchmark_results/run_xxx.json

  # paired Baseline vs Optimized -> Wilcoxon / McNemar significance table
  python scripts/benchmark_report.py base.json opt.json --compare

  # write instead of print
  python scripts/benchmark_report.py run.json --out benchmark_results/report.md

  # machine-readable analysis block instead of Markdown
  python scripts/benchmark_report.py run.json --json
"""
from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.benchmark.export import build_comparison_markdown, build_markdown
from src.benchmark.stats import analyze_results, compare_runs


def _load(path: str) -> dict:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def main() -> None:
    # Windows consoles default to cp1252; the report uses –, ·, → characters.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="InventraAI benchmark report (Markdown)")
    ap.add_argument("files", nargs="+", help="Saved run JSON file(s)")
    ap.add_argument("--compare", action="store_true", help="Treat the two files as Baseline then Optimized")
    ap.add_argument("--json", action="store_true", help="Print the analysis block as JSON")
    ap.add_argument("--out", default="", help="Write to this file instead of stdout")
    args = ap.parse_args()

    jobs = [_load(p) for p in args.files]

    if args.compare:
        if len(jobs) != 2:
            ap.error("--compare needs exactly two files: baseline.json optimized.json")
        result = compare_runs(jobs[0], jobs[1])
        text = json.dumps(result, indent=2) if args.json else build_comparison_markdown(result)
    elif args.json:
        payload = [analyze_results(j.get("results") or [], models=j.get("models") or None,
                                   price_map=(j.get("metadata") or {}).get("model_prices_usd_per_1m") or {})
                   for j in jobs]
        text = json.dumps(payload[0] if len(payload) == 1 else payload, indent=2)
    else:
        text = "\n\n---\n\n".join(build_markdown(j) for j in jobs)

    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(text + "\n")
        print(f"Saved: {args.out}")
    else:
        print(text)


if __name__ == "__main__":
    main()
