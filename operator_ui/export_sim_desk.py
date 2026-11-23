"""Build the offline, common-clock plan view of the two native chicane trials."""
import argparse
import base64
import csv
import gzip
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gazebo_bridge.chicane_audit import run as audit_trial
from operator_ui.export_chicane import DATA, STATIC, check, digest, geometry, native_record, read_json

OUTPUT = ROOT / "submission" / "Simulation-Desk.html"
FIELDS = ["time_s", "speed_mps", "nominal_mps", "target_mps", "request_curvature_1pm",
          "curvature_1pm", "clearance_m", "roll_deg", "pitch_deg", "force_n"]


def load_trial(folder, case, plan, native):
    audit_trial(folder)
    mission = read_json(folder/"mission.json")
    check(mission["case"]==case and mission["step_s"]==.002 and mission["profile"]=="raised_centered",
          "Expected matched 2 ms raised centered chicane trial")
    if native:
        trial = native_record(case, plan)
        check(mission["producer"]=="QNX x86_64","Native controller attribution mismatch")
        samples = [frame[1] for frame in trial["frames"]]
    else:
        check(mission["producer"]=="host-cpp-lockstep","Expected a new host C++ lockstep run")
        parts, barriers = geometry(folder, plan, case)
        with gzip.open(folder/"poses.json.gz","rt",encoding="utf-8") as f:
            journal = json.load(f)
        check(journal["link_order"]==["base","wheel_fl","wheel_fr","wheel_rl","wheel_rr"],"Unexpected wheel link order")
        samples = [f["poses"] for f in journal["frames"]]
        trial = dict(run_id=mission["run_id"], events=mission["events"], gates=mission["gate_hits"],
                     contacts=mission["contact_pairs"],checks=mission["checks"],parts=parts,barriers=barriers,
                     terminal=mission["terminal_cause"],native=None,digests=mission["artifact_sha256"],
                     root=folder.name)
    with (folder / "trace.csv").open(newline="", encoding="utf-8") as f:
        trace = list(csv.DictReader(f))
    with gzip.open(folder / "commands.json.gz", "rt", encoding="ascii") as f:
        commands = json.load(f)["records"]
    rows = []
    for i, (poses, row) in enumerate(zip(samples, trace, strict=True)):
        speed, steer = commands[2*i:2*i+2]
        values = [float(row[key]) for key in FIELDS]
        rows.append(dict(values=values, poses=poses, reply=[float(speed["reply"].split()[0]),
                         float(steer["reply"].split()[0])], wire=[speed["request"],speed["reply"],
                         steer["request"],steer["reply"]]))
    return {key: trial[key] for key in ("run_id", "events", "gates", "contacts", "checks", "parts",
            "barriers", "terminal", "native", "digests", "root")} | dict(rows=rows)


def build(early_dir=None, late_dir=None, source_label="QNX OS 8.0"):
    plan = read_json(DATA / "plan.json")
    native = early_dir is None and late_dir is None
    if not native and (early_dir is None or late_dir is None):
        raise ValueError("Supply both host trial directories")
    folders = (DATA/"qnx-early-2ms",DATA/"qnx-late-2ms") if native else (Path(early_dir),Path(late_dir))
    runs = {case: load_trial(folder,case,plan,native) for case,folder in zip(("early","late"),folders,strict=True)}
    early, late = (runs[k]["rows"] for k in ("early","late"))
    i = next(i for i,(a,b) in enumerate(zip(early,late)) if a["values"][4] != b["values"][4])
    check(i > 0 and early[i]["values"][0] == runs["early"]["events"]["release_s"] and
          all(a["poses"] == b["poses"] for a,b in zip(early[:i+1],late[:i+1])),
          "The measured initial trajectories or first steering request differ")
    data = dict(schema="loadwise-sim-desk/1", runs=runs, plan=plan, fields=FIELDS, native=native,source_label=source_label,
                first_change_s=early[i]["values"][0], plan_sha256=digest(DATA/"plan.json"))
    packed = json.dumps(data, separators=(",", ":"), ensure_ascii=True, allow_nan=False).encode("ascii")
    template = (STATIC/"sim_desk.html").read_text(encoding="utf-8")
    for marker, ext in (("STYLE","css"),("SCRIPT","js")):
        template = template.replace("{{"+marker+"}}", (STATIC/f"sim_desk.{ext}").read_text(encoding="utf-8"))
    a,b = template.split("{{DATA}}")
    return a, packed, b


def html_bytes(left, packed, right):
    return (left+base64.b64encode(gzip.compress(packed,mtime=0)).decode("ascii")+right).encode("utf-8")


def render_pair(early_dir, late_dir, source_label="Host C++"):
    """Return standalone playback of a newly executed, audited host pair."""
    if early_dir is None or late_dir is None:
        raise ValueError("Live render requires two host trial directories")
    return html_bytes(*build(early_dir,late_dir,source_label))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--out", type=Path, default=OUTPUT)
    args=parser.parse_args()
    left, packed, right = build()
    if args.check:
        existing=args.out.read_text(encoding="utf-8")
        check(existing.startswith(left) and existing.endswith(right), "Simulation desk source differs")
        check(gzip.decompress(base64.b64decode(existing[len(left):-len(right)],validate=True))==packed,
              "Embedded recordings differ")
    else:
        args.out.write_bytes(html_bytes(left,packed,right))
    print(f"{args.out.name}: two journal-verified QNX / Gazebo trials, SHA-256 {digest(args.out)}")
