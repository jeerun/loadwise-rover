"""Count the VOBS values of a retained LWFC run whose journal copy differs from the correctly rounded parse of the wire.

The plant sends each vehicle observation as decimal text (LWFC1 VOBS, at most 4 decimals). lwfc_traffic journals the
values it parsed (`I VOBS`, printed with %.17g). Builds before 4679ab2 parsed them with the guest's strtod(), which
the QNX 8.0 guest does not round correctly (results/lwfc/pilots/README.md, dev-08da4e and dev-2021d3).

Two independent counts, both read only the retained files of the run folder:
- wire: each journal `I VOBS` record is matched, in order, to the next VOBS frame the plant sent (frames.ndjson.gz,
  dir tx) with the same vehicle, node, edge, load and task state and the same values to 1e-12; progress, x, y and speed
  (the journal holds no yaw) are compared with Python's float() of the wire strings, which is correctly rounded;
- text: without the wire, a journal value counts when it is not the nearest double of its own 4-decimal rounding.
Every differing value is also measured in ULPs of the wire value.

usage: python results/lwfc/vobs_rounding.py results/lwfc/pilots/dev-08da4e [--expect 215]
"""
import argparse
from collections import Counter
import gzip
import json
import math
from pathlib import Path
import sys

FIELDS = ("progress", "x", "y", "speed")


def journal_records(folder):
    paths = sorted((folder / "controller" / "guest").glob("*.journal.gz"))
    if not paths:
        raise SystemExit(f"{folder}: no controller/guest/*.journal.gz")
    with gzip.open(paths[0], "rt", encoding="ascii", newline="") as f:
        lines = [l for l in f.read().splitlines() if " I VOBS " in l]
    out = []
    for line in lines:
        body = line[:line.rfind(" *")].split(" ")
        k = body.index("VOBS")
        veh, node, edge, progress, x, y, speed, load, task = body[k + 1:k + 10]
        out.append(((veh, node, edge, load, task), (progress, x, y, speed)))
    return out


def wire_frames(folder):
    out = []
    with gzip.open(folder / "frames.ndjson.gz", "rt", encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            r = json.loads(line)
            if r.get("dir") == "tx" and r["f"].startswith("LWFC1 VOBS "):
                w = r["f"].split(" ")
                # LWFC1 VOBS run seq veh node edge progress x y yaw speed load task
                out.append(((w[4], w[5], w[6], w[12], w[13]), (w[7], w[8], w[9], w[11])))
    return out


def same(a, b):
    return all(math.isclose(float(p), float(q), rel_tol=1e-12, abs_tol=1e-12) for p, q in zip(a, b))


def count(folder):
    journal, wire = journal_records(folder), wire_frames(folder)
    by_field, ulps, records_with_difference, unmatched, i = Counter(), Counter(), 0, 0, 0
    for key, values in journal:
        j = i
        while j < len(wire) and not (wire[j][0] == key and same(wire[j][1], values)):
            j += 1
        if j == len(wire):
            unmatched += 1
            continue
        differs = False
        for name, jtext, wtext in zip(FIELDS, values, wire[j][1]):
            jv, wv = float(jtext), float(wtext)
            if jv != wv:
                by_field[name] += 1
                ulps[abs(jv - wv) / math.ulp(wv)] += 1
                differs = True
        records_with_difference += differs
        i = j + 1
    text = Counter(name for _, values in journal for name, t in zip(FIELDS, values) if float("%.4f" % float(t)) != float(t))
    return dict(run=folder.name, journal_vobs_records=len(journal), wire_vobs_frames_sent=len(wire),
                values_compared=len(FIELDS) * (len(journal) - unmatched), unmatched_records=unmatched,
                wire_count=sum(by_field.values()), wire_by_field=dict(sorted(by_field.items())),
                records_with_difference=records_with_difference,
                ulp_distances={("%g" % k): v for k, v in sorted(ulps.items())},
                text_count=sum(text.values()), text_by_field=dict(sorted(text.items())))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--expect", type=int, help="fail unless both counts equal this number")
    args = parser.parse_args(argv)
    result = count(args.folder)
    print(json.dumps(result))
    if result["unmatched_records"]:
        print("FAIL: journal records without a matching wire frame", file=sys.stderr)
        return 1
    if args.expect is not None and not (result["wire_count"] == result["text_count"] == args.expect):
        print(f"FAIL: expected {args.expect}, wire count {result['wire_count']}, text count {result['text_count']}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
