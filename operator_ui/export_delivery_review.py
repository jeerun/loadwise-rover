"""Build a local, gate-aware optical replay next to the two One Carton MP4s."""
import argparse
import html
import json
from pathlib import Path

from isaac_bridge.reach_delivery import (GATE, RECEIPT, ROOT, SHOTS, check, sha, studio)
from operator_ui.pallet_fit import fit_report
from operator_ui.reach_support import elevation, support_report

STUDY = ROOT/"results/web-sweep/reach-balance"
OUT = STUDY/"delivery"
SOURCE = Path(__file__).resolve().parent/"static"
NAME = "Open-Delivery.html"
VIDEOS = ["LoadWise-One-Carton.mp4", "LoadWise-One-Carton-4K.mp4"]


def caption_ranges():
    def stamp(t):
        return round(sum(float(part)*scale for part, scale in zip(t.replace(",", ".").split(":"),
                                                                  [3600, 60, 1], strict=True)), 3)

    result = []
    for i, block in enumerate((OUT/"captions.srt").read_text("utf-8").strip().split("\n\n"), 1):
        counter, clocks, line = block.split("\n", 2)
        start, stop = map(stamp, clocks.split(" --> "))
        if int(counter) != i or not 0 <= start < stop < SHOTS/30 or result and start < result[-1][1]:
            raise ValueError("Unordered narration")
        result.append([start, stop, " ".join(line.splitlines())])
    return result


def sources():
    ticket = studio.read(RECEIPT)
    track = studio.read(OUT/"delivery.json.gz")
    master = STUDY/"film/track.json.gz"
    check(track, studio.read(master))
    if track["master"] != sha(master):
        raise ValueError("Wrong handoff take")
    estimate = studio.read(STUDY/"analysis.json")
    slot, = (s for s in estimate["slots"] if s["id"] == ticket["unit_id"])
    withdrawal = ticket["withdrawal"]
    if (estimate["model"] != withdrawal["model"] or slot["net_kg"] != ticket["net_kg"]
            or slot["loaded_kg"] != withdrawal["loaded_kg"]
            or abs(slot["cg_pickup_mm"]-1000*withdrawal["cg_height_m"]) > 1e-5):
        raise ValueError("Different vehicle or load in balance estimate")
    support = support_report(track, ticket, slot)
    for record in support["cases"]:
        record["nominal_svg"] = elevation(support["geometry"], record)
        record["excluded_svg"] = elevation(support["geometry"], record, excluded=True)
    cells, phases, frames = [], [], track["frames"]
    for f in frames:
        if f["phase"] not in phases:
            phases.append(f["phase"])
        cart, pt = f["cart"], f["feeder"]
        sample = [f["clock"], phases.index(f["phase"]), *cart["vehicle_xy_m"], cart["vehicle_heading_rad"],
                  cart["mast_m"], pt["x_m"], pt["y_m"], pt["yaw_rad"], pt["station_m"], pt["speed_m_s"],
                  *cart["cargo_center_xyz_m"]]
        cells.append([round(x, 8) for x in sample])
    events = []
    for row in ticket["events"]:
        events.append([next(i for i, frame in enumerate(frames) if frame["clock"] >= row["time_s"]), row["time_s"]])
    site, hall = studio.read(ROOT/"sim/factory_square.json"), studio.read(ROOT/"sim/shipping_f.json")
    return dict(positions=cells, phases=phases, events=events, gate=GATE, videos=VIDEOS,
                registration=fit_report(track, ticket), support=support,
                balance=dict(pick=slot["cg_pickup_mm"]/1000, low=slot["cg_travel_mm"]/1000,
                             rear=estimate["ballast_kg"], speed=withdrawal["speed_cap_mps"]),
                ticket={k: ticket[k] for k in ("contents", "unit_id", "net_kg", "rack_kg", "base_kg",
                         "transport_kg", "route_m", "delivery_s", "travel_mast_m", "height_m")},
                banks=[p for p in site["banks"] if p["id"] in ("shipping", "outbound")],
                portal=next(p for p in site["portals"] if p["id"] == "south_e"),
                fixtures=site["fixtures"]+[p for p in hall["fixtures"] if p["kind"] == "rack"],
                captions=caption_ranges(), job_sha=sha(OUT/"delivery.json.gz"))


def export():
    data = sources()
    raw = json.dumps(data, separators=(",", ":"), allow_nan=False, ensure_ascii=True).replace("<", r"\u003c")
    template, css, js = ((SOURCE/f"delivery_review.{k}").read_text("utf8") for k in ("html", "css", "js"))
    for tag, value in [("STYLES", css), ("JOURNAL", raw), ("PLAYER", js),
                       ("ORDER", html.escape(data["ticket"]["unit_id"]))]:
        if template.count("@"+tag+"@") != 1:
            raise ValueError(tag)
        template = template.replace("@"+tag+"@", value)
    return template.encode("utf-8")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("output", type=Path)
    p.add_argument("--check", action="store_true")
    args = p.parse_args()
    raw = export()
    if args.check:
        if args.output.read_bytes() != raw:
            raise SystemExit("Outdated delivery viewer")
    else:
        with args.output.open("xb") as f:
            f.write(raw)
    print(NAME, len(raw), "bytes", sha(args.output))


if __name__ == "__main__":
    main()
