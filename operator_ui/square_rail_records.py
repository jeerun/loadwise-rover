"""Select inspectable public frames from the native rail commissioning runs."""
import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SPEC = ROOT / "sim/square_rail.json"
REPORT = ROOT / "results/endurance-v2/rail-transfer/report.json"
BASE_FIELDS = ("seq", "time_s", "x_m", "v_m_s", "command_m_s", "reason")
FIELDS = BASE_FIELDS + (
          "obstructed", "input_age_ms", "load_secured", "guest_decision_ns",
          "payload_kg", "release_permit")
CURVE_FIELDS = BASE_FIELDS + (
    "s_m", "y_m", "yaw_rad", "bogies", "segment", "curvature_1pm", "obstructed",
    "input_age_ms", "guest_decision_ns", "payload_kg", "release_permit")


def registered_cases(spec_path, report_path, schema, fields, required):
    raw = report_path.read_bytes()
    report = json.loads(raw)
    spec_bytes = spec_path.read_bytes()
    spec_hash = hashlib.sha256(spec_bytes).hexdigest()
    source_hash = hashlib.sha256(raw).hexdigest()
    if report["schema"] != schema or report["site_sha256"] != spec_hash:
        raise ValueError("Freight rail trials and proposed track configuration differ")
    native = json.loads(report_path.with_name("native.json").read_bytes())
    hashes = native["files"]
    if (native["mode"] != "QNX" or native["status"] != "complete"
            or native["run_id"] != report["run_id"] or native["guest_identity"]["release"] != "8.0.0"
            or native["site_sha256"] != spec_hash or hashes["report.json"] != source_hash
            or hashes["wire.jsonl.gz"] != hashlib.sha256(report_path.with_name("wire.jsonl.gz").read_bytes()).hexdigest()):
        raise ValueError("A complete native QNX rail commissioning record is required")
    if not required.issubset(report["cases"]):
        raise ValueError("Missing native rail moves or fault trials")
    cases = {}
    for name, case in report["cases"].items():
        frames = case["frames"]
        if not frames or any(a["time_s"] >= b["time_s"] for a, b in zip(frames, frames[1:])):
            raise ValueError(f"Missing or unordered rail observations in {name}")
        if not all(k in v for k in fields for v in frames):
            raise ValueError(f"Incomplete rail command or measured state in {name}")
        cases[name] = {k: case[k] for k in ("origin", "destination", "arrived")}
        cases[name]["frames"] = [[v[k] for k in fields] for v in frames]
    return {"spec": json.loads(spec_bytes), "site_sha256": spec_hash,
            "source_sha256": source_hash, "run_id": report["run_id"],
            "fields": fields, "cases": cases}


def public_rail():
    rail = registered_cases(SPEC, REPORT, "loadwise-rail-transfer-review/1",
                            FIELDS, {"eastbound", "westbound", "obstruction", "stale", "unsecured"})
    curve = registered_cases(SPEC.with_name("square_rail_curve.json"),
                             REPORT.parent.parent / "rail-curve/report.json",
                             "loadwise-rail-curve-review/1", CURVE_FIELDS,
                             {"corner_north", "corner_west", "obstructed", "overspeed", "stale"})
    if curve["spec"]["parent_rail_sha256_lf"] != rail["site_sha256"]:
        raise ValueError("The curve uses a different freight deck and wheel register")
    rail["curve"] = curve
    return rail
