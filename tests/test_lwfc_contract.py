"""The LWFC runner and the QNX process set must agree on one contract (runtime/lwfc/contract.py).

The QNX processes cannot run on the host, so this test reads their C++ sources: the options lwfc_super parses and its
usage line, the UDP port, the journal name, the slog2 buffer set and buffers, the /dev/lwfc paths and the errno of a
rejected control write, the spawn table (binaries, cell names, priorities, role names) and the registered fault
actions. It fails when the runner (run_shift.py, guest.py, check_lwfc.py, build_lwfc.py) or a process drifts from
contract.py. Host test, standard library only:

  python -m unittest discover -s tests -p test_lwfc_contract.py
"""
import json
from pathlib import Path
import re
import shlex
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from runtime.lwfc import contract  # noqa: E402


def source(path):
    return (ROOT / path).read_text(encoding="utf-8")


def function_body(text, signature):
    start = text.index(signature)
    depth, i = 0, text.index("{", start)
    for j in range(i, len(text)):
        depth += {"{": 1, "}": -1}.get(text[j], 0)
        if depth == 0:
            return text[i:j + 1]
    raise ValueError("unbalanced " + signature)


def parsed_options(body):
    """Options a parse_args body accepts: (with a value, flags)."""
    value = set(re.findall(r'k == "(-{1,2}[A-Za-z-]+)" && v', body))
    every = set(re.findall(r'k == "(-{1,2}[A-Za-z-]+)"', body))
    return value, every - value


class SuperCommandLine(unittest.TestCase):
    def setUp(self):
        self.text = source("runtime/lwfc/lwfc_super.cpp")
        self.value, self.flags = parsed_options(function_body(self.text, "bool parse_args("))
        self.usage = re.search(r'"usage: lwfc_super (.*?)\\n"', self.text.replace('"\n                             "', "")).group(1)

    def test_option_sets(self):
        self.assertEqual(self.value, set(contract.SUPER_VALUE_OPTIONS))
        self.assertEqual(self.flags, set(contract.SUPER_FLAGS))
        for option in contract.SUPER_VALUE_OPTIONS + contract.SUPER_FLAGS:
            self.assertIn(option, self.usage, "the usage line documents " + option)

    def test_runner_arguments_are_accepted(self):
        from runtime.lwfc import run_shift
        self.assertEqual(run_shift.DEFAULT_SUPER_ARGS, contract.SUPER_ARGS)
        line = (contract.SUPER_ARGS + " " + contract.SUPER_BIND_ARGS).format(run="r-1", dir="/tmp/lwfc-r-1", port=contract.UDP_PORT,
                                                                            bind="192.0.2.1")
        tokens = shlex.split(line)
        k = 0
        while k < len(tokens):
            option = tokens[k]
            if option in self.value:
                self.assertLess(k + 1, len(tokens), option + " needs a value")
                k += 2
            else:
                self.assertIn(option, self.flags, "lwfc_super would reject " + option + " and exit 2")
                k += 1

    def test_port(self):
        self.assertIn('port = "%d"' % contract.UDP_PORT, self.text)
        self.assertIn("port < 1 || port > 65535", self.text, "lwfc_super refuses a port outside 1..65535 before spawning")
        gw = source("runtime/lwfc/lwfc_gw.cpp")
        self.assertIn("int port = %d;" % contract.UDP_PORT, gw)
        from runtime.lwfc import run_shift
        self.assertEqual(run_shift.DEFAULT_PORT, contract.UDP_PORT)

    def test_children_get_the_folder_and_port(self):
        spawn = function_body(self.text, "auto spawn = [&](Child& c)")
        self.assertIn('"--run-dir", args.run_dir', spawn)
        self.assertIn('"--bind", args.bind, "--port", args.port', spawn)
        self.assertIn("if (e.cell) av.push_back(e.cell);", spawn, "the cell name is argv[1] of lwfc_cell")


