"""Generate a full-size synthetic shift and independently check the browser's CSV reports.

    python -m operator_ui.check_aisle_capacity --out build/shift-295
    python -m operator_ui.check_aisle_capacity --out build/shift-check --page build/Aisle-Planner.html

    python -m operator_ui.check_aisle_capacity --check

The first command only needs Python. The second uses Playwright with Chromium and WebKit.
No network, guest, robot or customer input is needed. Use a new output directory for each run.
"""

import argparse
import csv
from decimal import Decimal
import hashlib
import heapq
import itertools
import json
from pathlib import Path
import random
import subprocess


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def metres(mm):
    return str(Decimal(mm) / 1000)


def millimetres(value):
    mm = Decimal(value) * 1000
    require(mm == int(mm), "Non-integral millimetres in fixture result")
    return int(mm)


def generate(folder):
    # Six departments joined by cross aisles. Include labels that exercise UTF-8 CSV import.
    rng = random.Random(3183)
    areas = ["Storage", "接收区", "รับสินค้า", "Emballage", "Usinage", "Dispatch"]
    stops = [f"{area} {i:02d}" for area in areas for i in range(1, 9)]
    pairs = [(i, i + 1) for i in range(48) if i % 8 != 7] + [(i, i + 8) for i in range(40)]
    pairs += rng.sample([(i, i + 9) for i in range(40) if i % 8 != 7], 14)
    aisles = [["from", "to", "length_m", "width_m"]]
    for a, b in pairs:
        length = {1: 6000, 8: 8000, 9: 10000}[b - a] + rng.choice([0, 0, 100, 250, 500])
        width = rng.choice([1460, 1630, 1780, 1950, 2160, 2430, 2520])
        aisles.append([stops[a], stops[b], metres(length), metres(width)])

    jobs = [["from", "to", "trips", "loaded_width_m", "gap_m"]]
    for i in range(24):
        a, b = rng.sample(stops, 2)
        gap = rng.choice([120, 150, 200])
        needed = [1300, 1420, 1460, 1620, 1630, 1780, 1950, 2220][i % 8]
        jobs.append([a, b, rng.randint(1, 24), metres(needed - gap * 2), metres(gap)])
    require(len(set(pairs)) == 96 and sum(row[2] for row in jobs[1:]) == 295, "Fixture changed")
    folder.mkdir(parents=True)
    for filename, rows in (("Aisles.csv", aisles), ("Jobs.csv", jobs)):
        with (folder / filename).open("x", encoding="utf-8-sig", newline="") as f:
            csv.writer(f, quoting=csv.QUOTE_ALL, lineterminator="\n").writerows(rows)


def rows(path):
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def shortest(graph, job, blocked):
    """Heap Dijkstra with integer lengths and full loaded clearances, independent of WASM."""
    start, end, _, required = job
    found = set()
    queue = [(0, start)]
    while queue:
        cost, point = heapq.heappop(queue)
        if point == end:
            return cost
        if point not in found:
            found.add(point)
            for dest, (distance, opening, lane) in graph[point].items():
                if lane not in blocked and opening >= required and dest not in found:
                    heapq.heappush(queue, (cost + distance, dest))
    return None


def check_job(graph, blocked, job, row, distance):
    start, end, trips, needed = job
    require((row["from"], row["to"], int(row["one_way_trips"])) == (start, end, trips), "Job mismatch")
    require(row["matching_qnx_run"] == row["matching_qnx_seq"] == "", "Unexpected QNX attribution")
    require(millimetres(row["loaded_width_m"]) + 2 * millimetres(row["required_gap_per_side_m"]) == needed,
            "Reported width or gap changed")
    if distance is None:
        require(int(row["trips_held"]) == trips and row["scenario_m_per_trip"] == row["scenario_m_for_job"] == ""
                and row["scenario_result"] != "ADMITTED" and not row["path"], "Held job treated as routed")
        return
    require(row["scenario_result"] == "ADMITTED" and int(row["trips_held"]) == 0, "Missing route")
    require(millimetres(row["scenario_m_per_trip"]) == distance
            and millimetres(row["scenario_m_for_job"]) == trips * distance, "Distance mismatch")
    path = row["path"].split(" → ")
    require(path[0] == start and path[-1] == end and len(set(path)) == len(path), "Path endpoints or loop")
    total = 0
    for a, b in itertools.pairwise(path):
        length, width, lane = graph[a][b]
        require(width >= needed and lane not in blocked, f"Blocked or narrow lane {lane}")
        total += length
    require(total == distance, "Path is not shortest")


