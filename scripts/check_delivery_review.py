"""Check the two-robot delivery, operator release and private review receipts without a GPU."""
import argparse
from hashlib import sha256
from itertools import groupby
import json
import math
from pathlib import Path
import re

from isaac_bridge.capture_reach_delivery import SCOPE, SCRIPTS
from isaac_bridge.delivery_cameras import plans
from isaac_bridge.reach_delivery import (GATE, GEOMETRY, OVERLAP, RECEIPT, ROOT, SHOTS, check, require,
                                         sha, studio)
from operator_ui.export_delivery_review import NAME, OUT, STUDY, VIDEOS, caption_ranges, export
from operator_ui.pallet_fit import fit_report, margins
from operator_ui.reach_support import support_report
from scripts.check_reach_balance_release import SITE, UNIT, deployment

ORDER = OUT/"delivery.json.gz"
SCREEN = {
    "opened": 0, "pickup": 492, "on-board": 1112, "clear": 1171, "expanded": 1171,
    "gate": GATE, "guard": GATE, "set-down": 2068, "arrived": 2106
}
WIDTHS = [(1920, 1080), (3840, 2160)]


def read(file):
    return json.loads((OUT/file).read_bytes())


def summed(hashes):
    return sha256(b"".join(bytes.fromhex(s) for s in hashes)).hexdigest()


def visit(job, case, build, expected, *, origin=SITE):
    require(case["schema"] == "loadwise-pt1-orbit-visit/1" and case["source"] == sha(ORDER)
            and case["manifest"] == build and case["url"] == origin+"?relay="+UNIT
            and [case[k] for k in ("engine", "width", "height")] == expected
            and not case["errors"] and case["shutters"] == SHOTS and case["held_sim_s"] == 10
            and case["rigid_links"] == SHOTS*12 and case["affine_links"] == SHOTS*7
            and 0 <= case["peak_world_error"] < 1e-8 and 0 <= case["peak_instance_error"] < 1e-5,
            "Wrong browser visit or link transforms")
    changes = [next(group) for _, group in groupby(job["frames"], key=lambda r: r["phase"])]
    require(len(changes) == len(case["commands"]) and
            all(abs(c["clock"]-f["clock"]) < 1e-8 and c["phase"] == f["phase"] and c["owner"] == f["owner"]
                for c, f in zip(case["commands"], changes)) and
            abs(case["first_gate_time"]-job["frames"][GATE]["clock"]) < 1e-8 and
            abs(case["delivery_time"]-job["frames"][-1]["clock"]) < 1e-8, "Different handoff or release time")


def speech():
    edit, voice = read("edit.json"), read("voice.json")["cues"]
    require(edit["frames"] == SHOTS and edit["rate"] == 30 and len(edit["chapters"]) == 8
            and list(voice) == list(edit["starts"]), "Wrong delivery cut")
    captions = caption_ranges()
    lines = []
    for key, speed, text in read("script.json"):
        start = edit["starts"][key]/30
        parts = voice[key]["lines"]
        require(" ".join(p["text"] for p in parts) == text and voice[key]["speed"] == speed, "Incorrect voice line")
        lines.extend([[start+p["from"], start+p["to"], p["text"]] for p in parts])
    require(len(captions) == len(lines) == 19 and all(
        abs(a-x) < .00051 and abs(b-y) < .00051 and " ".join(msg.split()) == part
        for (a, b, msg), (x, y, part) in zip(captions, lines)), "Different caption or time")


def rebuild(record, job, build):
    require(record["schema"] == "loadwise-delivery-source-check/1" and
            record["source"] == "895a71cf04a74cfe2abe9130fb2faf4662129b61" and
            record["manifest"] == build and record["staged_including_manifest"] == 402 and
            len(record["preview"]) == 16 and record["raw_motion_poses"] == SHOTS,
            "Unexpected historical stage")
    for name, digest in record["preview"].items():
        if name.startswith("results/"):
            require(sha(ROOT/name) == digest, "Changed export input")
    require(record["delivery"] == {"journey2/delivery.json.gz": sha(ORDER),
                                   "reach01/track.json.gz": job["master"],
                                   "reach01/factory.json.gz": job["scene"]}, "Delivery inputs differ")
    exports = record["exports"]
    require(len(exports) == 2 and len({s["raw"]["scene"] for s in exports}) == 2 and
            [s["lane"]["different_rgb_channels"] for s in exports] == [22, 24],
            "Missing either clean export")
    for s in exports:
        require(s["film"] == dict(track=job["master"], scene=job["scene"], png=sha(STUDY/"film/aisle.png"))
                and s["exporter"] == sha(ROOT/"isaac_bridge/export_reach_handoff.cjs")
                and s["preparation"] == sha(ROOT/"isaac_bridge/prepare_reach_replay.cjs")
                and s["poses"] == len(OVERLAP) and s["lane"]["peak_delta"] == 1 and
                (s["lane"]["width"], s["lane"]["height"]) == (3072, 320), "Changed optical source")


