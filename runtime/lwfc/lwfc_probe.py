"""LWFC1 probe: a short, scripted conversation with an LWFC controller (lwfc_gw on the QNX guest, or the host stand-in).

It is not the plant. The five vehicles stand still at their home nodes and the cells report a closed door, a lift at
home and a running belt. The probe pairs (HELLO/READY), sends VOBS and COBS every 100 ms, sends ESTOP and RESUME as OP
frames, sends forged frames that must be dropped, and prints what came back:

    python runtime/lwfc/lwfc_probe.py --host <controller address> --port 47210 --run-id <run> [--seconds 6]

Exit 0 when the controller answered READY, every vehicle got a VCMD, every cell a CCMD, STATUS arrived, ESTOP was
ACCEPTED and set every vehicle to STOP, RESUME was ACCEPTED, and no forged frame got a reply. Round trips are measured
on this host's monotonic clock only; controller_ms in STATUS is the controller's clock and is never compared with it.
Python standard library only.
"""
import argparse
import re
import socket
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SITE = ROOT / "include/lwfc/site_model.inc"
SENSORS = {"door_f": "CLOSED", "lift_w": "HOME", "conveyor_b": "RUNNING"}


def site_model():
    text = SITE.read_text(encoding="utf-8")

    def block(name):
        m = re.search(r"constexpr \w+ %s\[\]=\{\n(.*?)\n\};" % name, text, re.S)
        return re.findall(r"\{(.*?)\},?$", m.group(1), re.M)

    nodes = [(a.strip('"'), float(x), float(y)) for a, x, y in (r.split(",") for r in block("nodes"))]
    dests = [(a.strip('"'), int(n)) for a, n, _ in (r.split(",") for r in block("destinations"))]
    fleet = [(a.strip('"'), int(home)) for a, _, home, _ in (r.split(",") for r in block("fleet"))]
    site16 = re.search(r'site_sha256_16\[\]="([0-9a-f]{16})"', text).group(1)
    homes = {vid: nodes[dests[home][1]] for vid, home in fleet}
    return homes, site16


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--host", required=True)
    ap.add_argument("--port", type=int, default=47210)
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--seconds", type=float, default=6.0)
    args = ap.parse_args()
    homes, site16 = site_model()
    run = args.run_id
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(0.005)
    dest = (args.host, args.port)
    seq = [0]
    sent_at = {}
    rtt_ms, frames, counts = [], [], {}
    last_vcmd, last_ccmd, opacks, status = {}, {}, [], []
    forged = set()

    def send(text, track=True):
        sock.sendto(text.encode("ascii"), dest)
        if track:
            sent_at[seq[0]] = time.monotonic()

    def next_seq():
        seq[0] += 1
        return seq[0]

    def drain(until):
        while time.monotonic() < until:
            try:
                data, _ = sock.recvfrom(2048)
            except (socket.timeout, TimeoutError, BlockingIOError, ConnectionResetError):
                continue
            line = data.decode("ascii", "replace")
            f = line.split()
            if len(f) < 3 or f[0] != "LWFC1":
                continue
            kind = f[1]
            counts[kind] = counts.get(kind, 0) + 1
            frames.append(line)
            if kind in ("VCMD", "CCMD", "OPACK") and f[3].isdigit():
                s = int(f[3])
                if s in forged:
                    counts["REPLY_TO_FORGED"] = counts.get("REPLY_TO_FORGED", 0) + 1
                if s in sent_at:
                    rtt_ms.append((time.monotonic() - sent_at.pop(s)) * 1000)
            if kind == "VCMD":
                last_vcmd[f[4]] = (f[5], f[9])
            elif kind == "CCMD":
                last_ccmd[f[4]] = (f[5], f[7])
            elif kind == "OPACK":
                opacks.append((int(f[3]), f[4], f[5]))
            elif kind == "STATUS":
                status.append(f[3:])

    # Pairing.
    ready = None
    deadline = time.monotonic() + 5
    while ready is None and time.monotonic() < deadline:
        send("LWFC1 HELLO %s %s" % (run, site16), track=False)
        end = time.monotonic() + 0.5
        while time.monotonic() < end and ready is None:
            drain(time.monotonic() + 0.05)
            ready = next((l for l in frames if l.startswith("LWFC1 READY %s " % run)), None)
    if ready is None:
        print("PROBE FAIL: no READY from the controller")
        return 1

    def report_all():
        for vid, (key, x, y) in homes.items():
            send("LWFC1 VOBS %s %d %s %s - 0 %.3f %.3f 0 0 - IDLE" % (run, next_seq(), vid, key, x, y))
        for cell, sensor in SENSORS.items():
            send("LWFC1 COBS %s %d %s %s 0 0" % (run, next_seq(), cell, sensor))

    t0 = time.monotonic()
    estop_seq = resume_seq = None
    stop_seen_after_estop = set()
    while time.monotonic() - t0 < args.seconds:
        tick = time.monotonic()
        report_all()
        el = tick - t0
        if estop_seq is None and el >= args.seconds * 0.35:
            estop_seq = next_seq()
            send("LWFC1 OP %s %d ESTOP" % (run, estop_seq))
        if resume_seq is None and el >= args.seconds * 0.65:
            resume_seq = next_seq()
            send("LWFC1 OP %s %d RESUME" % (run, resume_seq))
        if 0.5 < el and not forged:
            # Forged: a replayed sequence number (seq 1 was answered long ago), an unknown run and an unpaired sender;
            # none may be answered.
            forged.add(1)
            send("LWFC1 VOBS %s 1 CV1 %s - 0 %.3f %.3f 0 0 - IDLE" % ((run,) + homes["CV1"]), track=False)
            forged.add(next_seq())
            send("LWFC1 VOBS other-run %d CV1 %s - 0 %.3f %.3f 0 0 - IDLE" % ((seq[0],) + homes["CV1"]), track=False)
            other = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            other.settimeout(0.05)
            other.sendto(("LWFC1 COBS %s %d door_f OPEN 0 0" % (run, next_seq())).encode("ascii"), dest)
            forged.add(seq[0])
            try:
                other.recvfrom(2048)
                counts["REPLY_TO_FORGED"] = counts.get("REPLY_TO_FORGED", 0) + 1
            except (socket.timeout, TimeoutError, BlockingIOError, ConnectionResetError):
                pass
            other.close()
        drain(tick + 0.1)
        if estop_seq is not None and (resume_seq is None):
            for vid, (motion, _reason) in last_vcmd.items():
                if motion == "STOP":
                    stop_seen_after_estop.add(vid)
    drain(time.monotonic() + 0.3)

    acks = {s: (a, r) for s, a, r in opacks}
    checks = {
        "ready": ready is not None,
        "vcmd_every_vehicle": set(last_vcmd) == set(homes),
        "ccmd_every_cell": set(last_ccmd) == set(SENSORS),
        "status": bool(status),
        "estop_accepted": acks.get(estop_seq, ("", ""))[0] == "ACCEPTED",
        "stop_after_estop": stop_seen_after_estop == set(homes),
        "resume_accepted": acks.get(resume_seq, ("", ""))[0] == "ACCEPTED",
        "forged_unanswered": counts.get("REPLY_TO_FORGED", 0) == 0,
    }
    print("PROBE %s run=%s controller_pid=%s" % ("PASS" if all(checks.values()) else "FAIL", run, ready.split()[3]))
    print("checks", " ".join("%s=%d" % (k, v) for k, v in checks.items()))
    print("frames", " ".join("%s=%d" % kv for kv in sorted(counts.items())))
    print("last_vcmd", " ".join("%s:%s/%s" % (k, m, r) for k, (m, r) in sorted(last_vcmd.items())))
    print("last_ccmd", " ".join("%s:%s/%s" % (k, c, r) for k, (c, r) in sorted(last_ccmd.items())))
    if status:
        s = status[-1]
        print("status controller_ms=%s traffic_pid=%s ticks=%s estop=%s (controller clock)" % tuple(s[:4]))
    if rtt_ms:
        q = statistics.quantiles(rtt_ms, n=20) if len(rtt_ms) >= 20 else [max(rtt_ms)] * 19
        print("host_round_trip_ms n=%d p50=%.2f p95=%.2f max=%.2f (host monotonic clock)" %
              (len(rtt_ms), statistics.median(rtt_ms), q[18], max(rtt_ms)))
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
