"""Offline register, packet and finite-actuation audit of the West apron comparison."""
import copy
import hashlib
import re

from runtime import west_apron_comparison as study
from runtime import west_freight as west
from runtime.check_west_freight import inspect_case, read_rows
from runtime.rail_loading_zones import read, require
from scripts.provenance import source_sha256


def inspect_layout(folder, name, record, models):
    spec = models[name]
    build = record["pt1_build"]
    wrong_model = models["existing" if name == "baseline" else "baseline"]
    require(record["spec"] == spec and build["model_sha256"] == west.registration(spec)
            and build["source_sha256_lf"] == source_sha256(west.SRC)
            and build["header_sha256"] == hashlib.sha256(west.header(spec)).hexdigest()
            and re.fullmatch(r"[0-9a-f]{64}", build["elf_sha256"])
            and build["target"] == "gcc_ntox86_64" and build["compiler"]
            and record["crossed_registration"] == dict(attempted_registration=west.registration(wrong_model),
                                                        exit_code=6, stdout=""),
            "Wrong model, compiled header or crossed-registration probe")
    require(set(record["sessions"]) == set(record["journals"]) == {"clear"}, "Expected one clear run per layout")
    rows = read_rows(folder / name, "clear", record)
    observed = inspect_case("clear", rows, record)
    stops = observed["gear_stops"]
    require(all(stop["measured_mps"] == 0 for stop in stops) and rows[-1]["pt_state"][1] == 0.,
            "A direction change or the final berth was reached while still rolling")
    require(abs(observed["arrival_error_mm"]) <= spec["controls"]["berth_tolerance_m"] * 1000,
            "Missed common terminal tolerance")
    events = observed["events"]
    return dict(run_id=record["run_id"], route_id=spec["route_id"], route_sha256=spec["route_sha256"],
                model_sha256=west.registration(spec), elf_sha256=build["elf_sha256"],
                route_length_m=spec["length_m"], gear_changes=len(stops), duration_s=events["at_west"]["time_s"],
                arrival_error_mm=observed["arrival_error_mm"], peak_mps=observed["peak_mps"],
                pt1_replies=len(rows), companion_received_s=events["companion_received"]["time_s"],
                log_file=f"{name}/clear.jsonl.gz", log_sha256=record["journals"]["clear"]["sha256"],
                initial_travel_cap_mps=spec["legs"][0]["cap_mps"], maneuver_cap_mps=spec["legs"][1]["cap_mps"],
                initial_travel_length_m=spec["legs"][0]["end_m"],
                maneuver_length_m=round(spec["length_m"]-spec["legs"][0]["end_m"], 9))


def review(folder):
    native = read(folder / "native.json")
    companion = read(west.factory_handoff.BUILD)
    require(native["schema"] == "loadwise-west-apron-native/1" and native["authority"] == "QNX"
            and native["guest_identity"] == read(west.PROOF)["guest_identity"] == companion["guest_identity"]
            and native["owner_proof_sha256_lf"] == source_sha256(west.PROOF)
            and native["source_sha256_lf"] == study.sources() and native["scope"] == study.SCOPE
            and native["b_build_sha256_lf"] == source_sha256(west.factory_handoff.BUILD)
            and native["b_elf_sha256"] == companion["guest_roundtrip_sha256"]
            and native["b_dock_trial_sha256_lf"] == source_sha256(west.B_STATION)
            and set(native["layouts"]) == set(study.ROUTES), "Acquisition registration differs")
    models = {name: study.route_model(path) for name, path in study.ROUTES.items()}
    require(models["baseline"] == west.model(), "Historical native model changed")
    layouts = {name: inspect_layout(folder, name, native["layouts"][name], models) for name in study.ROUTES}
    commissioned = read(west.RESULT / "native.json")
    require(layouts["baseline"]["elf_sha256"] == commissioned["pt1_build"]["elf_sha256"],
            "Baseline binary differs from the commissioned controller")
    for field in ("run_id", "model_sha256", "elf_sha256", "log_sha256"):
        require(len({x[field] for x in layouts.values()}) == len(layouts), f"Reused {field} across trials")
    require(len({x["companion_received_s"] for x in layouts.values()}) == 1, "Independent station trace changed")
    baseline = models["baseline"]
    return dict(schema="loadwise-west-apron-comparison/1", authority="QNX", guest_identity=native["guest_identity"],
                scope=study.SCOPE, cargo_id=baseline["cargo_id"], net_kg=baseline["net_kg"],
                gross_kg=baseline["gross_kg"], controls=baseline["controls"], layouts=layouts)


def negatives(folder):
    native = read(folder / "native.json")
    models = {name: study.route_model(path) for name, path in study.ROUTES.items()}
    record = native["layouts"]["alternative"]

    def rejected(operation):
        try:
            operation()
        except ValueError:
            return
        raise AssertionError("Corrupted registration or command was admitted")

    # Refuse a crossed receipt and a crossed wire log even if its own file hash is valid.
    rejected(lambda: inspect_layout(folder, "alternative", native["layouts"]["baseline"], models))
    other_rows = read_rows(folder / "baseline", "clear", native["layouts"]["baseline"])
    rejected(lambda: inspect_case("clear", other_rows, record))
    changed = copy.deepcopy(record)
    changed["crossed_registration"]["exit_code"] = 0
    rejected(lambda: inspect_layout(folder, "alternative", changed, models))
    rows = read_rows(folder / "alternative", "clear", record)
    shift = next(row for row in rows if " GEAR_STOP " in row["pt"][1])
    shift["pt_state"][1] = .01
    rejected(lambda: inspect_case("clear", rows, record))
