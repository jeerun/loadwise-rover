"""Export a committed, history-free source candidate and verify its archived run receipts."""
import argparse
import errno
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile


ROOT = Path(__file__).resolve().parents[1]
GPU_AUDITS = ("audit.json", "paced-audit.json", "planner-stop-audit.json")


def stream_sha256(stream):
    digest = hashlib.sha256()
    for block in iter(lambda: stream.read(1024 * 1024), b""):
        digest.update(block)
    return digest.hexdigest()


def publish_verified(candidate: Path, destination: Path) -> None:
    """Publish a checked file without replacing an existing destination."""
    try:
        os.link(candidate, destination)
        return
    except NotImplementedError:
        pass
    except OSError as error:
        unsupported = {errno.EXDEV, errno.EPERM, errno.EACCES, errno.ENOSYS,
                       errno.ENOTSUP, errno.EOPNOTSUPP, errno.EMLINK}
        if error.errno not in unsupported and getattr(error, "winerror", None) not in (1, 50, 1314):
            raise
    # A volume can disallow hard links (e.g. exFAT). Reserve a new output
    # exclusively and remove only that file if its copy or final flush fails.
    with candidate.open("rb") as source:
        target = destination.open("xb")
        identity = os.fstat(target.fileno())
        try:
            with target:
                shutil.copyfileobj(source, target, length=1024 * 1024)
        except BaseException:
            try:
                if os.path.samestat(identity, destination.lstat()):
                    destination.unlink()
            except FileNotFoundError:
                pass
            raise


