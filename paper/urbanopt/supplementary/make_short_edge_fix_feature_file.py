#!/usr/bin/env python3
"""SUPPLEMENTARY: feature file in which the footprint of ONE building is simplified.

way_399725111 (full_service_restaurant) fails in the standard URBANopt run: its footprint
has a 1.61 m edge, URBANopt's perimeter/core zoning turns that edge into a perimeter zone
of 0.02 m2 floor area, and EnergyPlus stops with "Temperature (high) out of bounds" in
that zone. Here the vertex that creates the short edge is removed (the one whose removal
changes the footprint area least). Everything else is identical to the main feature file.

    python3 make_short_edge_fix_feature_file.py <main feature file> <output feature file> <feature id>
"""
import json
import math
import sys


def xy(ring):
    lat0 = sum(p[1] for p in ring) / len(ring)
    r = 6378137.0
    return [(math.radians(p[0]) * r * math.cos(math.radians(lat0)), math.radians(p[1]) * r) for p in ring]


def area(ring):
    pts = xy(ring)
    return abs(sum(pts[i][0] * pts[i + 1][1] - pts[i + 1][0] * pts[i][1] for i in range(len(pts) - 1))) / 2


def main():
    src, dst, fid = sys.argv[1:4]
    d = json.load(open(src))
    for f in d["features"]:
        if f["properties"]["id"] != fid:
            continue
        ring = f["geometry"]["coordinates"][0]
        assert ring[0] == ring[-1]
        open_ring = ring[:-1]
        pts = xy(ring)
        n = len(open_ring)
        lengths = [math.dist(pts[i], pts[i + 1]) for i in range(n)]
        k = min(range(n), key=lambda i: lengths[i])          # shortest edge: vertex k -> k+1
        a0 = area(ring)
        best = None
        for drop in (k, (k + 1) % n):                        # try removing either end
            new_open = [p for i, p in enumerate(open_ring) if i != drop]
            new_ring = new_open + [new_open[0]]
            da = area(new_ring) - a0
            if best is None or abs(da) < abs(best[1]):
                best = (new_ring, da, drop)
        f["geometry"]["coordinates"][0] = best[0]
        print(f"{fid}: shortest edge {lengths[k]:.2f} m, removed vertex {best[2]}, "
              f"footprint area {a0:.2f} -> {a0 + best[1]:.2f} m2 ({100 * best[1] / a0:+.2f} %), "
              f"{n} -> {n - 1} vertices")
    json.dump(d, open(dst, "w"), indent=1)


if __name__ == "__main__":
    main()
