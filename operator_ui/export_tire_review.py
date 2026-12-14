"""Self-contained, synchronized close-up and cargo motion from two archived Gazebo stops."""
import argparse
from base64 import b64decode, b64encode
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path

from scripts.check_reach_cargo import FILE, get, local, need
from scripts.check_reach_rest import AFTER, ORDER
from scripts.check_reach_tire import exposure, file_sha, gauge, ledger, lens, light_band, read, review_motion
from scripts.draw_reach_cargo import paired

STATIC = Path(__file__).with_name("static")
MEDIA = lens.FOLDER/"browser.json"
CAPTURES = lens.FOLDER/"exposures.json"
PHOTO_OPEN = b'<script type="application/json" id="pictures">'
PHOTO_END = b'</script>'


def footprint(image, axis):
    """Match the signed gaps, plan positions and same-tick vertical reactions."""
    need(axis == ["fl", "fr", "rl", "rr"], "Unexpected wheel order")
    result = []
    for corner, force in zip(axis, image["forces"], strict=True):
        wheel = image["links"]["wheel_"+corner]
        x, y, z = local(image["links"]["base"], wheel)
        expected = (.34 if corner[0] == "f" else -.34, .22 if corner[1] == "l" else -.22, .08)
        need(all(abs(value-v) < 1e-8 for value, v in zip((x, y, z), expected)) and
             (force is None or 0 <= force < 1600), "Different tire position or outside the plotted force range")
        result.append(dict(gap_mm=1000*(wheel[2]-.08), force_n=force))
    need(abs(result[2]["gap_mm"]-image["gap_mm"]) < 1e-8, "Unmatched left rear")
    return result


def inputs(tape, cargo):
    data = dict(sources=[], reference=cargo["reference_s"], rows=[], trials=[])
    for key, ref in zip(lens.KEYS, paired(cargo), strict=True):
        run = tape["jobs"][key]
        need(ref["run"] == run["run"] and all(run["sources"][k] == v for k, v in ref["sources"].items()),
             "Wrong trial or source version")
        combined = []
        for image, item in zip(run["frames"], ref["detail"], strict=True):
            need(image["seq"] == item["seq"] and abs(image["time"]-item["time_s"]) < 1e-9 and
                 abs(item["gap_mm"]-image["gap_mm"]) < 1e-7 and image["run"] == ref["run"] and
                 image["stop"] == (image["time"] >= ref["stop_s"]), "Different load and tire instants")
            combined.append(dict(item, mesh_mm=image["mesh_mm"], stroke=image["stroke"], speed=image["speed"],
                                 tires=footprint(image, tape["axis"]),
                                 force=image["forces"][tape["axis"].index("rl")]))
        data["sources"].append(dict(case=key, run=run["run"], trial=ref["trial_sha256"], stop_s=ref["stop_s"]))
        data["rows"].append(combined)
    rest = read(AFTER)
    need(rest["source"] == file_sha(FILE) and rest["step_s"] == .02 and rest["end"] == 1650 and
         rest["plot_intervals"] == 300 and rest["wheel_order"] == list(ORDER), "Wrong return record")
    for ref, end in zip(cargo["runs"], rest["runs"], strict=True):
        need(ref["outcome"]["stopped"] and not ref["outcome"]["overturned"] and
             not ref["outcome"]["sustained_wheel_lift"], "Changed outcome in registered stops")
        need(ref["run"] == end["run"] and ref["trial_sha256"] == end["trial"] and
             end["brake"]/50 == ref["stop_s"] and len(end["strip"]) == 301 and
             end["rest"]["complete"] == 51 and end["rest"]["min_n"] > 0 and
             end["coverage"]["all_through_end"] and
             end["coverage"]["all_through_end"] <= end["brake"]+300, "Wrong final samples")
        data["trials"].append(dict({k: ref[k] for k in ("run", "case", "repeat", "step_s", "extremes")},
                                   after=end))
    need(len(data["trials"]) == 9 and tape["width_mm"] == 128 and tape["height_mm"] == 80 and
         tape["center_mm"] == 32 and len(data["rows"][0]) == len(data["rows"][1]) == 46, "Comparison changed")
    return data


