"""Rebuild or verify the small browser bundle for the paired factory cameras."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
SOURCES = tuple("operator_ui/static/paired_" + part + ".js" for part in ("scene", "materials", "tracking"))
OUTPUT = "operator_ui/static/paired-optics.min.js"
PUBLIC = "submission/paired-optics.min.js"
RECEIPT = ROOT / "operator_ui/static/paired-optics-build.json"
DRIVE_SOURCES = ("operator_ui/static/fleet_corner_motion.js", "operator_ui/static/fleet_bay_light.js")
DRIVE_OUTPUT = "operator_ui/static/forklift-drive.min.js"
DRIVE_PUBLIC = "submission/forklift-drive.min.js"
DRIVE_RECEIPT = ROOT / "operator_ui/static/forklift-drive-build.json"
ENV_PUBLIC = "submission/factory-environment.min.js"
ENV_SOURCES = tuple("operator_ui/static/" + file for file in (
    "fleet_factory_architecture.js", "fleet_floor_atlas.js", "fleet_environment.js"))
SITE = "sim/factory_square.json"
BUNDLES = {
    "stop-entry": (("operator_ui/static/fleet_stop_entry.js",),
                   "operator_ui/static/stop-entry.min.js", "submission/stop-entry.js",
                   ROOT / "operator_ui/static/stop-entry-build.json", "loadwise-stop-entry/1"),
    "stop-study": (tuple("operator_ui/static/fleet_stop_" + name + ".js" for name in ("model", "scene", "ui")),
                   "operator_ui/static/compare-stops.min.js", "submission/compare-stops.js",
                   ROOT / "operator_ui/static/compare-stops-build.json", "loadwise-stop-study/1"),
    "stop-style": (("operator_ui/static/fleet_stop_ui.css",),
                   "operator_ui/static/compare-stops.min.css", "submission/compare-stops.css",
                   ROOT / "operator_ui/static/compare-stops-style-build.json", "loadwise-stop-style/1"),
    "aisle-plan": (("operator_ui/static/aisles/plan.js",),
                   "operator_ui/static/aisles/plan.min.js", "inline:aisle-planner",
                   ROOT / "operator_ui/static/aisles/plan-build.json", "loadwise-aisle-plan/1"),
    "aisle-desk": (tuple("operator_ui/static/aisles/" + name + ".js" for name in
                         ("map", "desk", "review", "print")),
                   "operator_ui/static/aisles/desk.min.js", "inline:aisle-planner",
                   ROOT / "operator_ui/static/aisles/desk-build.json", "loadwise-aisle-desk/1"),
    "reach-lens": (tuple("operator_ui/static/rack_carrier_" + name + ".js"
                         for name in ("balance", "recording", "bench", "lens")),
                   "operator_ui/static/reach-lens.min.js", "inline:relay-balance",
                   ROOT / "operator_ui/static/reach-lens-build.json", "loadwise-reach-lens-build/1"),
    "factory-equipment": (("operator_ui/static/fleet_factory_finish.js",),
                          "operator_ui/static/factory-equipment.min.js", "submission/factory-equipment.js",
                          ROOT / "operator_ui/static/factory-equipment-build.json", "loadwise-factory-equipment/1"),
    "pickup-scene": (tuple("operator_ui/static/pickup_" + name + ".js" for name in
                          ("studio", "truck", "warehouse", "motion")),
                     "operator_ui/static/pickup-scene.min.js", "submission/pickup-scene.js",
                     ROOT / "operator_ui/static/pickup-scene-build.json", "loadwise-pickup-scene/1"),
    "workspace": (tuple("operator_ui/static/fleet_" + name + ".js" for name in
                        ("camera_locator", "compact_pins", "shift_tour", "pickup_proof", "proof_dialog")),
                  "operator_ui/static/fleet-workspace.min.js", "submission/fleet-workspace.js",
                  ROOT / "operator_ui/static/fleet-workspace-build.json", "loadwise-fleet-workspace/1"),
    "workspace-style": (("operator_ui/static/fleet_shift_tour.css", "operator_ui/static/fleet_pickup_proof.css"),
                        "operator_ui/static/fleet-workspace.min.css", "submission/fleet-tour.css",
                        ROOT / "operator_ui/static/fleet-workspace-style-build.json", "loadwise-fleet-workspace-style/1"),
    "shift-board": (("operator_ui/static/fleet_shift_board.js", "operator_ui/static/fleet_service_banks.js",
                     "operator_ui/static/fleet_yard_edge.js", SITE),
                    "operator_ui/static/shift-board.min.js", "submission/shift-board.js",
                    ROOT / "operator_ui/static/shift-board-build.json", "loadwise-shift-board/1"),
    "board-style": (("operator_ui/static/fleet_shift_board.css",),
                    "operator_ui/static/shift-board.min.css", "submission/shift-board.css",
                    ROOT / "operator_ui/static/shift-board-style-build.json", "loadwise-shift-board-style/1"),
    "fleet-launcher": (("operator_ui/static/fleet_dispatch_launcher.js",),
                       "operator_ui/static/fleet-launcher.min.js", "submission/fleet-dispatch-hooks.json",
                       ROOT / "operator_ui/static/fleet-launcher-build.json", "loadwise-fleet-launcher/1"),
    "shift-results": (("operator_ui/static/fleet_shift_results.js",),
                      "operator_ui/static/fleet-results.min.js", "submission/fleet-results.js",
                      ROOT / "operator_ui/static/fleet-results-build.json", "loadwise-fleet-results/1"),
    "shift-style": (("operator_ui/static/fleet_shift_results.css",),
                    "operator_ui/static/fleet-results.min.css", "submission/fleet-results.css",
                    ROOT / "operator_ui/static/fleet-results-style-build.json", "loadwise-fleet-results-style/1"),
    "fleet-dispatch": (tuple("operator_ui/static/fleet_dispatch_" + part + ".js"
                            for part in ("language", "api", "paths", "batch", "composer")),
                      "operator_ui/static/fleet-dispatch.min.js", "submission/fleet-dispatch.js",
                      ROOT / "operator_ui/static/fleet-dispatch-build.json", "loadwise-fleet-dispatch/1"),
    "dispatch-style": (("operator_ui/static/fleet_dispatch_composer.css",),
                       "operator_ui/static/fleet-dispatch.min.css", "submission/fleet-dispatch.css",
                       ROOT / "operator_ui/static/fleet-dispatch-style-build.json", "loadwise-fleet-dispatch-style/1"),
    "header-ident": (("operator_ui/static/fleet_header_ident.js",),
                     "operator_ui/static/fleet-header-ident.min.js", "inline:forklift-drive-edition",
                     ROOT / "operator_ui/static/fleet-header-ident-build.json", "loadwise-header-ident/1"),
    "operator-style": (("operator_ui/static/fleet_operator_finish.css",),
                       "operator_ui/static/fleet-operator.min.css", "submission/fleet-operator.css",
                       ROOT / "operator_ui/static/fleet-operator-style-build.json", "loadwise-operator-style/1"),
    "map-style": (tuple("operator_ui/static/" + name for name in
                       ("packing_floor_pin.css", "packing_floor_camera.css", "fleet_touch_camera.css")),
                  "operator_ui/static/packing-floor.min.css", "submission/packing-floor.css",
                  ROOT / "operator_ui/static/packing-floor-style-build.json", "loadwise-map-style/1"),
    "operator-brake": (("operator_ui/static/fleet_operator_stop.js",),
                       "operator_ui/static/operator-brake.min.js", "inline:forklift-drive-edition",
                       ROOT / "operator_ui/static/operator-brake-build.json", "loadwise-operator-brake-build/1"),
    # Insert these functions in the signed drive edition at their existing camera closures.
    "relay-desk": (("operator_ui/static/rack_carrier_desk.js",),
                   "operator_ui/static/relay-desk.min.js", "inline:factory-relay",
                   ROOT / "operator_ui/static/relay-desk-build.json", "loadwise-relay-desk-build/1"),
    "relay-finish": (("operator_ui/static/rack_carrier_finish.js",),
                     "operator_ui/static/relay-finish.min.js", "inline:relay-rollers",
                     ROOT / "operator_ui/static/relay-finish-build.json", "loadwise-relay-finish-build/1"),
    "opening-plan": (("operator_ui/static/fleet_opening_plan.js",),
                     "operator_ui/static/fleet-opening-plan.min.js", "inline:open-fleet",
                     ROOT / "operator_ui/static/fleet-opening-plan-build.json", "loadwise-opening-plan-build/1"),
    "shortcut-style": (("operator_ui/static/fleet_map_shortcuts.css",),
                       "operator_ui/static/fleet-map-shortcuts.min.css", "inline:forklift-drive-edition",
                       ROOT / "operator_ui/static/fleet-map-shortcuts-build.json", "loadwise-map-shortcuts-build/1"),
    "fleet-lenses": (("operator_ui/static/fleet_focus_lens.js", "operator_ui/static/fleet_tracking_switch.js",
                     "operator_ui/static/fleet_dispatch_finish.js"),
                    "operator_ui/static/fleet-lenses.min.js", "inline:forklift-drive-edition",
                    ROOT / "operator_ui/static/fleet-lenses-build.json", "loadwise-fleet-lenses-build/1"),
    "map-cameras": (tuple("operator_ui/static/" + source for source in
                          ("packing_floor_pin.js", "packing_floor_camera.js", "fleet_touch_camera.js",
                           "fleet_camera_tiles.js", "fleet_map_motion.js")),
                    "operator_ui/static/map-cameras.min.js", "submission/packing-floor.js",
                    ROOT / "operator_ui/static/map-cameras-build.json", "loadwise-map-cameras-build/1"),
    "paired": (SOURCES, OUTPUT, PUBLIC, RECEIPT, "loadwise-paired-optics-build/1"),
    "drive": (DRIVE_SOURCES, DRIVE_OUTPUT, DRIVE_PUBLIC, DRIVE_RECEIPT, "loadwise-forklift-drive-build/1"),
    "dock-surfaces": (("operator_ui/static/fleet_dock_surfaces.js",),
                      "operator_ui/static/fleet-dock-surfaces.min.js", "submission/fleet-dock-surfaces.js",
                      ROOT / "operator_ui/static/fleet-dock-surfaces-build.json", "loadwise-dock-surfaces-build/1"),
    "environment": (ENV_SOURCES + (SITE,), "operator_ui/static/factory-environment.min.js", ENV_PUBLIC,
                    ROOT / "operator_ui/static/factory-environment-build.json", "loadwise-factory-environment-build/1"),
}
VERSION = "0.25.12"
FLAGS = ["--minify", "--target=es2020", "--charset=utf8", "--legal-comments=none"]


def digest(data):
    return hashlib.sha256(data).hexdigest()


def sources(bundle):
    names = BUNDLES[bundle][0]
    return {name: (ROOT / name).read_text(encoding="utf-8").encode() for name in names}


def registration(raw, inputs, bundle):
    _, output, public, _, schema = BUNDLES[bundle]
    return dict(schema=schema,
                compiler="esbuild " + VERSION, flags=compiler_flags(bundle),
                sources={name: digest(source) for name, source in inputs.items()},
                output=dict(path=output, public_path=public,
                            bytes=len(raw), sha256=digest(raw)))


def compiler_flags(bundle):
    if bundle == "aisle-desk":
        # The test harness also executes the preceding route functions in isolation.
        return [*FLAGS, "--format=iife"]
    if bundle in ("operator-style", "stop-style", "dispatch-style", "shortcut-style"):
        # Keep the shared map selectors nested for the modern browser desk.
        return [*FLAGS, "--loader=css", "--supported:nesting=true"]
    return [*FLAGS, "--loader=css"] if BUNDLES[bundle][1].endswith(".css") else FLAGS


def checked_bundle(drive=False, *, bundle="paired"):
    if drive:
        bundle = "drive"
    _, output, _, receipt, _ = BUNDLES[bundle]
    raw = (ROOT / output).read_bytes()
    if json.loads(receipt.read_text(encoding="utf-8")) != registration(raw, sources(bundle), bundle):
        option = " --" + bundle if bundle != "paired" else ""
        raise ValueError(f"Camera or driving sources changed. Rebuild using python -m operator_ui.paired_optics_build{option} --build PATH_TO_ESBUILD")
    return raw


def build(executable, bundle):
    command = str(executable.resolve())
    version = subprocess.check_output([command, "--version"], text=True).strip()
    if version != VERSION:
        raise ValueError(f"Expected esbuild {VERSION}, found {version}")
    inputs = sources(bundle)
    script = b"\n".join(value for name, value in inputs.items() if name != SITE)
    # The verified driving page already contains the same survey. Keep its
    # hash in the build receipt, without embedding another copy in the JS.
    raw = subprocess.run([command, *compiler_flags(bundle)], check=True, input=script, stdout=subprocess.PIPE).stdout
    _, output, _, receipt, _ = BUNDLES[bundle]
    (ROOT / output).write_bytes(raw)
    receipt.write_bytes((json.dumps(registration(raw, inputs, bundle), indent=2) + "\n").encode())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--factory-equipment", dest="bundle", action="store_const", const="factory-equipment")
    for name in ("stop-entry", "stop-study", "stop-style", "aisle-plan", "aisle-desk", "header-ident", "map-style", "operator-style", "fleet-dispatch", "dock-surfaces", "reach-lens",
                 "workspace", "workspace-style", "pickup-scene", "shift-board", "board-style",
                   "fleet-launcher", "opening-plan", "shortcut-style", "dispatch-style", "shift-results", "shift-style"):
        group.add_argument("--" + name, dest="bundle", action="store_const", const=name)
    group.add_argument("--operator-brake", dest="bundle", action="store_const", const="operator-brake")
    group.add_argument("--drive", dest="bundle", action="store_const", const="drive")
    group.add_argument("--environment", dest="bundle", action="store_const", const="environment")
    group.add_argument("--map-cameras", dest="bundle", action="store_const", const="map-cameras")
    group.add_argument("--relay-desk", dest="bundle", action="store_const", const="relay-desk")
    group.add_argument("--relay-finish", dest="bundle", action="store_const", const="relay-finish")
    group.add_argument("--fleet-lenses", dest="bundle", action="store_const", const="fleet-lenses")
    parser.set_defaults(bundle="paired")
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--build", type=Path, metavar="ESBUILD")
    action.add_argument("--check", action="store_true")
    options = parser.parse_args()
    if options.build:
        build(options.build, options.bundle)
    print(f"PASS {len(checked_bundle(bundle=options.bundle)):,} registered bundle bytes")
