"""Verify the factory-wide judge cut with the original release and delivery receipts."""
import argparse
import gzip
import json
from pathlib import Path
import re

from scripts.check_one_map import check_prints, REVIEW
from scripts.check_reach_short import SITE, PROOF, read, require, sha, digest, event


BASE = PROOF/"relay"
MOVIE = "LoadWise-Factory-Relay"
FIRST, LAST, INSERT, DELTA = 1885, 2269, 580, 196
SOURCES = [
    ("rack", "silent", 153, 75),
    ("lift", "short", 510, 128),
    ("hold", "short", 800, 148),
    ("board", "silent", 596, 121),
    ("road", "delivery", 1565, 35),
    ("west", "delivery", 2034, 73),
]


def captions(file):
    for i, group in enumerate(file.read_text(encoding="utf8").strip().split("\n\n"), 1):
        no, bounds, words = group.split("\n", 2)
        stamp = [int(h)*3600000+int(m)*60000+int(s)*1000+int(ms)
                 for h, m, s, ms in re.findall(r"(\d\d):(\d\d):(\d\d),(\d\d\d)", bounds)]
        require(int(no) == i and len(stamp) == 2 and stamp[0] < stamp[1], "Caption range")
        yield (*stamp, " ".join(words.split()))


def audio(mix, script, voice, new, *, base=BASE, review=REVIEW):
    expected = []
    for a, b, text in captions(review/"LoadWise-One-Map.srt"):
        if b <= FIRST*40:
            expected.append((a, b, text))
        elif a >= LAST*40:
            expected.append((a+DELTA*40, b+DELTA*40, text))
    require(mix["voice"] == sha(base/"voice.json") and mix["srt"] == sha(base/(MOVIE+".srt"))
            and mix["edit"] == {"rack": 0, "lift": 75, "hold": 203, "board": 351, "west": 472}
            and list(mix["edit"]) == list(voice) == [s[0] for s in script]
            and len(mix["voice_pad"]) == len(voice) == 5, "Narrator order or digest changed")
    for (key, tempo, words), gap in zip(script, mix["voice_pad"]):
        t = 40*(FIRST + mix["edit"][key]+gap)
        line = voice[key]
        require(line["speed"] == tempo and digest(line["sha256"]) and
                " ".join(p["text"] for p in line["lines"]) == words.replace("Q N X", "QNX"), "Wrong spoken line")
        for p in line["lines"]:
            expected.append((t+round(1000*p["from"]), t+round(1000*p["to"]), p["text"]))
    require(len(new) == 52 and new == sorted(expected) and all(a[1] <= b[0] for a, b in zip(new, new[1:])),
            "Incorrect English captions")
    require("loadwiserover.com" in new[-1][-1] or "loadwiserover.com" in new[-2][-1], "Spoken link missing")


def spans(rows, job, source, origin, controls):
    require(len(rows) == len(SOURCES), "Missing inserted scene")
    frame = FIRST
    for line, (key, name, start, n) in zip(rows, SOURCES):
        ix = [start+(round(i*6/5) if name == "short" else i) for i in range(n)]
        require((line["key"], line["source"], line["start"], line["frames"]) == (key, name, start, n)
                and frame == line["at"] and line["indices"] == ix and line["sha256"] == source[name]
                and 0 <= line["max_rmse"] < 6 and 0 <= line["worst"] < n, "Wrong source or frame in "+key)
        if name == "short":
            require(all(controls[i] == dict(n=i, **event(i)) for i in ix), "Different brake or grant time")
            seqs = [controls[i]["host" if key == "lift" else "native"] for i in ix]
            require(289 in seqs if key == "lift" else (seqs[0], seqs[-1]) == (75, 686),
                    "Missing wheel lift or native reply")
        else:
            ids = [i+458 if name == "silent" else i for i in ix]
            if name == "silent":
                require(all(abs(job[i]["clock"]-origin[i-458]["clock"]) < 1e-8 for i in ids),
                        "Wrong handoff clock")
            require((job[ids[0]]["owner"], job[ids[-1]]["owner"]) == {
                "rack": ("F-RT", "F-RT"), "board": ("F-RT", "PT1"),
                "road": ("PT1", "PT1"), "west": ("PT1", "West receiving")}[key],
                "Cargo ownership changed in "+key)
        frame += n
    require(frame == LAST+DELTA, "Incorrect join")


