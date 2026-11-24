"""Capture and edit a four-wheel film exclusively from time-sampled, verified trial poses."""
import argparse
import hashlib
import json
import subprocess
import sys
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from isaac_bridge.render_replay import finish_surfaces, freeze, sha

FPS = 25
SIZE = (1920, 1080)
STAGES = {"adaptive": "dock", "nominal": "roll"}
# All times below are integral centiseconds in Gazebo's simulation clock.
# Every moving frame is an exact recorded 20 ms pose. Holds repeat one source frame.
CUTS = (
    ("departure", "Follow", ("adaptive",), tuple(range(0, 208, 4)), "1x"),
    ("matched-turn", "Turn", ("adaptive", "nominal"), tuple(range(164, 266, 2)), "0.5x"),
    ("matched-hold", "Turn", ("adaptive", "nominal"), (264,) * 28, "hold"),
    ("rollover", "Inspection", ("nominal",), tuple(range(180, 266, 2)), "0.5x"),
    ("rolled", "Inspection", ("nominal",), (264,) * 9, "hold"),
    ("resume", "Follow", ("adaptive",), tuple(range(268, 492, 4)), "1x"),
    ("dock", "Stop", ("adaptive",), tuple(range(492, 660, 4)), "1x"),
    ("docked", "Stop", ("adaptive",), (656,) * 18, "hold"),
)


def frame_name(policy, camera, cs):
    return f"{policy}-{camera}-{cs:03}.jpg"


def shot_list():
    wanted = defaultdict(set)
    for _, camera, policies, times, _ in CUTS:
        for policy in policies:
            wanted[policy, camera].update(times)
    return wanted


def text_hash(path):
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def capture(args):
    from isaacsim import SimulationApp
    app = SimulationApp({"headless": True, "width": SIZE[0], "height": SIZE[1],
                         "renderer": "RayTracedLighting", "multi_gpu": False})
    try:
        import carb
        import numpy as np
        import omni.replicator.core as rep
        import omni.timeline
        import omni.usd
        from PIL import Image
        from pxr import Usd, UsdGeom

        args.work.mkdir(parents=True, exist_ok=True)
        if any(args.work.iterdir()):
            raise ValueError("Use an empty capture directory")
        context = omni.usd.get_context()
        rep.orchestrator.set_capture_on_play(False)
        settings = carb.settings.get_settings()
        settings.set("/rtx/post/tonemap/op", 4)
        settings.set("/rtx/post/tonemap/filmIso", 200.)
        settings.set("/rtx/post/tonemap/whitepoint", 6500.)
        settings.set("/rtx/post/motionblur/enabled", False)
        captured = {}
        records = {}
        wanted = shot_list()
        for policy, key in STAGES.items():
            path = args.stages / f"{key}-film.usdc"
            receipt = json.loads((args.receipts / f"{key}.json").read_bytes())
            if (receipt["stage_sha256"] != sha(path) or receipt["mode"] != "RECORDED REPLAY"
                    or receipt["link_count"] != 9 or receipt["policy"] != policy):
                raise ValueError(f"Wrong source stage for {policy}")
            source = Usd.Stage.Open(str(path.resolve()))
            if not context.open_stage(str(path.resolve())):
                raise RuntimeError(f"Failed to open {path}")
            for _ in range(8):
                app.update()
            stage = context.get_stage()
            stage.SetEditTarget(stage.GetSessionLayer())
            if stage.GetPrimAtPath("/World").GetAttribute("loadwise:runId").Get() != receipt["run_id"]:
                raise ValueError("Stage/run identity mismatch")
            finish_surfaces(stage)
            if args.look == "finished":
                from isaac_bridge.finish import apply_finish
                apply_finish(stage)
            timeline = omni.timeline.get_timeline_interface()
            timeline.pause()
            timeline.commit()
            records[policy] = receipt
            for (which, camera), times in wanted.items():
                if which != policy:
                    continue
                camera_path = "/World/Cameras/" + camera
                lens = UsdGeom.Camera(stage.GetPrimAtPath(camera_path))
                # Compose both independent trajectories using the identical fixed Turn sensor window.
                if camera in ("Turn", "Inspection"):
                    width, offset_x, offset_y = {"Turn": (43., 4., 0.), "Inspection": (48., 2., -2.)}[camera]
                    lens.CreateHorizontalApertureAttr(width)
                    lens.CreateVerticalApertureAttr(width * 9 / 16)
                    lens.CreateHorizontalApertureOffsetAttr(offset_x)
                    lens.CreateVerticalApertureOffsetAttr(offset_y)
                product = rep.create.render_product(camera_path, SIZE)
                color = rep.AnnotatorRegistry.get_annotator("rgb")
                color.attach([product])
                try:
                    freeze(source, stage, camera_path, min(times) / 100)
                    for _ in range(80):
                        app.update()
                    for _ in range(3):
                        rep.orchestrator.step(rt_subframes=2, delta_time=0., wait_for_render=True)
                    for cs in sorted(times):
                        code, matrix = freeze(source, stage, camera_path, cs / 100)
                        app.update()
                        rep.orchestrator.step(rt_subframes=2, delta_time=0., wait_for_render=True)
                        rgb = np.asarray(color.get_data())[:, :, :3]
                        if rgb.shape != (1080, 1920, 3) or timeline.is_playing():
                            raise RuntimeError("Capture timeline or dimensions differ")
                        mean = float(rgb.mean())
                        if not 10 < mean < 225 or int(rgb.max()) - int(rgb.min()) < 50:
                            raise ValueError(f"Empty or overexposed frame at {cs}")
                        name = frame_name(policy, camera, cs)
                        Image.fromarray(rgb).save(args.work / name, quality=94, subsampling=0)
                        captured[name] = dict(timecode=code, camera_world_matrix=matrix,
                                              jpeg_sha256=sha(args.work / name))
                    print(f"Captured {which} / {camera}: {len(times)} source frames", flush=True)
                finally:
                    color.detach([product])
                    product.destroy()
            if sha(path) != receipt["stage_sha256"]:
                raise ValueError(f"Rendering altered stage {path}")
        for cs in wanted["adaptive", "Turn"]:
            pair = [captured[frame_name(policy, "Turn", cs)] for policy in STAGES]
            if pair[0]["camera_world_matrix"] != pair[1]["camera_world_matrix"]:
                raise ValueError("Comparison cameras differ")
        finish = ROOT / "isaac_bridge/finish.py"
        report = dict(mode="RECORDED REPLAY", source_physics="Gazebo Sim 8 DART", physics_steps=0, look=args.look,
                      source=records, frames=captured, resolution=SIZE, fps=FPS,
                      finish_sha256_lf=text_hash(finish) if args.look == "finished" else None,
                      still_renderer_sha256_lf=text_hash(ROOT / "isaac_bridge/render_replay.py"),
                      motion_renderer_sha256_lf=text_hash(Path(__file__)))
        (args.work / "renders.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")
    finally:
        app.close()