def inputs():
    job = studio.read(ORDER)
    master = STUDY/"film/track.json.gz"
    require(sha(master) == job["master"], "Different handoff take")
    route = check(job, studio.read(master))
    build = deployment(STUDY)
    rebuild(read("source-rebuild.json"), job, build)
    visit(job, read("desktop.json"), build, ["chromium", 1440, 900])
    visit(job, read("phone.json"), build, ["webkit", 390, 844])
    speech()
    return job, route


def photographs(job, route, record, mode):
    require(record["schema"] == "loadwise-delivery-check/1" and record["scope"] == SCOPE
            and record["mode"] == mode and record["manifest"] == sha(OUT/"manifest.json")
            and record["track"] == sha(ORDER) and record["continuity"] == route
            and record["camera_sha256"] == sha(ROOT/"isaac_bridge/delivery_cameras.py"), "Stale camera record")
    cuts = plans(job, mode, {"film": "film_", "gallery": "hero2_", "proof": "trial_"}[mode])
    require(record["cameras"] == {
        p["id"]: sha256((json.dumps(p, indent=2, allow_nan=False)+"\n").encode()).hexdigest()
        for p in cuts}, "Different lens or exposure")
    frames = record["frames"]
    expected = [s["frame"] for p in cuts for s in p["shots"]]
    if mode == "film":
        core = studio.read(STUDY/"optics/film.json")
        require(record["middle"] == core["ordered_sha256"] and set(expected).isdisjoint(OVERLAP)
                and record["sight"]["blocked"] == 0 and record["sight"]["segments"] == 2763
                and record["sight"]["setups"] == 13, "Wrong middle or obstructed sightlines")
        expected = sorted(expected + list(OVERLAP))
        require(expected == list(range(SHOTS)), "Clock would skip a frame")
        require(len(core["images"]) == len(OVERLAP) and all(i+OVERLAP.start == n and abs(t-q) < 1e-8 and x == y
                for (i, t, x), (n, q, y) in zip(core["images"], frames[OVERLAP.start:OVERLAP.stop])),
                "Changed a shared frame")
    hashes = [digest for n, t, digest in frames]
    require([n for n, t, d in frames] == expected and len(set(hashes)) == len(expected)
            and all(t == job["frames"][n]["clock"] and re.fullmatch("[0-9a-f]{64}", d) for n, t, d in frames)
            and summed(hashes) == record["ordered_sha256"], "Dropped, mistimed or repeated exposure")


def movie(item, number, ordered, media=None):
    require(item["schema"] == "loadwise-pt1-movie/1" and (item["width"], item["height"]) == WIDTHS[number]
            and item["faststart"] and item["scope"] == read("edit.json")["scope"]
            and item["file"] == VIDEOS[number] and item["subtitles"] == 19 and item["chapters"] == 8
            and item["frames"] == SHOTS and item["rate"] == 30 and abs(item["seconds"]-SHOTS/30) < .001
            and item["decode"]["count"] == SHOTS and item["decode"]["min_sigma"] > 12
            and 0 <= item["decode"]["max_proxy_rmse"] < 6 and item["bytes"] > 0
            and abs(item["audio"]["lufs"]+16) < .6 and item["audio"]["true_peak_dbtp"] < -1,
            "Invalid movie streams or incomplete decode")
    expect = dict(clock=sha(ORDER), receipt=sha(OUT/"film.json"), ordered=ordered,
                  narration=read("mix.json")["sha256"], captions=sha(OUT/"captions.srt"),
                  chapters=sha(OUT/"chapters.txt"), edit=sha(OUT/"edit.json"))
    require(item["inputs"] == expect, "Changed narration or movie clock")
    if media:
        path = media/VIDEOS[number]
        require(path.stat().st_size == item["bytes"] and sha(path) == item["sha256"]
                and sha(path.with_suffix(".srt")) == expect["captions"], "Wrong movie or subtitle")


