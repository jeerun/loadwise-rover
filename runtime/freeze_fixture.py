"""Pause one authenticated project guest while a host-side finite actuator keeps stepping."""
import argparse
import csv
import gzip
import ipaddress
import json
import multiprocessing as mp
import os
from pathlib import Path
import re
import secrets
import shutil
import signal
import subprocess
import sys
import time
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gazebo_bridge.native_campaign import Service, Target, ensure, write_json
from route_net.client import RouteLink
from runtime.target_proof import sha, utc
from scripts.provenance import source_sha256

DT = 0.02
HOLD = 1.2
NOMINAL_MPS = 1.8
TRIGGER_MPS = 1.7


def adapter_mac(text, guest):
    """Match an IPv4 and Ethernet address on the same BSD/QNX ifconfig interface."""
    for interface in re.split(r"(?m)^(?=[^\s:]+:\s)", text):
        if not re.search(r"(?m)^\s*inet\s+" + re.escape(guest) + r"(?:\s|$)", interface):
            continue
        mac = re.search(r"(?im)^\s*ether\s+([0-9a-f]{2}(?::[0-9a-f]{2}){5})(?:\s|$)", interface)
        if mac:
            return mac[1].replace(":", "").upper()
    raise ValueError("No Ethernet interface owns the authenticated guest IPv4")


def vm_fields(output, identity, mac):
    values = dict(re.findall(r'(?m)^([A-Za-z0-9_]+)="([^"\r\n]*)"\r?$', output))
    ensure(values.get("UUID", "").strip("{}").lower() == identity, "VirtualBox UUID mismatch")
    matches = [k for k, v in values.items() if re.fullmatch(r"macaddress[0-9]+", k, re.I)
               and v.upper() == mac]
    ensure(len(matches) == 1, "Selected VM does not own the authenticated guest network adapter")
    return values.get("VMState", "")


class Machine:
    def __init__(self, exe, identity, mac):
        self.exe, self.identity, self.mac = exe, identity, mac

    def state(self):
        p = subprocess.run([self.exe, "showvminfo", self.identity, "--machinereadable"],
                           capture_output=True, text=True, errors="replace", timeout=3, check=True)
        return vm_fields(p.stdout, self.identity, self.mac)

    def change(self, operation):
        ensure(operation in ("pause", "resume"), "Unexpected VM control operation")
        subprocess.run([self.exe, "controlvm", self.identity, operation],
                       capture_output=True, timeout=3, check=True)

    def restore(self):
        for _ in range(3):
            try:
                state = self.state()
                if state == "running":
                    return
                if state == "paused":
                    self.change("resume")
                    if self.state() == "running":
                        return
            except (OSError, subprocess.SubprocessError):
                pass
            time.sleep(0.1)
        raise RuntimeError("VM resume could not be confirmed by its matching UUID and adapter")


def pause_window(machine, trigger, attempted, resumed, path, epoch):
    # Runs in a separate host process. The plant continues exchanging state during every VBox call.
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    receipt = {"requested_hold_s": HOLD, "status": "waiting"}
    def mark(key):
        receipt[key] = time.monotonic() - epoch
        write_json(path, receipt)
    try:
        ensure(trigger.wait(12), "Moving trial did not request a pause")
        ensure(machine.state() == "running", "VM must be running before this fixture can own a pause")
        attempted.set()
        mark("pause_request_host_s")
        machine.change("pause")
        ensure(machine.state() == "paused", "VirtualBox pause was not confirmed")
        mark("pause_confirmed_host_s")
        time.sleep(HOLD)
        receipt["status"] = "completed"
    except Exception as exc:
        receipt.update(status="failed", error=type(exc).__name__)
        raise
    finally:
        if attempted.is_set():
            try:
                # Recovery is attempted even if a timed-out pause reached VirtualBox.
                mark("resume_request_host_s")
            finally:
                machine.restore()
                resumed.set()
            mark("resume_confirmed_host_s")
        write_json(path, receipt)


