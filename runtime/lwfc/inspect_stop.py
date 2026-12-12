"""Show the gap between a QNX traffic fault, expiry and the host's first stationary observation.

Run python -m runtime.lwfc.inspect_stop --check from a full checkout.
Only the four registered host-side files are used. All times are relative to shift start on the host.
"""
import argparse
import hashlib
import json
from pathlib import Path

from runtime.lwfc.check_lwfc import parse_frame, read_lines

ROOT = Path(__file__).resolve().parents[2] / "results/lwfc"
RUN = "shift-f-traffic-kill-20261201t130124z"
REGISTER = "a786a029c9a8ee6ce09d2698b18d694a3fb41c076ad064b1b2d81a357099cc3d"
CHART = ROOT / "web/cv2-stop.svg"
NS_MS = 1_000_000


def require(ok, message):
    if not ok:
        raise ValueError(message)


def trace(root=ROOT):
    registry = (root / "registered-runs.sha256").read_bytes()
    require(hashlib.sha256(registry).hexdigest() == REGISTER, "Register differs from the reviewed study")
    digests = {p: h for h, p in (line.split("  ", 1) for line in registry.decode().splitlines())}
    folder = root / RUN
    for name in ("actions.ndjson", "frames.ndjson.gz", "plant.ndjson.gz", "check.json"):
        require(hashlib.sha256((folder / name).read_bytes()).hexdigest() == digests[f"{RUN}/{name}"],
                f"Registered bytes changed in {name}")
    check = json.loads((folder / "check.json").read_bytes())
    require(check["run_id"] == RUN and check["mode"] == "qnx-guest", "Unexpected run")
    checks = check["checks"]
    require(all(checks[k]["ok"] for k in ("registration", "wire_vs_journal", "plant_replay", "fault")),
            "Inconsistent source verdicts")
    actions = (folder / "actions.ndjson").read_text(encoding="utf-8").splitlines()
    action, = [a for a in map(json.loads, actions) if a["kind"] == "fault"]
    require((action["process"], action["signal"], action["exit"]) == ("lwfc_traffic", "KILL", 0),
            "Unexpected fault")
    sent = action["sent_ns"]
    replies = []
    for packet in read_lines(folder / "frames.ndjson.gz"):
        if packet["dir"] != "rx" or packet["ch"] != "main":
            continue
        frame = parse_frame(packet["f"])
        if frame and frame["type"] == "VCMD" and frame["veh"] == "CV2":
            require(frame["run"] == RUN and (not replies or replies[-1]["ns"] < packet["ns"]),
                    "Out-of-order or unrelated command")
            replies.append(dict(frame, ns=packet["ns"], raw=packet["f"]))
    last = next(r for r in reversed(replies) if r["ns"] < sent)
    hold = next(r for r in replies if r["ns"] >= sent)
    resume = next(r for r in replies if r["ns"] > hold["ns"] and r["motion"] == "GO")
    require((last["motion"], hold["motion"]) == ("GO", "HOLD"), "Unexpected command sequence")
    expiry = last["ns"] + last["valid_ms"] * NS_MS
    require(sent < expiry < hold["ns"], "No gap between authority expiry and next command")

    fleet = {}
    for row in read_lines(folder / "plant.ndjson.gz"):
        if row["kind"] == "veh" and 24_800 <= row["t"] <= 26_800:
            vehicles = fleet.setdefault(row["t"], {})
            require(row["id"] not in vehicles, "Duplicate vehicle observation")
            vehicles[row["id"]] = row
    require(list(fleet) == list(range(24_800, 26_801, 100)), "Missing or reordered observation")
    samples = []
    for ms, vehicles in fleet.items():
        require(set(vehicles) == {"CV1", "CV2", "FL1", "FL2", "SC1"}, "Incomplete fleet")
        require(all(v["v"] == 0 for name, v in vehicles.items() if name != "CV2"), "Another vehicle moved")
        row = vehicles["CV2"]
        reply = next(r for r in reversed(replies) if r["ns"] <= ms * NS_MS)
        require(all(reply[k] == row[k] for k in ("motion", "reason", "version")), "Command mismatch")
        remaining = reply["ns"] + (reply["valid_ms"] - ms) * NS_MS
        # Host log rounds remaining authority to the nearest microsecond.
        require(abs(remaining - round(row["lease_ms"] * NS_MS)) <= 500, "Lease mismatch")
        samples.append((ms, row["v"], reply["seq"]))
    rest = next(ms for ms, v, _ in samples if ms * NS_MS > sent and v == 0)
    observed = checks["fault"]["expect"]["fleet_stationary_within_ms"]
    require(abs(rest - sent / NS_MS - observed["measured_ms"]) < 1e-7, "Stop disagrees with the trial")
    require(hold["ns"] < rest * NS_MS < resume["ns"], "Unexpected restart order")
    require(any(expiry < ms * NS_MS < hold["ns"] and 0 < v < last["limit"] and seq == last["seq"]
                for ms, v, seq in samples), "No deceleration observed in the command gap")
    return sent, expiry, last, hold, rest, resume, samples