def check_scenario(path, step, graph, lanes, jobs, blocked, kernel):
    plan = json.loads((path / f"plan{step}.json").read_bytes())
    report = rows(path / f"report{step}.csv")
    stress = rows(path / f"closure{step}.csv")
    require(plan["kernel"] == kernel and plan["blocked"] == blocked and len(report) == len(jobs),
            "Plan changed on export")
    require(all(row["kernel_sha256"] == kernel for row in report + stress), "Kernel mismatch")
    allowed = set(lanes).difference(blocked)
    require(len(stress) == len(allowed) and {row["aisle_id"] for row in stress} == allowed,
            "Incomplete closure comparison")
    base = [shortest(graph, job, blocked) for job in jobs]
    routed = held = total = 0
    for job, row, dist in zip(jobs, report, base):
        check_job(graph, blocked, job, row, dist)
        if dist is None:
            held += job[2]
        else:
            routed += job[2]
            total += dist * job[2]

    # Recalculate every job for every candidate, including jobs outside the displayed route.
    ranking = []
    for row in stress:
        lane = row["aisle_id"]
        require(row["additional_closure"] == lanes[lane], f"Wrong endpoints for {lane}")
        require(int(row["currently_held"]) == held and int(row["current_trips_with_route"]) == routed,
                f"Wrong baseline for {lane}")
        stopped = longer = extra = 0
        affected = []
        for index, (job, before) in enumerate(zip(jobs, base), 1):
            after = shortest(graph, job, [*blocked, lane])
            if before == after:
                continue
            require(before is not None and (after is None or before < after), "Impossible distance decrease")
            affected.append(str(index))
            if after is None:
                stopped += job[2]
            else:
                longer += job[2]
                extra += (after - before) * job[2]
        require(int(row["new_holds"]) == stopped and int(row["trips_with_longer_route"]) == longer
                and row["affected_job_numbers"] == " | ".join(affected)
                and millimetres(row["extra_m_on_routable_trips"]) == extra, f"Closure impact mismatch for {lane}")
        ranking.append((stopped, extra, longer))
    require(ranking == sorted(ranking, reverse=True), "Wrong closure ranking")
    result = dict(closed=blocked.copy(), routable=routed, held=held, metres=metres(total),
                  checks=(1 + len(stress)) * len(jobs),
                  hashes={item: sha(path / f"{item}{step}.csv") for item in ("report", "closure")})
    return result, stress[0]["aisle_id"]


def verify(folder):
    lanes, graph = {}, {}
    for i, edge in enumerate(rows(folder / "Aisles.csv"), 1):
        a, b, key = edge["from"], edge["to"], f"L{i}"
        lanes[key] = f"{a} – {b}"
        value = millimetres(edge["length_m"]), millimetres(edge["width_m"]), key
        graph.setdefault(a, {})[b] = value
        graph.setdefault(b, {})[a] = value
    jobs = [(r["from"], r["to"], int(r["trips"]), millimetres(r["loaded_width_m"]) + 2 * millimetres(r["gap_m"]))
            for r in rows(folder / "Jobs.csv")]
    require((len(graph), len(lanes), len(jobs)) == (48, 96, 24), "Fixture does not exercise the limits")
    kernel = sha(Path(__file__).parent / "static/aisles/route.wasm")
    outputs = []
    for engine in ("chromium", "webkit"):
        source = folder / engine
        results, blocked = [], []
        for step in range(3):
            result, first = check_scenario(source, step, graph, lanes, jobs, blocked, kernel)
            results.append(result)
            blocked.append(first)
        screen = json.loads((source / "browser.json").read_bytes())["rows"]
        require(len(screen) == len(results), "Missing screen readings")
        for step, (row, result) in enumerate(zip(screen, results)):
            require(row["step"] == step and row["feasible"] == f"{result['routable']} / 295"
                    and int(row["held"]) == result["held"]
                    and row["planned"] == f"{Decimal(result['metres']):,.2f} m", "Screen and CSV disagree")
        require(sha(source / "report2.csv") == sha(source / "reopened.csv"), "Reopened CSV changed")
        outputs.append(results)
    require(outputs[0] == outputs[1], "Different browser results")
    return outputs[0]