def inputs():
    return source_edit(check_prints(), BASE, REVIEW)


def source_edit(original, base, review):
    """Accept pathlib.Path or zipfile.Path. Always read the captions from that edition."""
    mix = read(base/"mix.json")
    old = read(review/"film-edit.json")
    require(mix["schema"] == "loadwise-relay-cut/1" and
            mix["previous"] == original and mix["fps"] == old["fps"] == 25 and
            mix["old_cut"] == [FIRST, LAST] and mix["insert"] == INSERT and
            mix["frames"] == old["frames"]+DELTA == 4451 and mix["captions"] == 52,
            "Wrong original source or duration")
    expect = [[p["first"] + (DELTA if p["first"] >= LAST else 0),
               "Lift, lower and hand off" if p["first"] == FIRST else p["title"]] for p in old["cuts"]]
    require(expect == mix["chapters"] and len(expect) == 17, "Changed chapter list")
    audio(mix, read(base/"script.json"), read(base/"voice.json")["cues"], list(captions(base/(MOVIE+".srt"))),
          base=base, review=review)
    require(read(base/"spans.json") == [dict(key=k, source=s, start=i, frames=n) for k, s, i, n in SOURCES],
            "Shot list changed")
    return mix


def verify(report, mix, media=None, *, proof=PROOF):
    base, film, edit = proof/"relay", proof/"film", proof/"delivery"
    snd = report["sound"]
    require(report["schema"] == "loadwise-factory-relay/1" and report["file"] == MOVIE+".mp4"
            and report["old"] == mix["previous"] and report["mix"] == sha(base/"mix.json")
            and report["rate"] == 25 and report["frames"] == mix["frames"] and
            report["seconds"] == mix["frames"]/25 < 180 and report["video"] == "1920x1080 H.264 4:2:0 Rec.709"
            and report["faststart"] and report["chapters"] == 17 and report["bytes"] > 0 and digest(report["sha256"])
            and snd["cues"] == 52 and snd["sha256"] == mix["srt"] and abs(snd["lufs"]+16) < .6
            and snd["true_peak_dbtp"] < -1, "Wrong release media")
    end = mix["frames"] - 300
    require(report["qr"] == [dict(width=w, first=n, frames=mix["frames"]-n, target=SITE,
                                  scan_start=end, scans=300) for w, n in ((640, 0), (1280, end))],
            "Wrong link or incomplete QR scan")
    decoded = report["decoded"]
    require(decoded["identical"] == FIRST+4255-LAST and digest(decoded["previous"]) and digest(decoded["full"])
            and decoded["inherited"] == "7fc48577fa1984db72b232474b23a62ccd87458f1ed7dcd883d4619af70e623e",
            "Different inherited pictures")
    job = json.loads(gzip.decompress((edit/"delivery.json.gz").read_bytes()))["frames"]
    origin = json.loads(gzip.decompress((film/"track.json.gz").read_bytes()))["frames"]
    videos = {p: read(film/(p+".json"))["sha256"] for p in ("silent", "short")}
    videos["delivery"] = read(edit/"4k.json")["sha256"]
    require(all(digest(x) for x in videos.values()) and len(set(videos.values())) == 3,
            "Missing or repeated movie source")
    spans(report["spans"], job, videos, origin, read(film/"frames.json")["events"])
    if media:
        file = media/report["file"]
        require(file.stat().st_size == report["bytes"] and sha(file) == report["sha256"]
                and sha(file.with_suffix(".srt")) == mix["srt"], "Different upload or sidecar")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--inputs-only", action="store_true")
    mode.add_argument("--media", type=Path, help="Judge folder containing the private MP4 and SRT")
    args = cli.parse_args()
    mix = inputs()
    print("PASS 17 chapters, 52 English cues and original operator cut")
    if not args.inputs_only:
        verify(read(BASE/"verified.json"), mix, args.media)
        print("PASS 3871 preserved pictures, 580 registered samples, 300 QR frames at both widths")
        print("Matched private files" if args.media else "Saved receipts only")
