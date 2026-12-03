#!/usr/bin/env python3
"""Generate synthetic Federal 2025 booths and stalls for the layout measurement (doc 15 §4.4).

Booths: the AEC's public Federal 2025 polling place list (ordinary polling places, type 1), merged
by premises the way Democracy Sausage stores multi-division booths, plus the repo's overseas list.
Everything else (stalls, free text, booth descriptions) is synthetic, drawn to match the real
distributions in ../booth_stats_federal_2025.csv. No real submissions are used.

Usage:
  python3 gen_data.py AEC_CSV OVERSEAS_CSV OUT_DIR

AEC_CSV: https://results.aec.gov.au/31496/Website/Downloads/GeneralPollingPlacesDownload-31496.csv
OVERSEAS_CSV: scrapers/federal_overseas_polling_places/overseas_polling_places_2025.csv
Writes OUT_DIR/booths.json (today's PollingPlacesSerializerForLookup shape plus lon/lat and ec_id).
"""

import bisect
import csv
import json
import os
import random
import re
import sys
from collections import Counter, defaultdict

random.seed(2025)
HERE = os.path.dirname(os.path.abspath(__file__))

# ---------------------------------------------------------------------------------------------
# Real distributions (booth_stats_federal_2025.csv)
# ---------------------------------------------------------------------------------------------


def load_stats():
    stats = defaultdict(dict)
    with open(os.path.join(HERE, "..", "booth_stats_federal_2025.csv"), newline="") as f:
        for r in csv.DictReader(f):
            stats[r["section"]][r["item"]] = r["value"]
    return stats


STATS = load_stats()
LEN_SECTION = next(k for k in STATS if k.startswith("2 text length"))


def length_sampler(field):
    """Returns (n_nonempty, sample()) from 'n=..; p10 p25 p50 p75 p90 p99; max=..'."""
    v = STATS[LEN_SECTION][field]
    m = re.match(r"n=(\d+); ([\d ]+|-); max=(\d+)", v)
    n = int(m.group(1))
    if n == 0:
        return 0, lambda: 0
    p = [int(x) for x in m.group(2).split()]
    mx = int(m.group(3))
    qs = [0.0, 0.1, 0.25, 0.5, 0.75, 0.9, 0.99, 1.0]
    vals = [max(1, int(p[0] * 0.6)), *p, mx]

    def sample():
        u = random.random()
        i = bisect.bisect_right(qs, u) - 1
        i = min(i, len(qs) - 2)
        t = (u - qs[i]) / (qs[i + 1] - qs[i])
        return max(1, round(vals[i] + t * (vals[i + 1] - vals[i])))

    return n, sample


def categorical(section):
    items = STATS[section]
    keys = list(items)
    weights = [int(items[k]) for k in keys]
    return keys, weights


# ---------------------------------------------------------------------------------------------
# Synthetic English-like text: content drives compression, so use real words, not random chars
# ---------------------------------------------------------------------------------------------

WORDS = """the a and of to in for on at with by from we our your you will be is are have has
sausage sizzle bbq barbecue cake stall bake sale coffee tea drinks cold hot fresh homemade
school public primary college community hall church centre parents friends p&c association
fundraising raise money support kids students class year local club scouts guides rotary
lions volunteers team morning afternoon until sold out early come along say hello grab bite
vegetarian vegan gluten free halal options available onions bread sauce mustard eftpos cash
only card accepted near entrance gate car park front main building library oval playground
canteen lemonade slices muffins scones cookies brownies jams pickles plants books raffle
prizes tickets lucky draw sponsored donated thanks all who help every dollar goes towards new
equipment excursions garden music sports program upgrade shade sail classroom resources
please bring reusable bags also selling coffee from 7am see you on election day""".split()

SITE_WORDS = "school community hall church centre college primary public uniting anglican catholic".split()


def text_of_length(n, capitalise=True):
    out = []
    length = 0
    while length < n:
        w = random.choice(WORDS)
        out.append(w)
        length += len(w) + 1
        if random.random() < 0.12:
            out[-1] += random.choice([".", ",", "!"])
    s = " ".join(out)[:n].rstrip()
    if capitalise and s:
        s = s[0].upper() + s[1:]
    return s


def stall_name(n):
    base = f"{random.choice(['St', 'Mt', 'North', 'South', 'East', 'West', 'Lake', 'Glen'])} {random.choice(WORDS).title()} {random.choice(SITE_WORDS).title()} {random.choice(['P&C', 'Fundraiser', 'Sausage Sizzle', 'Bake Sale', 'Parents Association', 'Scouts'])}"
    while len(base) < n:
        base += " " + random.choice(WORDS).title()
    return base[:n].rstrip()


def opening_hours(n):
    s = random.choice(["8am-2pm", "8am - 3pm", "7:30am-1pm", "8 till late", "9am to 4pm", "From 8am until sold out", "8am-6pm or until sold out"])
    while len(s) < n:
        s += " " + random.choice(WORDS)
    return s[:n]


def website(n):
    s = f"https://www.{random.choice(SITE_WORDS)}{random.choice(WORDS)}{random.randint(1, 99)}.org.au/"
    while len(s) < n:
        s += random.choice(WORDS) + "/"
    return s[:n]


