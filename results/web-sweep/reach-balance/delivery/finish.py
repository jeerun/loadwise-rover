"""Encode one documented browser trip from the checked JPEGs. Validate the delivered MP4s."""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory

import numpy as np

HERE = Path(__file__).resolve().parent
FPS = 30
SAMPLES = 2107
SPLICE = range(458, 1238)
FILTER = ("scale=in_range=full:in_color_matrix=bt601:out_range=tv:out_color_matrix=bt709,"
          "format=yuv420p,setparams=range=tv:color_primaries=bt709:color_trc=bt709:colorspace=bt709")
TEST = "scale=240:135:flags=area,format=gray"


def check(condition, message):
    if not condition:
        raise ValueError(message)


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def ff(*args):
    return subprocess.run([FF, "-hide_banner", "-nostdin", "-n", "-v", "error", "-xerror",
                           *args], stdout=subprocess.PIPE, check=True).stdout


def validate_sources(args):
    """An edit may not silently change the browser clock, lens order or the reused middle."""
    report = read(args.report)
    ticket = HERE / "delivery.json.gz"
    track = json.loads(gzip.decompress(ticket.read_bytes()))
    handoff = read(args.handoff)
    check(report.get("schema") == "loadwise-delivery-check/1" and report["mode"] == "film"
          and report["track"] == sha(ticket) and report["manifest"] == sha(args.stage/"manifest.json")
          and report["middle"] == handoff["ordered_sha256"], "Wrong source film")
    check(len(report["frames"]) == len(track["frames"]) == SAMPLES, "Wrong exposure count")
    ordered = hashlib.sha256()
    paths = []
    for i, (n, clock, digest) in enumerate(report["frames"]):
        check(i == n and clock == track["frames"][n]["clock"], f"Unexpected simulation clock at {i}")
        if n in SPLICE:
            which, idx = args.middle, n - SPLICE.start
            key, t, d = handoff["images"][idx]
            check(idx == key and d == digest and abs(t-clock) < 1e-8, f"Unmatched exchange at {n}")
        else:
            which, idx = args.stage, n
        path, = which.glob(f"film_*/{idx:04d}.jpg")
        check(sha(path) == digest, f"Image has changed at {n}")
        ordered.update(bytes.fromhex(digest))
        paths.append(path.resolve())
    check(ordered.hexdigest() == report["ordered_sha256"], "Invalid image ledger")
    mix = read(args.mix/"mix.json")
    check(mix["frames"] == SAMPLES and not mix["pilot"] and mix["sha256"] == sha(args.mix/"english.wav"),
          "Wrong narration")
    for item in ("captions.srt", "chapters.txt"):
        check(sha(args.mix/item) == sha(HERE/item), "Different master " + item)
    return paths, dict(clock=sha(ticket), receipt=sha(args.report), ordered=ordered.hexdigest(),
                       narration=mix["sha256"], captions=sha(HERE/"captions.srt"),
                       chapters=sha(HERE/"chapters.txt"), edit=sha(HERE/"edit.json"))


def encode(folder, mix, cuts, reduced):
    width, height, crf = (1920, 1080, 17) if reduced else (3840, 2160, 15)
    dest = folder/("LoadWise-One-Carton.mp4" if reduced else "LoadWise-One-Carton-4K.mp4")
    vf = FILTER.replace("scale=", "scale=1920:1080:flags=lanczos:") if reduced else FILTER
    if not dest.exists():
        ff(*cuts, "-i", mix/"english.wav", "-f", "srt", "-i", mix/"captions.srt", "-f", "ffmetadata",
           "-i", mix/"chapters.txt", "-map", "0:v:0", "-map", "1:a:0", "-map", "2:s:0",
           "-map_chapters", "3", "-map_metadata", "3", "-vf", vf,
           "-c:v", "libx264", "-crf", str(crf), "-pix_fmt", "yuv420p", "-g", str(FPS),
           "-preset", "medium", "-threads", "14", "-c:a", "aac", "-b:a", "224k", "-ar", "48000",
           "-metadata:s:a:0", "language=eng", "-c:s", "mov_text", "-metadata:s:s:0", "language=eng",
           "-disposition:s:0", "0", "-movflags", "+faststart", dest)
    return dest, width, height


