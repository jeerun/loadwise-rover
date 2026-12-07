"""Check that an LWFC guest run kept its services off root and still did its job.

    python runtime/lwfc/check_nonroot.py results/lwfc-nonroot/<run> --user 100
    python runtime/lwfc/check_nonroot.py --negative     # the registered root run and the retained pilot of 2026-12-07,
                                                        # whose services dropped root and then refused each other, must fail

Reads <run>/controller/super.ndjson (one {"ns", "line"} object per LWFC1 stdout line, as run_shift.py writes it) and
checks:
  * lwfc_super's START line names the user (user=<uid[:gid]>, not root);
  * every READY line of lwfc_traffic, the three cells, lwfc_gw and lwfc_statusd, respawns included, reports
    abilities=dropped_to_user and uid=<uid>;
  * at least one READY line per service role;
  * no ERROR line with drop_root (a service that could not drop root exits rather than continue as root);
  * the services worked off root: no client refused the server behind an LWFC name (lwfc_gw's OWNER_LOST with errno
    13, a cell's or lwfc_statusd's untrusted count), and the run's check.json, written by check_lwfc.py, says PASS.
    The first guest run with -U (results/lwfc-nonroot, 2026-12-07) showed why the last check is needed: every service
    reported abilities=dropped_to_user, and then no client could read its server's parent from /proc/<pid>/ctl, so
    each refused the other and the plant got no decision. The pilots of the next build (results/lwfc-next, the same
    day) pass every check here.
lwfc_super itself stays root: it needs SPAWN_SETUID/SETGID and PRIORITY to start and respawn the set.

run_shift.py accepts no ":" in --super-args, so give the user as a UID alone (-U 100; the GID then equals the UID).
"""
import argparse
import gzip
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
REGISTERED_ROOT_RUN = ROOT / "results/lwfc/shift-a-20261201t124203z"
REFUSING_PILOT = ROOT / "results/lwfc-nonroot/nonroot-smoke-20261207t161754z"
LINE = re.compile(r"LWFC1 (SUPER|TRAFFIC|CELL|GW|STATUSD) (\d+) ([A-Z_]+) (\S+) (\d+)(?: (\S*))?")
ROLES = {"lwfc_traffic", "lwfc_cell.door_f", "lwfc_cell.lift_w", "lwfc_cell.conveyor_b", "lwfc_gw", "lwfc_statusd"}


def lines(run_dir):
    for name in ("super.ndjson", "super.ndjson.gz"):
        path = Path(run_dir) / "controller" / name
        if path.exists():
            opener = gzip.open if name.endswith(".gz") else open
            with opener(path, "rt", encoding="utf-8") as f:
                for raw in f:
                    raw = raw.strip()
                    if raw:
                        yield json.loads(raw)["line"]
            return
    raise FileNotFoundError("no controller/super.ndjson in %s" % run_dir)


def detail(text):
    out = {}
    for item in (text or "").split(","):
        if "=" in item:
            k, v = item.split("=", 1)
            out[k] = v
    return out


def problems_of(texts, verdict, user):
    """The problems of one run from its LWFC1 stdout lines and the verdict of its check.json (None: no check.json)."""
    uid = user.split(":")[0]
    problems, ready_roles, start_seen, refused = [], set(), False, set()
    for text in texts:
        m = LINE.fullmatch(text)
        if not m:
            continue
        proc, _ms, event, name, pid, d = m.groups()
        kv = detail(d)
        if proc == "SUPER" and event == "START":
            start_seen = True
            if kv.get("user") != user:
                problems.append("lwfc_super START user=%s, expected %s" % (kv.get("user"), user))
        elif event == "READY" and name in ROLES:
            ready_roles.add(name)
            if kv.get("abilities") != "dropped_to_user" or kv.get("uid") != uid:
                problems.append("%s pid %s READY with abilities=%s uid=%s" % (name, pid, kv.get("abilities"), kv.get("uid")))
        elif event == "ERROR" and "drop_root" in (d or ""):
            problems.append("%s pid %s could not drop root: %s" % (name, pid, d))
        elif event == "OWNER_LOST" and kv.get("errno") == "13":
            refused.add("%s refused the server behind %s (errno 13)" % (name, kv.get("owner")))
        elif event in ("STATS", "STOP") and name in ROLES and kv.get("untrusted", "0") != "0":
            refused.add("%s counted untrusted servers" % name)
    if not start_seen:
        problems.append("no lwfc_super START line")
    for role in sorted(ROLES - ready_roles):
        problems.append("no READY line for %s" % role)
    problems.extend(sorted(refused))
    if verdict is None:
        problems.append("no check.json: the run was not checked by check_lwfc.py")
    elif verdict != "PASS":
        problems.append("check.json says %s: the set did not do its job off root" % verdict)
    return problems


def check(run_dir, user):
    """Returns a list of problems; empty means the run kept every service off root as `user`."""
    verdict = Path(run_dir) / "check.json"
    found = json.loads(verdict.read_text(encoding="utf-8")).get("verdict", "missing") if verdict.exists() else None
    return problems_of(lines(run_dir), found, user)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("run_dir", nargs="?", type=Path)
    parser.add_argument("--user", help="the UID[:GID] passed to run_shift.py --user")
    parser.add_argument("--negative", action="store_true",
                        help="confirm that the registered root run and the retained pilot whose services refused each "
                             "other fail the check")
    args = parser.parse_args()
    if args.negative:
        problems = check(REGISTERED_ROOT_RUN, "100")
        ok = any("abilities=root_locked" in p for p in problems) and any("START user=root" in p for p in problems)
        print("negative: the registered root run %s (%d problems)" % ("is rejected" if ok else "WAS NOT REJECTED", len(problems)))
        if not ok:
            return 1
        if REFUSING_PILOT.is_dir():
            problems = check(REFUSING_PILOT, "100")
            ok = (any("refused the server behind lwfc_traffic" in p for p in problems)
                  and any("check.json says FAIL" in p for p in problems)
                  and not any("READY with" in p or "START user" in p for p in problems))
            print("negative: the pilot whose services dropped root and refused each other %s (%d problems)"
                  % ("is rejected for that alone" if ok else "WAS NOT REJECTED FOR THAT", len(problems)))
            if not ok:
                return 1
        else:
            print("negative: %s is not in this checkout; skipped" % REFUSING_PILOT.relative_to(ROOT).as_posix())
        if args.run_dir is None:
            return 0
    if args.run_dir is None or not args.user:
        parser.error("give a run directory and --user")
    problems = check(args.run_dir, args.user)
    for p in problems:
        print("FAIL", p)
    print("PASS: every LWFC service ran as user %s and the run's check passed" % args.user if not problems
          else "FAIL: %d problems" % len(problems))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
