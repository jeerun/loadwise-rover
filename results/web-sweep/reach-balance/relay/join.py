"""Cut one chapter into the earlier One Map master. Copy all other H.264 samples."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess

from sound import FIRST, UNTIL, OLD, FPS, INSERT, NAME, DELTA, HERE, PREVIOUS, STARTS, read, sha, run

FF = os.environ.get("LW_FF", "ffmpeg")
PROBE = Path(FF).with_name("ffprobe.exe" if os.name == "nt" else "ffprobe")
SPANS = read(HERE/"spans.json")
BASE = HERE.parent


def check(ok, why):
    if not ok:
        raise ValueError(why)


def stream(file):
    raw = subprocess.check_output([PROBE, "-v", "error", "-select_streams", "v:0", "-show_data_hash", "sha256",
                                   "-show_entries", "stream=width,height,start_time,duration,nb_frames,avg_frame_rate,"
                                   "color_primaries,extradata_hash,codec_name,pix_fmt", "-of", "json", file])
    return json.loads(raw)["streams"][0]


def confirm(part, size, extra):
    s = stream(part)
    check(int(s["nb_frames"]) == size and abs(float(s["duration"])-size/FPS) < .0001 and
          s["avg_frame_rate"] == "25/1" and float(s["start_time"]) == 0 and s["color_primaries"] == "bt709"
          and (s["width"], s["height"], s["pix_fmt"], s["codec_name"]) == (1920, 1080, "yuv420p", "h264"),
          f"Bad trim {part.name}")
    check(s["extradata_hash"] == extra, f"H.264 parameter sets differ in {part.name}")


def span(a, out, name, index, size, extra):
    # The three source files are 30 fps CFR. Decode through the cut from a
    # whole second to avoid ambiguity when a source timestamp repeats in binary.
    media = read(BASE/"delivery/4k.json" if name == "delivery" else BASE/f"film/{name}.json")
    source = a.media/media["file"]
    check(sha(source) == media["sha256"], "Unregistered media "+source.name)
    sec, phase = divmod(index, 30)
    end = phase + size
    select = ""
    if name == "short":
        # Keep closest registered sample to frame i * 30/25, including both holds.
        end = phase + round((size-1)*6/5)+1
        select = r"select=not(eq(mod(n\,6)\,3)),"
    check(index + end-phase <= media["frames"], "Span exceeds source")
    cmd = [FF, "-nostdin", "-n", "-hide_banner", "-loglevel", "error", "-xerror",
           "-threads", "6", "-ss", str(sec), "-i", source, "-framerate", "25", "-i", a.labels/(out.stem+".png")]
    # Compose title colours in RGB, then quantize and mark Rec.709 on output.
    graph = (f"[0:v]trim=start_frame={phase}:end_frame={end},{select}settb=1/25,setpts=N,"
             "scale=1920:1080:flags=lanczos+accurate_rnd:in_color_matrix=bt709,format=rgb24,setsar=1[bg];"
             "[bg][1:v]overlay=format=rgb:eof_action=repeat,"
             "scale=in_range=full:out_range=tv:out_color_matrix=bt709:out_chroma_loc=center:flags=lanczos+accurate_rnd,"
             "format=yuv420p,setsar=1,settb=1/25,setpts=N[p]")
    cmd += ["-filter_complex_threads", "5", "-filter_complex", graph, "-map", "[p]", "-an", "-sn",
            "-map_chapters", "-1", "-map_metadata", "-1", "-r", "25", "-fps_mode", "cfr",
            "-c:v", "libx264", "-profile:v", "high", "-level:v", "4.1", "-crf", "14",
            "-preset", "slow", "-threads", "12", "-pix_fmt", "yuv420p", "-g", "50",
            "-chroma_sample_location", "center", "-x264-params", "colorprim=bt709:transfer=bt709:colormatrix=bt709:chromaloc=1",
            "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv", out]
    subprocess.run(cmd, check=True)
    confirm(out, size, extra)


def main(a):
    check(sha(a.previous) == read(PREVIOUS/"master.json")["sha256"], "Incorrect first cut")
    mix = read(a.mix/"mix.json")
    check(mix["previous"] == sha(a.previous) and mix["srt"] == sha(a.mix/(NAME+".srt"))
          and mix["audio"] == sha(a.mix/"normalized.wav") and mix["edit"] == STARTS, "Wrong soundtrack")
    extra = None
    check(sum(p["frames"] for p in SPANS) == INSERT, "Wrong edit length")
    a.out.mkdir(exist_ok=a.continue_edit)
    head, tail = (a.out/s for s in ("lead.mp4", "tail.mp4"))
    for part, opt, count in [(head, ["-i", a.previous, "-frames:v", str(FIRST)], FIRST),
                             (tail, ["-ss", str(UNTIL/FPS), "-i", a.previous], OLD-UNTIL)]:
        if not part.exists():
            # The originals use the BT.709 matrix with unspecified primaries and
            # transfer in the VUI. Tag all spans alike without re-encoding the floor.
            run(*opt, "-c:v", "copy", "-bsf:v", "h264_metadata=colour_primaries=1:transfer_characteristics=1:matrix_coefficients=1",
                "-map", "0:v:0", "-an", "-sn", "-map_chapters", "-1", "-map_metadata", "-1", part)
        if extra is None:
            extra = stream(head)["extradata_hash"]
        confirm(part, count, extra)
    parts = [head]
    for p in SPANS:
        key = p["key"]
        if a.first_pass and p["source"] == "delivery":
            print("Checked lead and first four spans. West route pending.")
            return
        shot = a.out/(key+".mp4")
        if not shot.exists():
            span(a, shot, p["source"], p["start"], p["frames"], extra)
        confirm(shot, p["frames"], extra)
        print("PASS", key, p["frames"], flush=True)
        parts.append(shot)
    parts.append(tail)
    clips = a.out/"clips.txt"
    clips.write_text("".join("file "+part.name+"\n" for part in parts), encoding="ascii", newline="\n")
    english = a.out/(NAME+".srt")
    if not english.exists():
        shutil.copyfile(a.mix/english.name, english)
    check(sha(english) == mix["srt"], "Caption mismatch")
    dest = a.out/(NAME+".mp4")
    if not dest.exists():
        run("-f", "concat", "-safe", "1", "-i", clips, "-i", a.mix/"normalized.wav", "-i", english,
            "-f", "ffmetadata", "-i", a.mix/"chapters.txt", "-map", "0:v:0", "-map", "1:a:0", "-map", "2:s:0",
            "-map_metadata", "3", "-map_chapters", "3", "-c:v", "copy", "-ar", "48000", "-c:a", "aac",
            "-b:a", "256k", "-c:s", "mov_text", "-metadata:s:a:0", "language=eng", "-metadata:s:s:0", "language=eng",
            "-disposition:s:0", "0", "-movflags", "+faststart", dest)
    confirm(dest, OLD+DELTA, extra)
    print("CHECK PENDING", dest, sha(dest))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("previous", "media", "mix", "labels", "out"):
        parser.add_argument(key, type=Path)
    parser.add_argument("--first-pass", action="store_true", help="Stop before the first PT1 travel shot")
    parser.add_argument("--continue-edit", action="store_true", help="Reuse checked spans from an earlier pass")
    main(parser.parse_args())
