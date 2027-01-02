#!/usr/bin/env python3
"""Summarise the OpenFreeMap timing runs (doc 15 §4.6).

Usage: python3 analyse_ofm.py NONE.jsonl OFM.jsonl
  NONE.jsonl: run.mjs 'first' matrix against the baseline build (no base map; Mapbox tiles are blocked).
  OFM.jsonl:  the same against the OpenFreeMap build, with BASEMAP=1 and ALLOW=tiles.openfreemap.org.
Prints medians and bootstrap 95% intervals of differences against 'today' with no base map, and the
pass mark from §4.4 (within max(5%, 100 ms) of today at 95% confidence).
"""

import json
import random
import statistics
import sys


def load(path):
    rows = [json.loads(line) for line in open(path)]
    return [r for r in rows if "error" not in r], [r for r in rows if "error" in r]


def boot(a, b, n=10000):
    random.seed(1)
    d = sorted(statistics.median(random.choices(b, k=len(b))) - statistics.median(random.choices(a, k=len(a))) for _ in range(n))
    return d[int(0.025 * n)], d[int(0.975 * n)]


def main(none_path, ofm_path):
    none, nerr = load(none_path)
    ofm, oerr = load(ofm_path)
    print(f"runs: none {len(none)} ok / {len(nerr)} errors; ofm {len(ofm)} ok / {len(oerr)} errors")
    get = lambda rows, layout, key: [r[key] for r in rows if r["layout"] == layout and r.get(key) is not None]
    base = get(none, "today", "firstMap")
    mark = max(0.05 * statistics.median(base), 100)
    print(f"today, no base map, points ready: median {statistics.median(base):.0f} ms; pass mark +{mark:.0f} ms")
    series = [
        ("bgview, no base map, points ready", get(none, "bgview", "firstMap")),
        ("today + OFM, points ready", get(ofm, "today", "firstMap")),
        ("bgview + OFM, points ready", get(ofm, "bgview", "firstMap")),
        ("today + OFM, base map rendercomplete", get(ofm, "today", "basemap")),
        ("bgview + OFM, base map rendercomplete", get(ofm, "bgview", "basemap")),
        ("bgview + OFM, both done (max)", [max(r["firstMap"], r["basemap"]) for r in ofm if r["layout"] == "bgview"]),
    ]
    for name, xs in series:
        lo, hi = boot(base, xs)
        d = statistics.median(xs) - statistics.median(base)
        verdict = "pass" if hi <= mark else "fail"
        print(f"{name}: median {statistics.median(xs):.0f} ms (n={len(xs)}), vs today {d:+.0f} ms [95% {lo:+.0f} to {hi:+.0f}] {verdict}")
    pre = lambda rows, layout: statistics.median(r["pre"] for r in rows if r["layout"] == layout)
    print(f"bytes per load (to points ready, and base map when on), bgview: none {pre(none, 'bgview') / 1024:.0f} KB, ofm {pre(ofm, 'bgview') / 1024:.0f} KB")


if __name__ == "__main__":
    main(*sys.argv[1:3])
