"""Bind each physical control batch to its applied LW2 packet and originating CUDA proposal."""
import csv
import gzip
import hashlib
import io
from pathlib import Path

from isaac_bridge.gpu_proposal_audit import evaluate

ROOT = Path(__file__).resolve().parents[1]
AUDIT = "results/gpu-proposal/audit.json"
TRIAL = "results/gpu-proposal/native-2ms"


def build(receipts):
    summary = receipts.json(AUDIT)
    if summary != evaluate(ROOT / TRIAL):
        raise ValueError("Published GPU and QNX audit differs from a fresh CPU verification")
    blobs = {}
    for name, digest in summary["input_sha256"].items():
        data = receipts.raw(f"{TRIAL}/{name}")
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError(f"GPU trial evidence changed: {name}")
        blobs[name] = data
    proof = "results/native-recheck-20261124/proof01/proof.json"
    stage = "results/isaac-feasibility/" + summary["native_evidence"]["matched_stage"]
    receipts.raw(proof)
    receipts.raw(stage)
    report = receipts.json(f"{TRIAL}/report.json")

    def rows(name):
        return csv.DictReader(io.StringIO(gzip.decompress(blobs[name + ".csv.gz"]).decode("utf8")))

    trace = list(rows("trace"))
    plans = {int(row["tick"]): row for row in rows("proposals")}
    packets = {}
    for row in rows("packets"):
        fields = row["datagram"].split()
        if (row["direction"], fields[1]) in (("tx", "S"), ("rx", "C")):
            packets[fields[1], int(fields[3])] = fields
    frames = []
    for reading in trace:
        sim_time = float(reading["sim_s"])
        frame = dict(tick=int(reading["tick"]), time_s=sim_time, pose_time_s=sim_time,
                     x_m=float(reading["x_m"]), y_m=float(reading["y_m"]), yaw_rad=float(reading["yaw_rad"]),
                     speed_mps=float(reading["forward_mps"]), wheel_torque_nm=float(reading["wheel_torque_Nm"]),
                     applied_mps=float(reading["target_mps"]),
                     applied_curvature_per_m=float(reading["approved_curvature_per_m"]),
                     authority="HOST", reason=reading["reason"], steer_reason=None, command_seq=None,
                     source_seq=None, source_tick=None, source_time_s=None, gpu_source_tick=None,
                     gpu_source_time_s=None, gpu_candidate=None, proposed_curvature_per_m=None,
                     requested_curvature_per_m=None, approved_curvature_per_m=None, requested_mps=None, approved_mps=None)
        if not (reading["reason"].startswith("HOST_") or reading["reason"] == "NO_COMMAND"):
            command_seq = int(reading["command_seq"])
            command = packets["C", command_seq]
            seq = int(command[4])
            state = packets["S", seq]
            tick = int(state[4])
            observed = trace[tick - 1]
            if (seq != int(reading["source_sample"]) or tick != int(command[5])
                    or float(state[6]) != round(1000 * float(observed["sim_s"]))
                    or tick > frame["tick"]):
                raise ValueError("LW2 source differs from physical batch")
            frame.update(authority="QNX", command_seq=command_seq, source_seq=seq, source_tick=tick,
                         source_time_s=float(observed["sim_s"]), steer_reason=command[15],
                         requested_mps=float(state[16]), approved_mps=float(command[8]),
                         requested_curvature_per_m=float(state[-2]), approved_curvature_per_m=float(command[11]))
            # While at rest the host sends a zero curvature. A recently finished candidate
            # can still exist in the planner queue; it did not generate that request.
            if frame["requested_mps"] > 0:
                gpu_tick = int(observed["gpu_source_tick"])
                candidate = plans[gpu_tick]
                proposed = float(candidate["curvature_per_m"])
                if proposed != frame["requested_curvature_per_m"] or gpu_tick > tick:
                    raise ValueError("CUDA proposal differs from the originating LW2 state")
                frame.update(gpu_source_tick=gpu_tick, gpu_source_time_s=float(trace[gpu_tick-1]["sim_s"]),
                             gpu_candidate=int(candidate["winner"]), proposed_curvature_per_m=proposed)
        frames.append(frame)

    # Open at the largest observed steering reduction while the QNX output was actively driving.
    active = [(i, f) for i, f in enumerate(frames)
              if f["proposed_curvature_per_m"] is not None and f["approved_mps"] > 0]
    focus, _ = max(active, key=lambda item: abs(item[1]["proposed_curvature_per_m"])
                   - abs(item[1]["approved_curvature_per_m"]))
    return {"run_id": summary["run_id"], "mode": "RECORDED REPLAY", "device": summary["device"],
            "profile": report["profile"], "period_s": report["sample_period_s"], "dt_s": report["engine_dt_s"],
            "focus_index": focus, "frames": frames, "summary": summary,
            "source": {"audit": receipts.record(AUDIT), "native": receipts.record(proof),
                       "trace": receipts.record(f"{TRIAL}/trace.csv.gz"), "stage": receipts.record(stage)}}
