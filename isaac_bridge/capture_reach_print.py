"""Reshoot the PT1 corridor and receiving lenses with the label atlas resident.

Use the same motion, complete lens plans and path-tracing settings as the
first pass. Keep the original images for the paired print-detail check.
"""
import argparse
from pathlib import Path
import shutil
import sys
import traceback

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE))

from isaac_bridge.capture_reach_delivery import render, resolve, save, sha
from isaac_bridge.delivery_cameras import plans

STREAMING = "/rtx-transient/resourcemanager/enableTextureStreaming"
KEYS = ("corridor", "arrive", "lineup", "reverse", "receive")
PROBES = (1532, 1540, 1636, 1708, 1721, 1798, 1904, 2067)


def finish(args, track, selected, before, after):
    if before is not False or after is not False:
        raise RuntimeError("The render did not retain the requested texture setting")
    manifest = sha(args.out/"manifest.json")
    if sha(args.original/"manifest.json") != manifest:
        raise ValueError("The two sessions must have the same scene, source, device and poses")
    inherited = []
    if not args.probe:
        for plan in plans(track, "film", "film_"):
            key = plan["id"]
            if plan in selected:
                continue
            if key.removeprefix("film_") in KEYS:
                raise ValueError("A replacement camera does not cover the entire original shot")
            inherited.append(key)
            shutil.copytree(args.original/key, args.out/key)
        for group in ("trial_", "hero2_"):
            for folder in sorted(args.original.glob(group+"*")):
                if folder.is_dir():
                    shutil.copytree(folder, args.out/folder.name)
    save(args.out/"print-source.json", {
        "schema": "loadwise-pt1-label/1", "capture": sha(Path(__file__)), "manifest": manifest,
        "plan": sha(args.plan), "setting": STREAMING, "before": before, "after": after,
        "reshoot": [row["id"] for row in selected], "inherited": inherited,
        "probe": args.probe, "frames": sum(len(p["shots"]) for p in selected)
    })


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    for arg in ("bundle", "take", "journey", "original", "out"):
        cli.add_argument(arg, type=lambda s: Path(s).resolve())
    cli.add_argument("--probe", action="store_true", help="Check eight exposures in a separate directory")
    args = cli.parse_args()
    args.hold = False
    data = resolve(args.bundle, args.take, args.journey)
    track = data[1]
    selection = plans(track, "film", "film_", KEYS, PROBES if args.probe else ())
    args.out.mkdir()
    args.plan = args.out/"plan.json"
    save(args.plan, selection)
    from isaacsim import SimulationApp
    app = SimulationApp(dict(headless=True, width=640, height=360, anti_aliasing=0, disable_viewport_updates=True,
                              multi_gpu=False, renderer="RealTimePathTracing", fast_shutdown=False,
                              extra_args=["--"+STREAMING+"=false"]))
    try:
        import carb
        settings = carb.settings.get_settings()
        # Transient setting, this process only. Set it before creation of the USD stage.
        settings.set_bool(STREAMING, False)
        before = settings.get(STREAMING)
        print("PRINT streaming at open", before, flush=True)
        render(args, app, data)
        finish(args, track, selection, before, settings.get(STREAMING))
        print("PRINT complete", flush=True)
    except BaseException:
        traceback.print_exc()
        raise
    finally:
        app.close()


if __name__ == "__main__":
    main()
