"""Audit the shared brake viewer using tracked frames, run IDs and browser receipts."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

from operator_ui.export_tire_review import AFTER, CAPTURES, FILE, MEDIA, inputs, validate
from scripts.check_reach_tire import digest, file_sha, ledger, lens, need, read, review_motion

ROOT = lens.FOLDER
VISITS = {"desktop": ("chromium", 1440, 900, False), "phone": ("webkit", 390, 844, True)}


def encoded(roll, package):
    need(package["schema"] == "loadwise-tire-package/1" and package["photos"] == file_sha(CAPTURES)
         and package["observations"] == file_sha(FILE) and package["rest"] == file_sha(AFTER)
         and len(package["frames"]) == 4, "Camera input changed")
    used, count = set(), 0
    for group, strip in zip(roll["groups"], package["frames"], strict=True):
        need(group["plan"]["id"] == strip["id"], "Swapped camera")
        for pic, row in zip(group["photos"], strip["samples"], strict=True):
            n, source, webp, length = row
            need((n, source) == (pic["seq"], pic["image"]) and digest(webp) and type(length) is int
                 and length > 0, "Wrong compressed sample")
            count += length
            used.add(webp)
    need(count == package["bytes"] and len(used) == 184, "Missing optical image")


def gap_label(gap):
    if 0 < abs(gap) < .001:
        return (">−" if gap < 0 else "<")+"0.001 mm"
    return f"{gap:.3f} mm".replace("-", "−")


def display(data, slot):
    a, b = (rows[slot] for rows in data["rows"])
    need(a["seq"] == b["seq"] == 267+slot and a["time_s"] == b["time_s"], "Shifted pose indices")
    def newtons(force):
        return "—" if force is None else f"{force:.1f} N"
    return [a["seq"], f"{a['time_s']:.2f} s", [gap_label(x["gap_mm"]) for x in (a, b)],
            [newtons(x["force"]) for x in (a, b)],
            [[[gap_label(t["gap_mm"]), newtons(t["force_n"])] for t in x["tires"]] for x in (a, b)]]


def post_brake(after):
    mark, brake, end = after["peak"], after["brake"], after["rest"]
    complete = after["coverage"]["all_through_end"]
    record = [[round(v*1e6), mask] for v, mask in after["strip"]]
    labels = [after["run"], f"{after['strip'][mark-brake][0]:.3f} mm at {mark/50:.2f} s",
              "51 / 51", f"{end['peak_speed_mps']*1000:.4f} mm/s",
              f"All four readings appear together at every sample from {complete/50:.2f} s "
              f"to 33.00 s. The brake request came at {brake/50:.2f} s.",
              *(f"{x:.1f} N" for x in end["final_n"])]
    return [labels, sha256(json.dumps(record, separators=(",", ":")).encode("ascii")).hexdigest()]


def inspection(data, note, spec, source):
    need(note["schema"] == "loadwise-tire-browser/1" and note["mode"] == "full" and not note["errors"]
         and note["source"] == source and digest(source) and note["version"]
         and (note["engine"], note["width"], note["height"], note["touch"]) == spec,
         "Different viewer, layout or incomplete playback")
    # 46 samples, two magnifications, three wheel events, five metrics,
    # and a delayed decode that must remain paused at the end.
    need(note["pictures"] == (46+2+3+5+1)*4 and
         set(note["screenshots"]) == {"peak", "detail", "full", "footprint", "swing", "rest"}
         and all(digest(v) for v in note["screenshots"].values()), "Missing image checks")
    need(note["frames"] == [display(data, i) for i in range(46)], "Readout differs from the wheel record")
    need(note["rest"] == [post_brake(t["after"]) for t in data["trials"]], "Wrong post-brake traces")
    need(note["peak"] == note["zoom"] == display(data, 22) and note["held"] == display(data, 45),
         "Detail or delayed pause changed time")
    need(note["before"] == display(data, 8) and note["swing"] == display(data, 14),
         "Different right rear event or brake request")


def verify(html=None):
    tape, roll, media = review_motion(), read(CAPTURES), read(MEDIA)
    ledger(tape, roll)
    encoded(roll, media)
    data = inputs(tape, read(FILE))
    source = validate(html, data, roll, media) if html else read(ROOT/"desktop/check.json")["source"]
    for folder, spec in VISITS.items():
        note = read(ROOT/folder/"check.json")
        inspection(data, note, spec, source)
        for shot, expected in note["screenshots"].items():
            need(file_sha(ROOT/folder/(shot+".jpg")) == expected, "Different screenshot")
    return source


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--html", type=Path, help="Also verify the actual offline player and all its camera bytes")
    print("PASS 184 images and 456 canvas comparisons on two desktop browser engines", verify(p.parse_args().html))