def alignment(report, job):
    spec = fit_report(job, studio.read(RECEIPT))
    tests = [("center", 0, 0), ("shift", 8, 0), ("yaw", 0, 1), ("keys", 0, 1),
             ("inside", 0, -.8), ("outside", 0, -.9), ("reverse", -12, -2), ("flush", -5, 0), ("return", 0, 0)]
    require(report["samples"] == spec["samples"] and re.fullmatch("[a-f0-9]{64}", report["image"])
            and len(report["states"]) == len(tests), "Missing alignment states")
    for case, (label, d, degrees) in zip(report["states"], tests):
        gap = min(margins(spec, 0, d, degrees))
        state = "in" if gap > 0 else "out" if gap < 0 else "flush"
        caption = f"{abs(gap):.2f} mm " + ("inside" if gap > 0 else "past end") if gap else "Flush with edge"
        require((case["label"], case["offset"], case["angle"], case["edge"], case["caption"]) ==
                (label, d, degrees, state, caption), "Wrong fit reading")
        theta = math.radians(degrees)
        u, v = case["x"], case["y"]-d
        x = u*math.cos(theta)+v*math.sin(theta)
        y = v*math.cos(theta)-u*math.sin(theta)
        require(abs(spec["deck"][1]/2-abs(case["y"])-gap) < 1e-6 and
                any(abs(abs(x-a)-w/2)+abs(abs(y-b)-h/2) < 1e-6 for a, b, w, h in spec["boards"]),
                "Wrong runner corner")


def supports(balance, job):
    ticket = studio.read(RECEIPT)
    slot, = (s for s in studio.read(STUDY/"analysis.json")["slots"] if s["id"] == ticket["unit_id"])
    cases = support_report(job, ticket, slot)["cases"]
    require(balance["held"] is True and len(balance["cases"]) == 8 and
            set(balance["screens"]) == {"raised", "low", "above", "seated", "excluded"} and
            all(re.fullmatch("[0-9a-f]{64}", s) for s in balance["screens"].values()),
            "Missing lift comparison")
    for j, row in enumerate(balance["cases"]):
        index, removed = divmod(j, 2)
        expected = cases[index]
        cg = expected["excluded" if removed else "model"]
        u, v = 255-cg["x"]/8, 438-cg["z"]/8
        require(row["opening"] and row["video"] == 0 and row["overflow"] == 0 and
                row["key"] == index and row["ballast"] is (not removed)
                and row["stamp"] == f'{expected["time"]:.2f} s' and
                row["total"] == f'F-RT total {cg["kg"]:g} kg' and
                row["dist"] == f'{abs(cg["gap"]):.1f} mm' and
                row["direction"] == ("past" if cg["gap"] < 0 else "behind")+" the front axle" and
                row["warning"] == ("past" if cg["gap"] < 0 else "within") and
                math.dist(row["marker"], (u, v)) < .00001 and math.dist(row["abscissa"], (u, 440)) < .00001,
                "Wrong frame, mass or projection in side view")


