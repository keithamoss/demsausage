#!/usr/bin/env python3
"""Write the static data trees for each layout in the measurement (doc 15 §4.4).

Usage: python3 build_layouts.py BOOTHS_JSON OUT_DIR [REAL_MAP_JSON]
  BOOTHS_JSON comes from gen_data.py (then use_real_points.py).
  REAL_MAP_JSON, if given, is served byte-for-byte as today's /api/0.1/map/ response.
  OUT_DIR/<layout>/ gets the files that layout serves, each with .gz, .br5 and .br11 copies.

Layouts:
  today    today's API, reproduced: /api/0.1/map/ GeoJSON here; search/lookup/nearby are answered
           by server.mjs from booths.json, in today's serializer shapes.
  full     one fuller points file carrying every card field the site reads.
  tiles    light points file + card files per web-mercator tile at zoom TILE_Z.
  booth    light points file + one card file per booth.
  chunks   light points file + card files of CHUNK booths in Hilbert-curve order.
  bgall    chunks, plus cards/all.json loaded in the background once the map is drawn.
  bgview   chunks, with the chunks covering the visible map loaded in the background.

The site's files leave out fields the public UI never reads (doc 15 round 60): extras, facility_type,
stall.source, favourited, extra_info, first/latest_report and booth opening_hours.
(wheelchair_access_description stays: pollingPlaceCard.tsx reads it, and crashes without it.)
Points features carry the booth id at the feature level only, as today's map file does.
The 'today' layout keeps today's exact shape.
"""

import gzip
import json
import math
import os
import sys
from collections import defaultdict

import brotli

ELECTION_ID = 58
TILE_Z = 11  # worst tile ~190 booths (inner Sydney); most tiles hold 1-6 booths
CHUNK = 100

ELECTION = {
    "id": ELECTION_ID,
    "name": "Federal Election 2025",
    "name_url_safe": "federal_election_2025",
    "short_name": "FED 2025",
    "geom": {"type": "Polygon", "coordinates": [[[112.9, -43.7], [153.7, -43.7], [153.7, -10.6], [112.9, -10.6], [112.9, -43.7]]]},
    "is_hidden": False,
    "is_primary": True,
    "is_federal": True,
    "is_state": False,
    "election_day": "2027-05-03T00:00:00+10:00",
    "polling_places_loaded": True,
    "jurisdiction": "aus",
}


def dump(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    raw = json.dumps(obj, separators=(",", ":"), sort_keys=True).encode()
    with open(path, "wb") as f:
        f.write(raw)
    precompress(path, raw)
    return len(raw)


def precompress(path, raw):
    with open(path + ".gz", "wb") as f:
        f.write(gzip.compress(raw, compresslevel=6, mtime=0))
    with open(path + ".br5", "wb") as f:
        f.write(brotli.compress(raw, quality=5))
    with open(path + ".br11", "wb") as f:
        f.write(brotli.compress(raw, quality=11))
    with open(path + ".live", "wb") as f:  # the live site: gzip ~level 1 via Cloudflare, uncached
        f.write(gzip.compress(raw, compresslevel=1, mtime=0))


def map_noms(stall):
    """Today's NomsBooleanJSONField: free_text becomes True, only true flags kept."""
    if stall is None:
        return None
    out = {}
    for k, v in stall["noms"].items():
        if k == "free_text":
            if v is not None:
                out[k] = True
        elif v is True:
            out[k] = v
    return out


def today_point(b):
    return {
        "type": "Feature",
        "id": b["id"],
        "geometry": b["geom"],
        "properties": {"noms": map_noms(b["stall"]), "name": b["name"], "premises": b["premises"], "state": b["state"], "ec_id": b["ec_id"]},
    }


def site_card(b):
    s = b["stall"]
    return {
        "id": b["id"],
        "name": b["name"],
        "premises": b["premises"],
        "state": b["state"],
        "geom": b["geom"],
        "address": b["address"],
        "divisions": b["divisions"],
        "entrance_desc": b["entrance_desc"],
        "booth_info": b["booth_info"],
        "wheelchair_access": b["wheelchair_access"],
        "wheelchair_access_description": b["wheelchair_access_description"],
        "chance_of_sausage": b["chance_of_sausage"],
        "has_approved_subs": b["has_approved_subs"],
        "stall": None
        if s is None
        else {"noms": s["noms"], "name": s["name"], "description": s["description"], "opening_hours": s["opening_hours"], "website": s["website"]},
    }


def light_point(b, key):
    f = today_point(b)
    f["properties"]["cf"] = key
    return f


def tile_key(b):
    n = 2**TILE_Z
    lon, lat = b["geom"]["coordinates"]
    x = int((lon + 180) / 360 * n)
    y = int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n)
    return f"t{TILE_Z}-{x}-{y}"