def container(file, w, h):
    raw = subprocess.check_output([PROBE, "-v", "error", "-show_streams", "-show_chapters",
                                   "-show_format", "-of", "json", file])
    doc = json.loads(raw)
    streams = {s["codec_type"]: s for s in doc["streams"]}
    v, a, s = (streams[k] for k in ("video", "audio", "subtitle"))
    check((v["width"], v["height"], v["pix_fmt"], v["codec_name"]) == (w, h, "yuv420p", "h264")
          and v["color_space"] == v["color_transfer"] == v["color_primaries"] == "bt709"
          and v["color_range"] == "tv", "Wrong video stream or range")
    check(int(v["nb_frames"]) == SAMPLES and abs(float(v["duration"])-SAMPLES/FPS) < .001
          and v["avg_frame_rate"] == v["r_frame_rate"] == f"{FPS}/1", "Incorrect video timing")
    ticks = json.loads(subprocess.check_output([
        PROBE, "-v", "error", "-select_streams", "v:0", "-show_entries", "packet=pts_time",
        "-of", "json", file]))["packets"]
    pts = sorted(float(p["pts_time"]) for p in ticks)
    check(len(pts) == SAMPLES and all(abs(t-i/FPS) < .00001 for i, t in enumerate(pts)),
          "Missing or repeated presentation time")
    check(a["codec_name"] == "aac" and a["channels"] == 2 and a["sample_rate"] == "48000"
          and a["tags"]["language"] == "eng" and abs(float(a["duration"])-SAMPLES/FPS) < .025
          and abs(float(a["start_time"])) < .001, "Audio length or language mismatch")
    check(s["codec_name"] == "mov_text" and s["tags"]["language"] == "eng", "English captions required")
    cue = read(HERE/"edit.json")
    check(len(doc["chapters"]) == len(cue["chapters"]) == 8 and doc["format"]["tags"]["title"] == cue["name"],
          "Chapter count or title mismatch")
    for chapter, (frame, label) in zip(doc["chapters"], cue["chapters"]):
        check(abs(float(chapter["start_time"])-frame/FPS) <= .001 and chapter["tags"]["title"] == label,
              f"Chapter drift at {frame}")
    with file.open("rb") as f:
        header = f.read(2**21)
    check(0 < header.find(b"moov") < header.find(b"mdat"), "Fast start required")
    return dict(sha256=sha(file), file=file.name, bytes=file.stat().st_size, width=w, height=h,
                faststart=True, chapters=8, seconds=float(v["duration"]), rate=FPS, frames=len(pts),
                video="H.264 4:2:0 Rec.709")


def captions_and_sound(file):
    actual = ff("-i", file, "-map", "0:s:0", "-f", "srt", "pipe:1").decode("utf8")
    expected = (HERE/"captions.srt").read_text(encoding="utf8")

    def cues(srt):
        groups = re.split(r"\n\n+", srt.strip().replace("\r", ""))
        times = re.compile(r"(\d\d):(\d\d):(\d\d),(\d\d\d)")
        for group in groups:
            index, timing, text = group.split("\n", 2)
            ticks = [int(h)*3600000 + int(m)*60000 + int(s)*1000 + int(ms)
                     for h, m, s, ms in times.findall(timing)]
            check(len(ticks) == 2, "Missing subtitle timestamps")
            yield (int(index), ticks, text)

    source, encoded = list(cues(expected)), list(cues(actual))
    check(len(source) == len(encoded) == 19, "Missing subtitles")
    for (i, ts, line), (j, times, text) in zip(source, encoded):
        check(i == j and line == text and max(abs(a-b) for a, b in zip(ts, times)) <= 1,
              f"English subtitle {i} mismatch")
    output = subprocess.run([FF, "-nostdin", "-hide_banner", "-i", file, "-vn", "-sn", "-af",
                             "loudnorm=I=-16:TP=-2:LRA=7:print_format=json", "-f", "null", "-"],
                            capture_output=True, check=True).stderr.decode("utf8", "replace")
    levels = json.loads(output[output.rindex("{"):output.rindex("}")+1])
    peak, loudness = float(levels["input_tp"]), float(levels["input_i"])
    check(abs(loudness+16) < .6 and peak < -1, "Clipped or unbalanced audio")
    return dict(subtitles=len(encoded), audio=dict(format="English AAC stereo 48 kHz",
                                                 lufs=loudness, true_peak_dbtp=peak))