class ProcessFiles(unittest.TestCase):
    def test_journal(self):
        self.assertIn('args.dir + "/%s"' % contract.JOURNAL, source("runtime/lwfc/lwfc_traffic.cpp"))
        checker = source("runtime/lwfc/check_lwfc.py")
        self.assertIn('"traffic.journal"', checker)
        self.assertIn('glob("*.journal.gz")', checker)
        self.assertIn('name.endswith(".journal")', source("runtime/lwfc/run_shift.py"))
        self.assertIn("cfg.record_inputs = args.record_inputs;", source("runtime/lwfc/lwfc_traffic.cpp"))
        self.assertIn("record_inputs = true", function_body(source("runtime/lwfc/lwfc_super.cpp"), "struct Args"))

    def test_slog2(self):
        self.assertIn('config.buffer_set_name = "%s";' % contract.SLOG2_BUFFER_SET, source("include/lwfc/qnx/qnx.hpp"))
        names = set()
        for f in ("lwfc_super", "lwfc_traffic", "lwfc_gw", "lwfc_statusd"):
            names.update(re.findall(r'open_log\("([a-z_]+)"\)', source("runtime/lwfc/%s.cpp" % f)))
        self.assertIn("qnx::open_log(site::cells[args.cell].name);", source("runtime/lwfc/lwfc_cell.cpp"))
        self.assertEqual(names | set(contract.CELLS), set(contract.SLOG2_BUFFERS))
        from runtime.lwfc import run_shift
        self.assertTrue(run_shift.SLOG2_LINE.search(" lwfc.12345 "))

    def test_dev_lwfc(self):
        text = source("runtime/lwfc/lwfc_statusd.cpp")
        paths = re.search(r"kPaths\[kFiles\] = \{(.*?)\};", text).group(1)
        self.assertEqual(re.findall(r'"([^"]+)"', paths), list(contract.VIEWS) + [contract.CONTROL])
        write = function_body(text, "int io_write(")
        self.assertIn("return " + contract.CONTROL_ERRNO_REJECTED + ";", write)
        self.assertIn("return " + contract.CONTROL_ERRNO_UNAVAILABLE + ";", write)
        runner = source("runtime/lwfc/run_shift.py")
        self.assertIn("> /dev/lwfc/control", runner)
        self.assertIn('accepted=a.get("exit") == 0', source("runtime/lwfc/check_lwfc.py"))


class SpawnTable(unittest.TestCase):
    def setUp(self):
        text = source("include/lwfc/qnx/supervision.hpp")
        self.rows = re.findall(r'\{ipc::kRole\w+, "(\w+)", (?:"(\w+)"|nullptr), (\d+)\}', text)
        self.super_priority = int(re.search(r"kSuperPriority = (\d+);", text).group(1))
        msg = source("include/lwfc/qnx/msg.hpp")
        self.role_names = re.findall(r'"([a-z_.]+)"', re.search(r"role_names\[kRoles\] = \{(.*?)\};", msg, re.S).group(1))

    def test_table(self):
        self.assertEqual(sorted({b for b, _, _ in self.rows} | {contract.SUPER}), sorted(contract.QNX_BINARIES))
        self.assertEqual(tuple(c for b, c, _ in self.rows if c), contract.CELLS)
        self.assertTrue(all(b == contract.CELL_PROCESS for b, c, _ in self.rows if c))
        self.assertEqual(tuple(self.role_names), contract.ROLES)
        prio = {role: int(p) for role, (_, _, p) in zip(self.role_names, self.rows)}
        prio[contract.SUPER] = self.super_priority
        self.assertEqual(prio, contract.PRIORITIES)

    def test_build_and_runner(self):
        build = source("runtime/lwfc/build_lwfc.py")
        built = re.findall(r'^    "(lwfc_\w+)": \("runtime/lwfc/', build, re.M)
        self.assertEqual(tuple(built), contract.QNX_BINARIES)
        from runtime.lwfc import run_shift
        self.assertEqual(run_shift.QNX_BINARIES, contract.QNX_BINARIES)

    def test_fault_actions(self):
        faults = json.loads(source("results/lwfc/faults.json"))
        for case in faults["cases"]:
            act = case["action"]
            if act["kind"] in ("signal", "stop_cont"):
                self.assertIn(act["process"], contract.QNX_BINARIES, case["id"])
                if act["process"] == contract.CELL_PROCESS:
                    self.assertIn(act.get("args"), contract.CELLS, case["id"])
                role = act["process"] + ("." + act["args"] if act.get("args") else "")
                self.assertIn(role, contract.ROLES, case["id"])


class GuestSide(unittest.TestCase):
    def test_remote_folder_and_label(self):
        guest = source("runtime/lwfc/guest.py")
        self.assertIn("contract.REMOTE_DIR.format(run=run_id)", guest)
        self.assertIn("contract.GUEST_RELEASE_PREFIX", guest)
        from runtime.lwfc import guest as guest_mod
        self.assertTrue(guest_mod.has_address("--bind 192.0.2.7"))
        self.assertFalse(guest_mod.has_address(contract.SUPER_ARGS + " " + contract.SUPER_BIND_ARGS))
        # QNX pidin and netstat print a socket as a.b.c.d.port; a guest drill once printed it unredacted.
        self.assertNotIn("192.0.2.7", guest_mod.redact("3  188432 rw 0 I4UDP  192.0.2.7.47210 *.*"))
        self.assertEqual(guest_mod.redact("QNX 8.0.0 2026/10/30-09:10:05EDT"), "QNX 8.0.0 2026/10/30-09:10:05EDT")

    def test_stdout_lines(self):
        qnx = source("include/lwfc/qnx/qnx.hpp")
        self.assertIn('"LWFC1 %s %lld %s %s %lld %s\\n"', qnx)
        procs = set()
        for f in ("lwfc_super", "lwfc_traffic", "lwfc_cell", "lwfc_gw", "lwfc_statusd"):
            procs.update(re.findall(r'qnx::say\("([A-Z]+)"', source("runtime/lwfc/%s.cpp" % f)))
        self.assertEqual(procs, set(contract.STDOUT_PROCS))


if __name__ == "__main__":
    unittest.main()