# ---------------------------------------------------------------------------------------------
# Booths
# ---------------------------------------------------------------------------------------------


def load_booths(aec_csv, overseas_csv):
    with open(aec_csv, encoding="utf-8-sig") as f:
        lines = f.readlines()[1:]  # first line is a title
    rows = [r for r in csv.DictReader(lines) if r["PollingPlaceTypeID"] == "1" and r["Latitude"]]
    groups = defaultdict(list)
    for r in rows:
        groups[(r["PremisesNm"], r["PremisesAddress1"], r["PremisesSuburb"], r["State"])].append(r)
    booths = []
    for (_premises, _a1, _sub, _state), rs in groups.items():
        r = rs[0]
        name = re.sub(r"\s*\([^)]*\)\s*$", "", r["PollingPlaceNm"]).strip()
        addr = ", ".join(x for x in (r["PremisesAddress1"], r["PremisesAddress2"], r["PremisesAddress3"]) if x)
        addr = f"{addr}, {r['PremisesSuburb'].title()} {r['PremisesStateAb']} {r['PremisesPostCode']}".strip(", ")
        booths.append(
            {
                "name": name,
                "premises": r["PremisesNm"],
                "address": addr,
                "state": r["State"],
                "divisions": sorted({x["DivisionNm"] for x in rs}),
                "lon": round(float(r["Longitude"]), 6),
                "lat": round(float(r["Latitude"]), 6),
                "ec_id": int(r["PollingPlaceID"]),
            }
        )
    with open(overseas_csv, encoding="utf-8-sig") as f:
        for i, r in enumerate(csv.DictReader(f)):
            if not r["Lat"] or not r["Long"]:
                continue
            booths.append(
                {
                    "name": r["PPName"],
                    "premises": r["PremisesName"],
                    "address": r["Address1"],
                    "state": "Overseas",
                    "divisions": [],
                    "lon": round(float(r["Long"].strip()), 6),
                    "lat": round(float(r["Lat"].strip()), 6),
                    "ec_id": 900000 + i,
                }
            )
    booths.sort(key=lambda b: (b["state"], b["name"], b["premises"]))
    for i, b in enumerate(booths):
        b["id"] = 100000 + i
    return booths


# ---------------------------------------------------------------------------------------------
# Stalls and noms (marginals from the stats)
# ---------------------------------------------------------------------------------------------

NOMS_KEYS = ["bbq", "cake", "coffee", "vego", "halal", "bacon_and_eggs", "free_text", "run_out"]


def make_noms_sets(n_stalls):
    marg = {k: int(v) for k, v in STATS["3 noms key (stalls setting it)"].items()}
    per_stall = {int(k): int(v) for k, v in STATS["4 noms keys per stall"].items()}
    scale = n_stalls / sum(per_stall.values())
    n_nothing = round(marg.pop("nothing") * scale)
    counts = []
    for k, v in sorted(per_stall.items()):
        c = round(v * scale)
        if k == 1:
            c -= n_nothing
        counts += [k] * max(c, 0)
    counts = counts[: n_stalls - n_nothing]
    while len(counts) < n_stalls - n_nothing:
        counts.append(1)
    # Draw the largest sets first, each key weighted by its remaining marginal, so the totals land close.
    counts.sort(reverse=True)
    remaining = {k: v * scale for k, v in marg.items()}
    sets = [{"nothing": True} for _ in range(n_nothing)]
    for k in counts:
        chosen = set()
        pool = [x for x in NOMS_KEYS if not (x == "run_out" and k < 2)]
        while len(chosen) < k and len(chosen) < len(pool):
            cands = [x for x in pool if x not in chosen]
            w = [max(remaining.get(x, 0), 0.01) for x in cands]
            x = random.choices(cands, w)[0]
            chosen.add(x)
            remaining[x] = remaining.get(x, 0) - 1
        sets.append({x: True for x in chosen})
    random.shuffle(sets)
    return sets


