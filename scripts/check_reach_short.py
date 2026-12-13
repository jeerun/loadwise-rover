"""Audit the small reach-truck film records. Pass --media to check a private screening copy.

The film replays the app's kinematic handoff and cuts away to separate physical tests.
The optical renderer never supplies a tire gap, a QNX reply or a time for the pad trials.
"""
import argparse
import csv
import gzip
from hashlib import sha256
import json
from pathlib import Path
import re

from isaac_bridge.check_reach_handoff import RECEIPT, ROOT, custody, plans
from scripts.check_reach_balance_release import (
    PROOF, SITE, SOURCE, UNIT, deployment, read, require, sha, verify_track,
)

FILM = PROOF / "film"
OPTICS = PROOF / "optics"
TARGET = f"{SITE}?relay={UNIT}&view=brake"
MEDIA = {
    "short": ("LoadWise-Could-It-Tip-4K.mp4", 3840, 2160),
    "phone": ("LoadWise-Could-It-Tip.mp4", 1920, 1080),
    "silent": ("LoadWise-Rack-to-Carrier-4K.mp4", 3840, 2160),
}
RATE = 30
LENGTH = 1780


def digest(value):
    return isinstance(value, str) and re.fullmatch("[a-f0-9]{64}", value) is not None


def event(n):
    """Translate presentation frame to its source. Every hold and cut is explicit."""
    if n < 185:
        return {"rtx": n}
    if n < 428:
        return {"estimate": "ballast" if n < 341 else "empty"}
    if n < 758:
        # Two independent 50 Hz traces. Six film frames per sample, except #289.
        if n < 560:
            return {"host": 267 + (n-428)//6}
        if n < 644:
            return {"host": 289}
        return {"host": 290 + (n-644)//6}
    if n < 1035:
        # Native trial. Hold the first refusal, lower at 4x, hold the first
        # admission, then run at 1x. Rounding stays on the 20 ms input clock.
        if n < 835:
            return {"native": 75}
        if n < 927:
            return {"native": 75 + round((n-835)*200/RATE)}
        if n < 987:
            return {"native": 686}
        return {"native": 686 + round((n-987)*50/RATE)}
    if n < 1630:
        return {"rtx": n-850}
    return {"still": 760}


def check_capture(frame, key, n, sample, row):
    t, gaps, packet = sample
    native = key == "native-high"
    require(frame["key"] == key and frame["seq"] == n and frame["verifiedLinks"] == 13 and
            int(row["seq"]) == n and float(row["time_s"]) == t, f"Wrong pose for {key} #{n}")
    require(len(frame["gaps"]) == 4 and all(abs(a-b) < .000501 for a, b in zip(gaps, frame["gaps"])),
            f"Wrong wheel reading for {key} #{n}")

    def speed(name):
        v = float(row[name])
        return f"{0 if abs(v)<.005 else v:.2f} m/s"

    stroke = f"{float(row['mast_m']):.3f} m"
    gap = f"{0 if abs(gaps[2])<.0005 else gaps[2]:.3f} mm"
    expected = {
        "packet": packet if native else f"#{n}   {row['reason']}",
        "scene-note": f"Gazebo · #{n} · " + row["reason"].replace("_", " "),
        "t": f"{t:.2f} s",
        "speed": speed("requested_speed_mps") if native else stroke,
        "command": speed("approved_speed_mps" if native else "requested_speed_mps"),
        "third": speed("speed_mps"),
        "observed": stroke if native else gap,
        "macro-number": gap,
    }
    for field, value in expected.items():
        require(frame["fields"][field] == value, f"Wrong {field} for {key} #{n}")


def captures(report, manifest):
    require(report["schema"] == "loadwise-lift-balance-film/1" and report["passed"] and not report["errors"]
            and (report["width"], report["height"], report["dpr"]) == (1440, 900, 2.5)
            and report["manifest"] == manifest and report["item"] == UNIT, "Wrong map capture")
    analysis = read(PROOF / "analysis.json")
    stock = next(s for s in analysis["slots"] if s["id"] == UNIT)
    files = report["files"]
    expected = {"ballast", "empty"}
    for name, field in (("ballast", "static_margin_mm"), ("empty", "without_ballast_mm")):
        offset = stock[field]
        data = files[name]["fields"]
        require(data["edge"] == f"{abs(offset):.1f} mm " + ("past" if offset < 0 else "behind") and
                data["stroke"] == f"{stock['stroke_m']:.3f} m" and data["forks"] == "16 kg" and
                stock["net_kg"] == 12 and stock["loaded_kg"] == 100, "Different counterweight estimate")
    radius = read(SOURCE.parent / "shipping-pallet-matrix/plan.json")["wheel_radius_m"]
    shots = [event(n) for n in range(LENGTH)]
    for key in ("direct-high", "direct-low", "native-high"):
        ref = analysis["recordings"][key]
        sample = verify_track(key, ref, radius)
        identity = dict(id=ref["run"], poses=ref["files"]["poses.json.gz"], trace=ref["files"]["trace.csv"])
        # The host graphs cover 5.34 to 6.24 s. The last four samples of each
        # curve stay visible as context beyond the last animated pose (#308).
        instants = range(267, 313)
        if key == "native-high":
            identity["wire"] = ref["files"]["wire.json.gz"]
            instants = sorted({s["native"] for s in shots if "native" in s})
        require(report["runs"][key] == identity, f"Wrong source trial for {key}")
        with (SOURCE / key / "trace.csv").open(newline="", encoding="utf8") as stream:
            rows = list(csv.DictReader(stream))
        for n in instants:
            frame = f"{key}-{n}"
            expected.add(frame)
            check_capture(files[frame], key, n, sample[n], rows[n-1])
    hashes = {v["sha256"] for v in files.values()}
    require(set(files) == expected and len(expected) == len(hashes) == 234 and all(map(digest, hashes)),
            "Missing, duplicated or unreferenced screen")
    return len(files)


def track():
    scene = read(OPTICS / "manifest.json")
    path = FILM / "track.json.gz"
    data = json.loads(gzip.decompress(path.read_bytes()))
    require(scene["track"] == sha(path) and scene["scene"] == data["scene"] and scene["timeline"] == 0
            and scene["frames"] == len(data["frames"]) == 780 and data["item"] == UNIT and
            (data["fps"], data["speed"], data["start"]) == (RATE, 4, 61), "Different optical scene or clock")
    for n, frame in enumerate(data["frames"]):
        require(abs(frame["clock"] - (61 + n*4/RATE)) < 1e-8 and
                frame["seated"] == (n >= 654) and frame["clear"] == (n >= 713),
                f"Different handoff state at {n}")
    return data


def optics(report, data, mode):
    prefix = "hero_" if mode == "gallery" else "film_"
    sequence = plans(mode, label=prefix)
    views = {p["id"]: sha256((json.dumps(p, indent=2, allow_nan=False)+"\n").encode()).hexdigest()
             for p in sequence}
    require(report["mode"] == mode and report["schema"] == "loadwise-reach-capture/1" and
            report["manifest"] == sha(OPTICS / "manifest.json") and report["shots"] == views and
            report["ticket"] == sha(RECEIPT) and report["track"] == sha(FILM / "track.json.gz") and
            report["scene"] == data["scene"] and report["camera_script"] == sha(ROOT/"isaac_bridge/reach_cameras.py")
            and report["motion"] == json.loads(json.dumps(custody(data))), "Different lenses or custody")
    expected = [shot["frame"] for p in sequence for shot in p["shots"]]
    images = report["images"]
    require([n for n, _, _ in images] == expected and len({h for _, _, h in images}) == len(expected)
            and all(t == data["frames"][n]["clock"] and digest(h) for n, t, h in images),
            "Duplicated, misplaced or missing exposure")
    require(sha256(b"".join(bytes.fromhex(h) for _, _, h in images)).hexdigest() == report["ordered_sha256"],
            "Different exposure sequence")
    return report["ordered_sha256"]


def captions(edit, voice, script, srt, chapters):
    require((edit["rate"], edit["frames"], edit["target"]) == (RATE, LENGTH, TARGET)
            and [k for k, _ in edit["chapters"]] == [0, 185, 428, 758, 1035, 1346, 1630],
            "Wrong picture lock or link")
    require(voice["sample_rate"] == 24000 and list(edit["starts"]) == list(voice["cues"]) ==
            [k for k, _, _ in script], "Different voice track")
    expected = []
    for name, speed, text in script:
        cue = voice["cues"][name]
        start = edit["starts"][name] / RATE
        require(digest(cue["sha256"]) and cue["speed"] == speed and
                text.replace("Q N X", "QNX") == " ".join(v["text"] for v in cue["lines"]),
                f"Changed lines at {name}")
        for line in cue["lines"]:
            sentence = line["text"].replace("Forty eight", "Forty-eight").replace("go ahead.", "go-ahead.")
            a, b = (round(1000*(start+line[x])) for x in ("from", "to"))
            require(0 <= a < b <= LENGTH/RATE*1000 and (not expected or expected[-1][1] < a),
                    "Cues outside cut or overlapping")
            expected.append((a, b, sentence))

    def stamp(code):
        h, m, s, ms = map(int, re.split("[:,]", code))
        return ((h*60 + m)*60 + s)*1000 + ms

    source = srt.strip().split("\n\n")
    require(len(source) == len(expected) == 16, "Missing subtitles")
    for n, lines in enumerate(source, 1):
        index, timing, *words = lines.splitlines()
        a, b = map(stamp, timing.split(" --> "))
        require(int(index) == n and (a, b, " ".join(words)) == expected[n-1],
                f"Caption {n} differs from narration")
    markers = chapters.strip().split("[CHAPTER]\n")[1:]
    cuts = edit["chapters"]
    require(len(markers) == len(cuts) == 7, "Missing chapter")
    for j, (frame, title) in enumerate(cuts):
        end = cuts[j+1][0] if j+1 < len(cuts) else LENGTH
        require(markers[j].strip() == f"TIMEBASE=1/{RATE}\nSTART={frame}\nEND={end}\ntitle={title}",
                f"Wrong chapter {j+1}")


def journal(log, manifest, images):
    require(log["schema"] == "loadwise-lift-conform/1" and log["frames"] == LENGTH == len(log["events"])
            and log["app_manifest"] == manifest and log["images"] == images and digest(log["visuals"]),
            "Wrong film inputs")
    for n, row in enumerate(log["events"]):
        require(row == dict(n=n, **event(n)), f"Wrong source at film frame {n}")


def media(record, kind, inputs, images, folder):
    name, width, height = MEDIA[kind]
    silent = kind == "silent"
    length = 780 if silent else LENGTH
    frames = record["decode"]
    require(record["schema"] == "loadwise-lift-media/1" and record["file"] == name and
            (record["width"], record["height"], record["rate"]) == (width, height, RATE)
            and record["frames"] == length == frames["count"] and abs(record["seconds"]-length/RATE) < .001
            and record["faststart"] and digest(record["sha256"]) and record["bytes"] > 0 and
            frames["min_mean"] > 12 and frames["min_sigma"] > 12 and frames["max_mean"] < 255
            and record["video"] == "H.264 4:2:0 Rec.709", f"Invalid stream or decode for {name}")
    if silent:
        require(record["ordered_sha256"] == images and "audio" not in record and record["chapters"] == 0,
                "Clean pass changed")
    else:
        audio = record["audio"]
        require(record["inputs"] == inputs and record["subtitles"] == 16 and record["chapters"] == 7
                and audio["format"] == "English AAC stereo 48 kHz" and abs(audio["lufs"]+16) < .6
                and audio["true_peak_dbtp"] < -1, "Different edit or mix")
        require(record["qr"] == {"640": TARGET, "1280": TARGET}, "Different decoded destination")
    if folder is not None:
        path = folder / name
        require(path.stat().st_size == record["bytes"], f"Incomplete delivery of {name}")
        checksum = sha256()
        with path.open("rb") as stream:
            for block in iter(lambda: stream.read(1024*1024), b""):
                checksum.update(block)
        require(checksum.hexdigest() == record["sha256"], f"Media changed in {name}")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    group = cli.add_mutually_exclusive_group()
    group.add_argument("--inputs-only", action="store_true", help="Validate the sources before rendering")
    group.add_argument("--media", type=Path, help="Also compare all three delivered MP4s, by name")
    args = cli.parse_args()
    manifest = deployment(PROOF)
    count = captures(read(FILM / "captures.json"), manifest)
    data = track()
    optics(read(OPTICS / "gallery.json"), data, "gallery")
    qr = read(FILM / "qr.json")
    require(qr["data"] == TARGET and len(qr["matrix"]) == 45 and
            all(re.fullmatch("[01]{45}", r) for r in qr["matrix"]), "Wrong QR input")
    captions(read(FILM / "edit.json"), read(FILM / "voice.json"), read(FILM / "script2.json"),
             (FILM/"captions.srt").read_text(encoding="utf8"), (FILM/"chapters.txt").read_text(encoding="utf8"))
    mix = read(FILM / "mix.json")
    require(mix["pilot"] is False and mix["frames"] == LENGTH and digest(mix["sha256"]), "Wrong audio master")
    print(f"PASS {count} browser captures, three recorded turn runs, six gallery views, 780 browser poses, "
          "16 captions, seven chapters")
    if args.inputs_only:
        return
    images = optics(read(OPTICS / "film.json"), data, "film")
    log = read(FILM / "frames.json")
    journal(log, manifest, images)
    inputs = dict(visuals=log["visuals"], audio=mix["sha256"], captions=sha(FILM / "captions.srt"),
                  clock=sha(FILM / "frames.json"))
    for kind in MEDIA:
        media(read(FILM / f"{kind}.json"), kind, inputs, images, args.media)
    player = read(FILM/"playback.json")
    offline = read(PROOF/"stop/desktop.json")
    require(player["html"] == offline["html"] and player["index"] == offline["index"]
            and player["pass"] and player["rejected"] and not player["errors"] and not player["network"]
            and player["inspected"] == 2267 and len(player["checks"]) == 61
            and player["movie"] == [1920, 1080, LENGTH, 16, "Could this truck tip over?"],
            "Different local movie, player or missing subtitles")
    if args.media:
        for kind in ("short", "phone"):
            sidecar = (args.media/MEDIA[kind][0]).with_suffix(".srt")
            require(sha(sidecar) == inputs["captions"], "Different English sidecar")
        require(sha(args.media/"Open-Lift-Review.html") == player["html"], "Wrong local player")
    received = " and three private files" if args.media else ""
    print(f"PASS {LENGTH} cuts and holds, 780 ordered optical frames, three media receipts{received}")


if __name__ == "__main__":
    main()
