"""Encode recorded browser frames, English captions and optional Windows narration."""

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import textwrap
import wave


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--ffmpeg", type=Path, required=True)
    parser.add_argument("--font", type=Path, required=True)
    parser.add_argument("--narrate", action="store_true", help="Use installed Windows English speech")
    parser.add_argument("--preview", type=Path, help="Also export a measured motion scene as a compact GIF")
    parser.add_argument("--preview-scene", type=int, default=0, help="Zero-based motion scene to export")
    parser.add_argument("--crf", type=int, default=18, choices=range(52), metavar="0..51",
                        help="H.264 constant rate factor; lower values use more space")
    args = parser.parse_args()
    folder, output = args.capture.resolve(), args.output.resolve()
    if output.exists():
        parser.error("Choose a new MP4 filename.")
    output.parent.mkdir(parents=True, exist_ok=True)
    capture = json.loads((folder / "capture.json").read_text(encoding="utf-8"))
    scenes = capture["scenes"]
    if args.preview and (args.preview.exists() or not 0 <= args.preview_scene < len(capture.get("clip_index", []))
                         or capture["clip_index"][args.preview_scene]["kind"] not in
                         ("recorded-link-poses", "paired-takeover-poses")):
        parser.error("Choose a fresh preview path and a scene that contains recorded motion.")
    # Keep all FFmpeg filter assets relative to its working directory for Windows drive paths.
    shutil.copyfile(args.font, folder / "caption-font.ttf")
    if args.narrate:
        shell = shutil.which("pwsh") or shutil.which("powershell")
        if not shell:
            parser.error("English narration requires PowerShell and Windows speech.")
        subprocess.run([shell, "-NoProfile", "-NonInteractive", "-File",
                        str(Path(__file__).with_name("narrate.ps1")), "-Capture", str(folder)], check=True)
    timeline = ["ffconcat version 1.0"]
    filters = ["fps=24", "pad=1280:820:0:0:color=0x142f32"]
    audio = bytearray()
    elapsed = 0
    for i, scene in enumerate(scenes):
        duration = scene["seconds"]
        wrapped = textwrap.fill(scene["caption"], width=105, break_long_words=False)
        lines = wrapped.splitlines()
        if len(lines) > 2:
            raise ValueError(f"Caption {i} needs three lines. Shorten its copy.")
        # Explicit baselines keep all captions inside the video band on Windows and Linux.
        for line_number, line in enumerate(lines):
            caption_file = f"caption-{i:02d}-{line_number}.txt"
            (folder / caption_file).write_bytes(line.encode("utf-8"))
            y = 739 + 32 * line_number
            filters.append(f"drawtext=fontfile=caption-font.ttf:textfile={caption_file}:fontsize=23:"
                           f"fontcolor=white:x=40:y={y}:enable='gte(t,{elapsed})*lt(t,{elapsed+duration})'")
        for frame in scene["frames"]:
            timeline.extend([f"file '{frame}'", f"duration {duration / len(scene['frames']):.8f}"])
        if args.narrate:
            with wave.open(str(folder / f"speech-{i:02d}.wav"), "rb") as speech:
                rate, channels, size = speech.getframerate(), speech.getnchannels(), speech.getsampwidth()
                segment = speech.readframes(speech.getnframes())
            available = rate * channels * size * duration
            if len(segment) > available:
                raise ValueError(f"Speech {i} exceeds its scene.")
            audio.extend(segment)
            audio.extend(bytes(available-len(segment)))
        elapsed += duration
    timeline.append(f"file '{scenes[-1]['frames'][-1]}'")
    (folder / "timeline.ffconcat").write_text("\n".join(timeline)+"\n", encoding="ascii")
    audio_args = []
    if args.narrate:
        with wave.open(str(folder / "narration.wav"), "wb") as combined:
            combined.setparams((channels,size,rate,0,"NONE","not compressed"))
            combined.writeframes(audio)
        audio_args = ["-i", "narration.wav", "-c:a", "aac", "-b:a", "128k"]
    ffmpeg = args.ffmpeg.resolve()
    version = subprocess.check_output([str(ffmpeg), "-version"], text=True).splitlines()[0]
    subprocess.run([str(ffmpeg), "-hide_banner", "-loglevel", "warning", "-n", "-f", "concat", "-safe", "1",
                    "-i", "timeline.ffconcat", *audio_args, "-vf", ",".join(filters), "-t", str(elapsed),
                    "-c:v", "libx264", "-preset", "fast", "-crf", str(args.crf), "-pix_fmt", "yuv420p",
                    "-movflags", "+faststart", str(output)], cwd=folder, check=True)
    probe = ffmpeg.with_name("ffprobe" + ffmpeg.suffix)
    inspected = json.loads(subprocess.check_output([str(probe), "-v", "error", "-show_entries",
        "format=duration,size:stream=codec_name,codec_type,width,height,channels", "-of", "json", str(output)], text=True))
    if abs(float(inspected["format"]["duration"]) - elapsed) > .1:
        raise ValueError("Final video does not match the captured scene durations.")
    with output.open("rb") as stream:
        checksum = hashlib.file_digest(stream, "sha256").hexdigest()
    receipt = {"filename": output.name, "bytes": output.stat().st_size, "sha256": checksum,"crf":args.crf,
               "ffmpeg": version, "browser": capture["browser"], "probe": inspected,
               "evidence": capture["evidence"], "captions": [s["caption"] for s in scenes]}
    if "clip_index" in capture:
        receipt["scenes"] = [dict(info, seconds=scene["seconds"], screen_samples=len(scene["frames"]))
                              for info,scene in zip(capture["clip_index"], scenes, strict=True)]
    if args.preview:
        preview = args.preview.resolve()
        first = scenes[args.preview_scene]
        sequence = ["ffconcat version 1.0"]
        for frame in first["frames"]:
            sequence.extend([f"file '{frame}'", f"duration {first['seconds'] / len(first['frames']):.8f}"])
        sequence.append(f"file '{first['frames'][-1]}'")
        (folder/"preview.ffconcat").write_text("\n".join(sequence)+"\n",encoding="ascii")
        filters = ("fps=10,scale=620:-1:flags=lanczos,split[a][b];"
                   "[b]palettegen=max_colors=96[p];[a][p]paletteuse=dither=bayer:bayer_scale=3")
        subprocess.run([str(ffmpeg),"-v","error","-n","-f","concat","-safe","1","-i","preview.ffconcat",
                        "-filter_complex",filters,"-loop","0","-t",str(first["seconds"]),str(preview)],
                       cwd=folder,check=True)
        receipt["preview"] = {"filename":preview.name, "scene":args.preview_scene, "sha256":hashlib.sha256(preview.read_bytes()).hexdigest(),
                              "seconds":first["seconds"], "bytes":preview.stat().st_size}
    output.with_suffix(".json").write_text(json.dumps(receipt,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({k: receipt[k] for k in ("filename","bytes","sha256","probe")},indent=2))


if __name__ == "__main__":
    main()