def player(report, job, src, media, desk):
    """Tie handoff, hold and delivery to the player itself, on both widths."""
    width, height, kind = (1440, 900, "complete") if desk else (390, 844, "portable")
    require(report["schema"] == "loadwise-delivery-review/1" and report["source"] == src
            and report["track"] == sha(ORDER) and report["movies"] == media and not report["errors"]
            and (report["width"], report["height"], report["test"]) == (width, height, kind),
            "Different playback files, screen or browser errors")
    labels = ["opened", "pause", "pickup", "on-board", "clear", "guard", "expanded", "gate", "moving"]
    labels.extend(["uhd", "arrived"] if desk else ["set-down"])
    seen = report["observations"]
    require([s["label"] for s in seen] == labels and set(report["screens"]) == {n+".jpg" for n in labels},
            "Missing player stop")
    owners = {UNIT: "On the shelf", "F-RT": "On F-RT", "PT1": "On PT1", "West receiving": "At West"}
    for s in seen:
        tag, n = s["label"], s["n"]
        require(s["paused"] and 0 <= n < SHOTS and abs(s["media"]-n/30) < .036 and s["body"] == width
                and n == SCREEN.get(tag, n) and s["width"] == (3840 if tag == "uhd" else 1920)
                and ((s["phase"] == "gate") == (n == GATE)), "Image not stopped at indicated frame")
        f = job["frames"][n]
        measure, unit = (f["cart"]["mast_m"], "m") if n <= GATE else (f["feeder"]["speed_m_s"], "m/s")
        require(s["owner"] == owners[f["owner"]] and s["weight"] == ("36 kg" if f["seated"] else "16 kg")
                and abs(float(s["display"].split()[0])-f["clock"]) <= .005001 and s["value"].endswith(" "+unit)
                and abs(float(s["value"].split()[0])-measure) < (.000501 if n <= GATE else .005001),
                "Coordinate, mass, label or unit mismatch")
        cart, pt = f["cart"], f["feeder"]
        for key, target in [("pt", [pt["x_m"], pt["y_m"], pt["yaw_rad"]]),
                            ("truck", [*cart["vehicle_xy_m"], cart["vehicle_heading_rad"]]),
                            ("carton", [*cart["cargo_center_xyz_m"][:2], 0.])]:
            x, y, angle = map(float, re.findall(r"-?\d*\.?\d+(?:e[+-]?\d+)?", s[key]))
            require(math.dist([x, -y, math.radians(-angle)], target) < 1e-7, "Drifted glyph "+key)
    require(seen[1]["n"] < GATE < seen[8]["n"] and (not desk or seen[8]["n"] == seen[9]["n"]),
            "Wrong release or quality switch")
    alignment(report["fit"], job)
    supports(report["balance"], job)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--inputs-only", action="store_true")
    mode.add_argument("--media", type=Path)
    args = cli.parse_args()
    job, route = inputs()
    from scripts.draw_reach_support import FIGURE, plot
    require(FIGURE.read_bytes() == plot(job), "Incorrect elevation plate")
    print("PASS", SHOTS, "poses per visit. Held until release. Support windows", route["chains"])
    if args.inputs_only:
        return
    manifest = read("manifest.json")
    require(manifest["schema"] == "loadwise-pt1-optical/1" and manifest["scope"] == SCOPE
            and manifest["timing"] == route and manifest["scene"] == job["scene"]
            and manifest["geometry"] == sha(GEOMETRY) and manifest["track"] == sha(ORDER)
            and manifest["sources"] == {p: sha(ROOT/p) for p in SCRIPTS}, "Unlinked renderer or scene")
    photos = read("gallery.json")
    film = read("film.json")
    photographs(job, route, read("probe.json"), "proof")
    photographs(job, route, photos, "gallery")
    photographs(job, route, film, "film")
    from scripts.check_delivery_lighting import check as check_light
    print("PASS shot exposure check", check_light()["peaks"])
    from scripts.check_delivery_label import verify as verify_label
    print("PASS projected print detail", verify_label(read("print.json"), job, film))
    print("PASS", len(photos["frames"]), "gallery exposures and", SHOTS, "verified optical ledger entries")
    movies = [read("1080.json"), read("4k.json")]
    for i, item in enumerate(movies):
        movie(item, i, film["ordered_sha256"], args.media)
    src = sha256(export()).hexdigest()
    for i, path in enumerate(["review.json", "review-phone.json"]):
        player(read(path), job, src, [item["sha256"] for item in movies], not i)
        image = "fit-phone.jpg" if i else "fit.jpg"
        require(sha(OUT/image) == read(path)["fit"]["image"], "Wrong registration screenshot")
        for name in (("seated",) if i else ("raised", "excluded", "seated")):
            photo = "support-"+name+("-phone" if i else "")+".jpg"
            require(sha(OUT/photo) == read(path)["balance"]["screens"][name], "Wrong truck elevation")
    if args.media:
        require(sha(args.media/NAME) == src, "Wrong offline delivery viewer")
        for n, _, digest in photos["frames"]:
            require(sha(args.media/f"4K/Delivery/{n:04d}.jpg") == digest, "Wrong gallery photo")
        print("PASS two delivered MP4s and sidecars, gallery and local page")
    print("PASS playback through PT1 release at both widths. 19 English caption timings and 8 chapters.")


if __name__ == "__main__":
    main()
