"""Build a standalone prediction challenge from four native blind-corner runs."""
import argparse
import base64
import csv
import gzip
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from operator_ui.export_crossing import PICKUP_X, STATIC, check, read_json, sha256, trial

SOURCE = ROOT / "results/blind-corner"
POLICIES = {"normal": "ordinary", "limited": "zoned"}
LABELS = {"normal": "Normal approach", "limited": "Limited approach"}
FIELDS = ("speed_mps", "target_mps", "issued_target_mps", "front_gap_m", "lateral_gap_m",
          "s_m", "nominal_mps", "upstream_nominal_mps")


def panel(key):
    limits = {"normal": "0.85 m/s request", "limited": "0.40 m/s zone cap"}
    return f"""<article aria-labelledby="{key}-title"><div class="panel-head"><h2 id="{key}-title">{LABELS[key]}</h2>
      <span>{limits[key]}</span></div><canvas class="scene" id="{key}-scene" aria-label="{LABELS[key]} recorded world poses"></canvas>
      <dl class="facts"><div><dt>Measured speed</dt><dd id="{key}-speed">—</dd></div>
      <div><dt>Applied target</dt><dd id="{key}-target">—</dd></div>
      <div><dt>Front gap in overlap</dt><dd id="{key}-gap">—</dd></div></dl>
      <div class="events" id="{key}-events"></div><p class="panel-note" id="{key}-note"></p></article>"""


def data():
    plan = read_json(SOURCE / "plan.json")
    audit = read_json(SOURCE / "audit.json")
    plan_hash = sha256(SOURCE / "plan.json")
    check(audit["plan_sha256"] == plan_hash, "Audit used a different plan")
    result = {"schema": "loadwise-blind-corner-exhibit/1", "plan": plan, "plan_sha256": plan_hash,
              "moving": {}, "parked": {}, "columns": FIELDS, "station_origin_m": PICKUP_X}
    for key, strategy in POLICIES.items():
        for traffic, identifier in (("moving", "blind"), ("parked", "clear")):
            folder = SOURCE / f"qnx-{identifier}-{strategy}"
            checked = trial(folder, "late" if traffic == "moving" else "clear")
            mission, native = checked["mission"], checked["receipt"]
            stats = audit["runs"][folder.name]
            check(mission["run_id"] == stats["run_id"] and mission["blind_strategy"] == native["blind_strategy"] == strategy
                  and mission["blind_plan_sha256"] == plan_hash and mission["reveal_gap_m"] == plan["reveal_gap_m"]
                  and (mission["approach_zone"] == plan["approach_zone"] if key == "limited" else mission["approach_zone"] is None)
                  and mission["samples"] == stats["samples"] and native["response_count"] == stats["native_reply_count"],
                  f"Unmatched counterfactual {folder.name}")
            summary = {"run_id": mission["run_id"], "outcome": mission["outcome"], "terminal_s": mission["terminal"]["time_s"],
                       "retained": stats["retained_load"], "docked": stats["docked"], "source_dir": checked["source_dir"],
                       "native_replies": native["response_count"], "controller_sha256": native["route_governor_sha256"],
                       "guest": native["guest_identity"], "artifact_sha256": mission["artifact_sha256"],
                       "receipt_sha256": sha256(folder / "native-session/native.json"), "encounter": stats["encounter"],
                       "closest_overlap_m": stats["closest_longitudinal_gap_while_overlapping_m"],
                       "contact_pairs": stats["solver"]["forklift_cart_contacts"], "chronology": stats["chronology"]}
            result[traffic][key] = summary
            if traffic == "parked":
                check(summary["docked"] and summary["retained"] and not summary["encounter"]["observed_in_range_overlap"],
                      "Invalid parked-cart cost comparison")
                continue
            check(summary["encounter"]["observed_in_range_overlap"], "Moving trial missed the crossing encounter")
            poses = checked["poses"]
            shapes = checked["shapes"]
            check(all(all(v == 0 for v in s["pose"][3:]) for s in shapes), "Review the visual rotation transform")
            if "shapes" in result:
                check(result["shapes"] == shapes and result["links"] == poses["link_order"], "Mismatched fixture")
            result.update(shapes=shapes, links=poses["link_order"])
            with (folder / "trace.csv").open(encoding="utf-8", newline="") as stream:
                rows = list(csv.DictReader(stream))
            summary["frames"] = [[f["time_s"], f["poses"], [float(row[n]) for n in FIELDS]]
                                 for f, row in zip(poses["frames"], rows, strict=True)]
            events = checked["events"].copy()
            if key == "limited":
                events["zone"] = stats["mapped_approach"]["first_zone_s"]
            summary["events"] = events
            summary["loaded_parameters"] = mission["loaded_parameters"]
    return result


def build(out, verify):
    obj = data()
    raw = json.dumps(obj, allow_nan=False, separators=(",", ":")).encode()
    payload = base64.b64encode(gzip.compress(raw, compresslevel=9, mtime=0)).decode()
    template = (STATIC / "blind.html").read_text(encoding="utf-8")
    for token, value in {"STYLE": (STATIC / "blind.css").read_text(encoding="utf-8"),
                         "JS": (STATIC / "blind.js").read_text(encoding="utf-8"),
                         "PANELS": "".join(panel(key) for key in POLICIES), "DATA": payload}.items():
        place = "{{" + token + "}}"
        check(template.count(place) == 1, f"Missing template variable {token}")
        template = template.replace(place, value)
    if verify:
        before, after = template.split(payload)
        shipped = out.read_text(encoding="utf-8")
        check(shipped.startswith(before) and shipped.endswith(after), "Shipped interface differs")
        check(gzip.decompress(base64.b64decode(shipped[len(before):-len(after)], validate=True)) == raw,
              "Shipped records differ")
    else:
        out.write_bytes(template.encode("utf-8"))
    print(out.name, out.stat().st_size, "bytes", sha256(out))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "submission/Blind-Corner.html")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    build(args.out, args.check)