def check_review(folder, page):
    """Verify the saved synthetic handoff without starting a browser or a VM."""
    current = hashlib.sha256(page).hexdigest()

    def record(name):
        return json.loads((folder / name).read_bytes())

    capacity = record("capacity.json")
    baseline = json.loads((folder.parent / "audit.json").read_bytes())
    require(capacity["page"] == current, "Capacity check needs the current page")
    # This release only adds a log. Preserve every route, distance and closure
    # digest from the original 295-trip exercise, independently of browser version.
    for name in ("files", "sample_plan", "scenarios"):
        require(capacity[name] == baseline[name], f"Reference shift changed in {name}")
    for name, digest in capacity["files"].items():
        require(sha(folder.parent / name) == digest, "Reference inputs changed")
    require(sha(folder.parent / "Warehouse-24.json") == capacity["sample_plan"], "Reference plan changed")

    review = record("Survey.json")
    plan = review["plan"]
    # Reconstruct this fixture's two bindings from its actual exports.
    snapshot = hashlib.sha256((json.dumps(plan, ensure_ascii=False, indent=2) + "\n").encode()).hexdigest()
    report = sha(folder / "Planning.csv")
    require(review["schema"] == "loadwise-shift-review/1" and review["practice"] is False
            and snapshot == review["plan_sha256"] and report == review["report_sha256"],
            "Review belongs to a different plan or report")
    actual = rows(folder / "Tally.csv")
    planned = rows(folder / "Planning.csv")
    require(len(actual) == len(planned) == len(plan["jobs"]) == len(review["counts"]) == 3, "Missing job")
    total = [0] * 4
    for n, (entry, scenario, job, data) in enumerate(zip(actual, planned, plan["jobs"], review["counts"]), 1):
        require(entry["job"] == scenario["job"] == str(n) and entry["snapshot_sha256"] == snapshot
                and entry["plan_sha256"] == report and entry["source"] == "Entered by reviewer"
                and int(entry["trips"]) == int(scenario["one_way_trips"]) == job["trips"]
                and entry["plan_result"] == scenario["scenario_result"]
                and all(entry[k] == scenario[k] for k in ("from", "to", "path", "shift_name", "closed_aisles",
                                                          "profile", "loaded_width_m"))
                and entry["gap_m"] == scenario["required_gap_per_side_m"]
                and not scenario["matching_qnx_run"] and not scenario["matching_qnx_seq"],
                f"Wrong context for job {n}")
        require([entry[k] for k in ("completed", "held", "reason")] == data, f"Wrong tally for job {n}")
        done, held = (int(v or 0) for v in data[:2])
        missing = job["trips"] - done - held
        exceptions = held if scenario["scenario_result"] == "ADMITTED" else done
        require(min(done, held, missing) >= 0 and int(entry["unreported"]) == missing
                and int(entry["to_review"]) == exceptions, f"Invalid counts for job {n}")
        total = [a+b for a, b in zip(total, (done, held, missing, exceptions))]
    require(total == [4, 5, 1, 1], "Synthetic tally changed")

    browser_runs = []
    for engine in ("chromium", "webkit"):
        receipt = record(engine + ".json")
        require(receipt["browser"] == engine and receipt["page"] == current and receipt["version"]
                and receipt["traffic"] == [] and receipt["errors"] == [], f"Stale or failed {engine} check")
        cases = receipt["cases"]
        require([x["width"] for x in cases if not x.get("offline")] == [1440, 390, 320]
                and sum(bool(x.get("offline")) for x in cases) == 1, "Check viewports and offline coverage")
        for case in cases:
            require(case["practice"] == [9, 3, 1, 1], "Wrong practice totals")
            if case.get("offline"):
                require(case["rows"] == 24 and case["large"] == [244, 51, 0, 0], "Wrong 24-job tally")
            else:
                require(case["custom"] == total and case["rejected"] >= 10
                        and case["review"] == sha(folder / "Survey.json")
                        and case["report"] == sha(folder / "Tally.csv"), f"Missing {engine} handoff check")
        browser_runs.append((receipt["offline"], cases))
    require(browser_runs[0] == browser_runs[1], "Review output differs between browsers")
    print("PASS", current, "browser reports and synthetic handoff match")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path, help="new folder for synthetic inputs and test reports")
    mode.add_argument("--check", action="store_true", help="verify the recorded review against the current build")
    parser.add_argument("--page", type=Path, help="local Aisle-Planner.html to test in both browsers")
    args = parser.parse_args()
    if args.check:
        if args.page:
            parser.error("--page needs --out")
        from operator_ui.aisle_planner import ROOT, render
        check_review(ROOT / "results/endurance-review/factory-square/aisle-capacity/shift-review", render())
        return
    if args.page and not args.page.is_file():
        parser.error("The browser check needs a local HTML file")
    generate(args.out)
    print("Generated 48 locations, 96 two-way aisles, 24 jobs and 295 one-way trips.", flush=True)
    if args.page:
        subprocess.run(["node", Path(__file__).with_suffix(".mjs"), args.page, args.out], check=True)
        results = verify(args.out)
        receipt = dict(scope="Synthetic survey, browser calculation only", page=sha(args.page),
                       files={name: sha(args.out / name) for name in ("Aisles.csv", "Jobs.csv")},
                       sample_plan=sha(args.out / "chromium/plan0.json"),
                       browsers={k: json.loads((args.out / k / "browser.json").read_bytes())
                                 for k in ("chromium", "webkit")}, scenarios=results)
        with (args.out / "audit.json").open("x", encoding="utf-8", newline="\n") as f:
            json.dump(receipt, f, indent=2)
            f.write("\n")
        print("PASS", sum(row["checks"] for row in results), "route checks per browser.",
              "Trips with routes", [row["routable"] for row in results])


if __name__ == "__main__":
    main()
