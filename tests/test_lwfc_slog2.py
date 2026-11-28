"""A guest run's slog2 dump must hold only that run's LWFC processes.

slogger2 keeps the buffers of processes that have exited, so `slog2info` on the guest also prints the lines of every
earlier run. The runner used to keep every line of an `lwfc*` buffer set, and 7 of the 14 retained pilot dumps
(results/lwfc/pilots/) hold other runs' lines (review of lwfc/integrated). run_shift.slog2_for_run() keeps only the
buffer sets `lwfc.<pid>` of lwfc_super and of every pid in its SPAWN lines (run_shift.run_pids()). This test checks the
filter on a constructed dump and on the retained pilot dumps, where the run id that each lwfc_super logs is an
independent witness: the 14 recorded before the filter (7 of them mixed) and every later one, which must hold only its
own run. Host test, standard library only:

  python -m unittest discover -s tests -p test_lwfc_slog2.py
"""
import json
from pathlib import Path
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from runtime.lwfc import run_shift  # noqa: E402

PILOTS = ROOT / "results/lwfc/pilots"
SUPERVISES = re.compile(r"lwfc_super [0-9]+ supervises run (dev-[0-9a-f]{6})")
# lwfc lines of other runs in the retained dumps (README.md of results/lwfc/pilots): run -> (lwfc lines, other runs')
MIXED = {"dev-08da4e": (71, 33), "dev-75d368": (110, 53), "dev-00f4f4": (152, 99), "dev-0ff092": (94, 49),
         "dev-8c7c2c": (94, 49), "dev-cd0d24": (150, 100), "dev-b377bf": (186, 129)}
# The run_shift.py pilots recorded before the filter; every later dump was written by slog2_for_run and must hold only
# its own run.
EARLIER = {"dev-08da4e", "dev-6eeb07", "dev-4263ad", "dev-250790", "dev-f416ec", "dev-75d368", "dev-00f4f4", "dev-26c65d",
           "dev-0ff092", "dev-29f6b8", "dev-8c7c2c", "dev-cd0d24", "dev-b377bf", "dev-d51002"}


def pilot(folder):
    lines = [json.loads(l)["line"] for l in (folder / "controller/super.ndjson").read_text(encoding="utf-8").splitlines() if l.strip()]
    super_pid = int(next(l.split()[1] for l in lines if l.startswith("LWFC_SUPER_PID ")))
    return super_pid, lines, (folder / "controller/slog2info.txt").read_text(encoding="utf-8")


class Slog2PerRun(unittest.TestCase):
    def test_constructed_dump(self):
        super_lines = ["LWFC_SUPER_PID 100", "LWFC1 SUPER 5 START lwfc_super 100 run=dev-000001,sched=RR30",
                       "LWFC1 SUPER 6 SPAWN lwfc_traffic 101 binary=lwfc_traffic,policy=RR,priority=22,attempt=1,pgroup=own",
                       "LWFC1 SUPER 9 DEATH lwfc_traffic 101 status=signal:9,uptime_ms=3,deaths_60s=1",
                       "LWFC1 SUPER 10 SPAWN lwfc_traffic 105 binary=lwfc_traffic,policy=RR,priority=22,attempt=2,pgroup=own",
                       "LWFC1 SUPER 11 SPAWN_FAILED lwfc_gw 0 errno=12,attempt=1"]
        pids = run_shift.run_pids(100, super_lines)
        self.assertEqual(pids, {100, 101, 105})
        dump = "\n".join([
            "Nov 27 16:49:57.581   lwfc.90     super*     0  lwfc_super 90 supervises run dev-000000 (RR30)",
            "Nov 27 16:50:00.000   lwfc.100    super*     0  lwfc_super 100 supervises run dev-000001 (RR30)",
            "Nov 27 16:50:00.100   lwfc.101    traffic*   0  journal recovered",
            "Nov 27 16:50:00.200   lwfc.105    traffic*   0  journal recovered",
            "Nov 27 16:50:00.300   lwfc.1050   traffic*   0  a pid that only starts like a run pid",
            "Nov 27 16:50:00.400   slogger2.7  main       0  not an lwfc buffer set"])
        kept, other = run_shift.slog2_for_run(dump, pids)
        self.assertEqual([l.split()[3] for l in kept], ["lwfc.100", "lwfc.101", "lwfc.105"])
        self.assertEqual(other, 2)

    def test_retained_pilot_dumps(self):
        folders = sorted(p.parents[1] for p in PILOTS.glob("dev-*/controller/slog2info.txt"))
        earlier = [f for f in folders if f.name in EARLIER]
        self.assertEqual(len(earlier), 14, "the 14 run_shift.py pilots recorded with the previous filter")
        for folder in folders:
            with self.subTest(run=folder.name):
                super_pid, super_lines, dump = pilot(folder)
                every = [l for l in dump.splitlines() if run_shift.SLOG2_LINE.search(l)]  # the previous filter
                kept, other = run_shift.slog2_for_run(dump, run_shift.run_pids(super_pid, super_lines))
                self.assertEqual(len(kept) + other, len(every))
                self.assertEqual((len(every), other), MIXED.get(folder.name, (len(every), 0)))
                # Independent witness: lwfc_super logs the run id it supervises.
                mine = {m.group(1) for m in map(SUPERVISES.search, kept) if m}
                self.assertEqual(mine, {folder.name}, "the kept lines name this run only")
                if folder.name in MIXED:
                    dropped = {m.group(1) for m in map(SUPERVISES.search, every) if m} - {folder.name}
                    self.assertTrue(dropped, "the dropped lines belong to other runs")


if __name__ == "__main__":
    unittest.main()
