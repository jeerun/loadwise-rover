"""Exercise a real LW2 UDP subprocess with signed turns, stale-state rearm and lease expiry."""
import argparse
import os
from pathlib import Path
import queue
import secrets
import subprocess
import sys
import threading
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from route_net.client import RouteLink


def check(condition, message):
    if not condition:
        raise RuntimeError(message)


def exercise(link, producer):
    tick = 0
    def phase(curvature, generation, age_s, accept, required=1):
        nonlocal tick
        # Only count decisions responding to distinct observations sent by this phase.
        start_seq = link.seq
        seen = set()
        deadline = time.monotonic() + 2.0
        while time.monotonic() < deadline:
            now = time.monotonic()
            tick += 1
            command = link.exchange(tick=tick, sim_ms=tick*20, measured_ms=tick*20,
                sample_wall=now-age_s, planner_wall=now, generation=generation, speed=1.4, forward=1.4,
                clearance=8., nominal=1.4, to_turn=2., route_curvature=0., requested_curvature=curvature,
                previous_ax=0.)
            if command.source_seq > start_seq and accept(command):
                seen.add(command.source_seq)
                if len(seen) >= required:
                    return command
            time.sleep(0.02)
        raise RuntimeError(f"Timed out waiting for generation {generation} curvature {curvature}; "
                           f"last reason {link.actuator.reason}, rejected {link.rejected}")

    left = phase(1.8, 1, 0., lambda c: c.target>0 and 0<c.curvature<1.8, required=3).curvature
    right = phase(-1.8, 1, 0., lambda c: c.target>0 and -1.8<c.curvature<0, required=3).curvature
    check(abs(right)>left, "The offset load must allow a larger turn toward its left support edge")
    phase(1.8, 1, 0.25, lambda c: c.target==0 and c.curvature==0 and c.reason=="STALE_SENSOR")
    phase(1.8, 1, 0., lambda c: c.target==0 and c.reason=="REARM", required=3)
    resumed = phase(1.8, 2, 0., lambda c: c.target>0 and c.curvature>0, required=2)
    seq = resumed.command_seq
    lease = resumed.deadline
    producer.terminate()
    producer.wait(timeout=2)
    time.sleep(max(0., lease - time.monotonic()) + 0.01)
    resumed.expire(time.monotonic())
    check((resumed.target,resumed.curvature,resumed.accel,resumed.reason)==(0.,0.,-2.,"HOST_EXPIRED"),
          "Expired local actuator must select its independent bounded braking fallback")
    check(resumed.command_seq==seq and resumed.floor>=2,"Host expiry renewed a command or lost its rearm floor")
    check(not link.rejected.get("FORMAT",0),"Producer emitted a command rejected by its matching host")
    print(f"LW2 UDP PASS: +{left:.3f}/{right:.3f} 1/m; stale stop, explicit rearm, producer termination and host expiry")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary",type=Path,default=ROOT/"build"/("route_governord.exe" if os.name=="nt" else "route_governord"))
    args = parser.parse_args()
    run_id = secrets.token_hex(8)
    producer = subprocess.Popen([str(args.binary.resolve()),"127.0.0.1","0",run_id,"adaptive"],
                                stdout=subprocess.PIPE,text=True)
    try:
        ready = queue.Queue()
        threading.Thread(target=lambda: ready.put(producer.stdout.readline()),daemon=True).start()
        fields = ready.get(timeout=3).split()
        check(len(fields)>=4 and fields[0]=="READY" and fields[2]==run_id,"Unexpected governor startup receipt")
        with RouteLink(("127.0.0.1",int(fields[1])),run_id,"raised_offset","adaptive") as link:
            exercise(link,producer)
    finally:
        if producer.poll() is None:
            producer.terminate()
            producer.wait(timeout=2)
        producer.stdout.close()


if __name__=="__main__":
    main()