def render(data):
    sent, expiry, _, hold, rest, resume, samples = data

    def x(ms):
        return 82 + 894 * (ms - samples[0][0]) / (samples[-1][0] - samples[0][0])

    def y(speed):
        return 262 - 120 * speed

    gap, end = x(expiry / NS_MS), x(hold["ns"] / NS_MS)
    mint, gold, paper, dim = "#60e4cc", "#ffc184", "#f3f7fc", "#afc3d3"
    elapsed = (rest - sent / NS_MS) / 1000
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1040" height="346" viewBox="0 0 1040 346" '
        'role="img" aria-labelledby="name description">',
        '<title id="name">CV2 speed during the registered traffic manager fault</title>',
        f'<desc id="description">Speed fell before the next reply. All five vehicles were stationary at '
        f'{rest / 1000:.2f} seconds. The host sampled every 100 milliseconds.</desc>',
        '<rect width="1040" height="346" rx="14" fill="#101e2a"/>',
        '<g font-family="Arial, Helvetica, sans-serif">',
    ]

    def label(px, py, text, fill=dim, size=17, align="middle", weight=400):
        svg.append(f'<text x="{px:.2f}" y="{py}" text-anchor="{align}" fill="{fill}" '
                   f'font-size="{size}" font-weight="{weight}">{text}</text>')

    label(30, 40, "CV2 speed (m/s)", paper, 24, "start", 700)
    label(1010, 40, f"{elapsed:.3f} s from kill request to first observed stop", mint, 22, "end", 700)
    svg.append(f'<rect x="{gap:.2f}" y="94" width="{end-gap:.2f}" height="168" fill="#46362b"/>')
    for level in (0, 0.4, 0.8, 1.2):
        svg.append(f'<path d="M82 {y(level):.0f}h894" stroke="#415261"/>')
        label(64, int(y(level)) + 6, f"{level:.1f}", align="end")
    for ms, _, _ in samples[::4]:
        label(x(ms), 292, f"{ms/1000:.1f}")
    for px, caption, color in (
        (x(sent / NS_MS), "Kill request", paper),
        (gap, "GO expires", gold),
        (end, f'HOLD #{hold["seq"]}', paper),
        (x(resume["ns"] / NS_MS), f'GO #{resume["seq"]}', mint),
    ):
        label(px, 81, caption, color, 18, weight=700)
        svg.append(f'<path d="M{px:.2f} 90V262" stroke="{color}" stroke-dasharray="4 5"/>')
    points = " ".join(f"{x(t):.2f},{y(v):.2f}" for t, v, _ in samples)
    svg.append(f'<polyline points="{points}" fill="none" stroke="{mint}" stroke-width="3.5"/>')
    for ms, speed, _ in samples:
        cx, cy = x(ms), y(speed)
        color = gold if gap < cx < end else mint
        svg.append(f'<circle cx="{cx:.2f}" cy="{cy:.2f}" r="5" fill="{color}" stroke="#101e2a" stroke-width="2"/>')
    label((gap + end) / 2, 111, "No valid lease", gold, 17, weight=700)
    stop_x = x(rest)
    label(stop_x, 194, "Fleet at rest", paper, 17, weight=700)
    label(stop_x, 233, f"{rest / 1000:.2f} s")
    svg.append(f'<path d="M{stop_x:.2f} 239v13" stroke="{paper}"/>')
    svg.append(f'<circle cx="{stop_x:.2f}" cy="262" r="9" fill="none" stroke="{paper}" stroke-width="2"/>')
    label(30, 327, "Shift F   /   Host model   /   100 ms samples", align="start")
    label(1010, 327, "Host time since shift start (s)", align="end")
    return "\n".join([*svg, "</g>", "</svg>", ""])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--write", action="store_true", help="Rebuild the SVG from the registered files")
    mode.add_argument("--check", action="store_true", help="Verify the committed chart (default)")
    args = parser.parse_args()
    data = trace()
    chart = render(data)
    if args.write:
        CHART.write_bytes(chart.encode())
    require(CHART.read_text(encoding="utf-8") == chart, "Chart differs from the registered records")
    sent, expiry, last, hold, rest, resume, samples = data
    for reply in (last, hold, resume):
        print(f'{reply["ns"] / 1e9:.7f} s  {reply["raw"]}')
    print(f"Request {sent / 1e9:.7f} s, expiry {expiry / 1e9:.7f} s, first stationary sample {rest / 1000:.2f} s")
    print(f"PASS. {len(samples)} CV2 observations checked against received commands.")


if __name__ == "__main__":
    main()
