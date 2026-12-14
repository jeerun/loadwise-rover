"""Independently decode the portrait cut, including all caption and QR frames."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess

import numpy as np
import zxingcpp

HERE = Path(__file__).resolve().parent
FILM = HERE.parent / "film"
FF = os.getenv("LW_FF") or shutil.which("ffmpeg")
PROBE = Path(FF).with_name("ffprobe.exe" if os.name == "nt" else "ffprobe")
TARGET = "https://loadwiserover.com/?relay=F-N2-L3-B5&view=compare"


def digest(path):
    with path.open("rb") as f:
        h = sha256()
        for piece in iter(lambda: f.read(1048576), b""):
            h.update(piece)
    return h.hexdigest()


def need(condition, reason):
    if not condition:
        raise ValueError(reason)


def clock(value):
    h, m, s = value.replace(",", ".").split(":")
    return (int(h) * 3600 + int(m) * 60 + float(s)) * 30


def subtitles():
    spoken = [0] * 1780
    for block in (FILM / "captions.srt").read_text(encoding="utf-8").strip().split("\n\n"):
        idx, times, caption = block.split("\n", 2)
        start, end = map(clock, times.split(" --> "))
        need(0 <= start < end <= len(spoken) and caption.strip(), "bad subtitle")
        for i in range(1780):
            if start <= i < end:
                need(spoken[i] == 0, "overlap")
                spoken[i] = int(idx)
    need(set(spoken) == set(range(17)), "16 subtitle cues")
    return spoken


def audio(file):
    return subprocess.check_output([FF, "-v", "error", "-nostdin", "-xerror", "-i", file, "-map", "0:a:0",
                                    "-f", "s16le", "-c:a", "pcm_s16le", "-"])


def inspect(clip, base):
    raw = json.loads((clip.parent / "conform.json").read_bytes())
    src = json.loads((FILM / "short.json").read_bytes())
    need(raw["schema"] == "lw-tip-portrait/1" and digest(clip) == raw["video"], "output identity")
    need(raw["master"] == digest(base) == src["sha256"], "source identity")
    need(raw["cut"] == digest(HERE / "phone.cjs"), "conformer changed")
    need(raw["frames"] == src["inputs"]["clock"] == digest(FILM / "frames.json"), "event timeline")
    need(raw["shutters"] == json.loads((FILM / "frames.json").read_bytes())["images"], "image roll")
    need(raw["captures"] == digest(FILM / "captures.json"), "matched cameras")
    need(raw["captions"] == src["inputs"]["captions"] == digest(FILM / "captions.srt"), "subtitle file")
    need(raw["spoken"] == subtitles(), "subtitle timing")
    probe = json.loads(subprocess.check_output([PROBE, "-v", "error", "-show_streams", "-show_chapters",
                                               "-of", "json", clip]))
    v, = [s for s in probe["streams"] if s["codec_type"] == "video"]
    a, = [s for s in probe["streams"] if s["codec_type"] == "audio"]
    need((v["width"], v["height"], v["pix_fmt"], v["codec_name"]) ==
         (1080, 1920, "yuv420p", "h264"), "portrait H.264")
    need(v["color_space"] == v["color_primaries"] == v["color_transfer"] == "bt709", "Rec.709")
    need(int(v["nb_frames"]) == 1780 and v["avg_frame_rate"] == "30/1"
         and abs(float(v["duration"])-1780/30) < .001, "video timing")
    need(a["sample_rate"] == "48000" and a["channels"] == 2 and a["codec_name"] == "aac"
         and a["tags"]["language"] == "eng" and abs(float(a["duration"])-1780/30) < .025, "audio format")
    pcm = audio(clip)
    need(pcm == audio(base), "decoded sound differs")
    chapters = json.loads((FILM / "edit.json").read_bytes())["chapters"]
    for c, (n, name) in zip(probe["chapters"], chapters, strict=True):
        need(abs(float(c["start_time"]) - n/30) < .001 and c["tags"]["title"] == name, "chapter markers")
    with clip.open("rb") as f:
        header = f.read(2**21)
        need(0 < header.find(b"moov") < header.find(b"mdat"), "fast start")
    frames = subprocess.Popen([FF, "-v", "error", "-nostdin", "-xerror", "-i", clip, "-map", "0:v:0", "-vf",
                               "scale=360:640:flags=area,format=gray", "-f", "rawvideo", "-"],
                              stdout=subprocess.PIPE)
    qr_frames, text_frames = [], 0
    light = []
    try:
        for i, cue in enumerate(raw["spoken"]):
            frame = np.frombuffer(frames.stdout.read(360*640), dtype=np.uint8).reshape(640, 360)
            # Check the actual text band including the silent gaps between every cue.
            present = bool(np.count_nonzero(frame[506:585] > 166) > 80)
            need(bool(cue) == present, f"visible subtitles at frame {i}")
            text_frames += int(present)
            subject = frame[126:468, :]
            light.append(float(subject.std()))
            if i >= 1630:
                need([t.text for t in zxingcpp.read_barcodes(frame)] == [TARGET], f"QR frame {i}")
                qr_frames.append(i)
        need(not frames.stdout.read(1) and frames.wait() == 0, "frame count or decode")
    finally:
        frames.stdout.close()
        if frames.poll() is None:
            frames.kill()
            frames.wait()
    need(min(light) > 12, "empty shot")
    result = dict(schema="lw-tip-portrait-decode/1", name=clip.name, sha256=raw["video"], bytes=clip.stat().st_size,
                  input=digest(clip.parent / "conform.json"), size=[1080, 1920], frames=len(light), fps=30,
                  min_luma_std=round(min(light), 3), chapters=len(chapters), caption_cues=16,
                  frames_with_captions=text_frames, same_stereo_pcm_sha256=sha256(pcm).hexdigest(),
                  qr=dict(width=360, count=len(qr_frames), target=TARGET))
    return json.dumps(result, indent=2) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    text = inspect(args.work/"LoadWise-Tip-Vertical.mp4", args.work.parent/"master1"/"LoadWise-Could-It-Tip-4K.mp4")
    if args.check:
        need(text == (HERE / "verified.json").read_text(encoding="utf-8"), "file receipt differs")
    else:
        (args.work / "verified.json").write_text(text, encoding="utf-8", newline="\n")
    print("PASS portrait framing, captions, audio and QR", text)