def hilbert_index(x, y, order=16):
    d = 0
    s = 1 << (order - 1)
    while s > 0:
        rx = 1 if x & s else 0
        ry = 1 if y & s else 0
        d += s * s * ((3 * rx) ^ ry)
        if ry == 0:
            if rx == 1:
                x = s - 1 - x
                y = s - 1 - y
            x, y = y, x
        s >>= 1
    return d


def fc(features):
    return {"type": "FeatureCollection", "features": features}


def common(root):
    dump(f"{root}/api/0.1/elections/public/index.json", [ELECTION])
    dump(f"{root}/api/0.1/elections/upcoming/index.json", [])


def dump_raw(path, raw):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(raw)
    precompress(path, raw)
    return len(raw)


def main(booths_path, out_dir, real_map=None):
    booths = json.load(open(booths_path))
    sizes = {}

    # today
    root = f"{out_dir}/today"
    common(root)
    if real_map:
        sizes["today points"] = dump_raw(f"{root}/api/0.1/map/index.json", open(real_map, "rb").read())
    else:
        sizes["today points"] = dump(f"{root}/api/0.1/map/index.json", fc([today_point(b) for b in booths]))

    # full
    root = f"{out_dir}/full"
    common(root)
    feats = []
    for b in booths:
        f = today_point(b)
        f["properties"]["card"] = site_card(b)
        feats.append(f)
    sizes["full points"] = dump(f"{root}/data/{ELECTION_ID}/points.json", fc(feats))

    # grouped layouts
    def grouped(name, key_of):
        root = f"{out_dir}/{name}"
        common(root)
        groups = defaultdict(dict)
        keys = {}
        for b in booths:
            k = key_of(b)
            keys[b["id"]] = k
            groups[k][str(b["id"])] = site_card(b)
        sizes[f"{name} points"] = dump(f"{root}/data/{ELECTION_ID}/points.json", fc([light_point(b, keys[b["id"]]) for b in booths]))
        card_bytes = []
        for k, cards in groups.items():
            obj = next(iter(cards.values())) if name == "booth" else cards
            card_bytes.append(dump(f"{root}/data/{ELECTION_ID}/cards/{k}.json", obj))
        card_bytes.sort()
        sizes[f"{name} card files"] = f"{len(card_bytes)} files, median {card_bytes[len(card_bytes) // 2]} B, max {card_bytes[-1]} B raw"

    grouped("booth", lambda b: f"b{b['id']}")
    grouped("tiles", tile_key)

    order = sorted(
        booths,
        key=lambda b: hilbert_index(int((b["geom"]["coordinates"][0] + 180) / 360 * 65535), int((b["geom"]["coordinates"][1] + 90) / 180 * 65535)),
    )
    chunk_of = {b["id"]: f"c{i // CHUNK}" for i, b in enumerate(order)}
    grouped("chunks", lambda b: chunk_of[b["id"]])
    # Background-load candidates (bgall, bgview) are served from the chunks tree; bgall also
    # loads every card in one file once the map is drawn.
    sizes["all cards file"] = dump(f"{out_dir}/chunks/data/{ELECTION_ID}/cards/all.json", {str(b["id"]): site_card(b) for b in booths})

    for k, v in sizes.items():
        print(f"{k}: {v}")


if __name__ == "__main__":
    main(*sys.argv[1:4])
