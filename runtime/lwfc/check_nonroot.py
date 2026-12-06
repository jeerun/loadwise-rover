"""Check that an LWFC guest run kept its services off root.

    python runtime/lwfc/check_nonroot.py results/lwfc-nonroot/<run> --user 100:100
    python runtime/lwfc/check_nonroot.py --negative     # the registered root runs must fail this check

Reads <run>/controller/super.ndjson (one {"ns", "line"} object per LWFC1 stdout line, as run_shift.py writes it) and
checks:
  * lwfc_super's START line names the user (user=<uid[:gid]>, not root);
  * every READY line of lwfc_traffic, the three cells, lwfc_gw and lwfc_statusd, respawns included, reports
    abilities=dropped_to_user and uid=<uid>;
  * at least one READY line per service role;
  * no ERROR line with drop_root (a service that could not drop root exits rather than continue as root).
lwfc_super itself stays root: it needs SPAWN_SETUID/SETGID and PRIORITY to start and respawn the set.
"""
import argparse
import gzip
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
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


def check(run_dir, user):
    """Returns a list of problems; empty means the run kept every service off root as `user`."""
    uid = user.split(":")[0]
    problems, ready_roles, start_seen = [], set(), False
    for text in lines(run_dir):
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
    if not start_seen:
        problems.append("no lwfc_super START line")
    for role in sorted(ROLES - ready_roles):
        problems.append("no READY line for %s" % role)
    return problems


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("run_dir", nargs="?", type=Path)
    parser.add_argument("--user", help="the UID[:GID] passed to run_shift.py --user")
    parser.add_argument("--negative", action="store_true",
                        help="confirm that the registered root run results/lwfc/shift-a-20261201t124203z fails the check")
    args = parser.parse_args()
    if args.negative:
        problems = check(ROOT / "results/lwfc/shift-a-20261201t124203z", "100:100")
        ok = any("abilities=root_locked" in p for p in problems) and any("START user=root" in p for p in problems)
        print("negative: the registered root run %s (%d problems)" % ("is rejected" if ok else "WAS NOT REJECTED", len(problems)))
        if not ok:
            return 1
        if args.run_dir is None:
            return 0
    if args.run_dir is None or not args.user:
        parser.error("give a run directory and --user")
    problems = check(args.run_dir, args.user)
    for p in problems:
        print("FAIL", p)
    print("PASS: every LWFC service ran as user %s" % args.user if not problems else "FAIL: %d problems" % len(problems))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
