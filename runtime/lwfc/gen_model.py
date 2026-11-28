"""Generate include/lwfc/site_model.inc for LoadWise Factory Control (LWFC) from the archived Transfer Court survey.

The admission table is produced by runtime/square_dispatch.py header(), the exact derivation that was compiled
into the archived QNX route-admission program, so route admission in LWFC is identical to square_dispatch.cpp.
LWFC appends the fleet (operator_ui/static/square_fleet_dispatch.js specs), the declared disc radii
(sim/square_equipment.json envelopes, same formula as the browser dispatcher), the three controlled cells and
the north-arcade sidings. --check fails when the committed file is not current.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from runtime.square_dispatch import ROLES, header, model  # noqa: E402

SITE = ROOT / "results/endurance-v2/square-dispatch/site.json"
FLEET_JS = ROOT / "operator_ui/static/square_fleet_dispatch.js"
EQUIPMENT = ROOT / "sim/square_equipment.json"
OUT = ROOT / "include/lwfc/site_model.inc"
# The north arcade (west_n .. east_n) parallels the court rows 8.8 m away. It is never the only route between two
# stations, so a vehicle may wait there without isolating any station (checked below).
SIDINGS = ("west_n", "north_pass", "pack_exit", "east_n")
ASSETS = {"carrier": "carrier_f", "forklift": "forklift_d", "scout": "scout_c"}
LOADS = {"carrier": "case", "forklift": "pallet", "scout": "none"}


def lf_sha256(path):
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def fail(message):
    raise SystemExit("gen_model: " + message)


def fleet():
    """Parse the five vehicle specs and the handling durations from the browser dispatcher."""
    text = FLEET_JS.read_text(encoding="utf-8")
    spec = re.compile(r'\{id:"[^"]+",kind:"(carrier|forklift|scout)",code:"([A-Z0-9]+)",name:"[^"]*",'
                      r'origin:"([a-z_]+)",asset:"([a-z_]+)",speed:([0-9.]+)')
    found = [dict(kind=m[1], code=m[2], home=m[3], asset=m[4], speed=float(m[5])) for m in spec.finditer(text)]
    if [v["code"] for v in found] != ["CV1", "FL1", "SC1", "FL2", "CV2"]:
        fail("fleet specs in %s no longer list CV1 FL1 SC1 FL2 CV2" % FLEET_JS.name)
    work = {}
    for kind in ("forklift", "carrier"):
        m = re.search(kind + r':\{kind:"[^"]+",mass:[0-9.]+,travelHeight:[0-9.]+,pick:([0-9.]+),place:([0-9.]+)\}', text)
        if not m:
            fail("cargoWork for %s not found in %s" % (kind, FLEET_JS.name))
        work[kind] = (float(m[1]), float(m[2]))
    work["scout"] = (0.0, 0.0)  # the scout carries no load
    return sorted(found, key=lambda v: v["code"]), work


def radii():
    """Disc radius per class: hypot(envelope x, y) / 2 + 0.06 m, as square_fleet_dispatch.js reset() does."""
    equipment = {e["id"]: e for e in json.loads(EQUIPMENT.read_text(encoding="utf-8"))["equipment"]}
    return [math.hypot(*equipment[ASSETS[k]]["envelope_m"][:2]) * .5 + .06 for k in ROLES]


def adjacency(edges):
    out = {}
    for e in edges:
        out.setdefault(e["a"], []).append(e["id"])
        out.setdefault(e["b"], []).append(e["id"])
    return out


def connected_without(nodes, edges, removed):
    """Station nodes stay mutually connected (any width) when the removed nodes are taken out."""
    keep = [n["id"] for n in nodes if n["id"] not in removed]
    seen, stack = {keep[0]}, [keep[0]]
    while stack:
        u = stack.pop()
        for e in edges:
            for a, b in ((e["a"], e["b"]), (e["b"], e["a"])):
                if a == u and b not in removed and b not in seen:
                    seen.add(b)
                    stack.append(b)
    return seen


def generate():
    survey = SITE.read_bytes()
    site = json.loads(survey)
    nodes, edges, stations = model(site)
    digest = lf_sha256(SITE)
    if hashlib.sha256(survey).hexdigest() != digest:
        fail("site.json must be stored with LF line endings (raw and LF SHA-256 differ)")
    table = header(SITE)
    table_sha = hashlib.sha256(table).hexdigest()
    node_index = {n["id"]: i for i, n in enumerate(nodes)}
    station_index = {s["id"]: i for i, s in enumerate(stations)}
    adj = adjacency(edges)
    vehicles, work = fleet()
    disc = radii()
    f = lambda x: format(float(x), ".17g")

    # Cells. door_f: the edges carrying the shipping_gate portal flag (the portal on the route into Shipping F).
    gate_edges = [e["id"] for e in edges if e.get("gate") == "shipping_gate"]
    if len(gate_edges) != 1:
        fail("expected exactly one shipping_gate edge")
    portal = {p["id"]: p for p in site["portals"]}["shipping_gate"]
    # lift_w: the westmost dead-end station (one approach edge) served by a load-carrying class.
    points = {n["id"]: n["xy_m"] for n in nodes}
    lift_candidates = sorted((points[s["node"]][0], s["id"]) for s in stations
                             if len(adj[s["node"]]) == 1 and ({"carrier", "forklift"} & set(s["vehicles"])))
    lift_station = lift_candidates[0][1]
    lift_node = stations[station_index[lift_station]]["node"]
    cells = [("door_f", 0, -1, gate_edges, "shipping_gate"),
             ("lift_w", 1, station_index[lift_station], adj[lift_node], "-"),
             ("conveyor_b", 2, station_index["conveyor"], adj[stations[station_index["conveyor"]]["node"]], "-")]
    for name in SIDINGS:
        if name not in node_index or any(s["node"] == name for s in stations):
            fail("siding %s must be a non-station node" % name)
    reach = connected_without(nodes, edges, set(SIDINGS))
    if not all(s["node"] in reach for s in stations):
        fail("the sidings would isolate a station")

    out = ["// Generated by runtime/lwfc/gen_model.py. Do not edit; run: python runtime/lwfc/gen_model.py",
           "// Survey: results/endurance-v2/square-dispatch/site.json (LF SHA-256 %s)." % digest,
           "// The admission block below is runtime/square_dispatch.py header() verbatim (SHA-256 %s)," % table_sha,
           "// the table compiled into the archived QNX route-admission program square-dispatch-4f26b7cb870805aa.",
           "// Fleet: operator_ui/static/square_fleet_dispatch.js specs and cargoWork. Disc radii: sim/square_equipment.json",
           "// envelopes (LF SHA-256 %s), radius = hypot(x, y) / 2 + 0.06 m." % lf_sha256(EQUIPMENT),
           "namespace lwfc {", "namespace site {"]
    out.append(table.decode("ascii").rstrip("\n"))
    out += ['constexpr char site_sha256[]="%s";' % digest,
            'constexpr char site_sha256_16[]="%s";' % digest[:16],
            'constexpr char admission_table_sha256[]="%s";' % table_sha,
            "constexpr double bounds_xy_m[4]={%s};" % ",".join(map(f, site["bounds_xy_m"])),
            "// Per class (carrier, forklift, scout): declared disc radius, carried load kind, handling durations.",
            "constexpr double disc_radius_m[3]={%s};" % ",".join(map(f, disc)),
            "constexpr const char* class_load[3]={%s};" % ",".join('"%s"' % LOADS[k] for k in ROLES),
            "constexpr int pick_ms[3]={%s};" % ",".join(str(round(work[k][0] * 1000)) for k in ROLES),
            "constexpr int place_ms[3]={%s};" % ",".join(str(round(work[k][1] * 1000)) for k in ROLES),
            "// Fleet sorted by id: id, class index, home station index, speed limit (m/s).",
            "constexpr Vehicle fleet[]={"]
    for v in vehicles:
        out.append('{"%s",%d,%d,%s},' % (v["code"], ROLES.index(v["kind"]), station_index[v["home"]], f(v["speed"])))
    out += ["};", "// Cells: name, kind (0 door, 1 lift, 2 conveyor), station index or -1, guarded edges, portal.",
            "constexpr Cell cells[]={"]
    for name, kind, station, guarded, portal_id in cells:
        mask = "".join("1" if e["id"] in guarded else "0" for e in edges)
        out.append('{"%s",%d,%d,"%s","%s"},' % (name, kind, station, mask, portal_id))
    out += ["};",
            "constexpr double door_portal_xy_m[2]={%s};" % ",".join(map(f, portal["xy_m"])),
            "constexpr int sidings[]={%s};" % ",".join(str(node_index[n]) for n in SIDINGS),
            "} // namespace site", "} // namespace lwfc", ""]
    return "\n".join(out).encode("ascii")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="fail when include/lwfc/site_model.inc is not current")
    args = parser.parse_args()
    data = generate()
    if args.check:
        current = OUT.read_bytes().replace(b"\r\n", b"\n") if OUT.is_file() else b""
        if current != data:
            raise SystemExit("gen_model: include/lwfc/site_model.inc is not current; run python runtime/lwfc/gen_model.py")
        print("site_model.inc current (%d bytes, SHA-256 %s)" % (len(data), hashlib.sha256(data).hexdigest()))
        return
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_bytes(data)
    print("wrote %s (%d bytes, SHA-256 %s)" % (OUT.relative_to(ROOT).as_posix(), len(data), hashlib.sha256(data).hexdigest()))


if __name__ == "__main__":
    main()