def examine(rows, packets, window):
    lo, hi = window["pause_confirmed_host_s"], window["resume_request_host_s"]
    paused = [r for r in rows if lo <= r["host_s"] < hi]
    expired = [r for r in paused if r["reason"] == "HOST_EXPIRED"]
    after_expiry = [r for r in paused if expired and r["tick"] >= expired[0]["tick"]]
    before = [r for r in rows if r["host_s"] < lo]
    post = [r for r in rows if r["host_s"] >= window["resume_confirmed_host_s"]]
    checks = {
        "moving_before_confirmed_pause": bool(before) and before[-1]["speed_mps"] >= .5,
        "host_states_sent_while_vm_paused": sum(lo < t < hi and d == "tx" and text.startswith("LW2 S ")
                                                for t, d, text in packets) >= 5,
        "host_expired_while_moving": bool(expired) and expired[0]["speed_mps"] > .1,
        "finite_stop_during_confirmed_pause": bool(expired) and expired[-1]["speed_mps"] == 0 and
                                            all(r["target_mps"] == 0 and r["governed_ax_mps2"] == -2
                                                for r in after_expiry),
        "no_new_guest_decisions_during_expiry": bool(expired) and all(
            r["command_seq"] == expired[0]["command_seq"] for r in after_expiry) and not any(
                expired[0]["host_s"] < t < hi and d == "rx" and text.startswith("LW2 C ")
                for t, d, text in packets),
        "resumed_guest_still_requires_rearm": any(r["generation"] == 1 and r["reason"] in {"HOST_REARM", "REARM"}
                                                  and r["target_mps"] == 0 for r in post),
        "fresh_authorization_moves_rover": any(r["generation"] == 2 and r["target_mps"] > 0 and
                                               r["speed_mps"] >= .5 for r in post),
    }
    return checks


def plant(link, trigger, resumed, epoch, rows, packets):
    velocity = position = ax = 0.
    tick, generation = 0, 1
    rearm_samples = set()
    link.packet_observer = lambda d, s, t: packets.append((t - epoch, d, s))
    while time.monotonic() - epoch < 10:
        start = time.monotonic()
        tick += 1
        c = link.exchange(tick=tick, sim_ms=tick*20, measured_ms=tick*20, sample_wall=start,
                          planner_wall=start, generation=generation, speed=velocity, forward=velocity,
                          clearance=100-position, nominal=NOMINAL_MPS, to_turn=50., route_curvature=0.,
                          requested_curvature=0., previous_ax=ax)
        next_v = max(0., velocity + c.accel * DT)
        position += .5 * (velocity + next_v) * DT
        ax, velocity = (next_v - velocity) / DT, next_v
        rows.append(dict(tick=tick, host_s=time.monotonic()-epoch, sim_s=tick*DT, generation=generation,
                         speed_mps=velocity, position_m=position, target_mps=c.target, governed_ax_mps2=c.accel,
                         reason=c.reason, source_seq=c.source_seq, command_seq=c.command_seq,
                         guest_elapsed_ms=c.governor_elapsed, lease_remaining_ms=1000*(c.deadline-time.monotonic())))
        if not trigger.is_set() and velocity >= TRIGGER_MPS and c.target > 0:
            trigger.set()
        if resumed.is_set() and generation == 1 and c.reason in {"HOST_REARM", "REARM"}:
            rearm_samples.add(c.source_seq)
            if len(rearm_samples) >= 3:
                generation = 2
        if generation == 2 and velocity >= .6 and c.target > 0:
            return
        time.sleep(max(0., DT - (time.monotonic()-start)))


