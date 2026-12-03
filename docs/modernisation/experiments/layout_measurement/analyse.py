#!/usr/bin/env python3
"""Summarise run.mjs output against the pass mark in doc 15 §4.4.

Usage: python3 analyse.py RESULTS.jsonl [RESULTS.jsonl ...]
Pass mark: a layout passes a metric when the upper end of the 95% bootstrap CI of
(layout median - today median) is within max(5% of today's median, 100 ms).
"""

import json
import random
import statistics
import sys
from collections import defaultdict

random.seed(1)


def boot_diff(a, b, n=4000):
    out = []
    for _ in range(n):
        out.append(statistics.median(random.choices(a, k=len(a))) - statistics.median(random.choices(b, k=len(b))))
    out.sort()
    return out[int(0.025 * n)], out[int(0.975 * n)]


def q(xs, p):
    xs = sorted(xs)
    k = (len(xs) - 1) * p
    lo = int(k)
    hi = min(lo + 1, len(xs) - 1)
    return xs[lo] + (xs[hi] - xs[lo]) * (k - lo)


rows = [json.loads(line) for f in sys.argv[1:] for line in open(f)]
# In the main matrix 'today' runs at 'live' and the others at br11: compare each br11 group with today/live.
MAIN = {s: "live" for s in {r["scenario"] for r in rows if r["layout"] == "today" and r["enc"] == "live"} if s != "firstmap"}
errors = [r for r in rows if "error" in r]
rows = [r for r in rows if "error" not in r]
groups = defaultdict(list)
for r in rows:
    groups[(r["scenario"], r["enc"], r["layout"])].append(r)

print(f"{len(rows)} runs, {len(errors)} errors")
for e in errors:
    print("  error:", e["layout"], e["scenario"], e["enc"], e["error"][:120])

for metric in ("firstMap", "action"):
    print(f"\n## {metric} (ms): median [IQR], diff vs today with 95% CI, pass")
    for scenario, enc in sorted({(s, e) for s, e, l in groups if l != "today" or MAIN.get(s) is None}):
        benc = MAIN.get(scenario, enc) if enc != "live" else enc
        base = [r[metric] for r in groups.get((scenario, benc, "today"), []) if metric in r]
        if not base:
            continue
        bm = statistics.median(base)
        allow = max(0.05 * bm, 100)
        print(f"\n{scenario} / {enc} (allowance {allow:.0f} ms)")
        for layout in ("today", "full", "tiles", "booth", "chunks", "bgall", "bgview"):
            genc = benc if layout == "today" else enc
            xs = [r[metric] for r in groups.get((scenario, genc, layout), []) if metric in r]
            if not xs:
                continue
            m = statistics.median(xs)
            line = f"  {layout:7} n={len(xs):2} {m:7.0f} [{q(xs, .25):.0f}-{q(xs, .75):.0f}]"
            if layout != "today" and len(xs) > 2 and len(base) > 2:
                lo, hi = boot_diff(xs, base)
                line += f"  diff {m - bm:+6.0f} ({lo:+.0f} to {hi:+.0f})  {'PASS' if hi <= allow else 'fail'}"
            g = groups[(scenario, genc, layout)]
            kb = statistics.median(r["postData"] if metric == "action" else r["preData"] for r in g) / 1024
            files = statistics.median(r["postFiles"] for r in g) if metric == "action" else ""
            hits = statistics.median(r.get("hits", 0) for r in g) if metric == "action" else ""
            line += f"  data {kb:.0f} KB" + (f", {files} files, {hits} booths" if metric == "action" else "")
            print(line)
