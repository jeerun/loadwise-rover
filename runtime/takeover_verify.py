"""Rebuild the offline native takeover audit from saved world, physics and stdio records."""
import argparse
from itertools import combinations
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gazebo_bridge.takeover_compare import describe, load, make_pair, prefix, read, require, sha


def save(path, value):
    data = (json.dumps(value, indent=2, allow_nan=False) + "\n").encode()
    if path.exists():
        require(path.read_bytes() == data, f"Existing audit at {path.name} differs from current inputs")
    else:
        path.write_bytes(data)


def verify(folder, search):
    pair_file = folder / "pair.json"
    primary = make_pair(folder / "earlier_1", folder / "later_1", folder / "earlier_2",
                        folder / "later_2", pair_file, search)
    save(pair_file, primary)
    cases = {}
    results = []
    checks = []
    repeat_checks = {}
    selections = read(search)["selection"]
    first, last = selections["earlier_tick"], selections["later_tick"]
    require(last == first + 2, "This audit expects a single measured intervening tick")
    for role, tick, outcome in (("earlier", first, "docked"), ("middle", first+1, "line_crossing"),
                                ("later", last, "rollover")):
        group = [load(folder / (role + "_" + str(rep))) for rep in (1, 2)]
        cases[role] = group
        for trial in group:
            mission = trial["mission"]
            require(mission["producer"] == "qnx-lockstep" and mission["activation_observed"]
                    and mission["outcome"] == outcome and mission["activation_tick"] == tick,
                    "Native physical outcome or intervention differs from the recorded case")
            facts = describe(trial, folder)
            fields = ("speed_mps", "clearance_m", "cross_track_m", "roll_deg", "pitch_deg")
            facts["terminal_observations"] = {k: mission["terminal"][k] for k in fields}
            results.append(facts)
        a, b = group
        repeat_checks[role] = {key: a[key] == b[key] for key in ("records", "trace", "frames")}
    for role_a, role_b in combinations(cases, 2):
        for rep, (a, b) in enumerate(zip(cases[role_a], cases[role_b]), 1):
            report = prefix(a, b)
            require(report["verified"], "Physical or command prefix mismatch")
            checks.append(dict(earlier=role_a, later=role_b, repeat=rep, audit=report))
    require(len({r["run_id"] for r in results}) == 6 and
            len({r["native"]["controller_sha256"] for r in results}) == 1,
            "Six distinct native sessions and one common executable required")
    result = dict(schema="loadwise-takeover-native-three/1", verified=True,
                  pair_sha256=sha(pair_file), search_sha256=sha(search),
                  joined_native_replies=sum(r["native"]["joined_decisions"] for r in results),
                  cases=results, pairwise_prefixes=checks, whole_trajectory_exact_repeats=repeat_checks,
                  interpretation="One declared raised/offset load and simulated route. "
                                 "Adaptive takeover is tick-scheduled; physical time advances only after replies. "
                                 "Tolerances and terminal predicates are fixed in the experiment plan.")
    save(folder / "three-outcomes.json", result)
    return result


if __name__ == "__main__":
    argument = argparse.ArgumentParser(description=__doc__)
    argument.add_argument("--folder", type=Path, default=ROOT / "results/takeover-native")
    argument.add_argument("--search", type=Path, default=ROOT / "results/takeover/search.json")
    args = argument.parse_args()
    saved = verify(args.folder, args.search)
    print(f"Verified {len(saved['cases'])} native runs, {saved['joined_native_replies']} matched replies, "
          f"{len(saved['pairwise_prefixes'])} pairwise common-prefix checks.")