def experiment(args):
    args.out.mkdir(parents=True, exist_ok=False)
    (args.out / ".gitattributes").write_bytes(b"* -text\n")
    receipt = dict(schema="loadwise-native-vm-freeze/1", status="in_progress", started_utc=utc(),
                   scope="LW2 native final acceleration, Windows finite 1-D actuator",
                   nominal_mps=NOMINAL_MPS, pause_trigger_mps=TRIGGER_MPS,
                   fixture_sha256_lf=source_sha256(Path(__file__)), proof_sha256=sha(args.proof))
    output, window = args.out / "freeze.json", args.out / "pause_window.json"
    write_json(output, receipt)
    service = worker = None
    rows, packets = [], []
    ctx = mp.get_context("spawn")
    trigger, attempted, resumed = ctx.Event(), ctx.Event(), ctx.Event()
    try:
        target = Target(args)
        target.verify()
        network = subprocess.run(target.ssh("ifconfig -a"), capture_output=True, text=True, timeout=6, check=True)
        machine = Machine(args.vboxmanage, str(args.vm_uuid), adapter_mac(network.stdout, str(args.guest)))
        ensure(machine.state() == "running", "The selected verified VM must already be running")
        receipt.update(verified_guest=target.proof["guest_identity"], uuid_and_guest_mac_matched=True,
                       route_governord_sha256=target.expected, proof_run_id=target.proof["run_id"])
        rid = "freeze-" + secrets.token_hex(8)
        service = Service(target, rid, "adaptive")
        service.ready_state()
        receipt.update(run_id=rid, ready=service.ready)
        epoch = time.monotonic()
        worker = ctx.Process(target=pause_window, args=(machine, trigger, attempted, resumed, window, epoch))
        worker.start()
        with RouteLink((str(args.guest), service.port), rid, "low_centered", "adaptive") as link:
            plant(link, trigger, resumed, epoch, rows, packets)
            receipt["rejected_commands"] = link.rejected
        worker.join(17)
        ensure(worker.exitcode == 0 and resumed.is_set(), "VM pause/resume worker did not complete")
        ensure(machine.state() == "running", "Restored VM did not report running")
        receipt["checks"] = examine(rows, packets, json.loads(window.read_bytes()))
        service.confirm()
        receipt.update(service_exit=service.exit_line, pause_window_sha256=sha(window))
        ensure(all(receipt["checks"].values()), "Freeze trial failed a recorded predicate")
        receipt["status"] = "passed"
    except (Exception, KeyboardInterrupt) as exc:
        reason = str(exc).partition(":")[0] if type(exc) in (ValueError, RuntimeError) else type(exc).__name__
        receipt.update(status="failed", error=reason)
    finally:
        try:
            if worker is not None and worker.pid is not None:
                worker.join(18)
                if attempted.is_set():
                    machine.restore()
                    receipt["final_vm_state"] = "running"
        except Exception as exc:
            receipt.update(status="failed", final_vm_state="unverified", restore_error=type(exc).__name__)
        if service:
            service.close()
        if rows:
            trace = args.out / "trace.csv"
            with trace.open("w", encoding="utf-8", newline="") as f:
                writer = csv.DictWriter(f, fieldnames=rows[0])
                writer.writeheader()
                writer.writerows(rows)
            receipt["trace_sha256"] = sha(trace)
        if packets:
            journal = args.out / "packets.csv.gz"
            with gzip.open(journal, "wt", encoding="ascii", newline="") as f:
                writer = csv.writer(f)
                writer.writerow(("host_s", "direction", "wire_ascii"))
                writer.writerows(packets)
            receipt["packets_sha256"] = sha(journal)
        receipt["finished_utc"] = utc()
        write_json(output, receipt)
    print(receipt["status"], receipt.get("error", ""), "freeze.json")
    return 0 if receipt["status"] == "passed" else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vm-uuid", type=uuid.UUID, required=True, help="exact registered, dedicated project VM")
    parser.add_argument("--vboxmanage", type=Path, default=shutil.which("VBoxManage") or
                        Path(os.environ.get("ProgramFiles", "")) / "Oracle/VirtualBox/VBoxManage.exe")
    parser.add_argument("--proof", type=Path, required=True)
    parser.add_argument("--guest", type=ipaddress.IPv4Address, required=True)
    parser.add_argument("--user", required=True)
    parser.add_argument("--ssh-port", type=int, default=22)
    parser.add_argument("--identity-file", type=Path, required=True)
    parser.add_argument("--known-hosts", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    return experiment(args)


if __name__ == "__main__":
    raise SystemExit(main())
