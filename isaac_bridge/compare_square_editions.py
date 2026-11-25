"""Compare the same Packing D camera and two matching native 4K crop regions."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / "results/endurance-review/factory-square/isaac"
BASE = "30412c6dfaac98888d07922fc7a14fe30ffda7b4"
REL = FOLDER.relative_to(ROOT).as_posix()
SOURCE = "court.jpg"
PATCH = (1830, 785, 2550, 1115)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def historical(name):
    return subprocess.check_output(["git", "show", f"{BASE}:{REL}/{name}"], cwd=ROOT)


def build(folder):
    from io import BytesIO
    from PIL import Image, ImageDraw, ImageFont

    previous = historical(SOURCE)
    current = (folder / SOURCE).read_bytes()
    previous_record = json.loads(historical("camera.json"))["views"]["court"]
    current_record = json.loads((folder / "camera.json").read_bytes())["views"]["court"]
    assert previous_record["matrix"] == current_record["matrix"]
    assert previous_record["camera"] == current_record["camera"]
    assert previous_record["source"] == current_record["source"]
    assert [digest(previous), digest(current)] == [previous_record["sha256"], current_record["sha256"]]
    proof = Image.new("RGB", (1440, 825), (27, 36, 35))
    caption = ImageDraw.Draw(proof)
    try:
        font = ImageFont.load_default(size=21)
    except TypeError:
        font = ImageFont.load_default()
    for index, (raw, name) in enumerate(((previous, "Earlier finish"), (current, "Current finish"))):
        img = Image.open(BytesIO(raw)).convert("RGB")
        assert img.size == (3840, 2160)
        left = 720 * index
        caption.text((left+14, 9), name, fill=(242, 235, 216), font=font)
        proof.paste(img.resize((720, 405), Image.Resampling.LANCZOS), (left, 40))
        caption.text((left+14, 453), "Native 1:1 crop", fill=(242, 235, 216), font=font)
        proof.paste(img.crop(PATCH), (left, 490))
    destination = folder / "comparison.jpg"
    proof.save(destination, quality=92, subsampling=0)
    report = {"schema":"loadwise-square-edition-comparison/1", "previous_commit":BASE, "camera":"court",
              "source":current_record["source"], "previous_sha256":digest(previous), "current_sha256":digest(current),
              "matched_camera":current_record["camera"], "native_crop_px":list(PATCH), "comparison_sha256":digest(destination.read_bytes())}
    (folder/"comparison.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf8",newline="\n")


def check(folder):
    report = json.loads((folder/"comparison.json").read_bytes())
    current = json.loads((folder/"camera.json").read_bytes())["views"]["court"]
    assert report["previous_commit"] == BASE and report["native_crop_px"] == list(PATCH)
    assert report["source"] == current["source"] and report["matched_camera"] == current["camera"]
    assert report["current_sha256"] == current["sha256"] == digest((folder/SOURCE).read_bytes())
    assert report["previous_sha256"] == "0c6326497a47727930b095a79fcbd49a648732f739e43051e39155cb19b7e9a0"
    assert report["comparison_sha256"] == digest((folder/"comparison.jpg").read_bytes())
    print("PASS matched source, camera, previous photograph and displayed pixel region")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, default=FOLDER)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if not args.check:
        build(args.folder)
    check(args.folder)
