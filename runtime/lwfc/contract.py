"""The contract between the LWFC host runner (run_shift.py, guest.py, check_lwfc.py) and the QNX process set
(lwfc_super, lwfc_traffic, lwfc_cell, lwfc_gw, lwfc_statusd). It is documented in runtime/lwfc/README.md ("Runner and
QNX process contract"); tests/test_lwfc_contract.py reads the C++ sources and fails when either side drifts from
these values. Python 3.12 standard library only; no I/O at import.
"""

# The five ELFs, deployed under these names into one folder; lwfc_super starts the others from it.
QNX_BINARIES = ("lwfc_super", "lwfc_traffic", "lwfc_cell", "lwfc_gw", "lwfc_statusd")
SUPER = "lwfc_super"

# Guest folder of a run: binaries and the traffic journal (lwfc_super --bin-dir and --run-dir).
REMOTE_DIR = "/tmp/lwfc-{run}"

# lwfc_super's command line as the runner starts it. {run}, {dir} and {port} are filled in by the runner. With the
# default bind, SUPER_BIND_ARGS is appended and {bind} is the guest's own address from the owner configuration, so
# lwfc_gw receives only on the host-only interface; the formatted command is never recorded, only this template.
SUPER_ARGS = "--run-id {run} --bin-dir {dir} --run-dir {dir} --port {port}"
SUPER_BIND_ARGS = "--bind {bind}"
# Options lwfc_super takes with a value, and flags without one (its usage line lists exactly these).
SUPER_VALUE_OPTIONS = ("--run-id", "--bin-dir", "--run-dir", "--bind", "--port", "-U", "--sync", "--duration-s")
SUPER_FLAGS = ("--no-record-inputs", "--no-lockdown")

# UDP port lwfc_gw binds (lwfc_super --port; also lwfc_gw's own default). 1..65535, checked by lwfc_super.
UDP_PORT = 47210

# lwfc_traffic's write-ahead journal in the run folder, with input (I) records on by default.
JOURNAL = "traffic.journal"

# slog2: every process registers its own buffer set with this name and one buffer named after its role.
SLOG2_BUFFER_SET = "lwfc"
SLOG2_BUFFERS = ("super", "traffic", "door_f", "lift_w", "conveyor_b", "gw", "statusd")

# The resource manager's files. The views are read with cat; the control file takes one operator line per line.
VIEWS = ("/dev/lwfc/fleet", "/dev/lwfc/cells", "/dev/lwfc/orders")
CONTROL = "/dev/lwfc/control"
# Result of `echo '<line>' > /dev/lwfc/control` (the write's errno, seen by the shell as its exit status):
#   success (exit 0): the line was accepted by lwfc_traffic
#   EINVAL: malformed, or rejected by lwfc_traffic (the reason is in slog2 and in lwfc_traffic's OP line)
#   EAGAIN: lwfc_traffic did not answer within 50 ms
CONTROL_ERRNO_REJECTED = "EINVAL"
CONTROL_ERRNO_UNAVAILABLE = "EAGAIN"

# The cells: one lwfc_cell binary, the cell name is its first argument (lwfc_cell door_f --run-id ...). The roles as
# lwfc_super and pidin name them.
CELL_PROCESS = "lwfc_cell"
CELLS = ("door_f", "lift_w", "conveyor_b")
ROLES = ("lwfc_traffic", "lwfc_cell.door_f", "lwfc_cell.lift_w", "lwfc_cell.conveyor_b", "lwfc_gw", "lwfc_statusd")
# SCHED_RR priorities lwfc_super gives (the spec's table; lwfc_statusd has a low base priority and a floating channel).
PRIORITIES = {"lwfc_super": 30, "lwfc_traffic": 22, "lwfc_cell.door_f": 20, "lwfc_cell.lift_w": 20,
              "lwfc_cell.conveyor_b": 18, "lwfc_gw": 15, "lwfc_statusd": 10}

# Every process prints its events on lwfc_super's stdout: LWFC1 <PROC> <guest_ms> <EVENT> <name> <pid> <detail>
STDOUT_PREFIX = "LWFC1 "
STDOUT_PROCS = ("SUPER", "TRAFFIC", "CELL", "GW", "STATUSD")

# The guest must identify as QNX 8.0 (uname -s, uname -r) before a run is labelled as QNX 8.0.
GUEST_SYSTEM = "QNX"
GUEST_RELEASE_PREFIX = "8.0"