def build(aec_csv, overseas_csv, out_dir):
    booths = load_booths(aec_csv, overseas_csv)
    n = len(booths)
    target = int(STATS["1 totals"]["booths"])
    print(f"booths: {n} (database had {target} active)")

    # chance_of_sausage, then stalls weighted by it (assumption: stalls are likelier where the chance is higher)
    cos_keys, cos_w = categorical("10 chance_of_sausage")
    weight_by_cos = {"(null)": 1.0, "0": 0.6, "1": 1.0, "2": 1.3, "3": 1.6, "4": 2.0}
    for b in booths:
        b["chance_of_sausage"] = None if b["state"] == "Overseas" else random.choices(cos_keys, cos_w)[0]
    n_stalls = round(int(STATS["1 totals"]["booths_with_stall"]) * n / target)
    domestic = [b for b in booths if b["state"] != "Overseas"]
    w = [weight_by_cos[b["chance_of_sausage"] or "(null)"] for b in domestic]
    stall_booths = set()
    while len(stall_booths) < n_stalls:
        stall_booths.add(random.choices(range(len(domestic)), w)[0])
    stall_list = [domestic[i] for i in sorted(stall_booths)]

    noms_sets = make_noms_sets(len(stall_list))
    _, s_name = length_sampler("stall.name")
    _, s_desc = length_sampler("stall.description")
    _, s_hours = length_sampler("stall.opening_hours")
    _, s_web = length_sampler("stall.website")
    _, s_free = length_sampler("stall.noms.free_text")
    _, s_extra = length_sampler("stall.extra_info")
    _, s_src = length_sampler("stall.source")
    scale = len(stall_list) / int(STATS["1 totals"]["booths_with_stall"])

    def n_of(field):
        return round(int(re.match(r"n=(\d+)", STATS[LEN_SECTION][field]).group(1)) * scale)

    # Owner-style submissions carry the text fields; most stalls are noms-only.
    owners = random.sample(range(len(stall_list)), min(len(stall_list), n_of("stall.description")))
    owner_set = set(owners)
    named = set(random.sample(owners, min(len(owners), n_of("stall.name"))))
    hours = set(random.sample(owners, min(len(owners), n_of("stall.opening_hours"))))
    webs = set(random.sample(owners, min(len(owners), n_of("stall.website"))))
    extras_i = set(random.sample(owners, min(len(owners), n_of("stall.extra_info"))))
    fav = set(random.sample(range(len(stall_list)), round(int(STATS["1 totals"]["favourited"]) * scale)))
    sources = ["Direct", "Facebook", "Twitter", "Instagram", "Tip-off", "Community group", "Media report"]

    for i, b in enumerate(stall_list):
        noms = dict(noms_sets[i])
        if noms.get("free_text"):
            noms["free_text"] = text_of_length(s_free())
        b["stall"] = {
            "noms": noms,
            "name": stall_name(s_name()) if i in named else "",
            "description": text_of_length(s_desc()) if i in owner_set else "",
            "opening_hours": opening_hours(s_hours()) if i in hours else "",
            "favourited": i in fav,
            "website": website(s_web()) if i in webs else "",
            "extra_info": text_of_length(s_extra()) if i in extras_i else "",
            "first_report": "2025-04-2%dT0%d:1%d:00+10:00" % (random.randint(1, 9), random.randint(0, 9), random.randint(0, 9)),
            "latest_report": "2025-05-0%dT0%d:2%d:00+10:00" % (random.randint(1, 3), random.randint(0, 9), random.randint(0, 9)),
            "source": random.choice(sources)[: max(6, s_src())],
        }
    for b in booths:
        b.setdefault("stall", None)

    # Booth fields
    _, b_entr = length_sampler("booth.entrance_desc")
    _, b_info = length_sampler("booth.booth_info")
    wa_keys, wa_w = categorical("8 wheelchair_access")
    ft_keys, ft_w = categorical("9 facility_type")
    n_entr = n_of_b = round(int(re.match(r"n=(\d+)", STATS[LEN_SECTION]["booth.entrance_desc"]).group(1)) * n / target)
    entr = set(random.sample(range(n), min(n, n_entr)))
    info = set(random.sample(range(n), round(84 * n / target)))
    has_subs_target = round(int(STATS["1 totals"]["has_approved_subs"]) * n / target)
    stall_ids = [b["id"] for b in stall_list]
    subs = set(random.sample(stall_ids, min(len(stall_ids), has_subs_target)))
    for i, b in enumerate(booths):
        b["geom"] = {"type": "Point", "coordinates": [b["lon"], b["lat"]]}
        b["facility_type"] = None if (ft := random.choices(ft_keys, ft_w)[0]) == "(none)" else ft
        b["booth_info"] = text_of_length(b_info()) if i in info else ""
        b["wheelchair_access"] = random.choices(wa_keys, wa_w)[0]
        b["wheelchair_access_description"] = ""
        b["entrance_desc"] = text_of_length(b_entr()) if i in entr else ""
        b["opening_hours"] = ""
        b["chance_of_sausage"] = None if b["chance_of_sausage"] in (None, "(null)") else int(b["chance_of_sausage"])
        b["extras"] = {
            "AdvBoothLocation": text_of_length(random.randint(8, 30)),
            "CCD": str(random.randint(10000000000, 99999999999)),
            "DecVoteEst": str(random.randint(0, 400)),
            "NoOfDecIssuingOff": str(random.randint(0, 4)),
            "NoOrdIssuingOff": str(random.randint(1, 12)),
            "OrdVoteEst": str(random.randint(100, 4000)),
        }
        b["has_approved_subs"] = b["id"] in subs

    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "booths.json"), "w") as f:
        json.dump(booths, f, separators=(",", ":"))
    print(f"stalls: {len(stall_list)}; nothing-only: {sum(1 for s in noms_sets if s == {'nothing': True})}")
    keys = Counter(k for b in stall_list for k in b["stall"]["noms"])
    print("noms keys:", dict(keys))
    print("keys per stall:", dict(sorted(Counter(len(b["stall"]["noms"]) for b in stall_list).items())))
    print("divisions per booth:", dict(sorted(Counter(len(b["divisions"]) for b in booths).items())))


if __name__ == "__main__":
    build(*sys.argv[1:4])
