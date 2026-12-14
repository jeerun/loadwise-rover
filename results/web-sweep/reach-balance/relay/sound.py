"""English insert for the private judge cut. Leave the original kit untouched."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import textwrap
import wave

import numpy as np

HERE = Path(__file__).resolve().parent
PREVIOUS = HERE.parents[1] / "one-map"
FIRST, UNTIL, INSERT, OLD, FPS = 1885, 2269, 580, 4255, 25
DELTA = INSERT - (UNTIL - FIRST)
STARTS = {"rack": 0, "lift": 75, "hold": 203, "board": 351, "west": 472}
LEAD = (10, 5, 14, 11, 4)
NAME = "LoadWise-Factory-Relay"
BASE = {
    "narrator": "0a6aa73a372e8b5402a849b83f5dc4ca9eb12632057a16f72554446f2bcd038a",
    "score": "274ede298f0d823b3e6d8924f08909639b17530f0e5e9a620ffef7e48079c15a",
    "ui": "65580cd85a35e831b447b663a0acd5b21511c4a738bd4ededc00a6b067ee6c5c",
}


def sha(file):
    with file.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def run(*args):
    cmd = [os.environ.get("LW_FF", "ffmpeg"), "-hide_banner", "-nostdin", "-n", *args]
    result = subprocess.run(cmd, capture_output=True)
    if result.returncode:
        raise ValueError(result.stderr.decode("utf8", "replace")[-2000:])
    return result.stderr.decode("utf8", "replace")


def unpack(path, expected, hz=24000, ch=1):
    if sha(path) != expected:
        raise ValueError(f"Different voice or stem {path.name}")
    with wave.open(str(path), "rb") as f:
        assert (f.getframerate(), f.getnchannels(), f.getsampwidth()) == (hz, ch, 2)
        return np.frombuffer(f.readframes(f.getnframes()), "<i2").reshape(-1, ch)


def pack(path, y, hz):
    assert len(y) == (OLD + DELTA) * (hz // FPS)
    with wave.open(str(path), "wb") as f:
        f.setparams((y.shape[1], 2, hz, 0, "NONE", "not compressed"))
        f.writeframes(y.astype("<i2").tobytes())


def stamp(n):
    sec, ms = divmod(n, 1000)
    h, sec = divmod(sec, 3600)
    return f"{h:02d}:{sec//60:02d}:{sec%60:02d},{ms:03d}"


def captions(out, voice, extra_ms):
    previous = (PREVIOUS/"LoadWise-One-Map.srt").read_text(encoding="utf8")
    def ms(s):
        h, m, sec, milli = map(int, re.split("[:,]", s))
        return ((h*60 + m)*60 + sec)*1000 + milli

    cues = []
    for block in previous.strip().split("\n\n"):
        _, times, body = block.split("\n", 2)
        a, b = map(ms, times.split(" --> "))
        if b <= FIRST*40:
            cues.append((a, b, body))
        elif a >= UNTIL*40:
            cues.append((a + extra_ms, b + extra_ms, body))
        else:
            assert FIRST*40 <= a < b <= UNTIL*40
    assert len(cues) == 45
    for key, pad in zip(STARTS, LEAD):
        start = (FIRST + STARTS[key] + pad)*40
        for p in voice[key]["lines"]:
            text = textwrap.fill(p["text"], width=38, break_long_words=False)
            assert len(text.splitlines()) <= 2
            cues.append((start + round(p["from"]*1000), start + round(p["to"]*1000), text))
    cues.sort()
    assert all(a < b <= c for (a, b, _), (c, _, _) in zip(cues, cues[1:]))
    with (out/(NAME+".srt")).open("x", encoding="utf8", newline="\n") as f:
        for i, (a, b, text) in enumerate(cues, 1):
            if i > 1:
                f.write("\n")
            f.write(f"{i}\n{stamp(a)} --> {stamp(b)}\n{text}\n")
    pieces = read(PREVIOUS/"film-edit.json")["cuts"]
    assert pieces[8]["first"] == FIRST and pieces[8]["until"] == UNTIL
    titles = [";FFMETADATA1", "title=LoadWise Rover | One factory. Five robots.",
              "artist=LoadWise Rover", "comment=Browser and recorded simulation. https://loadwiserover.com/"]
    chapters = []
    for p in pieces:
        a = p["first"] + (DELTA if p["first"] >= UNTIL else 0)
        b = p["until"] + (DELTA if p["until"] >= UNTIL else 0)
        title = "Lift, lower and hand off" if a == FIRST else p["title"]
        titles.extend(["[CHAPTER]", "TIMEBASE=1/1000", f"START={a*40}", f"END={b*40}", "title="+title])
        chapters.append([a, title])
    (out/"chapters.txt").write_text("\n".join(titles)+"\n", encoding="utf8", newline="\n")
    return len(cues), chapters


def assemble(previous, speech, out):
    if sha(speech/"voice.json") != sha(HERE/"voice.json"):
        raise ValueError("The speech differs from the registered take")
    voice = read(HERE/"voice.json")["cues"]
    assert list(voice) == list(STARTS)
    out.mkdir(parents=True)
    count, chapters = captions(out, voice, DELTA*40)
    hz = 24000
    unit = hz//FPS
    old = unpack(previous/"narrator.wav", BASE["narrator"])
    new = np.zeros((INSERT*unit, 1), "<i2")
    for (key, start), pad, end in zip(STARTS.items(), LEAD, [*list(STARTS.values())[1:], INSERT]):
        pcm = unpack(speech/(key+".wav"), voice[key]["sha256"])
        where = (start+pad)*unit
        assert where+len(pcm) <= end*unit
        new[where:where+len(pcm)] = pcm
    pack(out/"narrator.wav", np.concatenate([old[:FIRST*unit], new, old[UNTIL*unit:]]), hz)
    hz = 48000
    unit = hz//FPS
    score, ui = (unpack(previous/(key+".wav"), BASE[key], hz, 2) for key in ("score", "ui"))
    # Extend the score by nearly 12 beats at 92 BPM. A cosine splice inside
    # the old pickup chapter smooths the 13.9 ms difference to the video clock.
    cut = (FIRST+305)*unit
    overlap = round(.85*hz)
    add = DELTA*unit
    phase = (.5-.5*np.cos(np.linspace(0., np.pi, overlap)))[:, None]
    fading = score[cut-overlap:cut]*(1-phase) + score[cut-add-overlap:cut-add]*phase
    assert cut-add-overlap >= FIRST*unit and cut < UNTIL*unit
    audio = np.concatenate([score[:cut-overlap], np.rint(fading), score[cut-add:]])
    pack(out/"score.wav", audio, hz)
    assert not ui[FIRST*unit:UNTIL*unit].any()
    pack(out/"ui.wav", np.concatenate([ui[:cut], np.zeros((add, 2)), ui[cut:]]), hz)
    graph = ("[0:a]highpass=f=65,acompressor=threshold=.10:ratio=2:attack=18:release=150,"
             "volume=6dB,pan=stereo|c0=c0|c1=c0[voice];"
             "[voice][1:a][2:a]amix=inputs=3:normalize=0:duration=longest[a]")
    run("-i", out/"narrator.wav", "-i", out/"score.wav", "-i", out/"ui.wav", "-filter_complex", graph,
        "-map", "[a]", "-ar", "48000", "-c:a", "pcm_f32le", out/"mix.wav")
    norm = "loudnorm=I=-16:TP=-1.8:LRA=10"
    raw = run("-i", out/"mix.wav", "-af", norm+":print_format=json", "-f", "null", "-")
    m = json.loads(raw[raw.rfind("{"):raw.rfind("}")+1])
    norm += (f":linear=true:measured_I={m['input_i']}:measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}"
             f":measured_thresh={m['input_thresh']}:offset={m['target_offset']},aresample=48000")
    run("-i", out/"mix.wav", "-af", norm, "-ar", "48000", "-c:a", "pcm_s24le", out/"normalized.wav")
    entry = dict(schema="loadwise-relay-cut/1", previous=read(PREVIOUS/"master.json")["sha256"], stems=BASE,
                 fps=FPS, old_cut=[FIRST, UNTIL], insert=INSERT, frames=OLD+DELTA, captions=count,
                 chapters=chapters, edit=STARTS, voice_pad=list(LEAD), voice=sha(speech/"voice.json"),
                 audio=sha(out/"normalized.wav"), srt=sha(out/(NAME+".srt")))
    (out/"mix.json").write_text(json.dumps(entry, indent=2)+"\n", encoding="utf8", newline="\n")
    print("Mixed", count, "English cues in", (OLD+DELTA)/FPS, "seconds")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("previous", "voice", "output"):
        parser.add_argument(field, type=Path)
    args = parser.parse_args()
    assemble(args.previous, args.voice, args.output)
