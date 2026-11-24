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
from operator_ui.export_sim_library import OUT as STUDIO, generate as generate_studio
from operator_ui.lift_records import onboard

TEMPLATE = ROOT / "operator_ui/static/master_gallery.html"
TEAM = ROOT / "submission/UHD-Review"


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
    return dict(preset=preset, fps=data["fps"], release=trial["events"]["carry"], lift=trial["events"]["lift"],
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
    if complete and data.get("hdr") == "all":
        display_path = manifest.parent / "display/review.json"
        if not display_path.is_file():
            print(f"Awaiting the display conversion for {manifest.parent.name}")
            return []
        display = json.loads(display_path.read_bytes())
        with manifest.open("rb") as fp:
            source_hash = hashlib.file_digest(fp, "sha256").hexdigest()
        if (display["schema"] != "loadwise-uhd-display/1" or display["native_master_sha256"] != source_hash
                or display["run_id"] != data["run_id"] or display["fps"] != data["fps"]
                or display["dimensions"] != data["dimensions"] or len(display["sequence"]) != len(data["sequence"])):
            raise ValueError("Display conversion does not belong to this native film")
        for native, converted in zip(data["sequence"], display["sequence"], strict=True):
            if (native["source_tick"] != converted["source_tick"]
                    or native["hdr"]["sha256"] != converted["source_exr_sha256"]):
                raise ValueError("Display frame differs from its native exposure")
        for item, name in zip(entries, ("movie","hero","matched_still","comparison"), strict=True):
            original = item["file"]
            art = display[name]
            current = entry(root, manifest, art["file"], art["sha256"], item["title"], item["group"],
                            item["run"], item["clock"], item["kind"])
            item.update(current, raw_file=original,
                        display_record=quote(display_path.relative_to(root).as_posix()))
        entries[0]["poster"] = entries[1]["file"]
    return entries


def playback_copy(root, entries, destination):
    """Copy the screenable originals and capture receipts; retain editing sequences at source."""
    names = {"index.html","motion.html"}
    for item in entries:
        for key in ("file", "manifest", "poster", "contact_sheet", "raw_file", "display_record"):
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


def inspection_manifest(root, subject):
    native = root/f"inspection-{subject}"/"plate.json"
    if native.is_file():
        return native
    archive = TEAM/f"inspection-{subject}"
    source = archive/"plate.json"
    if not source.is_file():
        return None
    plate = json.loads(source.read_bytes())
    name = subject+"-8k.jpg"
    if plate["photo"]["file"] != name:
        raise ValueError("Unexpected inspection photo path")
    staging = root/"repository-photos"/subject
    staging.mkdir(exist_ok=True,parents=True)
    for file in (name,"plate.json"):
        original, destination = archive/file, staging/file
        with original.open("rb") as f:
            checksum = hashlib.file_digest(f,"sha256").hexdigest()
        if file==name and checksum!=plate["photo"]["sha256"]:
            raise ValueError("Archived inspection photo differs from its native capture")
        if destination.is_file():
            with destination.open("rb") as f:
                if hashlib.file_digest(f,"sha256").hexdigest()!=checksum:
                    raise ValueError(f"Different staged inspection photo or receipt in {staging}")
        else:
            with original.open("rb") as src, destination.open("xb") as dst:
                shutil.copyfileobj(src,dst)
    return staging/"plate.json"


def stage_motion_view(root, entries):
    """Keep the original 30-run offline renderer and route its navigation back to this screening room."""
    original = STUDIO.read_bytes()
    if original != generate_studio():
        raise ValueError("Portable 3D viewer differs from its current physical records")
    hook = b"await select(Math.max(0,initial));window.studio="
    options = TEMPLATE.with_name("master_studio_display.js").read_bytes().replace(b"\r\n",b"\n")
    substitutions = {
        b'<a href="LoadWise-Rover.html" title="Open operator console">':
            b'<a href="index.html" title="Return to camera originals">',
        b'<a id="analysis" class="analysis">': b'<a id="analysis" class="analysis" hidden style="display:none">',
        hook: options+b"\nawait select(Math.max(0,initial));installStudioDisplay(renderer,()=>{dirty=true;draw();});window.studio="
    }
    for before,after in substitutions.items():
        if original.count(before) != 1:
            raise ValueError("3D viewer navigation changed. Review the portable copy.")
        original = original.replace(before,after)
    plates = {item["plate_index"]:item for item in entries if item.get("library")}
    if plates:
        tag = b'<script type="application/json" id="atlas-shots">'
        head,marker,rest = original.partition(tag)
        catalog,close,tail = rest.partition(b"</script>")
        shots = json.loads(catalog)
        if not marker or not close or len(shots)!=len(plates):
            raise ValueError("3D studio and UHD simulation library have different recordings")
        for shot in shots:
            item = plates[shot["index"]]
            if shot["title"]!=item["title"] or f'{shot["time"]:.2f} s'!=item["clock"]:
                raise ValueError("UHD still and recorded studio frame differ")
            shot["image"] = item["file"]
        resolution = "1920 × 1080".encode("utf8")
        if tail.count(resolution)!=1:
            raise ValueError("Check the studio still resolution label")
        original = head+marker+json.dumps(shots,separators=(",",":")).replace("<",r"\u003c").encode()+close+tail.replace(resolution,"3840 × 2160".encode("utf8"))
    out = root/"motion.html"
    pending = out.with_suffix(".html.tmp")
    pending.write_bytes(original)
    pending.replace(out)
    archive = json.loads((ROOT/"results/vehicle-atlas/atlas.json").read_bytes())
    by_run = {shot["run"]:shot for shot in archive["shots"]}
    for item in entries:
        shot = by_run.get(item["run"])
        if shot:
            item["motion"] = "motion.html?view=inspection#"+quote(shot["directory"],safe="/")
            item["motion_time"] = shot["time_sim_s"]
            item["motion_case"] = shot["index"]


def write_index(root, entries):
    page = TEMPLATE.read_text(encoding="utf-8")
    if page.count("{{CATALOG}}") != 1:
        raise ValueError("Missing camera catalog insertion point")
    catalog = json.dumps(entries, ensure_ascii=True, separators=(",", ":"), allow_nan=False).replace("<", r"\u003c")
    temp = root/"index.html.tmp"
    temp.write_text(page.replace("{{CATALOG}}", catalog), encoding="utf-8", newline="\n")
    temp.replace(root/"index.html")


def checksum(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source,"sha256").hexdigest()


def team_edition(root, entries):
    """Give a teammate all four films, both machines and the complete trial library in a private clone."""
    selected = [dict(item) for item in entries if item["kind"]!="comparison"]
    if (sum(i["kind"]=="film" for i in selected)!=4 or sum(i.get("library",False) for i in selected)!=30
            or sum(i.get("dimensions")==[7680,4320] for i in selected)!=2):
        raise ValueError("The team edition needs every completed film, trial photograph and inspection plate")
    members = set()
    for item in selected:
        item.pop("raw_file",None)
        members.update(unquote(item[k]) for k in ("file","manifest","display_record","poster","contact_sheet") if k in item)
    TEAM.mkdir(parents=True,exist_ok=True)
    for name in sorted(members):
        original, copy = (root/name).resolve(strict=True), (TEAM/name).resolve()
        if not original.is_relative_to(root) or not copy.is_relative_to(TEAM):
            raise ValueError("A camera artifact is outside the review folders")
        copy.parent.mkdir(parents=True,exist_ok=True)
        if copy.exists():
            if checksum(copy)!=checksum(original):
                raise FileExistsError(f"A different team asset already exists at {copy}")
        else:
            with original.open("rb") as src, copy.open("xb") as dst:
                shutil.copyfileobj(src,dst)
    stage_motion_view(TEAM,selected)
    write_index(TEAM,selected)
    members.update(("index.html","motion.html"))
    records = {name:{"bytes":(TEAM/name).stat().st_size,"sha256":checksum(TEAM/name)} for name in sorted(members)}
    (TEAM/"files.json").write_text(json.dumps(records,indent=2)+"\n",encoding="utf8",newline="\n")
    verify_team()


def verify_team():
    records = json.loads((TEAM/"files.json").read_bytes())
    paths = {p.relative_to(TEAM).as_posix() for p in TEAM.rglob("*") if p.is_file()}
    if paths!=set(records)|{"files.json"}:
        raise ValueError("Missing or unexpected files in the team edition")
    for name,spec in records.items():
        path = (TEAM/name).resolve(strict=True)
        if not path.is_relative_to(TEAM) or path.stat().st_size!=spec["bytes"] or checksum(path)!=spec["sha256"]:
            raise ValueError(f"Shared camera artifact differs from its receipt: {name}")
    print(f"{TEAM / 'index.html'} ({len(records)} verified files, {sum(s['bytes'] for s in records.values()):,} bytes)")


def build(root, playback_zip=None, share=False):
    root = root.resolve()
    root.mkdir(exist_ok=True,parents=True)
    entries = []
    takes = []
    for manifest in sorted(root.rglob("master.json")):
        data = json.loads(manifest.read_bytes())
        if data.get("schema") == "loadwise-review-master/1":
            take = cargo_entries(root, manifest, data)
            if take:
                takes.append(take)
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
        poster = data["frames"][0]
        item["poster"] = entry(root, action, poster["file"], poster["sha256"], "", "", "", "", "photo")["file"]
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
        sheet = data["contact_sheet"]
        contact = entry(root, atlas, sheet["file"], sheet["sha256"], "", "", "", "", "comparison")
        for shot in sorted(data["shots"], key=lambda s:s["index"]):
            original = originals[shot["index"]]
            if any(original[k]!=shot[k] for k in ("family","title","run","time_sim_s")):
                raise ValueError(f"UHD plate differs from its original trial: {shot['index']}")
            plate = entry(root, atlas, shot["file"], shot["sha256"], shot["title"], shot["family"],
                          shot["run"], f'{shot["time_sim_s"]:.2f} s', "photo")
            plate["library"] = True
            plate["plate_index"] = shot["index"]
            plate["contact_sheet"] = contact["file"]
            entries.append(plate)
    for subject, group, title in (("cargo", "Four-wheel cargo rover", "8K inspection · loaded scissor lift"),
                                  ("scout", "Two-wheel Scout", "8K inspection · transfer station")):
        manifest = inspection_manifest(root, subject)
        if manifest:
            plate = json.loads(manifest.read_bytes())
            if (plate["schema"]!="loadwise-inspection-plate/1" or plate["dimensions"]!=[7680,4320]
                    or len(plate["tiles"])!=4 or plate["mode"]!="RECORDED REPLAY"):
                raise ValueError("Unexpected inspection plate")
            src = plate["source"]
            photo = entry(root,manifest,plate["photo"]["file"],plate["photo"]["sha256"],title,group,
                          src["run"],f'{src["time_sim_s"]:.2f} s',"photo")
            photo["dimensions"] = plate["dimensions"]
            entries.append(photo)
    if not entries:
        raise ValueError("Stage the Scout portraits or render a cargo master before opening the gallery")
    stage_motion_view(root,entries)
    out = root / "index.html"
    write_index(root,entries)
    print(f"{out} ({len(entries)} verified camera assets)")
    if share:
        team_edition(root,entries)
    if playback_zip:
        playback_copy(root, entries, playback_zip)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, nargs="?", default=ROOT / "build/master-4k")
    parser.add_argument("--playback-zip", type=Path, help="Write a movable viewing copy outside the frame folder")
    parser.add_argument("--team-edition", action="store_true", help="Stage the finished review for the project repository")
    parser.add_argument("--verify-team", action="store_true", help="Verify a clone's viewing copy without Isaac, FFmpeg or a GPU")
    args = parser.parse_args()
    if args.verify_team:
        verify_team()
    else:
        build(args.directory, args.playback_zip, args.team_edition)
