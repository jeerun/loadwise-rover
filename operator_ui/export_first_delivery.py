"""Build the portable first-delivery player from its registered movie and English cues."""
import argparse
import hashlib
import html
import json
from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[1]
DIRECTORY = "results/endurance-review/factory-square/first-delivery"
TEMPLATE = ROOT / "operator_ui/static/first_delivery.html"
PAGE = ROOT / "submission/First-Delivery.html"
MOVIE = "first-delivery.mp4"
POSTER = "first-delivery-poster.jpg"
CAPTIONS = "first-delivery.en.vtt"
STAMP = r"(?:(?:\d{2,}):)?\d{2}:\d{2}\.\d{3}"


def seconds(stamp):
    total = 0
    for field in stamp.split(":"):
        total = 60 * total + float(field)
    return total


def timestamp(value):
    return f"{int(value) // 60}:{int(value) % 60:02d}"


def transcript(captions, duration):
    blocks = re.split(r"\n[ \t]*\n", captions.strip())
    if not blocks or blocks[0] != "WEBVTT":
        raise ValueError("Expected English WebVTT")
    buttons = []
    previous = 0
    for block in blocks[1:]:
        lines = block.splitlines()
        if len(lines) > 1 and "-->" not in lines[0]:
            lines = lines[1:]
        times = re.fullmatch(f"({STAMP}) --> ({STAMP})", lines[0])
        if not times or len(lines) < 2:
            raise ValueError("Expected a timed, plain-language caption")
        start, end = (seconds(v) for v in times.groups())
        if not previous <= start < end <= duration + .05:
            raise ValueError("Caption is outside the film or overlaps the previous cue")
        previous = end
        wording = html.escape(" ".join(lines[1:]))
        # On a shared cue boundary Chrome can keep the outgoing native caption.
        # Land inside the selected cue, preserving the recorded chapter time.
        seek = start + min(.020, (end - start) / 2) if start else start
        buttons.append(f'<li><button type="button" class="cue" data-time="{start:.3f}" data-seek="{seek:.4f}">'
                       f'<time datetime="PT{start:.3f}S">{timestamp(start)}</time><span>{wording}</span></button></li>')
    if not buttons:
        raise ValueError("The recorded delivery has no captions")
    return "\n".join(buttons)


def registered_files():
    folder = ROOT / DIRECTORY
    record = json.loads((folder / "receipt.json").read_bytes())
    if record["schema"] != "loadwise-first-delivery-film/1":
        raise ValueError("Unknown first-delivery recording")
    files = {}
    for field, name in (("movie", MOVIE), ("poster", POSTER), ("captions", CAPTIONS)):
        entry = record[field]
        if entry["file"] != name:
            raise ValueError(f"Expected the registered {name}")
        raw = (folder / name).read_bytes()
        if hashlib.sha256(raw).hexdigest() != entry["sha256"]:
            raise ValueError(f"{name} differs from the first-delivery receipt")
        files[f"{DIRECTORY}/{name}"] = raw
    movie = record["movie"]
    if not 0 < movie["bytes"] == len(files[f"{DIRECTORY}/{MOVIE}"]) <= 25 * 1024 * 1024:
        raise ValueError("Unexpected first-delivery movie length")
    log = (folder / "shift-log.json").read_bytes()
    if hashlib.sha256(log).hexdigest() != record["shift_log_sha256"]:
        raise ValueError("Shift log differs from the first-delivery recording")
    files[f"{DIRECTORY}/shift-log.json"] = log
    return movie, files


def render(movie, files):
    width, height = movie["width"], movie["height"]
    if not all(isinstance(v, int) and 0 < v <= 4096 for v in (width,height)):
        raise ValueError("Invalid first-delivery frame dimensions")
    captions = files[f"{DIRECTORY}/{CAPTIONS}"].decode("utf-8").replace("\r\n","\n")
    duration = movie["duration_s"]
    values = {"WIDTH": str(width), "HEIGHT": str(height), "RATIO": f"{width}/{height}",
              "DURATION": timestamp(duration), "MEDIA": "../" + DIRECTORY,
              "CUES": transcript(captions, duration),
              "CAPTIONS": json.dumps(captions, ensure_ascii=False).replace("<", "\\u003c")}
    return re.sub(r"@([A-Z]+)@", lambda match: values[match[1]], TEMPLATE.read_text(encoding="utf-8")).encode()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--check",action="store_true")
    args = cli.parse_args()
    page = render(*registered_files())
    if args.check:
        if PAGE.read_bytes() != page:
            raise SystemExit("Regenerate submission/First-Delivery.html")
    else:
        PAGE.write_bytes(page)
    print(PAGE.name, len(page), "bytes", hashlib.sha256(page).hexdigest())
