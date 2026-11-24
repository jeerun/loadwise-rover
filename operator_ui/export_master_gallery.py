"""Build a portable, file-based screening room beside the original UHD media."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import shutil
import sys
from urllib.parse import quote, unquote
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from operator_ui.export_rover_hub import Receipts
from operator_ui.lift_records import onboard

TEMPLATE = ROOT / "operator_ui/static/master_gallery.html"


def entry(root, manifest, file, digest, title, group, run, clock, kind):
    path = (manifest.parent / file).resolve()
    relative = path.relative_to(root)
    if path.suffix.lower() not in {".jpg", ".png", ".mp4"} or not path.is_file():
        raise ValueError(f"Missing or unsupported master: {relative}")
    with path.open("rb") as source:
        computed = hashlib.file_digest(source, "sha256").hexdigest()
    if computed != digest:
        raise ValueError(f"Master differs from its capture receipt: {relative}")
    return dict(file=quote(relative.as_posix()), manifest=quote(manifest.relative_to(root).as_posix()),
                kind=kind, title=title, group=group, run=run, clock=clock, bytes=path.stat().st_size,
                sha256=digest)


def scout_entries(root, manifest, data):
    titles = {"scout-grip.jpg": "Gripper holding a specimen", "scout-recovery.jpg": "Recovery levers"}
    return [entry(root, manifest, photo["file"], photo["sha256"], titles[photo["file"]],
                  "Two-wheel Scout", photo["run_id"], f'{photo["simulation_time_s"]:.2f} s', "photo")
            for photo in data["images"]]


def recorded_instruments(data, preset):
    """Join each photographic exposure to its own native decision and physical state."""
    trial = onboard(Receipts(), preset)
    if (trial["run"] != data["run_id"] or trial["pose_sha256"] != data["pose_sha256"]
            or trial["native"]["sha256"] != data["native_receipt_sha256"]):
        raise ValueError("UHD mission and native platform session differ")
    readings = []
    for i, shot in enumerate(data["sequence"]):
        tick = shot["source_tick"]
        if not 0 <= tick < len(trial["track"]):
            raise ValueError("UHD exposure tick outside the physical record")
        t, speed, approved, _, *_ = trial["track"][tick]
        if (not math.isclose(t, shot["sim_time_s"], abs_tol=1e-7)
                or not math.isclose(t, data["first_sim_time_s"] + i / data["fps"], abs_tol=1e-7)):
            raise ValueError("UHD exposure time differs from the measured state")
        readings.append([tick, t, approved, speed, trial["samples"][tick][2]])
    return dict(preset=preset, fps=data["fps"], release=trial["events"]["carry"],
                turn=trial["turn"]["time_s"], readings=readings)


def cargo_entries(root, manifest, data):
    folders = {"results/platform-lift/qnx-high": "Raised deck", "results/platform-lift/qnx-low": "Low deck"}
    deck = folders[data["source_dir"]]
    mission = json.loads((ROOT / data["source_dir"] / "mission.json").read_bytes())
    if (data["run_id"] != mission["run"] or data["dimensions"] != [3840, 2160]
            or data["pose_sha256"] != mission["artifacts"]["poses.json.gz"]):
        raise ValueError(f"Camera and vehicle records differ in {manifest}")
    start, end = data["first_sim_time_s"], data["last_sim_time_s"]
    complete = start <= .04 and end >= mission["events"]["end"] - .04
    movie = data["movie"]
    entries = [entry(root, manifest, movie["file"], movie["sha256"],
                     f"{deck} · {'complete mission' if complete else 'turn sequence'}",
                     "Four-wheel cargo rover", data["run_id"], f"{start:.2f}–{end:.2f} s", "film")]
    if complete:
        entries[0]["mission"] = recorded_instruments(data, mission["preset"])
    for field, title in [("hero", "Turn entry"), ("matched_still", "Reference camera"),
                         ("comparison", "1080p and 4K detail")]:
        shot = data.get(field)
        if shot:
            if field=="comparison" and complete:
                title = "1080p and 4K detail · refined guard"
            entries.append(entry(root, manifest, shot["file"], shot["sha256"], f"{deck} · {title}",
                                 "Four-wheel cargo rover", data["run_id"], f'{shot["sim_time_s"]:.2f} s',
                                 "comparison" if field=="comparison" else "photo"))
    if data.get("hero"):
        entries[0]["poster"] = entries[1]["file"]
    return entries


def playback_copy(root, entries, destination):
    """Copy the screenable originals and capture receipts; retain editing sequences at source."""
    names = {"index.html"}
    for item in entries:
        for key in ("file", "manifest", "poster"):
            if key in item:
                names.add(unquote(item[key]))
    files = [(name,(root/name).resolve(strict=True)) for name in sorted(names)]
    if any(not p.is_relative_to(root) for _,p in files):
        raise ValueError("Media must remain inside the gallery folder")
    destination = destination.resolve()
    if destination.suffix.lower()!=".zip" or destination.is_relative_to(root):
        raise ValueError("Choose a .zip file outside its source folder")
    estimate = sum(p.stat().st_size for _,p in files)+65536
    if shutil.disk_usage(destination.parent).free < estimate:
        raise ValueError("Insufficient space for the optional playback ZIP on the destination volume")
    temp = destination.with_suffix(".zip.part")
    target = temp.open("xb")
    try:
        with target, zipfile.ZipFile(target,"w",compression=zipfile.ZIP_STORED,allowZip64=True) as archive:
            for name, source in files:
                info = zipfile.ZipInfo(name)
                with source.open("rb") as src, archive.open(info,"w",force_zip64=True) as member:
                    shutil.copyfileobj(src,member,1024*1024)
        with zipfile.ZipFile(temp) as archive:
            if archive.testzip():
                raise ValueError("Playback ZIP integrity check failed")
        if destination.exists():
            with destination.open("rb") as old, temp.open("rb") as new:
                if hashlib.file_digest(old,"sha256").digest()!=hashlib.file_digest(new,"sha256").digest():
                    raise FileExistsError(f"Choose a new playback ZIP filename: {destination}")
        else:
            temp.rename(destination)
    finally:
        temp.unlink(missing_ok=True)
    print(f"{destination} ({len(files)} files, {destination.stat().st_size:,} bytes)")


def build(root, playback_zip=None):
    root = root.resolve(strict=True)
    entries = []
    takes = []
    for manifest in sorted(root.rglob("master.json")):
        data = json.loads(manifest.read_bytes())
        if data.get("schema") == "loadwise-review-master/1":
            takes.append(cargo_entries(root, manifest, data))
    # Each full mission contributes its stills. Keep the separately rendered turn film.
    full_runs = {take[0]["run"] for take in takes if "mission" in take[0]}
    for take in sorted(takes, key=lambda items: "mission" not in items[0]):
        if take[0]["run"] in full_runs and "mission" not in take[0]:
            entries.extend(item for item in take if item["kind"] in {"film","comparison"})
        else:
            entries.extend(take)
    scout = root / "scout/receipt.json"
    if scout.is_file():
        data = json.loads(scout.read_bytes())
        if data.get("schema") != "loadwise-scout-uhd-review/1":
            raise ValueError("Unknown Scout master receipt")
        entries.extend(scout_entries(root, scout, data))
    action = root / "scout-action/receipt.json"
    if action.is_file():
        data = json.loads(action.read_bytes())
        if data.get("schema") != "loadwise-scout-uhd-action/1" or data["dimensions"] != [3840, 2160]:
            raise ValueError("Unknown Scout motion master")
        movie = data["movie"]
        first, last = data["first_sim_time_s"], data["last_sim_time_s"]
        item = entry(root, action, movie["file"], movie["sha256"], "Fall, brace and recover",
                     "Two-wheel Scout", data["run_id"], f"{first:.2f}–{last:.2f} s", "film")
        poster = data["frames"][0]["file"]
        item["poster"] = quote((action.parent / poster).resolve().relative_to(root).as_posix())
        entries.append(item)
    atlas = root / "trials-uhd/atlas.json"
    if atlas.is_file():
        data = json.loads(atlas.read_bytes())
        archive = json.loads((ROOT/"results/vehicle-atlas/atlas.json").read_bytes())
        originals = {s["index"]:s for s in archive["shots"]}
        if data.get("schema")!="loadwise-uhd-atlas/1":
            raise ValueError("Unknown simulation library master receipt")
        if sorted(s["index"] for s in data["shots"]) != sorted(originals):
            raise ValueError("UHD simulation library is missing an original trial or contains a duplicate")
        for shot in sorted(data["shots"], key=lambda s:s["index"]):
            original = originals[shot["index"]]
            if any(original[k]!=shot[k] for k in ("family","title","run","time_sim_s")):
                raise ValueError(f"UHD plate differs from its original trial: {shot['index']}")
            plate = entry(root, atlas, shot["file"], shot["sha256"], shot["title"], shot["family"],
                          shot["run"], f'{shot["time_sim_s"]:.2f} s', "photo")
            plate["library"] = True
            entries.append(plate)
    seen = set()
    unique = []
    for item in entries:
        if item["sha256"] not in seen:
            unique.append(item)
            seen.add(item["sha256"])
    entries = unique
    if not entries:
        raise ValueError("Stage the Scout portraits or render a cargo master before opening the gallery")
    page = TEMPLATE.read_text(encoding="utf-8")
    assert page.count("{{CATALOG}}") == 1
    catalog = json.dumps(entries, ensure_ascii=True, separators=(",", ":"), allow_nan=False).replace("<", r"\u003c")
    out = root / "index.html"
    temp = root / "index.html.tmp"
    temp.write_text(page.replace("{{CATALOG}}", catalog), encoding="utf-8", newline="\n")
    temp.replace(out)
    print(f"{out} ({len(entries)} verified camera assets)")
    if playback_zip:
        playback_copy(root, entries, playback_zip)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, nargs="?", default=ROOT / "build/master-4k")
    parser.add_argument("--playback-zip", type=Path, help="Write a movable viewing copy outside the frame folder")
    args = parser.parse_args()
    build(args.directory, args.playback_zip)