def verify_recorded_trials(extracted, scratch):
    """Run portable checks against the archive's own code and files."""
    if (extracted / "submission/Mixed-Traffic.html").is_file():
        subprocess.run([sys.executable, "-m", "operator_ui.export_mixed_traffic", "--check"], cwd=extracted, check=True)
        for script, flags in (("check_mixed_traffic_model.mjs", []), ("check_mixed_traffic_browser.mjs", ["--check"])):
            subprocess.run(["node", "operator_ui/" + script, *flags], cwd=extracted, check=True)
    for script in ("scripts/check_demo.py", "results/native-recheck-20261124/verify.py",
                   "results/native-recheck-20261124/timing.py"):
        subprocess.run([sys.executable, "-I", script], cwd=extracted, check=True)
    subprocess.run([sys.executable, "runtime/check_route_observer.py", "results/qnx-route-observer/trials"],
                   cwd=extracted, check=True)
    subprocess.run([sys.executable, "runtime/check_scout_interference.py", "--check"], cwd=extracted, check=True)
    subprocess.run([sys.executable, "-m", "unittest", "operator_ui.test_recorded_encoding"], cwd=extracted, check=True)
    subprocess.run([sys.executable, "operator_ui/export_sim_library.py", "--check"], cwd=extracted, check=True)
    subprocess.run([sys.executable, "operator_ui/export_rover_hub.py", "--check"], cwd=extracted, check=True)
    subprocess.run([sys.executable, "-m", "gazebo_bridge.check_shuttle", "--check"], cwd=extracted, check=True)
    subprocess.run([sys.executable, "-m", "scripts.check_crossing_sources"], cwd=extracted, check=True)
    subprocess.run([sys.executable, "operator_ui/export_shuttle.py", "--check"], cwd=extracted, check=True)
    subprocess.run([sys.executable, "-m", "isaac_bridge.check_atlas", "--negative"], cwd=extracted, check=True)
    subprocess.run([sys.executable, "-m", "isaac_bridge.check_station", "--saved", "results/vehicle-atlas"],
                   cwd=extracted, check=True)
    if (extracted/"results/product-studio").is_dir():
        subprocess.run([sys.executable, "-m", "isaac_bridge.check_product", "--negative"], cwd=extracted, check=True)
    subprocess.run([sys.executable, "-m", "isaac_bridge.check_editorial_camera"], cwd=extracted, check=True)
    subprocess.run([sys.executable, "-m", "isaac_bridge.check_rack_cassette", "--negative"], cwd=extracted, check=True)
    subprocess.run([sys.executable, "-m", "gazebo_bridge.check_lift_cycle", "--negative"], cwd=extracted, check=True)
    subprocess.run([sys.executable, "-m", "gazebo_bridge.check_platform_lift", "--check", "--negative"], cwd=extracted, check=True)
    subprocess.run([sys.executable, "scripts/check_floor_monitor.py"], cwd=extracted, check=True)
    if (extracted / "submission/Packing-Fleet.html").is_file():
        subprocess.run([sys.executable, "-m", "gazebo_bridge.check_packing_passage", "--check", "--negative"],
                       cwd=extracted, check=True)
        subprocess.run([sys.executable, "operator_ui/export_packing_fleet.py", "--check", "--require-media"],
                       cwd=extracted, check=True)
    if (extracted / "submission/Mixed-Floor.html").is_file():
        for module in ("gazebo_bridge.mixed_floor_check", "operator_ui.export_mixed_floor", "operator_ui.export_mixed_orbit"):
            subprocess.run([sys.executable, "-m", module, "--check"], cwd=extracted, check=True)
    if (extracted / "results/endurance-v2/outbound-dispatch/report.json").is_file():
        subprocess.run([sys.executable, "-m", "gazebo_bridge.outbound_dispatch_check", "--check", "--negative"],
                       cwd=extracted, check=True)
    if (extracted / "results/endurance-v2/outbound-service/report.json").is_file():
        subprocess.run([sys.executable, "-m", "gazebo_bridge.outbound_service_check", "--check", "--negative"],
                       cwd=extracted, check=True)
    for directory,module,arguments in (
        ("outbound-arm","gazebo_bridge.outbound_arm_check",["--check","--negative"]),
        ("outbound-arm","runtime.outbound_arm_qnx_check",["--check","--negative"]),
        ("battery-exchange","gazebo_bridge.battery_exchange_check",["--check","--negative"]),
        ("battery-exchange","runtime.check_battery_interlock",["--check","--negative"]),
        ("mobile-battery","gazebo_bridge.check_mobile_battery",["--check","--negative"]),
        ("mobile-battery","runtime.check_mobile_battery_qnx",["--check","--negative"]),
        ("mobile-battery","runtime.mobile_battery_timing",["--check"]),
        ("floor-lift","gazebo_bridge.check_floor_lift",[]),
    ):
        if (extracted / "results/endurance-v2" / directory / "report.json").is_file():
            subprocess.run([sys.executable,"-m",module,*arguments],cwd=extracted,check=True)
    if (extracted / "submission/Mobile-Battery.html").is_file():
        subprocess.run([sys.executable, "-m", "operator_ui.export_mobile_battery", "--check"], cwd=extracted, check=True)
    if (extracted / "submission/Factory-Square.html").is_file():
        for module in ("sim.square_layout", "gazebo_bridge.check_square_dispatch"):
            subprocess.run([sys.executable, "-m", module, "--check", "--negative"], cwd=extracted, check=True)
        for module in ("gazebo_bridge.square_gauge", "operator_ui.export_factory_square", "isaac_bridge.capture_square_factory"):
            subprocess.run([sys.executable, "-m", module, "--check"], cwd=extracted, check=True)
    if (extracted / "submission/Factory-Photographs.html").is_file():
        subprocess.run([sys.executable, "-m", "operator_ui.check_square_live", "--check", "--negative"],
                       cwd=extracted, check=True)
    if (extracted/"submission/Fleet-Dispatch.html").is_file():
        subprocess.run([sys.executable,"-m","operator_ui.export_factory_square","--fleet","--check"],cwd=extracted,check=True)
        for option in ("--check","--check-public"):
            subprocess.run(["node","operator_ui/check_fleet_operations.mjs",option],cwd=extracted,check=True)
    if (extracted/"submission/Shipping-Pick.html").is_file():
        for module in ("gazebo_bridge.check_shipping_pick","isaac_bridge.capture_shipping_pick",
                       "isaac_bridge.check_shipping_pick_film","operator_ui.export_shipping_pick","operator_ui.export_qnx_coverage"):
            subprocess.run([sys.executable,"-m",module,"--check"],cwd=extracted,check=True)
        for checker in ("check_shipping_pick.mjs","check_qnx_coverage.mjs"):
            for option in ("--check","--check-public"):
                subprocess.run(["node","operator_ui/"+checker,option],cwd=extracted,check=True)
    if (extracted/"submission/Shipping-Forklift.html").is_file():
        subprocess.run([sys.executable,"-m","gazebo_bridge.check_shipping_mobile_pick","--check"],cwd=extracted,check=True)
        subprocess.run([sys.executable,"-m","gazebo_bridge.check_shipping_pallet_pick","--check"],cwd=extracted,check=True)
        for directory,case in (("shipping-mobile-pick","native"),("shipping-mobile-pick","native-east"),("shipping-pallet-pick","native")):
            subprocess.run([sys.executable,"-m","isaac_bridge.capture_mobile_shipping","--check",
                            "--trial","results/endurance-v2/"+directory+"/"+case,
                            "--out","results/endurance-review/"+directory+"/"+case],cwd=extracted,check=True)
        subprocess.run([sys.executable,"-m","operator_ui.export_mobile_shipping","--check"],cwd=extracted,check=True)
        for option in ("--check","--check-public"):
            subprocess.run(["node","operator_ui/check_mobile_shipping.mjs",option],cwd=extracted,check=True)
    if (extracted/"submission/Pallet-Rack.html").is_file():
        for module in ("gazebo_bridge.shipping_matrix_mechanics","gazebo_bridge.check_shipping_matrix",
                       "isaac_bridge.capture_pallet_rack", "isaac_bridge.check_pallet_shutters"):
            subprocess.run([sys.executable,"-m",module,"--check"],cwd=extracted,check=True)
        if (extracted/"results/endurance-v2/shipping-pallet-matrix/repetitions/report.json").is_file():
            subprocess.run([sys.executable,"-m","gazebo_bridge.check_shipping_matrix","--repetitions","--check"],
                           cwd=extracted,check=True)
        plan=json.loads((extracted/"results/endurance-v2/shipping-pallet-matrix/plan.json").read_bytes())
        subprocess.run([sys.executable,"-m","isaac_bridge.capture_pallet_rack","--check","--slots",*plan["conditions"]],
                       cwd=extracted,check=True)
        subprocess.run([sys.executable,"-m","operator_ui.export_pallet_rack","--check"],cwd=extracted,check=True)
        for option in ("--check","--check-public"):
            subprocess.run(["node","operator_ui/check_pallet_rack.mjs",option],cwd=extracted,check=True)
    if (extracted/"submission/Pallet-Fleet.html").is_file():
        subprocess.run([sys.executable,"-m","operator_ui.export_pallet_fleet","--check"],cwd=extracted,check=True)
        for option in ("--check","--check-public"):
            subprocess.run(["node","operator_ui/check_pallet_fleet.mjs",option],cwd=extracted,check=True)
    if (extracted/"submission/Fleet-Orders.html").is_file():
        subprocess.run([sys.executable,"-m","operator_ui.export_fleet_orders","--check"],cwd=extracted,check=True)
        if (extracted/"submission/First-Delivery.html").is_file():
            for module in ("operator_ui.check_first_delivery_film", "operator_ui.export_first_delivery"):
                subprocess.run([sys.executable, "-m", module, "--check"], cwd=extracted, check=True)
            subprocess.run(["node", "operator_ui/check_first_delivery_player.mjs", "--check"], cwd=extracted, check=True)
        if (extracted/"submission/Shift-Review.html").is_file():
            subprocess.run([sys.executable, "-m", "operator_ui.export_shift_review", "--check"], cwd=extracted, check=True)
            subprocess.run(["node", "operator_ui/check_shift_review.mjs", "--check"], cwd=extracted, check=True)
        for option in ("--check","--check-public"):
            subprocess.run(["node","operator_ui/check_pallet_quick.mjs",option],cwd=extracted,check=True)
        if (extracted/"operator_ui/check_practice_visibility.mjs").is_file():
            subprocess.run(["node","operator_ui/check_practice_visibility.mjs","--check"],cwd=extracted,check=True)
    if (extracted/"submission/LoadWise-First-Look.mp4").is_file():
        subprocess.run([sys.executable,"-m","scripts.capture_factory_trailer","--check"],cwd=extracted,check=True)
    for edition, name in (("jury", "Rack-Dispatch"), ("tour", "Factory-Tour")):
        if (extracted/f"submission/LoadWise-{name}.mp4").is_file():
            subprocess.run([sys.executable,"-m","scripts.capture_dispatch_edit","--edition",edition,"--check"],
                           cwd=extracted,check=True)
    if (extracted/"submission/Twin-Mobile-Pick.html").is_file():
        for module in ("gazebo_bridge.check_twin_mobile_pick", "isaac_bridge.capture_twin_mobile_pick",
                       "operator_ui.export_twin_mobile_pick"):
            subprocess.run([sys.executable, "-m", module, "--check"], cwd=extracted, check=True)
        for option in ("--check", "--check-public"):
            subprocess.run(["node", "operator_ui/check_twin_mobile_pick.mjs", option], cwd=extracted, check=True)
    if (extracted/"submission/Twin-Lifts.html").is_file():
        subprocess.run([sys.executable,"-m","gazebo_bridge.check_twin_forklift","--check"],cwd=extracted,check=True)
        if (extracted/"results/endurance-review/factory-square/twin-optics/camera.json").is_file():
            subprocess.run([sys.executable,"-m","isaac_bridge.capture_twin_forklift","--check"],cwd=extracted,check=True)
        subprocess.run([sys.executable,"-m","operator_ui.export_twin_lifts","--check"],cwd=extracted,check=True)
        for option in ("--check","--check-public"):
            subprocess.run(["node","operator_ui/check_twin_lifts.mjs",option],cwd=extracted,check=True)
    if (extracted / "scripts/judge_photo_renditions.py").is_file():
        subprocess.run([sys.executable,"-m","scripts.judge_photo_renditions","--check"],cwd=extracted,check=True)
    if (extracted / "scripts/driver_photographs.py").is_file():
        subprocess.run([sys.executable, "-m", "scripts.driver_photographs", "--check"], cwd=extracted, check=True)
        subprocess.run(["node", "operator_ui/check_judge_gallery.mjs", "--check", "--driver-gallery"],
                       cwd=extracted, check=True)
    if (extracted / "isaac_bridge/capture_onboard_optics.py").is_file():
        subprocess.run([sys.executable, "-m", "isaac_bridge.capture_onboard_optics", "--check"], cwd=extracted, check=True)
        factory = extracted / "results/endurance-review/factory-square"
        drive = json.loads((factory / "driver-gallery/drive.json").read_bytes())
        for file, digest in ((extracted / "submission/Fleet-Orders.html", drive["app_sha256"]),
                             (factory / "onboard-optics/optics.json", drive["optics_sha256"]),
                             (factory / "driver-gallery/onboard-drive.mp4", drive["movie"]["sha256"])):
            with file.open("rb") as stream:
                if stream_sha256(stream) != digest:
                    raise ValueError(f"Source kit has a different onboard trip component: {file.name}")
    if (extracted / "scripts/judge_drive_assets.py").is_file():
        for module in ("scripts.judge_drive_assets","isaac_bridge.capture_square_drive_plates"):
            subprocess.run([sys.executable,"-m",module,"--check"],cwd=extracted,check=True)
        subprocess.run(["node","isaac_bridge/check_square_drive_registration.mjs","--check"],cwd=extracted,check=True)
    if (extracted / "operator_ui/square_fleet_cargo.py").is_file():
        for script in ("check_square_stick.mjs","check_square_fleet.mjs","check_fleet_orders.mjs"):
            subprocess.run(["node","operator_ui/"+script,"--check"],cwd=extracted,check=True)
        subprocess.run(["node","operator_ui/check_square_fleet.mjs","--check-public"],cwd=extracted,check=True)
    if (extracted / "submission/Ground-Freight.html").is_file():
        for module in ("sim.ground_freight","runtime.check_ground_freight"):
            subprocess.run([sys.executable,"-m",module,"--check","--negative"],cwd=extracted,check=True)
        subprocess.run([sys.executable,"-m","operator_ui.export_ground_freight","--check"],cwd=extracted,check=True)
        for option in ("--check","--check-public"):
            subprocess.run(["node","operator_ui/check_ground_freight.mjs",option],cwd=extracted,check=True)
    if (extracted/"results/endurance-review/factory-square/ground-optics/camera.json").is_file():
        for module in ("isaac_bridge.capture_ground_freight","isaac_bridge.check_ground_freight_optical_stage"):
            subprocess.run([sys.executable,"-m",module,"--check"],cwd=extracted,check=True)
        if (extracted/"results/endurance-review/factory-square/ground-optics/guide/frames.json").is_file():
            subprocess.run([sys.executable,"-m","isaac_bridge.ground_freight_guide","--check"],cwd=extracted,check=True)
        subprocess.run(["node","operator_ui/check_ground_freight.mjs","--check-comparison"],cwd=extracted,check=True)
        for option in ("--check","--check-public"):
            subprocess.run(["node","operator_ui/check_ground_camera.mjs",option],cwd=extracted,check=True)
    if (extracted / "submission/Freight-Loading.html").is_file():
        subprocess.run([sys.executable,"-m","runtime.check_freight_berth","--check","--negative"],cwd=extracted,check=True)
        subprocess.run([sys.executable,"-m","gazebo_bridge.check_freight_berth","--check","--negative"],cwd=extracted,check=True)
        subprocess.run([sys.executable,"-m","operator_ui.export_freight_loading","--check"],cwd=extracted,check=True)
        for option in ("--check","--check-public"):
            subprocess.run(["node","operator_ui/check_freight_loading.mjs",option],cwd=extracted,check=True)
    if (extracted / "results/endurance-v2/rail-curve/report.json").is_file():
        for module in ("sim.square_rail","runtime.check_rail_transfer","runtime.check_rail_curve"):
            subprocess.run([sys.executable,"-m",module,"--check","--negative"],cwd=extracted,check=True)
        subprocess.run([sys.executable,"-m","sim.square_rail_curve","--check"],cwd=extracted,check=True)
        for script in ("check_square_rail_clearance","check_square_rail_curve","check_square_rail_running_gear",
                       "capture_court_rail","check_court_rail"):
            subprocess.run(["node","operator_ui/"+script+".mjs","--check"],cwd=extracted,check=True)
        subprocess.run(["node","operator_ui/check_court_rail.mjs","--check-public"],cwd=extracted,check=True)
    if (extracted / "submission/Shipping-F.html").is_file():
        for module in ("gazebo_bridge.check_shipping_door", "runtime.check_shipping_door_qnx"):
            subprocess.run([sys.executable, "-m", module, "--check", "--negative"], cwd=extracted, check=True)
        subprocess.run([sys.executable, "-m", "operator_ui.export_shipping_door", "--check"], cwd=extracted, check=True)
        if (extracted / "results/endurance-review/shipping-door/isaac/camera.json").is_file():
            subprocess.run([sys.executable, "-m", "isaac_bridge.capture_shipping_door", "--check"], cwd=extracted, check=True)
    if (extracted / "results/endurance-review/mobile-battery/isaac/camera.json").is_file():
        subprocess.run([sys.executable, "-m", "isaac_bridge.capture_mobile_battery", "--check"], cwd=extracted, check=True)
    if (extracted / "submission/Industrial-Scout.html").is_file():
        for exporter, flags in (
            ("export_endurance.py", []),
            ("export_scout_grip.py", ["--industrial"]),
            ("export_industrial_floor.py", []),
            ("export_recovery.py", []),
        ):
            subprocess.run([sys.executable, str(Path("operator_ui") / exporter), *flags, "--check"],
                           cwd=extracted, check=True)
        subprocess.run([sys.executable, "-m", "gazebo_bridge.industrial_linear_hop", "--review", "--check"],
                       cwd=extracted, check=True)
    geometry_page = scratch / "atlas-source.html"
    subprocess.run([sys.executable, "operator_ui/export_sim_library.py", "--geometry-page", str(geometry_page)],
                   cwd=extracted, check=True)
    atlas = json.loads((extracted / "results/vehicle-atlas/atlas.json").read_bytes())
    with geometry_page.open("rb") as page:
        if stream_sha256(page) != atlas["source_page_sha256"]:
            raise ValueError("The geometry-only camera capture page differs from the archived source")

    base = extracted / "results/isaac-feasibility"
    published = json.loads((base / "audit.json").read_bytes())
    # Include every published run, preserving its report order. The failed first
    # calibration remains archived separately with the original failure receipt.
    trials = {json.loads(path.read_bytes())["run_id"]: path.parent for path in base.glob("*/report.json")}
    if not published or any(item["run_id"] not in trials for item in published):
        raise ValueError("Published Isaac audit has a missing trial")
    regenerated = scratch / "isaac-audit.json"
    subprocess.run([sys.executable, "-m", "isaac_bridge.audit",
                    *(str(trials[item["run_id"]]) for item in published), "--out", str(regenerated)],
                   cwd=extracted, check=True)
    if json.loads(regenerated.read_bytes()) != published:
        raise ValueError("Published Isaac audit differs from the packaged traces")
    subprocess.run([sys.executable, "-m", "isaac_bridge.check_motion"], cwd=extracted, check=True)
    gallery = scratch / "industrial-replay.json"
    subprocess.run([sys.executable, "-m", "isaac_bridge.check_industrial", "--negative-checks",
                    "--output", str(gallery)], cwd=extracted, check=True, stdout=subprocess.DEVNULL)
    recorded = json.loads((extracted / "results/replay-cameras/industrial/audit.json").read_bytes())
    portable = json.loads(gallery.read_bytes())
    # USD and texture hashes were separately witnessed on the RTX host. The
    # portable verifier can repeat every released image, movie and control join.
    for key in ("mode", "schema", "status", "gallery_sha256", "shots", "movie", "rejected_mutations"):
        if portable[key] != recorded[key]:
            raise ValueError("Industrial replay audit differs on " + key)
    print("Verified industrial replay stills, film and negative checks")

    proposal = extracted / "results/gpu-proposal"
    for audit_name in GPU_AUDITS:
        candidate = json.loads((proposal / audit_name).read_bytes())
        runs = [path.parent for path in proposal.glob("*/report.json")
                if json.loads(path.read_bytes()).get("run_id") == candidate["run_id"]]
        if len(runs) != 1:
            raise ValueError("GPU audit requires exactly one matching recorded trial")
        verified = scratch / ("gpu-proposal-" + audit_name)
        subprocess.run([sys.executable, "-m", "isaac_bridge.gpu_proposal_audit", str(runs[0]),
                        "--out", str(verified)], cwd=extracted, check=True)
        if json.loads(verified.read_bytes()) != candidate:
            raise ValueError(f"Published {audit_name} differs from the packaged GPU proposal trial")