def images(capture, roll):
    import numpy as np
    from PIL import Image
    packets = []
    for take in roll["groups"]:
        plan = take["plan"]
        frames = []
        for item in take["photos"]:
            path = capture/plan["id"]/f'{item["seq"]:03d}.png'
            with Image.open(BytesIO(get(path, item["image"]))) as raw:
                close = plan["view"] == "tire"
                im = raw if close else raw.resize((648, 864), Image.Resampling.LANCZOS)
                buf = BytesIO()
                im.save(buf, format="WEBP", quality=94 if close else 90, method=4)
                buf.seek(0)
                with Image.open(buf) as decoded:
                    need(decoded.size == im.size, "Changed extent")
                    if close:
                        pixels = np.asarray(decoded.convert("RGB"))
                        gauge(pixels)
                        need(abs(light_band(pixels)-item["backlit_rows"]) <= 1, "Compressed tire gap changed")
                frames.append(buf.getvalue())
        packets.append(frames)
    return packets


def receipt(groups, roll):
    receipts = []
    for packed, source in zip(groups, roll["groups"], strict=True):
        rows = []
        for blob, pic in zip(packed, source["photos"], strict=True):
            need(blob[:4] == b"RIFF" and blob[8:12] == b"WEBP", "Different photo format")
            rows.append([pic["seq"], pic["image"], sha256(blob).hexdigest(), len(blob)])
        receipts.append(dict(id=source["plan"]["id"], samples=rows))
    return dict(schema="loadwise-tire-package/1", frames=receipts,
                photos=file_sha(CAPTURES), observations=file_sha(FILE), rest=file_sha(AFTER),
                bytes=sum(len(b) for group in groups for b in group))


def render(data, groups):
    def encode(d):
        return json.dumps(d, separators=(",", ":"), allow_nan=False).replace("<", r"\u003c")
    html = (STATIC/"tire_review.html").read_text(encoding="utf8")
    photos = [[b64encode(b).decode("ascii") for b in g] for g in groups]
    for token, value in (("@STYLE@", (STATIC/"tire_review.css").read_text(encoding="utf8")),
                         ("@APP@", (STATIC/"tire_review.js").read_text(encoding="utf8")),
                         ("@DATA@", encode(data)), ("@FRAMES@", encode(photos))):
        need(html.count(token) == 1, "Missing template marker "+token)
        html = html.replace(token, value)
    return html.encode("utf8")


def validate(path, data, roll, proof):
    html = get(path)
    body = html.partition(PHOTO_OPEN)[2].partition(PHOTO_END)[0]
    raw = [[b64decode(s, validate=True) for s in group] for group in json.loads(body)]
    need(receipt(raw, roll) == proof and proof["bytes"] > 0, "Unknown optical frames")
    need(render(data, raw) == html, "Different player or data")
    return sha256(html).hexdigest()


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("html", type=Path)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--captures", type=Path)
    mode.add_argument("--check", action="store_true")
    cli.add_argument("--record", type=Path, help="Create the initial WebP receipt at a fresh path")
    args = cli.parse_args()
    tape = review_motion()
    data = inputs(tape, read(FILE))
    roll = read(CAPTURES)
    ledger(tape, roll)
    need(not args.record or args.captures, "A recording needs the lossless captures")
    if args.captures:
        need(exposure(tape, args.captures, "film") == roll, "Different optical sources")
        groups = images(args.captures, roll)
        proof = receipt(groups, roll)
        if args.record:
            with args.record.open("x", encoding="utf8", newline="\n") as f:
                json.dump(proof, f, indent=2)
                f.write("\n")
        else:
            need(proof == read(MEDIA), "Different WebP encodes")
        with args.html.open("xb") as f:
            f.write(render(data, groups))
    digest = validate(args.html, data, roll, read(args.record or MEDIA))
    print("PASS 2 x 46 synchronized pairs and 9 cargo records", digest, args.html.stat().st_size, "bytes")


if __name__ == "__main__":
    main()