@lru_cache(maxsize=24)
def font(size, bold=False):
    from PIL import ImageFont
    for filename in (("segoeuib.ttf", "DejaVuSans-Bold.ttf") if bold else ("segoeui.ttf", "DejaVuSans.ttf")):
        try:
            return ImageFont.truetype(filename, size)
        except OSError:
            continue
    raise RuntimeError("Install Segoe UI or DejaVu Sans for English film captions")


def command_strip(draw, x, y, witness, policy):
    color = "#f4b75c" if policy == "nominal" else "#9bd6c4"
    draw.text((x, y), policy.capitalize(), font=font(26, True), fill=color)
    if witness["authority"] == "QNX":
        command = f"QNX command #{witness['sequence']}    {witness['approved_speed_mps']:.2f} m/s"
    else:
        command = f"Host fallback    {witness['approved_speed_mps']:.2f} m/s"
    draw.text((x, y + 39), command, font=font(31, True), fill="white")
    draw.text((x, y + 85), f"{witness['reason']}   /   {witness['run_id']}", font=font(23), fill="#bfd0cf")


def assemble(args):
    from PIL import Image, ImageDraw
    from isaac_bridge.command_witness import for_frame

    record = json.loads((args.work / "renders.json").read_bytes())
    args.out.mkdir(parents=True, exist_ok=True)
    if any(args.out.iterdir()):
        raise ValueError("Use an empty film destination")
    if not args.ffmpeg:
        raise ValueError("Supply --ffmpeg with the project environment's encoder")
    for filename, entry in record["frames"].items():
        if sha(args.work / filename) != entry["jpeg_sha256"]:
            raise ValueError(f"Raw render changed: {filename}")

    @lru_cache(maxsize=8)
    def source_frame(name):
        with Image.open(args.work / name) as opened:
            return opened.convert("RGB")

    movie = args.out / "QNX-Turn.mp4"
    encoder = subprocess.Popen([str(args.ffmpeg), "-hide_banner", "-loglevel", "error", "-f", "rawvideo",
                                "-pix_fmt", "rgb24", "-video_size", "1920x1080", "-framerate", str(FPS),
                                "-i", "pipe:0", "-an", "-c:v", "libx264", "-preset", "medium", "-crf",
                                "19", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(movie)],
                               stdin=subprocess.PIPE)
    films = []
    with encoder, encoder.stdin:
        for cut, camera, policies, times, playback in CUTS:
            for cs in times:
                matched = len(policies) == 2
                witnesses = {policy: for_frame(policy, cs / 100) for policy in policies}
                files = {p: frame_name(p, camera, cs) for p in policies}
                for policy, decision in witnesses.items():
                    if decision["run_id"] != record["source"][policy]["run_id"]:
                        raise ValueError("Decision and recorded stage have different identities")
                if matched:
                    frame = Image.new("RGB", SIZE, "#122226")
                    draw = ImageDraw.Draw(frame)
                    draw.text((56, 130), "Same load. Same turn.", font=font(68, True), fill="#f5f2e8")
                    draw.text((58, 230), "30 kg raised-offset cargo   /   Fixed camera", font=font(29), fill="#c6d5d1")
                    for x, policy in ((0, "adaptive"), (962, "nominal")):
                        shot = source_frame(files[policy]).resize((958, 539), Image.Resampling.LANCZOS)
                        frame.paste(shot, (x, 303))
                        command_strip(draw, x + 45, 877, witnesses[policy], policy)
                else:
                    policy = policies[0]
                    frame = source_frame(files[policy]).copy()
                    draw = ImageDraw.Draw(frame, "RGBA")
                    draw.rectangle((0, 925, 1920, 1080), fill=(11, 27, 30, 237))
                    command_strip(draw, 45, 937, witnesses[policy], policy)
                    scene = {"departure": "Departure", "rollover": "Turn inspection", "rolled": "Rollover",
                             "resume": "Dock approach", "dock": "Final stop", "docked": "Docked"}[cut]
                    draw.text((1870, 972), scene, font=font(44, True), fill="white", anchor="ra")
                draw = ImageDraw.Draw(frame, "RGBA")
                draw.rectangle((0, 0, 1920, 72), fill=(13, 28, 31, 230))
                draw.text((44, 17), "LOADWISE   /   RECORDED REPLAY", font=font(27, True), fill="#d3ece4")
                clock = {"0.5x": "Half speed", "1x": "Real speed", "hold": "Frame held"}[playback]
                draw.text((1874, 17), f"{cs/100:.2f} s Gazebo   /   {clock}", font=font(27), fill="white", anchor="ra")
                index = len(films)
                if (cut, cs) in (("departure", 124), ("matched-turn", 264), ("docked", 656)):
                    poster = args.out / f"{cut}.jpg"
                    if not poster.exists():
                        frame.save(poster, quality=94, subsampling=0)
                films.append(dict(index=index, segment=cut, time_sim_s=cs/100, playback=playback,
                                  camera=camera, inputs=files, commands=witnesses))
                encoder.stdin.write(frame.tobytes())
    if encoder.returncode:
        raise RuntimeError(f"FFmpeg exited {encoder.returncode}")
    probe = args.ffmpeg.with_name("ffprobe" + args.ffmpeg.suffix)
    media = json.loads(subprocess.check_output([str(probe), "-v", "error", "-show_entries",
                       "stream=codec_name,width,height,r_frame_rate,nb_frames:format=duration,size",
                       "-of", "json", str(movie)]))
    video = media["streams"][0]
    if (video["codec_name"] != "h264" or (video["width"], video["height"]) != SIZE
            or video["r_frame_rate"] != f"{FPS}/1" or int(video["nb_frames"]) != len(films)
            or abs(float(media["format"]["duration"]) - len(films)/FPS) > .0001):
        raise ValueError("Encoded output differs from the edit")
    subprocess.run([str(args.ffmpeg), "-hide_banner", "-loglevel", "error", "-i", str(movie),
                    "-f", "null", "-"], check=True)
    record["command_witness_sha256_lf"] = text_hash(ROOT / "isaac_bridge/command_witness.py")
    record["edit"] = films
    record["ffprobe"] = media
    record["movie_sha256"] = sha(movie)
    record["poster_sha256"] = {p.name: sha(p) for p in sorted(args.out.glob("*.jpg"))}
    (args.out / "receipt.json").write_text(json.dumps(record, separators=(",", ":"), allow_nan=False) + "\n", encoding="utf8")
    print(f"{len(films)} frames; {len(films)/FPS:.2f} seconds; {movie.stat().st_size} bytes")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("step", choices=("capture", "edit"))
    parser.add_argument("--stages", type=Path, default=ROOT / "build/isaac-scenes")
    parser.add_argument("--receipts", type=Path, default=ROOT / "results/replay-cameras")
    parser.add_argument("--work", required=True, type=Path, help="New raw-frame cache for capture; existing for edit")
    parser.add_argument("--look", choices=("baseline", "finished"), default="finished")
    parser.add_argument("--out", type=Path, help="New movie destination for edit")
    parser.add_argument("--ffmpeg", type=Path)
    options = parser.parse_args()
    if options.step == "edit" and (options.out is None or options.ffmpeg is None):
        parser.error("edit requires --out and --ffmpeg")
    (capture if options.step == "capture" else assemble)(options)