def package(destination):
    destination = destination.parent.resolve() / destination.name
    if destination.suffix.lower() != ".zip":
        raise ValueError("Choose a new .zip file")
    if not destination.parent.is_dir():
        raise ValueError("Create the output directory first")
    if os.path.lexists(destination):
        raise FileExistsError(destination)
    revision = subprocess.check_output(["git", "rev-parse", "--verify", "HEAD"], cwd=ROOT, text=True).strip()
    with tempfile.TemporaryDirectory(dir=destination.parent, prefix=".source-") as scratch:
        scratch = Path(scratch)
        archive = scratch / "source.zip"
        # text=auto uses the platform's EOL in git archive, too. Hash the same
        # source bytes in the Windows handoff and in Linux CI.
        subprocess.run(["git", "-c", "core.autocrlf=false", "-c", "core.eol=lf",
                        "archive", "--format=zip", "--prefix=loadwise-rover/",
                        "--output", str(archive), revision], cwd=ROOT, check=True)
        with zipfile.ZipFile(archive) as zipped:
            if zipped.testzip() is not None or zipped.comment.decode("ascii") != revision:
                raise ValueError("Archive checksum or declared source revision is invalid")
            entries = [p for p in zipped.namelist() if not p.endswith("/")]
            if any(not p.startswith("loadwise-rover/") or ".git" in Path(p).parts
                   or ".." in Path(p).parts for p in entries):
                raise ValueError("Unexpected source archive path")
        # Release the extracted worktree and check products before any
        # fallback output copy. Both temporary areas are owned by this call.
        # A kit destination can already be deep in a Windows worktree. Use the
        # system temp folder for extraction so the nested source paths fit.
        with tempfile.TemporaryDirectory(dir=None if os.name == "nt" else scratch, prefix="lw-check-") as review:
            review = Path(review)
            with zipfile.ZipFile(archive) as zipped:
                zipped.extractall(review)
            verify_recorded_trials(review / "loadwise-rover", review)
        with archive.open("rb") as verified:
            checksum = stream_sha256(verified)
        publish_verified(archive, destination)
    return {"source_commit": revision, "filename": destination.name, "files": len(entries),
            "bytes": destination.stat().st_size, "sha256": checksum,
            "extracted_native_receipts_verified": True}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new local ZIP path")
    try:
        print(json.dumps(package(parser.parse_args().output), indent=2))
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        sys.exit(str(error))
