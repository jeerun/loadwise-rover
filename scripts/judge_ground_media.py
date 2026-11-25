"""Check the five public freight-camera objects against the recorded run and the offline page."""
import base64
import gzip
import hashlib
import json
import re

from isaac_bridge.check_industrial import jpeg_size


DIRECTORY = "results/endurance-review/factory-square/ground-optics/"
STUDY = "results/endurance-v2/ground-freight/"
VIEWS = {"pickup", "approach", "hold", "delivery"}
SOURCE_FIELDS = (
    "tick", "seq", "time_s", "x_m", "y_m", "yaw_rad", "s_m", "v_m_s", "command_m_s",
    "reason", "occupied", "load_accepted", "release_permit", "pallet_xyz_m", "pallet_yaw_rad",
    "pallet_onboard", "fork_top_m",
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def check_guided_frames(embedded, camera, camera_sha, read):
    raw = read(DIRECTORY + "guide/frames.json")
    original = json.loads(raw)
    keys = ("brake", "stop", "restart", "delivery")
    require(original["schema"] == "loadwise-ground-freight-guide/1"
            and original["run_id"] == camera["run_id"] and original["case"] == "occupied"
            and original["camera_sha256"] == camera_sha and original["source_movie_sha256"] == camera["movie"]["sha256"]
            and original["fps"] == camera["movie"]["fps"] and set(original["views"]) == set(keys),
            "The four guided events must belong to the registered passage")
    require({k: v for k, v in embedded.items() if k != "views"} == {k: v for k, v in original.items() if k != "views"}
            and set(embedded["views"]) == set(keys), "Incorrect operator guide identity")

    frames = camera["movie"]["frames"]
    conditions = (
        lambda f: f["occupied"] and f["v_m_s"] > 0 and f["command_m_s"] == 0,
        lambda f: f["occupied"] and f["v_m_s"] == 0,
        lambda f: not f["occupied"] and f["command_m_s"] > 0,
        lambda f: f["release_permit"],
    )
    previous = -1
    for key, condition in zip(keys, conditions):
        index = next(i for i in range(previous + 1, len(frames)) if condition(frames[i]))
        frame = frames[index]
        view = original["views"][key]
        shown = embedded["views"][key]
        require(view["frame_index"] == index and view["dimensions"] == [1920, 1080]
                and all(view[field] == frame[field] for field in ("tick", "seq", "time_s", "reason", "x_m",
                        "y_m", "yaw_rad", "v_m_s", "command_m_s", "pallet_onboard")), "Wrong source event for " + key)
        require(view["file"] == key + ".webp" and {k: v for k, v in shown.items() if k != "src"} == view,
                "Guided photo differs from its registered record: " + key)
        image = read(DIRECTORY + "guide/" + view["file"])
        prefix = "data:image/webp;base64,"
        require(shown["src"].startswith(prefix) and base64.b64decode(shown["src"][len(prefix):], validate=True) == image
                and image[:4] == b"RIFF" and image[8:12] == b"WEBP" and len(image) == view["bytes"]
                and digest(image) == view["sha256"], "Incorrect embedded guided image: " + key)
        previous = index
    return digest(raw)


def registered(page, read):
    """Read from the working tree or a reviewer ZIP using the same relative paths."""
    match = re.search(rb'<script id="record" type="application/octet-stream">([A-Za-z0-9+/=]+)</script>', page)
    require(match is not None, "Ground freight application source payload missing")
    desk = json.loads(gzip.decompress(base64.b64decode(match[1], validate=True)))
    published = desk.get("optics")
    if published is None:
        return None, None, {}  # The original release predates the recorded cameras.

    raw_receipt = read(DIRECTORY + "camera.json")
    camera = json.loads(raw_receipt)
    report_bytes = read(STUDY + "report.json")
    report = json.loads(report_bytes)
    camera_sha = digest(raw_receipt)
    require(
        camera["schema"] == "loadwise-ground-freight-optics/1"
        and camera["run_id"] == report["run_id"] == published["run_id"] == desk["run_id"]
        and camera["case"] == published["case"] == "occupied"
        and camera["report_sha256"] == digest(report_bytes)
        and camera["native_sha256"] == digest(read(STUDY + "native.json"))
        and camera["site_sha256"] == digest(read(STUDY + "site.json"))
        and camera["wire_sha256"] == digest(read(STUDY + "wire.jsonl.gz"))
        and published["base"] == "../" + DIRECTORY and published["camera_sha256"] == camera_sha,
        "Ground camera registration differs from its native source or media location",
    )
    states = report["cases"]["occupied"]["frames"]
    require(set(camera["views"]) == set(published["views"]) == VIEWS, "Unexpected freight-camera views")
    media = {}

    def source_tick(frame):
        tick = frame["tick"]
        require(type(tick) is int and 0 <= tick < len(states), "Invalid ground camera tick")
        require(all(frame[key] == states[tick][key] for key in SOURCE_FIELDS),
                f"Ground camera pose, command or load differs at tick {tick}")
        return tick

    for lens, view in camera["views"].items():
        source_tick(view)
        name = lens + ".jpg"
        shown = published["views"][lens]
        require(view["file"] == name and all(shown[k] == view[k] for k in
                ("file", "sha256", "tick", "seq", "time_s", "dimensions")), "Incorrect photo metadata for " + lens)
        image = read(DIRECTORY + name)
        require(digest(image) == view["sha256"] and list(jpeg_size(image)) == view["dimensions"] == [3840, 2160],
                "Incorrect UHD photograph for " + lens)
        media[DIRECTORY + name] = image

    movie = camera["movie"]
    shown = published["movie"]
    name = "passage.mp4"
    require(movie["file"] == name and all(shown[k] == movie[k] for k in ("file", "sha256", "dimensions", "fps"))
            and movie["dimensions"] == [1920, 1080] and movie["fps"] == 25, "Incorrect ground passage movie format")
    ticks = [source_tick(frame) for frame in movie["frames"]]
    require(ticks == shown["ticks"] == [row["tick"] for row in states[::2]] and movie["frame_count"] == len(ticks)
            and abs(report["sample_period_s"] * 2 * movie["fps"] - 1) < 1e-8,
            "Ground passage omits samples or changes their playback timing")
    clip = read(DIRECTORY + name)
    require(clip[4:8] == b"ftyp" and digest(clip) == movie["sha256"], "Incorrect registered passage movie")
    method = camera["distribution"]
    recipe = read("isaac_bridge/finish_ground_freight_media.py").replace(b"\r\n", b"\n")
    proof = json.loads(read(DIRECTORY + "optical-stage.json"))
    require(proof["run_id"] == camera["run_id"] and proof["source_camera_sha256"] == camera_sha
            and proof["source_actor"] == camera["geometry_source_sha256"] and proof["source_report"] == digest(report_bytes)
            and proof["mp4"] == method["container"] == {"codec": "H.264", "width": 1920, "height": 1080,
                "frames": len(ticks), "fps": movie["fps"], "duration_s": len(ticks) / movie["fps"]},
            "Optical scene proof does not describe this release and native timeline")
    require(method["schema"] == "loadwise-ground-freight-distribution/1" and method["source_sha256_lf"] == digest(recipe)
            and method["full_decode_passed"] and method["native_1080p_preserved"] and method["passes"] == 2
            and re.fullmatch(r"[0-9a-f]{64}", method["master_sha256"]) and method["master_sha256"] != movie["sha256"]
            and method["master_bytes"] > movie["bytes"] == len(clip), "Incorrect source-master or encode record")
    media[DIRECTORY + name] = clip
    guide_sha = check_guided_frames(published["guide"], camera, camera_sha, read) if "guide" in published else None
    return camera_sha, guide_sha, media
