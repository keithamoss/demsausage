#!/usr/bin/env python3
"""Recolour OpenFreeMap's Positron style toward today's Mapbox Studio base map (doc 15 §4.6).

Usage: python3 recolour.py POSITRON_JSON OUT_JSON
POSITRON_JSON is https://tiles.openfreemap.org/styles/positron. Today's map is neutral grey:
near-white land, mid-grey water, white roads with pale casings, grey letter-spaced suburb labels.
"""
import json
import sys

PAINT = {
    "background": {"background-color": "#f5f5f5"},
    "park": {"fill-color": "#ececec"},
    "water": {"fill-color": "#d3d3d3"},
    "landuse_residential": {"fill-color": "#f2f2f2"},
    "landcover_wood": {"fill-color": "#e9e9e9"},
    "waterway": {"line-color": "#d3d3d3"},
    "building": {"fill-color": "#ebebeb", "fill-outline-color": "#dddddd"},
    "highway_minor": {"line-color": "#e6e6e6"},
    "highway_major_casing": {"line-color": "#dcdcdc"},
    "highway_motorway_casing": {"line-color": "#d6d6d6"},
    "waterway_line_label": {"text-color": "#a0a0a0"},
    "water_name_point_label": {"text-color": "#9a9a9a"},
    "water_name_line_label": {"text-color": "#9a9a9a"},
    "highway-name-minor": {"text-color": "#8a8a8a"},
    "highway-name-major": {"text-color": "#8a8a8a"},
    "label_other": {"text-color": "#8c8c8c"},
    "label_village": {"text-color": "#7a7a7a"},
    "label_town": {"text-color": "#6a6a6a"},
    "label_state": {"text-color": "#8c8c8c"},
    "label_city": {"text-color": "#555555"},
    "label_city_capital": {"text-color": "#555555"},
}
UPPERCASE = {"label_other", "label_village", "label_state", "highway-name-major", "highway-name-minor"}


def main(src, out):
    s = json.load(open(src))
    s["sources"].pop("ne2_shaded", None)  # unused by any layer; avoids a fetch
    for layer in s["layers"]:
        layer.setdefault("paint", {}).update(PAINT.get(layer["id"], {}))
        if layer["id"] in UPPERCASE:
            layer.setdefault("layout", {})["text-transform"] = "uppercase"
            layer["layout"]["text-letter-spacing"] = 0.15
    s["name"] = "Democracy Sausage grey (from OpenFreeMap Positron)"
    json.dump(s, open(out, "w"), separators=(",", ":"))


if __name__ == "__main__":
    main(*sys.argv[1:3])
