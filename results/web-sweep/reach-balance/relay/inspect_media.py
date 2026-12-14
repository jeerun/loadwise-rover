"""Decode the private edit and compare it with all three original sources and the previous cut."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess

import numpy as np

from sound import FIRST, UNTIL, OLD, FPS, INSERT, NAME, DELTA, PREVIOUS, read, sha, run
from join import FF, PROBE, SPANS, BASE, check


def dec(*args):
    return subprocess.check_output([FF, "-hide_banner", "-xerror", "-v", "error", "-nostdin", "-threads", "8", *args])


def frame_hashes(file, expected):
    # Compare each YUV picture after decoding. Container timestamps, colour
    # tags and parameter-set packets alone do not affect the result.
    seen = []
    text = dec("-i", file, "-map", "0:v:0", "-pix_fmt", "yuv420p", "-fps_mode", "passthrough",
               "-f", "framehash", "-hash", "sha256", "pipe:1").decode("ascii")
    for line in text.splitlines():
        if line.startswith("#"):
            continue
        track, dts, pts, length, size, key = [s.strip() for s in line.split(",")]
        check((int(track), int(dts), int(pts), int(length), int(size)) ==
              (0, len(seen), len(seen), 1, 3110400), "Picture count or timing mismatch")
        seen.append(key)
    check(len(seen) == expected, "Truncated movie")
    return seen


def ordered(keys):
    return sha256(b"".join(bytes.fromhex(k) for k in keys)).hexdigest()


def grey(file, start, length, rate):
    sec, skip = divmod(start, rate)
    vf = (f"trim=start_frame={skip}:end_frame={skip+length},"
          "scale=240:135:flags=area,format=gray")
    raw = dec("-ss", str(sec), "-i", file, "-map", "0:v:0", "-vf", vf, "-fps_mode", "passthrough",
              "-f", "rawvideo", "pipe:1")
    return np.frombuffer(raw, np.uint8).reshape(length, 135, 240)


def compare(render, media, early=False):
    # An independent decoder reads the 30 fps sources. Select the registered
    # time for each 25 fps output sample. Mask only the new title bands.
    total = 472 if early else INSERT
    observed = grey(render, 0 if early else FIRST, total, FPS)
    check(observed.std(axis=(1, 2)).min() > 12, "Flat or missing picture")
    where, ledger = 0, []
    for cut in SPANS:
        if where == total:
            break
        name, size, n = cut["source"], cut["frames"], cut["start"]
        report = read(BASE/"delivery/4k.json" if name == "delivery" else BASE/f"film/{name}.json")
        file = media/report["file"]
        check(sha(file) == report["sha256"], "Wrong source")
        indices = [round(i*30/25) if name == "short" else i for i in range(size)]
        witness = grey(file, n, indices[-1]+1, 30)[indices]
        top, bottom = (0, 100) if cut["key"] == "rack" else (16, 135) if name == "short" else (35, 135)
        delta = witness[:, top:bottom].astype("float32") - observed[where:where+size, top:bottom]
        rmse = np.sqrt((delta**2).mean(axis=(1, 2)))
        worst = int(rmse.argmax())
        check(rmse.max() < 6, f"Different input to {cut['key']} at frame {worst}, {rmse[worst]:.3f}")
        ledger.append(dict(**cut, sha256=report["sha256"], at=FIRST+where, worst=worst,
                           max_rmse=round(float(rmse.max()), 4), indices=[n+i for i in indices]))
        where += size
    check(where == total, "Wrong duration in inserted scene")
    return ledger


def codes(file, count, width, start):
    from zxingcpp import read_barcodes, BarcodeFormat

    end = count-300
    height = width*9//16
    decoded = []
    cmd = [FF, "-hide_banner", "-xerror", "-v", "error", "-nostdin", "-threads", "8",
           "-ss", str(start/FPS), "-i", file, "-map", "0:v:0",
           "-vf", f"scale={width}:{height}:flags=lanczos,format=gray",
           "-fps_mode", "passthrough", "-f", "rawvideo", "pipe:1"]
    with subprocess.Popen(cmd, stdout=subprocess.PIPE) as p:
        try:
            for i in range(start, count):
                pixels = np.frombuffer(p.stdout.read(width*height), np.uint8).reshape(height, width)
                tags = [r.text for r in read_barcodes(pixels, formats=BarcodeFormat.QRCode)]
                check(tags == (["https://loadwiserover.com/"] if i >= end else []), f"Wrong QR at {i}")
                if tags:
                    decoded.append(i)
            check(p.stdout.read(1) == b"" and p.wait() == 0, "QR pass failed")
        except BaseException:
            p.kill()
            raise
    return dict(width=width, first=start, frames=count-start, target="https://loadwiserover.com/",
                scan_start=decoded[0], scans=len(decoded))


def container(file, mix):
    def doc(*options):
        return json.loads(subprocess.check_output([PROBE, "-v", "error", *options, "-of", "json", file]))
    meta = doc("-show_streams", "-show_format", "-show_chapters")
    streams = {s["codec_type"]: s for s in meta["streams"]}
    v, a, s = (streams[k] for k in ("video", "audio", "subtitle"))
    count = OLD+DELTA
    check((v["codec_name"], v["width"], v["height"], v["pix_fmt"], v["color_range"]) ==
          ("h264", 1920, 1080, "yuv420p", "tv") and v["color_transfer"] == v["color_primaries"]
          == v["color_space"] == "bt709" and v["r_frame_rate"] == v["avg_frame_rate"] == "25/1"
          and int(v["nb_frames"]) == count, "Video properties changed")
    check(a["codec_name"] == "aac" and int(a["sample_rate"]) == 48000 and a["channels"] == 2 and
          a["tags"]["language"] == s["tags"]["language"] == "eng" and s["codec_name"] == "mov_text",
          "English streams missing")
    for st in (v, a, meta["format"]):
        check(abs(float(st["duration"]) - count/FPS) < .025 and float(st["duration"]) < 180,
              "Wrong running time")
    chapters = [(round(float(c["start_time"])*FPS), c["tags"]["title"]) for c in meta["chapters"]]
    check(chapters == list(map(tuple, mix["chapters"])), "Unexpected chapter")
    packets = doc("-select_streams", "v:0", "-show_entries", "packet=pts_time,flags")["packets"]
    times = sorted(float(p["pts_time"]) for p in packets)
    check(len(times) == count and all(abs(t-i/FPS) < .00001 for i, t in enumerate(times)), "Clock discontinuity")
    keys = {round(float(p["pts_time"])*FPS) for p in packets if "K" in p["flags"]}
    check(all(n in keys for n, _ in chapters), "Not every chapter is seekable")
    with file.open("rb") as f:
        intro = f.read(1024*1024)
    check(0 < intro.find(b"moov") < intro.find(b"mdat"), "Expected fast start")
    return dict(bytes=file.stat().st_size, sha256=sha(file), file=file.name, faststart=True, chapters=len(chapters),
                rate=FPS, frames=count, video="1920x1080 H.264 4:2:0 Rec.709", seconds=float(v["duration"]))


def soundtrack(file, expected):
    def cues(text):
        for line in re.split(r"\n\n+", text.strip().replace("\r", "")):
            order, times, body = line.split("\n", 2)
            ms = [int(h)*3600000+int(m)*60000+int(s)*1000+int(n)
                  for h, m, s, n in re.findall(r"(\d\d):(\d\d):(\d\d),(\d\d\d)", times)]
            check(len(ms) == 2, "Missing subtitle time")
            yield int(order), ms, body

    target = list(cues(expected.read_text(encoding="utf8")))
    actual = list(cues(dec("-i", file, "-map", "0:s:0", "-f", "srt", "pipe:1").decode("utf8")))
    check(len(actual) == len(target) == 52, "Truncated narration")
    for (i, left, english), (j, right, words) in zip(target, actual):
        check(i == j and english == words and max(abs(x-y) for x, y in zip(left, right)) <= 1, f"Caption drift at {i}")
    log = run("-i", file, "-vn", "-sn", "-af", "loudnorm=I=-16:TP=-1.8:LRA=10:print_format=json", "-f", "null", "-")
    levels = json.loads(log[log.rindex("{"):log.rindex("}")+1])
    loudness, peak = float(levels["input_i"]), float(levels["input_tp"])
    check(abs(loudness+16) < .6 and peak < -1, "Audio check failed")
    return dict(cues=len(actual), sha256=sha(expected), lufs=loudness, true_peak_dbtp=peak)


def audit(previous, media, mix, dest):
    check(sha(previous) == read(PREVIOUS/"master.json")["sha256"], "Unknown One Map source")
    audio = read(mix/"mix.json")
    movie = dest/(NAME+".mp4")
    result = dict(schema="loadwise-factory-relay/1", **container(movie, audio),
                  old=sha(previous), mix=sha(mix/"mix.json"))
    result["sound"] = soundtrack(movie, dest/(NAME+".srt"))
    check(result["sound"]["sha256"] == audio["srt"], "Unexpected captions")
    result["spans"] = compare(movie, media)
    print("PASS insert, source clocks, chapters and English", flush=True)
    before = frame_hashes(previous, OLD)
    after = frame_hashes(movie, result["frames"])
    inherited = before[:FIRST] + before[UNTIL:]
    check(inherited == after[:FIRST] + after[FIRST+INSERT:], "Altered an inherited picture")
    idx = FIRST
    for part in result["spans"]:
        n = part["frames"]
        check(frame_hashes(dest/(part["key"]+".mp4"), n) == after[idx:idx+n], "Mux changed source pictures")
        idx += n
    result["decoded"] = dict(previous=ordered(before), inherited=ordered(inherited), identical=len(inherited),
                             full=ordered(after))
    print("PASS decoded images", result["decoded"]["identical"], "unchanged", flush=True)
    result["qr"] = [codes(movie, OLD+DELTA, width, start) for width, start in ((640, 0), (1280, OLD+DELTA-300))]
    with (dest/"verified.json").open("x", encoding="utf8", newline="\n") as out:
        out.write(json.dumps(result, separators=(",", ":"))+"\n")
    print("PASS", result["sound"], result["qr"])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ("previous", "media", "mix", "out"):
        p.add_argument(arg, type=Path)
    a = p.parse_args()
    audit(a.previous, a.media, a.mix, a.out)