def small_decode(*src, filters=TEST):
    raw = ff(*src, "-an", "-sn", "-vf", filters, "-f", "rawvideo", "pipe:1")
    check(len(raw) == SAMPLES*240*135, "Incomplete picture decode")
    return np.frombuffer(raw, dtype=np.uint8).reshape(SAMPLES, 240*135)


def compare(reference, decoded):
    """Compare every 240 x 135 luma proxy to its own source, including both camera joins."""
    means, deviations = decoded.mean(axis=1), decoded.std(axis=1)
    check(means.min() > 12 and means.max() < 240 and deviations.min() > 12, "Flat or empty frame")
    errors = []
    for i in range(0, SAMPLES, 50):
        chunk = slice(i, i+50)
        errors.extend(np.mean((decoded[chunk].astype(np.float32)-reference[chunk])**2, axis=1))
    worst = int(np.argmax(errors))
    rms = float(np.sqrt(errors[worst]))
    check(rms < 6, f"Picture differs from the registered exposure at {worst} by {rms}")
    return dict(count=len(decoded), min_mean=round(float(means.min()), 3),
                max_mean=round(float(means.max()), 3), min_sigma=round(float(deviations.min()), 3),
                worst_frame=worst, max_proxy_rmse=round(rms, 4), probe="240 x 135 area luminance, 8 bit")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("report", "middle", "stage", "mix", "output"):
        cli.add_argument(name, type=Path)
    cli.add_argument("--handoff", type=Path, default=HERE.parent/"optics/film.json",
                     help="Fresh output of check_reach_handoff for the shared 780 pictures")
    cli.add_argument("--recheck", action="store_true", help="Read already encoded movies and validate again")
    args = cli.parse_args()
    paths, seal = validate_sources(args)
    args.output.mkdir(exist_ok=args.recheck)
    print("Validated", len(paths), "registered images", seal["ordered"], flush=True)
    with TemporaryDirectory(dir=args.output) as work:
        sequence = Path(work)/"cut.ffconcat"
        # The list lives only for this process. No local filesystem paths in receipts or MP4 metadata.
        check(all("'" not in p.as_posix() and "\n" not in p.as_posix() for p in paths), "Invalid concat path")
        sequence.write_text("ffconcat version 1.0\n"+"".join("file '"+p.as_posix()+"'\n" for p in paths),
                            encoding="utf8", newline="\n")
        cuts = ["-r", str(FPS), "-f", "concat", "-safe", "0", "-i", sequence.resolve()]
        reference = small_decode(*cuts, filters=FILTER+","+TEST)
        for reduced in (True, False):
            file, width, height = encode(args.output, args.mix, cuts, reduced)
            print("Checking", file.name, flush=True)
            meta = container(file, width, height)
            meta.update(captions_and_sound(file))
            meta.update(schema="loadwise-pt1-movie/1", inputs=seal, scope=read(HERE/"edit.json")["scope"],
                        decode=compare(reference, small_decode("-i", file)))
            target = args.output/("1080.json" if reduced else "4k.json")
            if target.exists():
                check(read(target) == meta, "Previous verification mismatch")
            else:
                with target.open("x", encoding="utf8", newline="\n") as out:
                    out.write(json.dumps(meta, indent=2)+"\n")
            print("PASS", meta["file"], meta["sha256"], meta["bytes"], meta["decode"], flush=True)


if __name__ == "__main__":
    FF = os.getenv("LW_FF") or shutil.which("ffmpeg")
    PROBE = Path(FF).with_name("ffprobe.exe" if os.name == "nt" else "ffprobe")
    main()
