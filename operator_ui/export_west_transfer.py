"""Build the offline West receiving evidence viewer from both audited guest journals."""
import argparse
import gzip
import json
from pathlib import Path

from runtime.check_west_freight import review

ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / "results/endurance-v2/west-freight-transfer"
PAGE = ROOT / "submission/West-Transfer.html"


def render():
    report = review(RUN)
    if report != json.loads((RUN / "report.json").read_bytes()):
        raise ValueError("West transfer summary differs from the operational journals")
    native = json.loads((RUN / "native.json").read_bytes())
    for name, case in report["cases"].items():
        journal = RUN / native["journals"][name]["file"]
        selected = {e["seq"] for e in case["events"].values()}
        selected.update(stop["seq"] for stop in case["gear_stops"])
        series = []
        with gzip.open(journal, "rt", encoding="ascii") as file:
            for line in file:
                row = json.loads(line)
                seq = row["seq"]
                if (seq - 1) % 10 and seq not in selected:
                    continue
                obs, cmd = row["pt"]
                cmd = cmd.split()
                s, speed = row["pt_state"]
                series.append([seq, int(cmd[7]), round(speed, 6), round(s, 5), cmd[5],
                               bool(int(obs.split()[8])), row.get("b", [None, ""])[1].split()[9:10]])
        case["series"] = series
    report["step_s"] = native["spec"]["controls"]["step_s"]
    template = (ROOT / "operator_ui/static/west_transfer.html").read_text("utf-8")
    return template.replace("@@DATA@@", json.dumps(report, separators=(",", ":"),
                                                      allow_nan=False).replace("<", "\\u003c")).encode()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--check", action="store_true")
    args = cli.parse_args()
    data = render()
    if args.check:
        if PAGE.read_bytes() != data:
            raise SystemExit("Regenerate West-Transfer.html")
    else:
        PAGE.write_bytes(data)
    print(PAGE.name, len(data), "bytes")
