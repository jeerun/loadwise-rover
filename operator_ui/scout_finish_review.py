"""Embed the matched-camera Scout finish inspection in the offline recovery desk."""
import base64
import gzip
import hashlib
import html
import json
from pathlib import Path

TEMPLATE = Path(__file__).with_name("static") / "scout_finish_review.html"


def finish_review(root):
    folder = root / "production"
    report = folder / "production-camera.json"
    if not report.is_file():
        return ""

    before_path = root / "apex-camera.json"
    before = json.loads(before_path.read_bytes())
    after = json.loads(report.read_bytes())
    keys = ("run_id", "source", "mode", "seq", "time_s", "pose_sha256", "width", "height")
    camera_keys = ("eye_m", "target_m", "horizontal_aperture_mm", "focal_length_mm")
    if any(before[key] != after[key] for key in keys) or any(
        before["camera"][key] != after["camera"][key] for key in camera_keys
    ):
        raise ValueError("Original and revised Scout images require the same camera and physical frame")
    before_ref = after["before"]
    if (before_ref["sha256"] != before["sha256"]
            or before_ref["receipt_sha256"] != hashlib.sha256(before_path.read_bytes()).hexdigest()
            or after["mechanism_sha256"] != hashlib.sha256((root / "production-mechanism.json.gz").read_bytes()).hexdigest()):
        raise ValueError("Scout comparison inputs differ from the registered photographs or geometry")

    images = []
    for key, image in (("apex", after), ("hero", after["hero"]), ("detail", after["detail"])):
        filename = image["file"]
        if Path(filename).name != filename or not filename.endswith(".jpg"):
            raise ValueError("Expected a local Scout photograph")
        raw = (folder / filename).read_bytes()
        if hashlib.sha256(raw).hexdigest() != image["sha256"] or not raw.startswith(b"\xff\xd8\xff"):
            raise ValueError(f"Scout finish image differs from the camera record: {filename}")
        data = base64.b64encode(raw).decode("ascii")
        images.append(f'<script type="application/octet-stream" id="photo-production-{key}">{data}</script>')
    movie = after["movie"]
    frames_path = root / "active-1ms" / "frames.ndjson.gz"
    with gzip.open(frames_path, "rt", encoding="utf8") as capture:
        frames = [json.loads(row) for row in capture]
    first, last = movie["first_seq"], movie["last_seq"]
    if not (1 <= first <= before["seq"] <= last <= len(frames)) or movie["frames"] != last - first + 1:
        raise ValueError("Production film does not cover the registered jump frame")
    for frame, sample in zip(frames[first - 1:last], movie["samples"], strict=True):
        pose = json.dumps(frame["poses"], separators=(",", ":")).encode()
        if (sample["seq"] != frame["seq"] or sample["time_s"] != frame["time_s"]
                or sample["pose_sha256"] != hashlib.sha256(pose).hexdigest()):
            raise ValueError("Production film sample differs from the physical replay")
    if movie["file"] != "powered-jump.mp4":
        raise ValueError("Unexpected production film")
    film = (folder / movie["file"]).read_bytes()
    if hashlib.sha256(film).hexdigest() != movie["sha256"] or film[4:8] != b"ftyp":
        raise ValueError("Production film differs from the registered capture")
    encoded = base64.b64encode(film).decode("ascii")
    images.append(f'<script type="application/octet-stream" id="film-production-hop">{encoded}</script>')
    return (TEMPLATE.read_text("utf8")
            .replace("<!-- CAPTURES -->", "".join(images))
            .replace("<!-- FRAME -->", f'{before["seq"]} · {before["time_s"]:.2f} s')
            .replace("<!-- RUN -->", html.escape(after["run_id"]))
            .replace("<!-- FILM -->", f'Frames {first}–{last} · {movie["first_time_s"]:.2f}–{movie["last_time_s"]:.2f} s'))
