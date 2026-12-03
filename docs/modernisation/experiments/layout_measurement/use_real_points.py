#!/usr/bin/env python3
"""Put the real public points file under the synthetic card text.

Usage: python3 use_real_points.py REAL_MAP_JSON SYNTHETIC_BOOTHS_JSON OUT_BOOTHS_JSON

REAL_MAP_JSON is the public /api/0.1/map/?election_id=58 response (Federal 2025). It has no
personal data: ids, positions, names, premises, state, ec_id and noms flags. Everything the map
file doesn't carry (addresses, divisions, entrance text, stall name/description/hours/website,
free_text wording, chance_of_sausage) stays synthetic from gen_data.py.

Booths are joined on (name, premises, state); the few that don't match take leftover synthetic
records. Booths with real noms get a stall: the joined synthetic stall's text if it had one,
otherwise one from the pool of synthetic stalls on booths that have no real stall.
Neither file is committed.
"""

import json
import sys


def main(real_path, syn_path, out_path):
    real = json.load(open(real_path))["features"]
    syn = json.load(open(syn_path))
    key = lambda n, p, s: (n, p, s)
    by_key = {key(b["name"], b["premises"], b["state"]): b for b in syn}

    used = set()
    pairs = []
    unmatched = []
    for f in real:
        p = f["properties"]
        b = by_key.get(key(p["name"], p["premises"], p["state"]))
        if b is not None and id(b) not in used:
            used.add(id(b))
            pairs.append((f, b))
        else:
            unmatched.append(f)
    leftovers = [b for b in syn if id(b) not in used]
    pairs += list(zip(unmatched, leftovers))

    real_stall = {f["id"] for f, _ in pairs if f["properties"]["noms"]}
    pool = [b["stall"] for f, b in pairs if b["stall"] is not None and f["id"] not in real_stall]

    out = []
    for f, b in pairs:
        p = f["properties"]
        o = dict(b)
        o.update(id=f["id"], geom=f["geometry"], lon=f["geometry"]["coordinates"][0], lat=f["geometry"]["coordinates"][1], name=p["name"], premises=p["premises"], state=p["state"], ec_id=p["ec_id"])
        if p["noms"]:
            stall = dict(b["stall"] if b["stall"] is not None else pool.pop())
            text = stall["noms"].get("free_text") or "Sausage sizzle and cake stall run by the school community"
            noms = {k: True for k, v in p["noms"].items() if k != "free_text"}
            if "free_text" in p["noms"]:
                noms["free_text"] = text
            stall["noms"] = noms
            o["stall"] = stall
        else:
            o["stall"] = None
            o["has_approved_subs"] = False
        out.append(o)

    out.sort(key=lambda o: o["id"])
    json.dump(out, open(out_path, "w"))
    print(f"{len(out)} booths ({len(unmatched)} unmatched), {sum(1 for o in out if o['stall'])} stalls")


if __name__ == "__main__":
    main(*sys.argv[1:4])
