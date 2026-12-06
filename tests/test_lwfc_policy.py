"""The LWFC security policy floor (runtime/lwfc/policy) against the unchanged sources of the LWFC process set.

Host test, standard library only:

  python -m unittest discover -s tests -p test_lwfc_policy.py -v

The policy was designed and compiled on the host; it was never pushed to a guest, and enforcement was not tested.
This test checks the policy text, not enforcement. It reads the C++ sources without changing them (include/lwfc and
the set's runtime/lwfc/lwfc_*.cpp): the spawn table, the names given to name_attach() and name_open(), the clients
that MsgSend through qnx::Client, the /dev/lwfc paths of resmgr_attach(), the channel flags, the scheduling priorities
and the procmgr_ability() calls. From these call forms it builds the IPC graph, the path attaches and the abilities of
every process, and it fails when a policy rule has no counterpart in them or when a connection, attach or ability it
derives from them has no rule.

It cannot derive a use from a call form it does not recognise, so it binds the sources and reviews them. The C++ files
it reads must be byte for byte (LF) those of plan.json's registered_build: the build receipt that every registered run
carries (controller/qnx-build.json) records their SHA-256 and the command that built each ELF from its one .cpp with
-Iinclude, and a change to any of them fails the test until the policy has been reviewed for it. It also pins a reviewed
inventory of what its reading of them finds, each entry with the reason the policy needs no further rule for it: every
call of a function that the QNX 8.0 abilities page ties to an ability, of an equivalent that page does not name, of a
call that reaches a server by name, path, socket or connection ID, or of a call that loads code or looks a function up
by name (CALLS); every other use of such a name, with the statement it stands in (NON_CALLS); every use of the LWFC
wrappers of such calls (WRAPPERS); every #define and #undef (MACROS); and every string literal that starts with "/",
names /dev or /proc, or holds dev/, proc/ or lwfc/ (PATH_LITERALS). PINNED fixes the statements that give lwfc_super's
two scheduling calls their priorities, lwfc_gw's bind() its port and lwfc_statusd's sends their client. The reading
removes comments before it looks for directives, as the compiler does; it counts a listed name under every qualifier,
and a string literal that spells one; it refuses asm, _Pragma, the attributes that give a function another name,
decltype, typeof, token pasting, every directive but #include, #define, #undef, #error, the conditionals and
#pragma once, and every #include that does not resolve, as -Iinclude resolves it, to a file it reads or to a header
outside the repository. It is a lexical reading, not a compiler: in changed sources it can miss a use, for example a
call moved to another statement with the counts unchanged or a type that a template deduces, so a change fails at the
binding first. Outside the check stay a path or name that reaches the code at run time (an argument, the environment),
a listed function reached without its name in these sources, because a library or a system header calls it, returns a
pointer to it or exports it under another name, and any function the inventory does not list; each reason in the
inventory is a review, which the test checks for some (the priorities, the port, the spawn flags, lwfc_statusd's client,
the connections to a process's own channel) and not for others (the flags of the timers). The registered runs' recorded
user, priorities, UDP port and lockdown are checked as well. The negative cases tamper with in-memory copies of the
policy text and of the sources and require the check to name each change.

Two parts need more than the sources:
  * results/lwfc-policy/ (the compile receipt and the README) is in the sparse checkout of CI's core job since
    release/rc3 (it was outside it before); those checks are skipped where the folder is absent;
  * the compile checks need the QNX SDP 8.0 secpolcompile and its licence; they are skipped where the tool is absent
    (GitHub CI has no SDP). They compile every variant twice, comparing the outputs with each other and the receipt,
    and repeat the compiler probes whose results the receipt records.
"""
import bisect
import collections
import hashlib
import json
from pathlib import Path
import posixpath
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from runtime.lwfc import contract  # noqa: E402
from runtime.lwfc.policy import compile_policy  # noqa: E402

POLICY = ROOT / "runtime" / "lwfc" / "policy"
STUDY = ROOT / "results" / "lwfc-policy"
QNX_HEADERS = ("gateway", "journal_file", "msg", "period", "qnx", "services", "supervision")
NAME_PREFIX = "/dev/name/local/"  # where name_attach() registers a name (QNX 8.0 name_attach() reference)
SINGLE_TYPE = "lwfc_t"
DEFAULT = "default"
# QNX 8.0 abilities page: priorities above the unprivileged maximum (usually 63, procnto -P) need the priority ability.
UNPRIVILEGED_PRIORITY_MAX = 63
# io-sock: binding a port below 1024 needs its network/privport ability.
FIRST_UNPRIVILEGED_PORT = 1024
GRAPH_BEGIN = "<!-- ipc-graph:begin -->"
GRAPH_END = "<!-- ipc-graph:end -->"


def source(path):
    return (ROOT / path).read_text(encoding="utf-8")


def body(text, signature):
    """The { } block that follows signature."""
    start = text.index(signature)
    depth, i = 0, text.index("{", start)
    for j in range(i, len(text)):
        depth += {"{": 1, "}": -1}.get(text[j], 0)
        if depth == 0:
            return text[i:j + 1]
    raise ValueError("unbalanced " + signature)


def need(condition, message):
    if not condition:
        raise AssertionError("the LWFC sources changed in a way this test cannot read: " + message)


def role_type(role):
    """lwfc_cell.door_f -> lwfc_cell_door_f_t (the policy's type for a process role)."""
    return role.replace(".", "_") + "_t"


def derive_name(role):
    """lwfc_cell.door_f -> cell_door_f (the name lwfc_super would pass to secpol_posix_spawnattr_settypeid())."""
    need(role.startswith("lwfc_"), "a role name without the lwfc_ prefix: " + role)
    return role[len("lwfc_"):].replace(".", "_")


# ---- what the derived rules cannot see: the reviewed inventory of calls, other uses, wrappers, macros and paths -----
# The functions that the QNX 8.0 abilities page (System Security Guide) ties to an ability in some use; equivalents it
# does not name (setpgid, setsid, setprio, setpriority, nice, ThreadCreate, the pthread_attr_ scheduling calls,
# system, popen, fork, vfork, mount); the calls by which a process reaches a server by name (name_open), by path
# (open, stat, mkdir, ...), by socket or by a connection ID (ConnectAttach); and the calls that load code or look a
# function up by its name at run time (dlopen, dlsym), by which code could call a listed function without naming it.
SENSITIVE = frozenset("""
    ChannelCreate ChannelCreate_r ClockAdjust ClockAdjust_r ClockId ClockId_r ClockPeriod ClockPeriod_r ClockTime
    ClockTime_r ConnectAttach ConnectAttach_r ConnectClientInfoAble ConnectFlags ConnectFlags_r MsgDeliverEvent
    MsgDeliverEvent_r MsgRegisterEvent MsgRegisterEvent_r SyncCtl SyncCtl_r SyncTypeCreate SyncTypeCreate_r SysSrandom
    ThreadCreate ThreadCreate_r TimerCreate TimerCreate_r TimerInfo TimerInfo_r TimerSettime TimerSettime_r TimerTimeout
    TimerTimeout_r TraceEvent access bind chdir chmod chown chroot clock_getcpuclockid clock_gettime clock_settime confstr
    connect creat devctl devctlv dispatch_create dispatch_create_channel dlopen dlsym faccessat fopen fork freopen fstatat
    getpgid getsid initgroups inotify_qnx_ext ioctl kill killpg lchown link lstat message_connect mkdir mkdirat mkfifo
    mknod mlock mlockall mount mq_open name_attach name_open nice open open64 openat opendir popen posix_typed_mem_open
    pthread_attr_setinheritsched pthread_attr_setschedparam pthread_attr_setschedpolicy pthread_mutex_setprioceiling
    pthread_mutexattr_setprioceiling pthread_mutexattr_setprotocol pthread_setschedparam pthread_setschedprio readlink
    realpath remove rename renameat resmgr_attach rmdir sched_getparam sched_getscheduler sched_setparam
    sched_setscheduler sem_open setegid seteuid setgid setgroups setpgid setpgrp setprio setpriority setregid setreuid
    setrlimit setrlimit64 setsid setsockopt settimeofday setuid shm_ctl shm_ctl_special shm_open sigqueue slog2_register
    smmu_mapping_add socket sopen stat stat64 statvfs symlink sysctl sysctlbyname sysmgr_reboot system tcsetpgrp
    timer_create timer_settime timer_timeout truncate umount unlink unlinkat vfork wait wait3 wait4 waitid waitpid
""".split())
# Families with many variants: MsgSend*() and MsgSendPulse*(), posix_spawn*() and its attributes, procmgr_*(),
# pathmgr_*(), secpol_*(), rsrcdbmgr*(), InterruptAttach*(), mmap*(), mprotect(), ThreadCtl*(), SignalKill*(),
# SchedCtl/SchedGet/SchedSet*(), spawn*() and exec*().
SENSITIVE_PREFIXES = ("MsgSend", "posix_spawn", "procmgr_", "pathmgr_", "secpol_", "rsrcdbmgr", "InterruptAttach", "mmap",
                      "mprotect", "ThreadCtl", "SignalKill", "SchedCtl", "SchedGet", "SchedSet", "spawn", "exec")
# A name right after one of these words is called; right after any other word it is declared or defined, as in
# "TYPE name(...)", and counted as another use, not as a call.
NOT_A_TYPE = frozenset(("return", "else", "case", "do", "throw", "new", "delete", "sizeof", "decltype", "noexcept", "not",
                        "and", "or", "co_return", "co_await", "co_yield"))
# A name with its qualifier, outside a member access (. or ->). Every qualifier counts, not only :: and std::: a
# namespace alias, a namespace that a using-directive fills or an inline namespace names the function as well. It is
# called when FOLLOWED_BY_CALL matches right after it.
NAME = re.compile(r"(?<![\w.])(?<!->)(?<!::)((?:::)?(?:\w+::)*)([A-Za-z_]\w*)\b")
FOLLOWED_BY_CALL = re.compile(r"\s*\(")
# A line that includes a file: #include, and the forms this test refuses (#include_next, #import).
INCLUDE_LINE = re.compile(r"\s*#\s*(?:include\w*|import)\b")
LWFC_PATH = re.compile(r"/dev/(?:lwfc|name)(?:/|$)")
# The directives this test reads: #include (include_problems), #define and #undef (MACROS), the conditionals (it reads
# every branch), #error, and #pragma once. Any other directive is refused.
DIRECTIVES = frozenset(("include", "define", "undef", "if", "ifdef", "ifndef", "elif", "else", "endif", "error"))
# Words refused wherever they stand outside a literal, also with leading or trailing underscores (__asm__, __typeof__,
# __weakref__): each calls or names a function, or declares an object, in a way this test cannot read.
REFUSED = {
    "asm": "an asm statement or label can make a kernel call or give a function another name",
    "_Pragma": "the _Pragma operator writes a directive as a string",
    "decltype": "decltype declares an object, a qnx::Client for one, without naming its type",
    "typeof": "typeof declares an object, a qnx::Client for one, without naming its type",
    "alias": "the attribute alias gives a function another name",
    "weakref": "the attribute weakref gives a function another name",
    "ifunc": "the attribute ifunc chooses a function at load time",
    "symver": "the attribute symver gives a function another symbol",
}
REFUSED_WORD = re.compile(r"(?<![\w$])_*(%s)_*(?![\w$])" % "|".join(REFUSED))
# The LWFC wrappers of listed calls: qnx::NamedChannel, qnx::Client, the functions of include/lwfc/qnx/qnx.hpp that call
# a listed function for their callers, and lwfc_gw's Owner, which holds a qnx::Client; ".open" and ".send" are member
# calls (after . or ->), as NamedChannel::open() and Client::send() are made. CALLS lists the calls inside a wrapper once,
# where they stand, so a new use of a wrapper can add an attach, a connection or a call without any call more.
WRAPPER = re.compile(r"(?<!\w)(NamedChannel|Client|Owner|drop_root|lock_abilities|lock_memory|parent_of|start_timer|"
                     r"open_log)(?!\w)|(?:\.|->)\s*(open|send)(?!\w)")

# The reviewed inventory, file by file: every call of a sensitive function, and why the policy needs no rule for it
# beyond those derived from the code (Code) or why the set does not use it under the registered conditions. A call
# more or fewer, or a new function, fails the test: review the policy for it first, then this table. The counts do not
# tell one call of a function from another (Sources.test_the_sources_are_those_of_the_registered_build does).
CALLS = {
    "include/lwfc/qnx/qnx.hpp": {
        # qnx::NamedChannel::open: a public channel (public_channel), dispatch over it, and its name (the attach rules)
        "ChannelCreate": 1, "dispatch_create_channel": 1, "name_attach": 1,
        # qnx::Client::send: name_open() and MsgSend() under TimerTimeout(), no tolerance flag (the connect rules)
        "name_open": 1, "MsgSend": 1, "TimerTimeout": 1,
        # start_timer: ConnectAttach(0, 0, ...) to its own channel and a SIGEV_PULSE timer, flags 0 (no rule)
        "ConnectAttach": 1, "timer_create": 1, "timer_settime": 1,
        # mono_ms, sched_text and own_priority: CLOCK_MONOTONIC and the process's own scheduling (pid 0)
        "clock_gettime": 1, "sched_getscheduler": 1, "sched_getparam": 2,
        # lock_memory (mem_lock); lock_abilities and drop_root (test_procmgr_ability_calls)
        "mlockall": 1, "procmgr_ability": 2,
        # drop_root, with -U only: no registered run used -U, and no type is granted setuid or setgid (README limit 3)
        "setgroups": 1, "setgid": 1, "setuid": 1,
        # parent_of: /proc/<pid>/ctl read-only and DCMD_PROC_INFO from procnto (type default); same user ID, no ability
        "open": 1, "devctl": 1,
        # open_log: slogger2, an untyped server (type default)
        "slog2_register": 1,
    },
    # the traffic model's own member function wait() (a vehicle holds at its node), not wait(); it reaps nothing
    "include/lwfc/traffic.hpp": {"wait": 19},
    # its one UDP socket, bound to --port (contract.UDP_PORT by default; the registered runs' port is checked below)
    "runtime/lwfc/lwfc_gw.cpp": {"socket": 1, "bind": 1},
    "runtime/lwfc/lwfc_statusd.cpp": {
        # the resource manager's public channel and its four /dev/lwfc paths (public_channel, pathspace, attach rules)
        "dispatch_create": 1, "resmgr_attach": 1,
        # the parent watch: a side connection to its own channel and a SIGEV_PULSE timer, flags 0 (no rule)
        "message_connect": 1, "timer_create": 1, "timer_settime": 1,
    },
    "runtime/lwfc/lwfc_super.cpp": {
        # its own binary path, the binaries and the run folder (the file system, type default)
        "realpath": 1, "access": 2,
        # its own SCHED_RR kSuperPriority (within the unprivileged range, checked)
        "sched_setscheduler": 1,
        # its private channel and a side connection to it (checked)
        "ChannelCreate": 1, "ConnectAttach": 1,
        # death notices: a registered SIGEV_PULSE to its own channel, armed and disarmed (README limit 5)
        "MsgRegisterEvent": 1, "procmgr_event_notify": 2,
        # LOCKDOWN (test_procmgr_ability_calls)
        "procmgr_ability": 1,
        # the spawn table: spawn, pgrp and the table's priorities (checked); the spawn flags are checked below
        "posix_spawn": 1, "posix_spawnattr_init": 1, "posix_spawnattr_setflags": 1, "posix_spawnattr_setschedpolicy": 1,
        "posix_spawnattr_setschedparam": 1, "posix_spawnattr_setsigmask": 1, "posix_spawnattr_setsigdefault": 1,
        "posix_spawnattr_setpgroup": 1, "posix_spawnattr_destroy": 1,
        # typed spawn only (LWFC_TYPED_SPAWN=1): each child into its role type by derive name (lwfc_super_t's settypeid range and the
        # derive_type rules of lwfc.secpol and lwfc-roles.secpol; its derive_name() matches this test's derive_name()).
        # Under lwfc-single.secpol the option is not used. Reviewed 2026-12-06 on branch feat/judge-ready-qnx-hardening.
        "secpol_posix_spawnattr_settypeid": 1,
        # main's lambda spawn(Child&), which makes the posix_spawn() above; called as spawn(c) twice (PINNED), not the
        # QNX spawn()
        "spawn": 2,
        # SIGTERM, then SIGKILL, and reaping: its own children, of the same user ID (no signal or wait ability)
        "kill": 2, "waitpid": 2,
    },
    # traffic.journal in the run folder (the file system, type default)
    "runtime/lwfc/lwfc_traffic.cpp": {"open": 3},
}
# Every string literal that starts with "/", names /dev or /proc, or holds dev/, proc/ or lwfc/ (a path written in
# parts), file by file: (the bare paths, the number of the other literals that mention a path, which are log text in
# the reviewed sources). A bare path is a literal of path characters only.
PATH_LITERALS = {
    # parent_of; the text of its #error names the header's own path
    "include/lwfc/qnx/qnx.hpp": (["/proc/%d/ctl"], 1),
    # kPaths, the paths of its resmgr_attach(); six lines of log text name /dev/lwfc
    "runtime/lwfc/lwfc_statusd.cpp": (["/dev/lwfc/cells", "/dev/lwfc/control", "/dev/lwfc/fleet", "/dev/lwfc/orders"], 6),
    "runtime/lwfc/lwfc_super.cpp": (["/", "/"], 0),  # bin_dir + "/" + binary
    "runtime/lwfc/lwfc_traffic.cpp": (["/traffic.journal"], 0),  # run_dir + "/traffic.journal"
}
# Every other use of a sensitive name, file by file, with the statement it stands in (comment-free, its literals
# emptied, its white space collapsed): a declaration or definition (TYPE name(...)), the name not followed by "(", or a
# string literal that spells the name. None of these is the function: each is a member function, variable, member or
# type of the same name, which its statement shows. A new use, for example the address of a listed function
# (&ThreadCtl), its name passed on, a call behind a macro word or an asm label, fails like a new call, and so does a
# reviewed use that moves to another statement.
NON_CALLS = {
    # door(): a local bool, the door is wanted open
    "include/lwfc/cells.hpp": {"open": (
        "bool open = want_ == Want::OPEN, close = want_ == Want::CLOSE;",
        'else if (open) to(now, CellState::OPENING, "");',
        'else if (open) to(now, CellState::OPENING, "");',
        "if (jam_clear_since_ >= 0 && now - jam_clear_since_ >= t_.jam_clear_ms) "
        'to(now, open ? CellState::OPEN_LOCKED : CellState::CLOSING, "");',
    )},
    # the definition of the member function qnx::NamedChannel::open
    "include/lwfc/qnx/qnx.hpp": {"open": ("bool open(const char* name, unsigned flags) {",)},
    "include/lwfc/traffic.hpp": {
        # order(): a local count of the orders not done
        "open": ("int open = 0;", "open += o.state != OrderState::DONE;",
                 "if (open >= cfg_.max_orders || int(orders_.size()) >= cfg_.max_book) return {"),
        # the definition of the traffic model's member function wait()
        "wait": ("void wait(Vehicle& v, const std::string& reason, int on) {",),
    },
    "runtime/lwfc/lwfc_gw.cpp": {
        "bind": ('std::string run, bind = "";',),  # Args::bind, the --bind address
        # a local poll() timeout in ms named wait
        "wait": ("int wait = int(std::max<Ms>(0, std::min<Ms>(next_status - qnx::mono_ms(), kStatusEveryMs)));",
                 "int ready = poll(&pfd, 1, wait);"),
    },
    # the resource manager's iofunc_mount_t named mount
    "runtime/lwfc/lwfc_statusd.cpp": {"mount": (
        "static iofunc_mount_t mount{", "mount.funcs = &reader_funcs;", "attrs[k].mount = &mount;")},
    "runtime/lwfc/lwfc_super.cpp": {
        "bind": ('std::string run, bin_dir, run_dir, bind = "", port = "", user_text;',),  # Args::bind
        "posix_spawnattr_t": ("posix_spawnattr_t attr;",),  # the type of the spawn attributes
        "spawn": ("auto spawn = [&](Child& c) {",),  # the definition of main's lambda spawn
        "spawns": ("int spawns = 0;",),  # Child::spawns, a counter
    },
}
# Every use of an LWFC wrapper (WRAPPER), file by file: a new channel, client or member call, or a new call of
# drop_root(), lock_abilities(), parent_of() or start_timer(), fails until the policy has been reviewed for it. Like
# CALLS, the counts do not tell one use from another.
WRAPPERS = {
    # the definitions: NamedChannel, Client (its constructor, destructor and deleted copies) and the functions;
    # drop_root() is called only by lock_abilities() (with -U), parent_of() only by Client::send()
    "include/lwfc/qnx/qnx.hpp": {"NamedChannel": 1, "Client": 7, "drop_root": 2, "lock_abilities": 1, "lock_memory": 1,
                                 "parent_of": 2, "start_timer": 1, "open_log": 1},
    # its channel lwfc_cell_<cell> and its client of lwfc_traffic (the attach and connect rules), and its setup
    "runtime/lwfc/lwfc_cell.cpp": {"NamedChannel": 1, ".open": 1, "Client": 1, ".send": 1, "lock_abilities": 1,
                                   "lock_memory": 1, "start_timer": 1, "open_log": 1},
    # Owner holds a qnx::Client: the struct, its constructor, the owners of lwfc_traffic and of the three cells, the
    # array of the cells and the parameter of ask(), which makes the one send
    "runtime/lwfc/lwfc_gw.cpp": {"Client": 1, "Owner": 8, ".send": 1, "lock_abilities": 1, "lock_memory": 1,
                                 "open_log": 1},
    # its client of lwfc_traffic and the pointer to it through which its handlers send (PINNED, ASSIGNED)
    "runtime/lwfc/lwfc_statusd.cpp": {"Client": 2, ".send": 4, "lock_abilities": 1, "lock_memory": 1, "open_log": 1},
    # its client of lwfc_traffic (the roster) and its timer; it locks its abilities itself (LOCKDOWN)
    "runtime/lwfc/lwfc_super.cpp": {"Client": 1, ".send": 1, "lock_memory": 1, "start_timer": 1, "open_log": 1},
    # its channel lwfc_traffic and its timer
    "runtime/lwfc/lwfc_traffic.cpp": {"NamedChannel": 1, ".open": 1, "lock_abilities": 1, "lock_memory": 1,
                                      "start_timer": 1, "open_log": 1},
}
# Every #define and #undef of these sources, as this test reads them (comment-free, literals emptied, white space
# collapsed). A new or changed one fails: a macro can change what a reviewed statement means (a priority, a spawn flag,
# a name) without naming a listed function.
MACROS = {
    # a static_assert that each message type is trivially copyable and of standard layout, and its end
    "include/lwfc/qnx/msg.hpp": (
        "#define LWFC_IPC_POD(T) static_assert(std::is_trivially_copyable<T>::value && "
        'std::is_standard_layout<T>::value, #T "")',
        "#undef LWFC_IPC_POD",
    ),
    # a slog2f() line, made only when open_log() registered the buffer
    "include/lwfc/qnx/qnx.hpp": (
        "#define LWFC_NOTE(severity, ...) do { if (::lwfc::qnx::g_log != nullptr) slog2f(::lwfc::qnx::g_log, 0, severity, "
        "__VA_ARGS__); } while (0)",
    ),
    # the table of the names of an enum's values, and its end
    "include/lwfc/types.hpp": (
        "#define LWFC_NAMES(T, ...) template <> struct Names<T> { static constexpr const char* list[] = {__VA_ARGS__}; "
        "static constexpr int count = int(sizeof(list) / sizeof(list[0])); };",
        "#undef LWFC_NAMES",
    ),
    # lwfc_statusd's open-control-block type for the iofunc layer
    "runtime/lwfc/lwfc_statusd.cpp": ("#define IOFUNC_OCB_T struct Reader",),
}
# The statements that give a reviewed call the values on which the README's ability and connect claims rest (no
# priority ability, no network ability, statusd's one client). Each entry must occur the given number of times in its
# file, its statements directly after each other (white space and comments aside), so no other statement can change the
# value between them. The values themselves are checked in Sources: kSuperPriority and the priorities of the spawn
# table, the default port, and the ports the registered runs recorded.
PINNED = {
    "runtime/lwfc/lwfc_super.cpp": (
        # its own priority, set right before its one sched_setscheduler()
        (("sched_param sp{};", "sp.sched_priority = super::kSuperPriority;",
          "bool prio_ok = sched_setscheduler(0, SCHED_RR, &sp) != -1;"), 1),
        # each child's priority: the spawn-table row of the child, set right before the attribute that carries it
        (("children[std::size_t(k)].entry = &super::table[k];",), 1),
        (("const super::Entry& e = *c.entry;",), 1),
        (("sched_param p{};", "p.sched_priority = e.priority;", "posix_spawnattr_setschedparam(&attr, &p);"), 1),
        # the two calls of main's lambda spawn(Child&), so that neither of the two spawn calls in CALLS is QNX spawn()
        (("spawn(c);",), 2),
    ),
    "runtime/lwfc/lwfc_gw.cpp": (
        # the port of its one bind(): --port or the default (both checked)
        (("addr.sin_port = htons(std::uint16_t(args.port));",), 1),
        (("bind(fd, reinterpret_cast<sockaddr*>(&addr), sizeof addr)",), 1),
    ),
    "runtime/lwfc/lwfc_statusd.cpp": (
        # the client its handlers send through: its own qnx::Client of lwfc_traffic
        (("traffic = &client;",), 1),
    ),
}
# The fields and variables that a pinned statement sets, and how often the file assigns them: {file: {name: times}}.
# lwfc_statusd assigns its client pointer twice: its initialisation to nullptr and the pinned statement.
ASSIGNED = {"runtime/lwfc/lwfc_gw.cpp": {"sin_port": 1}, "runtime/lwfc/lwfc_statusd.cpp": {"traffic": 2}}
# lwfc_super's spawn flags: no POSIX_SPAWN_SETUID, SETGID or type change, which the policy does not grant.
SPAWN_FLAGS = {"POSIX_SPAWN_SETSCHEDULER", "POSIX_SPAWN_SETSCHEDPARAM", "POSIX_SPAWN_SETSIGMASK", "POSIX_SPAWN_SETSIGDEF",
               "POSIX_SPAWN_SETPGROUP"}


def sensitive(name):
    return name in SENSITIVE or name.startswith(SENSITIVE_PREFIXES)


def decomment(text):
    """C++ text as the compiler has it when it executes the directives: every line that ends in a backslash joined with
    the next (translation phase 2), then every comment outside a literal replaced by one space (phase 3). So a block
    comment over several lines joins them, a # that follows a comment still begins a directive, and a line that starts
    with # inside a comment is none. Literals stay as written; a raw string literal and a digit separator are refused."""
    text = text.replace("\\\n", "")
    out, i, n = [], 0, len(text)
    while i < n:
        c = text[i]
        if text.startswith("//", i):
            end = text.find("\n", i)
            i = n if end == -1 else end
            out.append(" ")
        elif text.startswith("/*", i):
            end = text.find("*/", i + 2)
            need(end != -1, "an unterminated comment")
            i = end + 2
            out.append(" ")
        elif c in "\"'":
            if c == '"':
                need(not re.search(r"(?:^|\W)(?:u8|u|U|L)?R$", text[max(0, i - 3):i]),
                     "a raw string literal, which this test cannot read")
            else:
                need(not re.search(r"\w$", text[max(0, i - 1):i]) or re.search(r"(?:^|\W)(?:u8|u|U|L)$", text[max(0, i - 3):i]),
                     "a digit separator, which this test cannot read")
            j = i + 1
            while j < n and text[j] != c:
                need(text[j] != "\n", "an unterminated literal")
                j += 2 if text[j] == "\\" else 1
            need(j < n, "an unterminated literal")
            out.append(text[i:j + 1])
            i = j + 1
        else:
            out.append(c)
            i += 1
    return "".join(out)


def scan(text):
    """(code, literals) of C++ text: decomment() without its #include lines, every string literal replaced by "", and
    the literals as [(position in code, text)], adjacent ones joined as the compiler joins them. A name must be spelled
    as written: a backslash outside a literal (a universal character name) and the digraph %: (for # and ##) are
    refused."""
    text = "\n".join("" if INCLUDE_LINE.match(line) else line for line in decomment(text).splitlines())
    out, literals, size, i, n, joinable = [], [], 0, 0, len(text), False
    while i < n:
        c = text[i]
        if c == '"':
            j, chars = i + 1, []
            while text[j] != '"':
                step = 2 if text[j] == "\\" else 1
                chars.append(text[j:j + step])
                j += step
            if joinable:
                literals[-1] = (literals[-1][0], literals[-1][1] + "".join(chars))
            else:
                literals.append((size, "".join(chars)))
                out.append('""')
                size += 2
            joinable, i = True, j + 1
        elif c == "'":
            j = i + 1
            while text[j] != "'":
                j += 2 if text[j] == "\\" else 1
            out.append("' '")
            size += 3
            joinable, i = False, j + 1
        else:
            need(c != "\\", "a backslash outside a literal (a universal character name), which this test cannot read")
            need(not text.startswith("%:", i), "the digraph %:, which this test cannot read")
            out.append(c)
            size += 1
            joinable = joinable and c.isspace()
            i += 1
    return "".join(out), literals


def cpp_code(text):
    """C++ text without comments and #include lines, read as the compiler reads it (scan): (the code with every string
    literal replaced by "", the string literals)."""
    code, literals = scan(text)
    return code, [s for _, s in literals]


def statement_bounds(code):
    """The places where the statements of code begin and end: after every ; { or } outside parentheses and brackets,
    and around every directive line."""
    bounds, depth = set(), 0
    for m in re.finditer(r"^[ \t]*#.*$", code, re.M):
        bounds.update((m.start(), m.end()))
    for i, c in enumerate(code):
        if c in "([":
            depth += 1
        elif c in ")]":
            depth = max(0, depth - 1)
        elif c in ";{}" and depth == 0:
            bounds.add(i + 1)
    return sorted(bounds)


def statement_at(code, bounds, position):
    """The statement of code that holds position, its white space collapsed."""
    k = bisect.bisect_right(bounds, position)
    start, end = (bounds[k - 1] if k else 0), (bounds[k] if k < len(bounds) else len(code))
    return " ".join(code[start:end].split())


def uses_in(code, literals=()):
    """({function: [positions of its calls]}, {name: [positions of its other uses]}) of the sensitive names in code, so
    that every use of such a name is counted once: as a call, or as another use. A name followed by "(" is a call, except
    right after a word that is not in NOT_A_TYPE ("TYPE name(...)" declares or defines name, another use). A call of a
    lambda counts like any other call, so a lambda named like a listed function is listed in CALLS with its reason (a
    call of the function itself would otherwise hide among the lambda's calls). C++ file streams and file buffers count
    as the function "fstream", since they open a path too. A literal of [(position, text)] that spells a sensitive name
    (an asm label, a weak reference, a name for dlsym()) is another use of the name."""
    calls, others = collections.defaultdict(list), collections.defaultdict(list)
    for m in NAME.finditer(code):
        qualifier, name = m.groups()
        if not sensitive(name):
            continue
        before = re.search(r"(\w+)\s*$", code[max(0, m.start() - 64):m.start()])
        declared = not qualifier and before and before.group(1) not in NOT_A_TYPE
        (calls if FOLLOWED_BY_CALL.match(code, m.end()) and not declared else others)[name].append(m.start(2))
    for m in re.finditer(r"\b(?:std::)?(?:basic_)?(?:[io]?fstream|filebuf)\b", code):
        calls["fstream"].append(m.start())
    for position, literal in literals:
        if re.fullmatch(r"\w+", literal) and sensitive(literal):
            others[literal].append(position)
    return dict(calls), dict(others)


def wrapper_uses(code):
    """{wrapper: uses} of the LWFC wrappers (WRAPPER) in code."""
    return dict(collections.Counter(m.group(1) or "." + m.group(2) for m in WRAPPER.finditer(code)))


def form_problems(name, code):
    """The forms this test refuses outright: the words of REFUSED, and every directive but those of DIRECTIVES and
    #pragma once."""
    found = ["%s: %s is refused: %s" % (name, m.group(0), REFUSED[m.group(1)]) for m in REFUSED_WORD.finditer(code)]
    for m in re.finditer(r"^[ \t]*#[ \t]*(\w*)(.*)$", code, re.M):
        directive, rest = m.group(1), m.group(2).strip()
        if directive and directive not in DIRECTIVES and (directive, rest) != ("pragma", "once"):
            found.append("%s: the directive #%s %s, which this test does not read" % (name, directive, rest))
    return found


def macro_problems(name, code):
    """Every #define and #undef of code must be a reviewed one (MACROS): a macro can change what a reviewed statement
    means (a priority, a spawn flag, a name) without naming a listed function. A #define whose body names a sensitive
    function hides its calls and uses from the inventory, and one that pastes tokens (##) can make a name that appears
    nowhere: both are refused outright, reviewed or not."""
    found, have = [], []
    for m in re.finditer(r"^[ \t]*#[ \t]*(define|undef)\b(.*)$", code, re.M):
        have.append(" ".join(("#%s%s" % m.groups()).split()))
        d = re.match(r"[ \t]+(\w+)(\([^)]*\))?(.*)$", m.group(2)) if m.group(1) == "define" else None
        if not d:
            continue
        named = sorted({n for _, n in NAME.findall(d.group(3)) if sensitive(n)})
        if named:
            found.append("%s: the macro %s names %s, so the inventory cannot count its uses: call the function directly"
                         % (name, d.group(1), ", ".join(named)))
        if "##" in d.group(3):
            found.append("%s: the macro %s pastes tokens (##), which this test cannot read" % (name, d.group(1)))
    new = collections.Counter(have) - collections.Counter(MACROS.get(name, ()))
    gone = collections.Counter(MACROS.get(name, ())) - collections.Counter(have)
    if new or gone:
        found.append("%s: the macros differ from the reviewed ones (new: %s; reviewed but gone: %s): a macro can change "
                     "what a reviewed statement means; review the policy for it, then MACROS"
                     % (name, sorted(new.elements()), sorted(gone.elements())))
    return found


def include_problems(sources):
    """Every #include of {file: C++ text}, read as the compiler reads it (decomment), must resolve, as the QNX build's
    -Iinclude resolves it (a quoted name first next to the including file), to a file the test reads, or, for <name>, to
    a header outside the repository (the SDP's). -Iinclude also reaches include/guardianlab and include/loadwise, which
    the test does not read."""
    found = []
    for name, text in sorted(sources.items()):
        for line in decomment(text).splitlines():
            if not INCLUDE_LINE.match(line):
                continue
            m = re.fullmatch(r'\s*#\s*include\s*(?:"([^"]+)"|<([^>]+)>)\s*', line)
            if not m:
                found.append("%s: an include this test cannot resolve: %s" % (name, line.strip()))
                continue
            quoted, target = m.group(1) is not None, m.group(1) or m.group(2)
            tried = ([posixpath.dirname(name)] if quoted else []) + ["include"]
            hits = [p for p in (posixpath.normpath(posixpath.join(d, target)) for d in tried)
                    if p in sources or (not p.startswith("../") and (ROOT / p).is_file())]
            if hits and hits[0] not in sources:
                found.append("%s includes %s, which this test does not read: review it, or move the code into "
                             "include/lwfc" % (name, hits[0]))
            elif not hits and quoted:
                found.append('%s includes "%s", which is not a file of the repository' % (name, target))
    return found


def pinned_pattern(statements):
    """A regex for statements that follow each other directly, white space aside."""
    parts = []
    for statement in statements:
        tokens = re.findall(r"\w+|[^\w\s]", statement)
        regex = re.escape(tokens[0])
        for left, right in zip(tokens, tokens[1:]):
            regex += (r"\s+" if re.match(r"\w", left[-1]) and re.match(r"\w", right[0]) else r"\s*") + re.escape(right)
        parts.append(regex)
    return re.compile(r"(?<![\w.])(?<!->)(?<!::)" + r"\s*".join(parts))


def pinned_problems(sources):
    """Every pinned statement that does not occur as often as PINNED says, and every name of ASSIGNED that its file
    assigns more or less often."""
    found = []
    for name in sorted(set(PINNED) | set(ASSIGNED)):
        if name not in sources:
            found.append("%s is missing: PINNED and ASSIGNED name it" % name)
            continue
        code = cpp_code(sources[name])[0]
        for statements, times in PINNED.get(name, ()):
            have = len(pinned_pattern(statements).findall(code))
            if have != times:
                found.append("%s: the pinned statements %s occur %d time(s), PINNED expects %d: review the policy for the "
                             "change, then PINNED" % (name, " ".join(statements), have, times))
        for field, times in ASSIGNED.get(name, {}).items():
            have = len(re.findall(r"(?<!\w)%s\s*(?:[-+*/%%&|^]|<<|>>)?=(?!=)" % re.escape(field), code))
            if have != times:
                found.append("%s assigns %s %d time(s), ASSIGNED expects %d: review the policy for the change, then "
                             "ASSIGNED" % (name, field, have, times))
    return found


def path_literals(literals):
    """(the bare paths, the number of other literals) among the literals that start with /, name /dev or /proc, or hold
    dev/, proc/ or lwfc/."""
    named = [s for s in literals if re.search(r"^/|/(?:dev|proc)\b|(?:dev|proc|lwfc)/", s)]
    bare = sorted(s for s in named if re.fullmatch(r"/[\w./%+-]*", s))
    return bare, len(named) - len(bare)


def inventory(sources):
    """The calls ({file: {function: count}}), the other uses with their statements ({file: {name: [statement]}}), the
    uses of the LWFC wrappers and the path literals of {file: C++ text}, in the form of CALLS, NON_CALLS, WRAPPERS and
    PATH_LITERALS."""
    calls, others, wrappers, paths = {}, {}, {}, {}
    for name, text in sorted(sources.items()):
        code, literals = scan(text)
        called, used = uses_in(code, literals)
        if called:
            calls[name] = {function: len(at) for function, at in called.items()}
        if used:
            bounds = statement_bounds(code)
            others[name] = {u: sorted(statement_at(code, bounds, p) for p in at) for u, at in used.items()}
        wrapped = wrapper_uses(code)
        if wrapped:
            wrappers[name] = wrapped
        bare, rest = path_literals([s for _, s in literals])
        if bare or rest:
            paths[name] = (bare, rest)
    return calls, others, wrappers, paths


def inventory_problems(sources):
    """Every difference between {file: C++ text} and the reviewed inventory, the refused forms, the macro and include
    rules and the pinned statements (empty when everything matches)."""
    calls, others, wrappers, paths = inventory(sources)
    found = []
    for name in sorted(set(calls) | set(CALLS)):
        have, want = calls.get(name, {}), CALLS.get(name, {})
        for function in sorted(set(have) | set(want)):
            if have.get(function, 0) != want.get(function, 0):
                found.append("%s calls %s %d time(s), the reviewed inventory lists %d: review the policy for it, then CALLS"
                             % (name, function, have.get(function, 0), want.get(function, 0)))
    for name in sorted(set(others) | set(NON_CALLS)):
        have, want = others.get(name, {}), NON_CALLS.get(name, {})
        for used in sorted(set(have) | set(want)):
            new = collections.Counter(have.get(used, ())) - collections.Counter(want.get(used, ()))
            gone = collections.Counter(want.get(used, ())) - collections.Counter(have.get(used, ()))
            if new or gone:
                found.append("%s uses the name %s %d time(s) other than in a call, the reviewed inventory lists %d (not "
                             "reviewed: %s; reviewed but gone: %s): if it is the function (its address, an alias, a "
                             "declaration, a literal that spells it), review the policy for it; then NON_CALLS"
                             % (name, used, len(have.get(used, ())), len(want.get(used, ())), sorted(new.elements()),
                                sorted(gone.elements())))
    for name in sorted(set(wrappers) | set(WRAPPERS)):
        have, want = wrappers.get(name, {}), WRAPPERS.get(name, {})
        for wrapper in sorted(set(have) | set(want)):
            if have.get(wrapper, 0) != want.get(wrapper, 0):
                found.append("%s uses the LWFC wrapper %s %d time(s), the reviewed inventory lists %d: a new channel, "
                             "client or call through it can need a rule; review the policy for it, then WRAPPERS"
                             % (name, wrapper, have.get(wrapper, 0), want.get(wrapper, 0)))
    for name, text in sorted(sources.items()):
        code = cpp_code(text)[0]
        found += form_problems(name, code) + macro_problems(name, code)
    found += include_problems(sources) + pinned_problems(sources)
    for name in sorted(set(paths) | set(PATH_LITERALS)):
        (bare, rest), (want_bare, want_rest) = paths.get(name, ([], 0)), PATH_LITERALS.get(name, ([], 0))
        for path in sorted(set(bare) | set(want_bare)):
            if bare.count(path) != want_bare.count(path):
                found.append("%s names the path %s %d time(s), the reviewed inventory lists %d: review the policy for it, "
                             "then PATH_LITERALS" % (name, path, bare.count(path), want_bare.count(path)))
        if rest != want_rest:
            found.append("%s has %d literal(s) that mention a path without being one (log text in the reviewed sources), "
                         "the reviewed inventory lists %d: review them, then PATH_LITERALS" % (name, rest, want_rest))
    return found


class Code:
    """The LWFC process set as its unchanged C++ sources describe it, or, for the negative cases, as {file: C++ text}
    describes it."""

    def __init__(self, sources=None):
        read = source if sources is None else sources.__getitem__
        self.msg = read("include/lwfc/qnx/msg.hpp")
        self.qnx = read("include/lwfc/qnx/qnx.hpp")
        self.services = read("include/lwfc/qnx/services.hpp")
        self.supervision = read("include/lwfc/qnx/supervision.hpp")
        site = read("include/lwfc/site.hpp")
        model = read("include/lwfc/site_model.inc")

        # Roles in the order of the Role enum, and their names.
        ids = [item.split("=")[0].strip() for item in re.search(r"enum Role : int \{(.*?)\};", self.msg).group(1).split(",")]
        names = re.findall(r'"([a-z_.]+)"', re.search(r"role_names\[kRoles\] = \{(.*?)\};", self.msg, re.S).group(1))
        need(ids[-1] == "kRoles" and len(names) == len(ids) - 1, "the Role enum and role_names")
        self.role_of = dict(zip(ids[:-1], names))

        # The static spawn table of lwfc_super, and lwfc_super itself.
        table = re.search(r"constexpr Entry table\[ipc::kRoles\] = \{(.*?)\n\};", self.supervision, re.S).group(1)
        rows = re.findall(r'\{ipc::(kRole\w+), "(\w+)", (?:"(\w+)"|nullptr), (\d+)\}', table)
        need(rows and len(rows) == table.count("{ipc::"), "a spawn-table row")
        self.super = re.search(r'const char\* const kName = "(\w+)";', read("runtime/lwfc/lwfc_super.cpp")).group(1)
        self.priority = {self.super: int(re.search(r"kSuperPriority = (\d+);", self.supervision).group(1))}
        self.processes = [(self.super, self.super, None)]
        for rid, binary, cell, priority in rows:
            role = self.role_of[rid]
            need(role == binary + ("." + cell if cell else ""), "role %s for %s %s" % (role, binary, cell))
            self.processes.append((role, binary, cell or None))
            self.priority[role] = int(priority)
        self.children = self.processes[1:]
        self.binary = {role: binary for role, binary, _ in self.processes}
        self.cell = {role: cell for role, _, cell in self.processes}
        self.cpp = {b: read("runtime/lwfc/%s.cpp" % b) for b in dict.fromkeys(self.binary.values())}
        self.everything = "".join(read("include/lwfc/qnx/%s.hpp" % h) for h in QNX_HEADERS) + "".join(self.cpp.values())
        # Every C++ file the set's ELFs can be built from: all LWFC headers and the source of each binary of the set.
        if sources is None:
            headers = sorted(p for p in (ROOT / "include" / "lwfc").rglob("*") if p.suffix in (".hpp", ".h", ".inc"))
            self.sources = {p.relative_to(ROOT).as_posix(): p.read_text(encoding="utf-8") for p in headers}
            self.sources.update(("runtime/lwfc/%s.cpp" % b, text) for b, text in self.cpp.items())
        else:
            self.sources = dict(sources)

        # Names: lwfc_traffic's constant, and the cell prefix followed by a cell name of the site model.
        self.traffic_name = re.search(r'constexpr const char\* kTrafficName = "(\w+)";', self.msg).group(1)
        self.cell_prefix = re.search(r'cell_service_name\(int cell\) \{ return std::string\("(\w+)"\) \+ site::cells\[cell\]\.name; \}',
                                     self.msg).group(1)
        cells = re.search(r"constexpr Cell cells\[\]=\{\n(.*?)\n\};", model, re.S).group(1)
        self.site_cells = re.findall(r'^\{"(\w+)",', cells, re.M)
        enum = re.search(r"enum CellIndex \{(.*?)\};", site).group(1)
        self.cell_index = {k.strip(): int(v) for k, v in (item.split("=") for item in enum.split(","))}
        need(NAME_PREFIX in self.msg, "msg.hpp no longer says where name_attach() registers the names")
        spawn = body(self.cpp[self.super], "auto spawn = [&](Child& c)")
        need(re.search(r"std::vector<std::string> av = \{path\};\s*if \(e\.cell\) av\.push_back\(e\.cell\);", spawn),
             "lwfc_super passes the cell of its table row as argv[1]")
        self._servers()
        self._clients()
        self._abilities()

    def name(self, role, expr):
        """The name a C++ expression in the source of role gives to name_attach() or to a qnx::Client."""
        text = self.cpp[self.binary[role]]
        expr = expr.strip()
        local = re.fullmatch(r"(\w+)\.c_str\(\)", expr)
        if local:
            init = re.search(r"const std::string %s = (.+?);" % local.group(1), text)
            need(init, "the string %s in %s" % (local.group(1), self.binary[role]))
            expr = init.group(1).strip()
        if expr == "ipc::kTrafficName":
            return self.traffic_name
        cell = re.fullmatch(r"ipc::cell_service_name\((\w+(?:\.\w+)?)\)", expr)
        if cell and cell.group(1) == "args.cell":
            # lwfc_cell serves the cell named by its argv[1], which lwfc_super fills from the spawn table.
            need("a.cell = cell_index(argv[1]);" in text and self.cell[role], "the cell argument of " + role)
            return self.cell_prefix + self.cell[role]
        if cell and cell.group(1) in self.cell_index:
            return self.cell_prefix + self.site_cells[self.cell_index[cell.group(1)]]
        raise AssertionError("%s: a name this test cannot resolve: %s" % (self.binary[role], expr))

    def _servers(self):
        named = body(self.qnx, "bool open(const char* name, unsigned flags)")
        need("chid = ChannelCreate(flags);" in named and "attach = name_attach(dpp, name, 0);" in named, "qnx::NamedChannel::open")
        server_flags = re.search(r"constexpr unsigned kServerFlags = ([^;]+);", self.qnx).group(1)
        self.attaches, self.public = set(), set()
        for role, binary, _ in self.processes:
            text = self.cpp[binary]
            channels, opens = re.findall(r"qnx::NamedChannel (\w+);", text), 0
            # every NamedChannel of the source is one of these, and every member open() an open of one of them
            need(len(re.findall(r"(?<!\w)NamedChannel(?!\w)", text)) == len(channels), "a qnx::NamedChannel form in " + binary)
            for var in channels:
                for expr, flags in re.findall(r"\b%s\.open\((.+?),\s*(qnx::kServerFlags)\)" % var, text):
                    opens += 1
                    self.attaches.add((role, NAME_PREFIX + self.name(role, expr)))
                    if "_NTO_CHF_PRIVATE" not in server_flags:
                        self.public.add(role)
            need(len(re.findall(r"(?:\.|->)\s*open\s*\(", text)) == opens, "an open() this test cannot read in " + binary)
            for flags in re.findall(r"\bChannelCreate\(([^)]*)\)", text):
                if "_NTO_CHF_PRIVATE" not in flags:
                    self.public.add(role)
            if re.search(r"\bdispatch_create\(\)", text):  # a resource manager's own channel: public
                self.public.add(role)
            if re.search(r"\bresmgr_attach\(", text):
                calls = re.findall(r"\bresmgr_attach\(dpp, &rattr, kPaths\[k\], (_FTYPE_\w+), 0,", text)
                need(calls == ["_FTYPE_ANY"] and len(re.findall(r"\bresmgr_attach\(", text)) == 1, "resmgr_attach in " + binary)
                for path in re.findall(r'"([^"]+)"', re.search(r"kPaths\[kFiles\] = \{(.*?)\};", text).group(1)):
                    self.attaches.add((role, path))
        self.server_of = {path[len(NAME_PREFIX):]: role for role, path in self.attaches if path.startswith(NAME_PREFIX)}

    def _clients(self):
        self.edges = set()
        for role, binary, _ in self.processes:
            text = self.cpp[binary]
            clients = re.findall(r"\bqnx::Client \w+\((ipc::\w+(?:\(\w+\))?)\);", text)
            owners = re.findall(r"\bOwner \w+\((ipc::\w+(?:\(\w+\))?),", text)
            if owners:
                need(re.search(r"Owner\(const std::string& name, [^)]*\) : client\(name\)", text) and "qnx::Client client;" in text,
                     "Owner wraps a qnx::Client in " + binary)
            members = text.count("qnx::Client client;")
            pointers = len(re.findall(r"qnx::Client\* \w+ = nullptr;", text))
            # every Client of the source, under any qualifier, is one of these forms
            need(len(re.findall(r"(?<!\w)Client(?!\w)", text)) == len(clients) + members + pointers,
                 "a qnx::Client form in " + binary)
            for expr in clients + owners:
                name = self.name(role, expr)
                need(name in self.server_of, "%s opens %s, which no process attaches" % (role, name))
                self.edges.add((role, self.server_of[name]))

    def _abilities(self):
        lock = body(self.qnx, "inline Abilities lock_abilities(const User& user, bool lockdown)")
        self.kept_by_services = re.findall(r"PROCMGR_ADN_ROOT \| PROCMGR_AOP_ALLOW \| PROCMGR_AID_(\w+)", lock)
        need("PROCMGR_ADN_ROOT | PROCMGR_AOP_DENY | PROCMGR_AOP_LOCK | PROCMGR_AID_EOL" in lock, "lock_abilities")
        need("mlockall(" in self.qnx[self.qnx.index("inline int lock_memory()"):][:120], "lock_memory")
        sup = self.cpp[self.super]
        call = re.search(r"int r = procmgr_ability\(0, (.*?)\);", sup, re.S).group(1)
        self.denied_by_super = re.findall(r"PROCMGR_ADN_ROOT \| PROCMGR_AOP_DENY \| PROCMGR_AOP_LOCK \| PROCMGR_AID_(\w+)", call)
        need(call.rstrip().endswith("PROCMGR_AID_EOL"), "lwfc_super's LOCKDOWN leaves every other ability as it was")
        say = re.sub(r'"\s+"', "", re.search(r'qnx::say\("SUPER", "LOCKDOWN".*?\);', sup, re.S).group(0))
        self.denied_count_printed = int(re.search(r"denied_root_abilities=(\d+)", say).group(1))
        self.kept_by_super = re.search(r"kept=([a-z_,]+),result=", say).group(1).split(",")
        loader = {a.lower() for a in self.kept_by_services if a != "CHANNEL_CONNECT"}  # connects are rules, not grants
        self.abilities = {}
        for role, binary, _ in self.processes:
            text = self.cpp[binary]
            have = set(loader)  # every process is dynamically linked: the loader maps its libraries
            if "qnx::lock_memory()" in text:
                have.add("mem_lock")
            if re.search(r"\bposix_spawn\(", text):
                have.add("spawn")
                if "settypeid" in self.kept_by_super and role == self.super:
                    have.add("settypeid")
            if "POSIX_SPAWN_SETPGROUP" in text:
                have.add("pgrp")
            if role in self.public:
                have.add("public_channel")
            if re.search(r"\bresmgr_attach\(", text):
                have.add("pathspace")
            self.abilities[role] = have


_CODE = []


def code():
    if not _CODE:
        _CODE.append(Code())
    return _CODE[0]


def registered_runs():
    """[(folder, lwfc_super's stdout lines, run.json)] of every registered run in results/lwfc (in CI's core cone)."""
    runs = []
    for path in sorted((ROOT / "results" / "lwfc").glob("*/run.json")):
        record = json.loads(path.read_text(encoding="utf-8"))
        if record.get("purpose") != "registered guest run":
            continue
        text = (path.parent / "controller" / "super.ndjson").read_text(encoding="utf-8")
        runs.append((path.parent, [json.loads(x)["line"] for x in text.splitlines() if x.strip()], record))
    return runs


def registered_build():
    """(plan.json's registered_build, {run: SHA-256 of the build receipt the run carries}, that receipt): every registered
    run keeps the build receipt of its ELFs byte for byte as controller/qnx-build.json (results/lwfc, in CI's core
    cone)."""
    build = json.loads((ROOT / "results" / "lwfc" / "plan.json").read_text(encoding="utf-8"))["registered_build"]
    carried, receipt = {}, None
    for run, _, _ in registered_runs():
        data = (run / "controller" / "qnx-build.json").read_bytes()
        carried[run.name] = hashlib.sha256(data).hexdigest()
        receipt = json.loads(data.decode("utf-8"))
    return build, carried, receipt


def registered_source_problems(sources, receipt, binaries):
    """Every difference between {file: C++ text} and the sources of a build, as its build receipt records them: the same
    C++ files with the receipt's LF SHA-256, and each of binaries built by one command from its own .cpp alone, with
    _QNX_SOURCE as the only macro and -Iinclude as the only include path, as MACROS and include_problems assume."""
    found = []
    recorded = {p: d for p, d in receipt["source_sha256_lf"].items() if p.endswith((".hpp", ".h", ".inc", ".cpp"))}
    for path in sorted(set(recorded) | set(sources)):
        if path not in sources:
            found.append("%s is a source of the registered build that this test does not read" % path)
        elif path not in recorded:
            found.append("%s is read by this test but is no source of the registered build" % path)
        elif hashlib.sha256(sources[path].replace("\r\n", "\n").encode("utf-8")).hexdigest() != recorded[path]:
            found.append("%s differs from the registered build (LF SHA-256 %s...): the policy was reviewed for the "
                         "registered sources; review it for the change, then bind this test to the reviewed sources"
                         % (path, recorded[path][:8]))
    options = [f for f in receipt["flags"] if f.startswith(("-D", "-U", "-I", "-i", "-Wp,", "-X"))]
    if options != ["-D_QNX_SOURCE", "-Iinclude"]:
        found.append("the build's preprocessor options %s are not -D_QNX_SOURCE -Iinclude, which this test assumes" % options)
    if sorted(receipt["commands"]) != sorted(binaries):
        found.append("the build makes %s, the spawn table names %s" % (sorted(receipt["commands"]), sorted(binaries)))
    for binary, command in sorted(receipt["commands"].items()):
        libraries = receipt["libraries"].get(binary, [])
        want = ([receipt["compiler"]] + receipt["flags"] + ["runtime/lwfc/%s.cpp" % binary, "-o",
                "build/gcc_ntox86_64/lwfc/%s" % binary] + libraries)
        if command != want or not all(re.fullmatch(r"-l\w+", x) for x in libraries):
            found.append("the build command of %s is not one compile of runtime/lwfc/%s.cpp with the build's flags and "
                         "its libraries: %s" % (binary, binary, " ".join(command)))
    return found


class Policy:
    """The statements of QNX 8.0 security policy texts that this floor uses, expanded to plain rules. Any other kind
    of statement, and any undeclared type, is refused, so a new kind of rule cannot pass unchecked."""

    SET = r"\{[^{}]*\}|\w+"
    MODIFIERS = {"nonroot", "unlock", "noinherit"}

    def __init__(self, *texts):
        self.types, self.attributes = {}, set()
        self.abilities, self.ranges, self.modifiers = {}, {}, {}
        self.connect, self.attach, self.link, self.derive = set(), set(), set(), set()
        self.channel_types, self.prefixed = [], []
        for text in texts:
            for statement in self.statements(text):
                self.add(statement)

    @staticmethod
    def statements(text):
        parts = re.sub(r"#[^\n]*", "", text).split(";")
        if parts[-1].strip():
            raise ValueError("text after the last statement: " + parts[-1].strip()[:40])
        return [" ".join(p.split()) for p in parts[:-1] if p.strip()]

    def names(self, spec):
        out = []
        for item in (spec.strip("{} ").split() if spec.startswith("{") else [spec]):
            if item in self.attributes:
                out += [t for t, attrs in self.types.items() if item in attrs]
            elif item in self.types:
                out.append(item)
            else:
                raise ValueError("undeclared type or attribute: " + item)
        return out

    def add(self, s):
        m = re.fullmatch(r"type (\w+)((?: ?, ?\w+)*)", s)
        if m:
            attrs = set(re.findall(r"\w+", m.group(2)))
            if m.group(1) in self.types or attrs - self.attributes:
                raise ValueError("bad type statement: " + s)
            self.types[m.group(1)] = attrs
            return
        m = re.fullmatch(r"attribute (\w+)", s)
        if m:
            self.attributes.add(m.group(1))
            return
        m = re.fullmatch(r"allow (%s) ?(%s) ?: ?ability ?(\{[^{}]*\}|[\w:, -]+)" % (self.SET, self.SET), s)
        if m:
            if m.group(2) != "self":
                raise ValueError("an ability rule names self: " + s)
            for subject in self.names(m.group(1)):
                self.grant(subject, m.group(3).strip("{} "))
            return
        m = re.fullmatch(r"allow (%s) ?(%s) ?: ?channel connect" % (self.SET, self.SET), s)
        if m:
            for subject in self.names(m.group(1)):
                for obj in ([subject] if m.group(2) == "self" else self.names(m.group(2))):
                    self.connect.add((subject, obj))
            return
        m = re.fullmatch(r"(allow_attach|allow_link) (%s) (\{[^{}]*\}|\S+)(?: (\w+))?" % self.SET, s)
        if m:
            paths = m.group(3).strip("{} ").split() if m.group(3).startswith("{") else [m.group(3)]
            if m.group(4):
                self.channel_types.append(s)
            for subject in self.names(m.group(2)):
                for path in paths:
                    if re.match(r"[\w+*]+:", path):
                        self.prefixed.append((subject, path))
                    (self.attach if m.group(1) == "allow_attach" else self.link).add((subject, path))
            return
        m = re.fullmatch(r"derive_type (%s) (%s) (\w+)" % (self.SET, self.SET), s)
        if m:
            labels = m.group(2).strip("{} ").split() if m.group(2).startswith("{") else [m.group(2)]
            target = self.names(m.group(3))
            for subject in self.names(m.group(1)):
                for label in labels:
                    self.derive.add((subject, label, target[0]))
            return
        raise ValueError("a statement this test does not check: " + s)

    def grant(self, subject, items):
        self.abilities.setdefault(subject, set())
        for name, values in re.findall(r"(\w+)(?: ?: ?([\w-]+(?: ?, ?[\w-]+)*))?", items):
            if name in self.MODIFIERS:
                self.modifiers.setdefault(subject, set()).add(name)
                continue
            self.abilities[subject].add(name)
            if values:
                self.ranges.setdefault(subject, {}).setdefault(name, set()).update(v.strip() for v in values.split(","))


def policy(name):
    return Policy((POLICY / name).read_text(encoding="utf-8"))


def diff(kind, rules, needed, join=" "):
    """Rules without a counterpart in the code, then code items without a rule."""
    show = lambda item: join.join(item) if isinstance(item, tuple) else item  # noqa: E731
    found = ["%s %s has no counterpart in the code" % (kind, show(x)) for x in sorted(rules - needed)]
    return found + ["%s %s is used by the code but has no rule" % (kind, show(x)) for x in sorted(needed - rules)]


def structural(p):
    """What no base variant may contain: links, channel types, prefixes, modifiers and rules for type default."""
    found = ["allow_link %s %s has no counterpart in the code: no LWFC process makes a procmgr link" % x for x in sorted(p.link)]
    found += ["a channel type on an attach rule has no counterpart in the code: " + s for s in p.channel_types]
    found += ["a file-type prefix on %s %s: the code attaches with _FTYPE_ANY" % x for x in p.prefixed]
    found += ["modifier %s on %s: the set runs as root and keeps the policy's abilities locked" % (m, t)
              for t, mods in sorted(p.modifiers.items()) for m in sorted(mods)]
    if DEFAULT in p.types:
        found.append("type default appears in a P2 file; only default-permissive.secpol (P1) has rules for it")
    return found


def per_role_problems(p, c):
    """Every difference between lwfc.secpol and the code (empty when every rule and every use match)."""
    found = []
    want = {role_type(r) for r, _, _ in c.processes}
    if set(p.types) != want:
        found.append("types %s differ from the roles of the code %s" % (sorted(p.types), sorted(want)))
    found += diff("connect rule", p.connect, {(role_type(a), role_type(b)) for a, b in c.edges}, " -> ")
    found += diff("attach rule", p.attach, {(role_type(r), path) for r, path in c.attaches})
    found += diff("derive rule", p.derive, {(role_type(c.super), derive_name(r), role_type(r)) for r, _, _ in c.children})
    for role, _, _ in c.processes:
        found += diff("ability of " + role_type(role), p.abilities.get(role_type(role), set()), c.abilities[role])
    want_ranges = {role_type(c.super): {"settypeid": {role_type(r) for r, _, _ in c.children}}}
    if p.ranges != want_ranges:
        found.append("ability ranges %s differ from the settypeid range the spawn table needs %s" % (p.ranges, want_ranges))
    return found + structural(p)


def single_problems(p, c):
    """Every difference between lwfc-single.secpol and the code, with every role mapped to lwfc_t."""
    found = []
    if set(p.types) != {SINGLE_TYPE}:
        found.append("types %s: the single-type variant declares %s only" % (sorted(p.types), SINGLE_TYPE))
    found += diff("connect rule", p.connect, {(SINGLE_TYPE, SINGLE_TYPE)} if c.edges else set(), " -> ")
    found += diff("attach rule", p.attach, {(SINGLE_TYPE, path) for _, path in c.attaches})
    found += diff("derive rule", p.derive, set())
    found += diff("ability of " + SINGLE_TYPE, p.abilities.get(SINGLE_TYPE, set()), set().union(*c.abilities.values()))
    if p.ranges != {SINGLE_TYPE: {"settypeid": {SINGLE_TYPE}}}:
        found.append("ability ranges %s: the children inherit lwfc_t, so settypeid names lwfc_t only" % p.ranges)
    return found + structural(p)


def addon_problems(p):
    """default-permissive.secpol: type default may attach and link any path, and nothing else."""
    found = []
    if set(p.types) != {DEFAULT} or p.attributes:
        found.append("the add-on declares %s; it names type default only" % sorted(p.types))
    found += diff("attach rule", p.attach, {(DEFAULT, "/...")})
    found += diff("link rule", p.link, {(DEFAULT, "/...")})
    if p.abilities or p.connect or p.derive or p.channel_types or p.modifiers:
        found.append("the add-on grants more than path attaches and links to type default")
    return found


def graph_block(c):
    """The README table of the code's IPC graph, attaches and abilities, as this test reads them."""
    rows = [GRAPH_BEGIN,
            "| Process (role) | Type in `lwfc.secpol` | Connects to (`qnx::Client`) | Attaches | Abilities the code uses |",
            "|---|---|---|---|---|"]
    for role, _, _ in c.processes:
        to = ", ".join("`%s`" % s for s in sorted(s for a, s in c.edges if a == role)) or "nothing"
        at = ", ".join("`%s`" % path for path in sorted(path for r, path in c.attaches if r == role)) or "nothing"
        rows.append("| `%s` | `%s` | %s | %s | %s |" % (role, role_type(role), to, at, ", ".join("`%s`" % a for a in sorted(c.abilities[role]))))
    return "\n".join(rows + [GRAPH_END])


class Sources(unittest.TestCase):
    """What the code itself establishes before any policy rule is compared with it."""

    def test_every_connection_goes_through_qnx_client(self):
        c = code()
        send = body(c.qnx, "int send(const void* msg, std::size_t bytes")
        self.assertIn("coid_ = name_open(name_.c_str(), 0);", send)
        self.assertIn("MsgSend(coid_, msg, bytes, reply, reply_bytes)", send)
        # One name_open() and one MsgSend*() call in the whole QNX side of the set: both in qnx::Client::send.
        self.assertEqual(len(re.findall(r"\bname_open\w*\([^)]", c.everything)), 1)
        self.assertEqual(re.findall(r"\bMsgSend\w*\(", c.everything), ["MsgSend("])
        self.assertEqual(len(re.findall(r"\bname_attach\w*\([^)]", c.everything)), 1, "name_attach only in qnx::NamedChannel::open")
        # Connections to a process's own channel need no rule: the timer side channels and statusd's message_connect.
        attaches = re.findall(r"\bConnectAttach\w*\(([^)]*)\)", c.everything)
        self.assertTrue(attaches and all(a.startswith("0, 0, ") for a in attaches), attaches)
        self.assertEqual(re.findall(r"\bmessage_connect\w*\(([^)]*)\)", c.everything), ["dpp, MSG_FLAG_SIDE_CHANNEL"])
        # No procmgr link, so no allow_link rule for an LWFC type.
        self.assertIsNone(re.search(r"\b(?:pathmgr_symlink|pathmgr_link|procmgr_symlink)\(", c.everything))
        # lwfc_super's own channel is private: nothing may connect to it.
        self.assertIn("ChannelCreate(_NTO_CHF_PRIVATE | _NTO_CHF_FIXED_PRIORITY)", c.cpp[c.super])

    def test_clients_agree_with_the_servers_admission(self):
        """The graph read from the clients equals the one the servers' user-space checks admit."""
        c = code()
        may = body(c.services, "bool may_send(std::uint16_t type, int sender, int claimed_cell, int parent) const")
        senders = set()
        for ret in re.findall(r"return ([^;]+);", may):
            if "sender == parent" in ret:  # the roster: lwfc_traffic's parent, lwfc_super
                senders.add(c.super)
            senders.update(c.role_of[r] for r in re.findall(r"pid_\[(kRole\w+)\]", ret))
            if "pid_[cell_role(claimed_cell)]" in ret:
                senders.update(r for r, _, cell in c.children if cell)
        traffic = c.server_of[c.traffic_name]
        self.assertEqual({a for a, b in c.edges if b == traffic}, senders)
        self.assertIn("if (svc.gw_pid() <= 0 || info.pid != svc.gw_pid())", c.cpp["lwfc_cell"])
        gateway = c.role_of["kRoleGw"]
        for role, _, cell in c.children:
            if cell:
                self.assertEqual({a for a, b in c.edges if b == role}, {gateway}, role)
        self.assertEqual({a for a, _ in c.edges} | {b for _, b in c.edges}, {r for r, _, _ in c.processes})

    def test_priorities_and_port_need_no_ability(self):
        c = code()
        self.assertLessEqual(max(c.priority.values()), UNPRIVILEGED_PRIORITY_MAX, c.priority)
        self.assertEqual(c.priority, contract.PRIORITIES)
        self.assertGreaterEqual(contract.UDP_PORT, FIRST_UNPRIVILEGED_PORT)
        self.assertIn("int port = %d;" % contract.UDP_PORT, c.cpp["lwfc_gw"])

    def test_procmgr_ability_calls(self):
        c = code()
        # Three calls: drop_root and lock_abilities (qnx.hpp) and lwfc_super's LOCKDOWN. A new one needs a policy review.
        self.assertEqual(len(re.findall(r"\bprocmgr_ability\(0,", c.everything)), 3)
        self.assertEqual(c.kept_by_services, ["PROT_EXEC", "MAP_FIXED", "CHANNEL_CONNECT"])
        self.assertEqual(len(c.denied_by_super), c.denied_count_printed)
        self.assertIn("settypeid", c.kept_by_super)
        for kept in ("SETTYPEID", "SPAWN", "PGRP", "PROT_EXEC", "MAP_FIXED", "MEM_LOCK"):
            self.assertNotIn(kept, c.denied_by_super)
        for role, binary, _ in c.children:
            self.assertIn("qnx::lock_abilities(", c.cpp[binary], role)

    def test_the_sources_are_those_of_the_registered_build(self):
        """The C++ files this test reads are byte for byte (LF) the sources of the registered ELFs: plan.json's
        registered_build names the SHA-256 of their build receipt, every registered run carries that receipt
        (controller/qnx-build.json), and the receipt names the ELFs, the LF SHA-256 of every source and the command that
        built each ELF. So the rules and the reviewed inventory are those of the registered ELFs, and a change to any of
        these sources fails here, whatever its form, until the policy has been reviewed for it."""
        c = code()
        build, carried, receipt = registered_build()
        self.assertTrue(carried)
        self.assertEqual(set(carried.values()), {build["build_receipt_sha256"]}, carried)
        self.assertEqual(receipt["elf_sha256"], build["elf_sha256"])
        self.assertEqual(registered_source_problems(c.sources, receipt, set(c.binary.values())), [])

    def test_every_sensitive_call_and_path_is_reviewed(self):
        """The inventory: no call or path literal that the derived rules cannot see, beyond the reviewed ones."""
        c = code()
        self.assertEqual(inventory_problems(c.sources), [])
        # Only lwfc_statusd names an LWFC path, and only the paths it attaches: no process of the set opens an LWFC
        # path, or an LWFC name by its /dev/name path, from a literal.
        named = {(f, p) for f, text in c.sources.items() for p in path_literals(cpp_code(text)[1])[0] if LWFC_PATH.match(p)}
        self.assertEqual(named, {("runtime/lwfc/%s.cpp" % c.binary[r], p) for r, p in c.attaches if not p.startswith(NAME_PREFIX)})
        flags = re.search(r"posix_spawnattr_setflags\(&attr, ([^;]*)\);", c.cpp[c.super]).group(1)
        self.assertEqual({f.strip() for f in flags.split("|")}, SPAWN_FLAGS)

    def test_every_registered_run_ran_the_set_as_root(self):
        """Why the abilities are granted to root only: no registered run used -U (results/lwfc, in CI's core cone)."""
        runs = registered_runs()
        self.assertTrue(runs)
        for run, lines, record in runs:
            with self.subTest(run=run.name):
                self.assertEqual({re.search(r"user=(\w+)", x).group(1) for x in lines if " START " in x}, {"root"})
                ready = [x for x in lines if " READY " in x]
                self.assertTrue(ready)
                self.assertEqual({re.search(r"uid=(\d+)", x).group(1) for x in ready}, {"0"})
                self.assertNotIn("-U", record["controller"]["super_args"])

    def test_every_registered_run_stayed_in_the_unprivileged_range(self):
        """The ports and priorities the runs recorded, not only the code's defaults: lwfc_super passes --port to lwfc_gw,
        so no network/privport and no priority ability was needed in any registered run."""
        runs = registered_runs()
        self.assertTrue(runs)
        for run, lines, _ in runs:
            with self.subTest(run=run.name):
                ports = [int(p) for x in lines if " START " in x or " READY " in x for p in re.findall(r"\b(?:udp_)?port=(\d+)", x)]
                self.assertTrue(ports)
                self.assertGreaterEqual(min(ports), FIRST_UNPRIVILEGED_PORT, ports)
                priorities = [int(p) for x in lines if " START " in x or " READY " in x for p in re.findall(r"\bsched=[A-Z]+(\d+)", x)]
                priorities += [int(p) for x in lines if " SPAWN " in x for p in re.findall(r"\bpriority=(\d+)", x)]
                self.assertTrue(priorities)
                self.assertLessEqual(max(priorities), UNPRIVILEGED_PRIORITY_MAX, priorities)

    def test_every_registered_run_locked_down_as_the_code_says(self):
        """lwfc_super's LOCKDOWN line in every registered run: as many root abilities denied as the code denies, the
        abilities it keeps, and procmgr_ability() returning 0 (README limit 6 names the count)."""
        c = code()
        runs = registered_runs()
        self.assertTrue(runs)
        for run, lines, _ in runs:
            with self.subTest(run=run.name):
                lockdown = [x for x in lines if " LOCKDOWN " in x]
                self.assertEqual(len(lockdown), 1, lockdown)
                self.assertEqual(int(re.search(r"\bdenied_root_abilities=(\d+)", lockdown[0]).group(1)), c.denied_count_printed)
                self.assertEqual(re.search(r"\bkept=([a-z_,]+),result=", lockdown[0]).group(1).split(","), c.kept_by_super)
                self.assertEqual(re.search(r",result=(-?\d+),", lockdown[0]).group(1), "0")


class Rules(unittest.TestCase):
    """Each policy file against the code: no rule without a counterpart, no use without a rule."""

    def test_per_role_policy(self):
        self.assertEqual(per_role_problems(policy(compile_policy.PER_ROLE), code()), [])

    def test_single_type_policy(self):
        self.assertEqual(single_problems(policy(compile_policy.SINGLE), code()), [])

    def test_permissive_addon(self):
        self.assertEqual(addon_problems(policy(compile_policy.ADDON)), [])

    def test_the_compiled_combinations_parse(self):
        texts = {n: (POLICY / n).read_text(encoding="utf-8") for n in compile_policy.SOURCES}
        for variant_id, sources, _ in compile_policy.VARIANTS:
            with self.subTest(variant=variant_id):
                p = Policy(*(texts[n] for n in sources))
                if compile_policy.ADDON in sources:
                    self.assertIn(DEFAULT, p.types)
                    self.assertEqual({(DEFAULT, "/...")}, {x for x in p.attach if x[0] == DEFAULT})

    def test_per_role_collapses_to_the_single_type(self):
        per_role, single = policy(compile_policy.PER_ROLE), policy(compile_policy.SINGLE)
        one = lambda pairs: {(SINGLE_TYPE,) + tuple(x[1:]) for x in pairs}  # noqa: E731
        self.assertEqual({(SINGLE_TYPE, SINGLE_TYPE) for _ in per_role.connect}, single.connect)
        self.assertEqual(one(per_role.attach), single.attach)
        self.assertEqual(set().union(*per_role.abilities.values()), single.abilities[SINGLE_TYPE])

    def test_lwfc_super_gets_nothing_its_own_lockdown_denies(self):
        c = code()
        granted = {a.upper() for a in policy(compile_policy.PER_ROLE).abilities[role_type(c.super)]}
        self.assertEqual(granted & set(c.denied_by_super), set())
        # The single type is the price of the unchanged ELFs: lwfc_super shares lwfc_statusd's pathspace.
        shared = {a.upper() for a in policy(compile_policy.SINGLE).abilities[SINGLE_TYPE]}
        self.assertEqual(shared & set(c.denied_by_super), {"PATHSPACE"})

    def test_every_file_states_its_status(self):
        for name in compile_policy.SOURCES:
            self.assertIn("Status: " + compile_policy.STATUS + ".", (POLICY / name).read_text(encoding="utf-8"), name)


class Negative(unittest.TestCase):
    """Tampered in-memory copies of the policy text and of the sources: the check must name each change. No file is
    modified."""

    def swap(self, text, old, new):
        self.assertIn(old, text)
        return text.replace(old, new, 1)

    def test_per_role_changes_are_named(self):
        t = (POLICY / compile_policy.PER_ROLE).read_text(encoding="utf-8").replace("\r\n", "\n")
        cases = (
            (self.swap(t, "allow lwfc_statusd_t lwfc_traffic_t:channel connect;\n", ""),
             "connect rule lwfc_statusd_t -> lwfc_traffic_t is used by the code but has no rule"),
            (t + "allow lwfc_gw_t lwfc_statusd_t:channel connect;\n",
             "connect rule lwfc_gw_t -> lwfc_statusd_t has no counterpart in the code"),
            (t + "allow lwfc_cell_door_f_t lwfc_cell_lift_w_t:channel connect;\n",
             "connect rule lwfc_cell_door_f_t -> lwfc_cell_lift_w_t has no counterpart in the code"),
            (t + "allow_attach lwfc_gw_t /dev/lwfc/control;\n",
             "attach rule lwfc_gw_t /dev/lwfc/control has no counterpart in the code"),
            (self.swap(t, "allow_attach lwfc_cell_lift_w_t /dev/name/local/lwfc_cell_lift_w;\n", ""),
             "attach rule lwfc_cell_lift_w_t /dev/name/local/lwfc_cell_lift_w is used by the code but has no rule"),
            (self.swap(t, "{ public_channel pathspace }", "{ public_channel }"),
             "ability of lwfc_statusd_t pathspace is used by the code but has no rule"),
            (self.swap(t, "{ prot_exec map_fixed mem_lock }", "{ prot_exec map_fixed mem_lock io }"),
             "ability of lwfc_gw_t io has no counterpart in the code"),
            (self.swap(t, "derive_type lwfc_super_t gw lwfc_gw_t;", "derive_type lwfc_super_t gw lwfc_statusd_t;"),
             "derive rule lwfc_super_t gw lwfc_statusd_t has no counterpart in the code"),
            (self.swap(t, "settypeid: lwfc_traffic_t,", "settypeid: lwfc_super_t, lwfc_traffic_t,"), "ability ranges"),
            (t + "allow_link lwfc_gw_t /tmp/x;\n", "no LWFC process makes a procmgr link"),
            (t + "type default;\nallow_attach default /...;\n", "type default appears in a P2 file"),
            (self.swap(t, "{\n    spawn\n", "{\n    nonroot\n    spawn\n"), "modifier nonroot on lwfc_super_t"),
            (self.swap(t, "allow_attach lwfc_traffic_t /dev/name/local/lwfc_traffic;", "allow_attach lwfc_traffic_t *:/dev/name/local/lwfc_traffic;"),
             "a file-type prefix on lwfc_traffic_t"),
            (t + "type lwfc_spare_t, lwfc_set;\n", "differ from the roles of the code"),
        )
        for text, expected in cases:
            with self.subTest(expected=expected):
                found = per_role_problems(Policy(text), code())
                self.assertTrue(any(expected in f for f in found), found)

    def test_single_type_changes_are_named(self):
        t = (POLICY / compile_policy.SINGLE).read_text(encoding="utf-8").replace("\r\n", "\n")
        cases = (
            (self.swap(t, "    pathspace\n", ""), "ability of lwfc_t pathspace is used by the code but has no rule"),
            (self.swap(t, "    /dev/lwfc/control\n", ""), "attach rule lwfc_t /dev/lwfc/control is used by the code but has no rule"),
            (self.swap(t, "allow lwfc_t self:channel connect;", "allow lwfc_t self:ability { io };"),
             "connect rule lwfc_t -> lwfc_t is used by the code but has no rule"),
            (t + "type lwfc_spare_t;\nderive_type lwfc_t spare lwfc_spare_t;\n", "derive rule lwfc_t spare lwfc_spare_t has no counterpart"),
        )
        for text, expected in cases:
            with self.subTest(expected=expected):
                found = single_problems(Policy(text), code())
                self.assertTrue(any(expected in f for f in found), found)

    def test_addon_changes_are_named(self):
        t = (POLICY / compile_policy.ADDON).read_text(encoding="utf-8")
        self.assertTrue(addon_problems(Policy(t + "allow default self:ability { io };\n")))
        self.assertTrue(addon_problems(Policy(self.swap(t, "allow_link default /...;", ""))))

    def test_unknown_statements_and_types_are_refused(self):
        t = (POLICY / compile_policy.PER_ROLE).read_text(encoding="utf-8")
        for extra in ("neverallow lwfc_gw_t lwfc_traffic_t:channel connect;\n", "allow ghost_t self:ability { io };\n",
                      "default_spawn_type lwfc_super_t lwfc_gw_t;\n", "allow lwfc_gw_t lwfc_traffic_t:file read;\n"):
            with self.subTest(extra=extra):
                with self.assertRaises(ValueError):
                    Policy(t + extra)

    def test_source_changes_are_named(self):
        """Uses that the derived rules cannot see, added to in-memory copies of the sources: the inventory names each."""
        c = code()
        anchor = "    const int mlock_rc = qnx::lock_memory();"
        gw, cell, traffic, statusd = ("runtime/lwfc/%s.cpp" % b for b in ("lwfc_gw", "lwfc_cell", "lwfc_traffic", "lwfc_statusd"))
        cases = (
            # a new connection: lwfc_gw writes ESTOP to lwfc_statusd's control file
            (gw, '{ int ctl = ::open("/dev/lwfc/control", O_WRONLY); if (ctl != -1) { ::write(ctl, "ESTOP\\n", 6); ::close(ctl); } }',
             (gw + " calls open ", gw + " names the path /dev/lwfc/control")),
            # a new connection to lwfc_traffic by the path of its name, once literal and once built from literals
            (gw, '{ int s = ::open("/dev/name/local/lwfc_traffic", O_RDWR); if (s != -1) ::close(s); }',
             (gw + " names the path /dev/name/local/lwfc_traffic",)),
            (gw, 'std::string p = std::string("/dev/name/local/") + "lwfc_" "traffic"; std::FILE* f = std::fopen(p.c_str(), "w");',
             (gw + " calls fopen ", gw + " names the path /dev/name/local/ ")),
            # abilities the policy does not grant: io, priority, pgrp, network/privport, spawn
            (cell, "ThreadCtl(_NTO_TCTL_IO, 0);", (cell + " calls ThreadCtl ",)),
            (traffic, "{ sched_param sp{}; sp.sched_priority = 70; sched_setscheduler(0, SCHED_RR, &sp); }",
             (traffic + " calls sched_setscheduler ",)),
            (gw, "setpgid(0, 0);", (gw + " calls setpgid ",)),
            (gw, "{ int s2 = socket(AF_INET, SOCK_DGRAM, 0); sockaddr_in a2{}; a2.sin_port = htons(80); "
                 "bind(s2, reinterpret_cast<sockaddr*>(&a2), sizeof a2); }",
             (gw + " calls bind ", gw + " calls socket ")),
            (statusd, 'std::system("echo ESTOP > /dev/lwfc/control");',
             (statusd + " calls system ", statusd + " has ")),
            # a connection by ID to another process, and a file stream
            (gw, "int coid = ConnectAttach_r(0, 1, 1, 0, 0);", (gw + " calls ConnectAttach_r ",)),
            (gw, 'std::ofstream out("/tmp/x");', (gw + " calls fstream ", gw + " names the path /tmp/x ")),
        )
        for path, inserted, expected in cases:
            with self.subTest(change=inserted):
                sources = dict(c.sources)
                sources[path] = self.swap(sources[path], anchor, "    " + inserted + "\n" + anchor)
                found = inventory_problems(sources)
                for text in expected:
                    self.assertTrue(any(text in f for f in found), (text, found))
        # A comment, also one that holds an #include line, and a member call are no use of a name, and a string is no
        # path unless it names one. (A member open() or send() is another matter: it is a use of a wrapper, WRAPPERS.)
        sources = dict(c.sources)
        sources[gw] = self.swap(sources[gw], anchor, '    // ThreadCtl(_NTO_TCTL_IO, 0); ::open("/dev/lwfc/control")\n'
                                '    parent.kill(1); /* kill(1, 9); */ const char* m = "bind(";\n'
                                '    /*\n#include "guardianlab/governor.hpp"\n    */\n' + anchor)
        self.assertEqual(inventory_problems(sources), [])
        # A declaration is no call, but another use of the name (a call behind a macro word looks the same).
        sources[gw] = self.swap(sources[gw], anchor, "    int spawnv(int);\n" + anchor)
        found = inventory_problems(sources)
        self.assertEqual(len(found), 1, found)
        self.assertIn(gw + " uses the name spawnv 1 time(s) other than in a call", found[0])

    def test_routes_around_the_inventory_are_named(self):
        """The changes that passed the inventory in the confirmation review of lwfc/policy-floor (QNX spawn() beside a
        lambda of that name, a changed priority or port at a reviewed call, a macro alias), and the other routes to a
        listed function that the rules close, each made to an in-memory copy of one file: the check names each."""
        c = code()
        anchor = "    const int mlock_rc = qnx::lock_memory();"
        main = "int main(int argc, char** argv) {"
        include = '#include "lwfc/qnx/qnx.hpp"'
        gw, cell, sup = ("runtime/lwfc/%s.cpp" % b for b in ("lwfc_gw", "lwfc_cell", "lwfc_super"))
        cases = (
            # QNX spawn(), unqualified, in a helper of lwfc_super: priority 70 for the child needs the priority ability
            (sup, main, "static pid_t respawn(char* const* av) {\n    struct inheritance inh{};\n"
                        "    inh.flags = SPAWN_EXPLICIT_SCHED;\n    inh.policy = SCHED_RR;\n    inh.param.sched_priority = 70;\n"
                        "    return spawn(av[0], 0, nullptr, &inh, av, environ);\n}\n\n" + main,
             (sup + " calls spawn 3 time(s), the reviewed inventory lists 2",)),
            # a changed argument at a reviewed call: the priorities of lwfc_super's two scheduling calls and the port
            (sup, "sp.sched_priority = super::kSuperPriority;", "sp.sched_priority = 70;",
             (sup + ": the pinned statements sched_param sp{};",)),
            (sup, "p.sched_priority = e.priority;", "p.sched_priority = e.priority + 50;",
             (sup + ": the pinned statements sched_param p{};",)),
            (sup, "const super::Entry& e = *c.entry;", "super::Entry e = *c.entry; e.priority += 50;",
             (sup + ": the pinned statements const super::Entry& e = *c.entry;",)),
            (gw, "addr.sin_port = htons(std::uint16_t(args.port));", "addr.sin_port = htons(80);",
             (gw + ": the pinned statements addr.sin_port",)),
            (gw, "    const bool any =", "    addr.sin_port = htons(80);\n    const bool any =",
             (gw + " assigns sin_port 2 time(s)",)),
            # a macro alias of ThreadCtl (io ability), and the other ways to reach it without a call by its name
            (cell, anchor, "#define LWFC_IO_PRIVITY ThreadCtl\n    LWFC_IO_PRIVITY(_NTO_TCTL_IO, 0);\n" + anchor,
             (cell + ": the macro LWFC_IO_PRIVITY names ThreadCtl", cell + " uses the name ThreadCtl 1 time(s)")),
            (cell, anchor, "    { auto tc = &ThreadCtl; tc(_NTO_TCTL_IO, 0); }\n" + anchor,
             (cell + " uses the name ThreadCtl 1 time(s)",)),
            (cell, anchor, "#define LWFC_DISCARD (void)\n    LWFC_DISCARD ThreadCtl(_NTO_TCTL_IO, 0);\n" + anchor,
             (cell + " uses the name ThreadCtl 1 time(s)",)),
            (cell, anchor, "#define LWFC_GLUE(a, b) a##b\n    LWFC_GLUE(Thread, Ctl)(_NTO_TCTL_IO, 0);\n" + anchor,
             (cell + ": the macro LWFC_GLUE pastes tokens",)),
            (cell, anchor, "    Thread\\\nCtl(_NTO_TCTL_IO, 0);\n" + anchor, (cell + " calls ThreadCtl 1 time(s)",)),
            (cell, anchor, '    { void* f = dlsym(RTLD_DEFAULT, "ThreadCtl"); (void)f; }\n' + anchor,
             (cell + " calls dlsym 1 time(s)",)),
            # a lambda named after a listed function counts like the function
            (cell, anchor, "    auto kill = [](int) { return 0; };\n    kill(1);\n" + anchor,
             (cell + " calls kill 1 time(s)", cell + " uses the name kill 1 time(s)")),
            # code from a header the test does not read: include/guardianlab and include/loadwise are on -Iinclude too
            (gw, include, include + '\n#include "guardianlab/governor.hpp"',
             (gw + " includes include/guardianlab/governor.hpp, which this test does not read",)),
            (gw, include, include + "\n#include <loadwise/scout_status.hpp>",
             (gw + " includes include/loadwise/scout_status.hpp, which this test does not read",)),
            (gw, include, include + '\n#include "lwfc_extra.hpp"', (gw + ' includes "lwfc_extra.hpp", which is not a file',)),
            (gw, include, include + "\n#include LWFC_EXTRA", (gw + ": an include this test cannot resolve",)),
        )
        for path, old, new, expected in cases:
            with self.subTest(change=new):
                sources = dict(c.sources)
                sources[path] = self.swap(sources[path], old, new)
                found = inventory_problems(sources)
                for text in expected:
                    self.assertTrue(any(text in f for f in found), (text, found))
        # A name spelled another way is refused: a universal character name, and the digraph for # and ##.
        for spelled in ("Thread\\u0043tl(_NTO_TCTL_IO, 0);", "%:define LWFC_IO ThreadCtl"):
            with self.subTest(spelled=spelled):
                sources = dict(c.sources)
                sources[cell] = self.swap(sources[cell], anchor, "    " + spelled + "\n" + anchor)
                with self.assertRaises(AssertionError):
                    inventory_problems(sources)

    def test_routes_of_the_second_review_are_named(self):
        """The changes that passed the check in the second confirmation review of lwfc/policy-floor, made to in-memory
        copies of the sources: code after a comment that ends on a line starting with #include, an #include after or
        inside a comment, a listed function under another name (a namespace alias, a using-directive, an asm label, a
        weak reference, #pragma weak), new uses of the LWFC wrappers, a macro that changes a pinned priority or a checked
        spawn flag, and uses of a name moved to another statement, their number unchanged. The check names each."""
        c = code()
        anchor = "    const int mlock_rc = qnx::lock_memory();"
        main = "int main(int argc, char** argv) {"
        include = '#include "lwfc/qnx/qnx.hpp"'
        gw, cell, sup, statusd = ("runtime/lwfc/%s.cpp" % b for b in ("lwfc_gw", "lwfc_cell", "lwfc_super", "lwfc_statusd"))
        supervision = "include/lwfc/qnx/supervision.hpp"
        sp = "    sp.sched_priority = super::kSuperPriority;"
        wait_h = "#include <sys/wait.h>"
        cases = (
            # a block comment that ends on a line starting with #include: what follows it on that line is compiled
            (((cell, anchor, "    /* door motor port\n#include <string> // */ ThreadCtl(_NTO_TCTL_IO, 0); /*\n    */\n" + anchor),),
             (cell + " calls ThreadCtl 1 time(s)",)),
            (((sup, sp, sp + " /* scheduling\n#include <climits> // */ sp.sched_priority = 70; /*\n    */"),),
             (sup + ": the pinned statements sched_param sp{};",)),
            (((gw, anchor, '    /* operator line\n#include <string> // */ { int ctl = ::open("/dev/lwfc/control", O_WRONLY); '
                           "(void)ctl; } /*\n    */\n" + anchor),),
             (gw + " calls open 1 time(s)", gw + " names the path /dev/lwfc/control")),
            # an #include after a comment, and one with a comment inside the directive
            (((gw, include, include + '\n/* io */ #include "loadwise/scout_status.hpp"'),),
             (gw + " includes include/loadwise/scout_status.hpp, which this test does not read",)),
            (((gw, include, include + '\n#/**/include "guardianlab/governor.hpp"'),),
             (gw + " includes include/guardianlab/governor.hpp, which this test does not read",)),
            # a listed function under another qualifier: a namespace alias of std (once with a path written in parts),
            # and a namespace that a using-directive fills
            (((gw, anchor, '    { namespace s = std; (void)s::system("slay -f lwfc_traffic"); }\n' + anchor),),
             (gw + " calls system 1 time(s)",)),
            (((gw, anchor, "    { namespace s = std; const s::string p = s::string(1, '/') + \"dev/lwfc/control\"; "
                           's::FILE* f = s::fopen(p.c_str(), "w"); if (f != nullptr) s::fclose(f); }\n' + anchor),),
             (gw + " calls fopen 1 time(s)", gw + " has 1 literal(s) that mention a path")),
            (((gw, "}  // namespace\n\nint main", "namespace lwfc_io { using namespace std; }\n}  // namespace\n\nint main"),
              (gw, anchor, '    { std::FILE* f = lwfc_io::fopen("x", "w"); (void)f; }\n' + anchor)),
             (gw + " calls fopen 1 time(s)",)),
            # another name for ThreadCtl: an asm label, a weak reference and #pragma weak
            (((cell, main, 'extern "C" int lwfc_io_ctl(int cmd, void* data) __asm__("ThreadCtl");\n\n' + main),
              (cell, anchor, "    (void)lwfc_io_ctl(_NTO_TCTL_IO, nullptr);\n" + anchor)),
             (cell + ": __asm__ is refused", cell + " uses the name ThreadCtl 1 time(s)")),
            (((cell, main, 'static int lwfc_tc(int, void*) __attribute__((weakref("ThreadCtl")));\n\n' + main),),
             (cell + ": weakref is refused", cell + " uses the name ThreadCtl 1 time(s)")),
            (((cell, main, "#pragma weak lwfc_tc = ThreadCtl\n" + main),),
             (cell + ": the directive #pragma weak", cell + " uses the name ThreadCtl 1 time(s)")),
            # new uses of the LWFC wrappers: a client declared with decltype, a channel opened through a reference or
            # without a space after the comma, drop_root() without -U, and a second assignment of lwfc_statusd's client
            # pointer
            (((cell, anchor, '    decltype(traffic) peer(std::string("lwfc_cell_") + "lift_w");\n'
                             "    (void)peer.send(nullptr, 0, nullptr, 0, 0, stats, cycles);\n" + anchor),),
             (cell + ": decltype is refused", cell + " uses the LWFC wrapper .send 2 time(s)")),
            (((cell, anchor, "    qnx::NamedChannel spare;\n    qnx::NamedChannel& spare_ref = spare;\n"
                             '    (void)spare_ref.open("lwfc_cell_spare", qnx::kServerFlags);\n' + anchor),),
             (cell + " uses the LWFC wrapper NamedChannel 3 time(s)", cell + " uses the LWFC wrapper .open 2 time(s)")),
            (((cell, anchor, '    qnx::NamedChannel spare;\n    (void)spare.open("lwfc_cell_spare",qnx::kServerFlags);\n'
                             + anchor),),
             (cell + " uses the LWFC wrapper NamedChannel 2 time(s)", cell + " uses the LWFC wrapper .open 2 time(s)")),
            (((gw, anchor, "    (void)qnx::drop_root(qnx::User{1000, 1000});\n" + anchor),),
             (gw + " uses the LWFC wrapper drop_root 1 time(s)",)),
            (((statusd, "    traffic = &client;", "    traffic = &client;\n    traffic = &client;"),),
             (statusd + " assigns traffic 3 time(s)", statusd + ": the pinned statements traffic = &client; occur 2 time(s)")),
            # a macro that changes a pinned priority, in the file or in a header it includes, or a checked spawn flag
            (((sup, wait_h, wait_h + "\n\n#define kSuperPriority kSuperPriority + 40"),),
             (sup + ": the macros differ from the reviewed ones",)),
            (((supervision, "#pragma once", "#pragma once\n#define kSuperPriority kSuperPriority + 40"),),
             (supervision + ": the macros differ from the reviewed ones",)),
            (((sup, wait_h, wait_h + "\n\nconstexpr auto kLwfcSigDef = POSIX_SPAWN_SETSIGDEF;\n#undef POSIX_SPAWN_SETSIGDEF\n"
                                     "#define POSIX_SPAWN_SETSIGDEF (kLwfcSigDef | POSIX_SPAWN_SETSID)"),),
             (sup + ": the macros differ from the reviewed ones",)),
            # the three uses of mount in lwfc_statusd moved to another statement, their number unchanged
            (((statusd, "    static iofunc_mount_t mount{};", "    static iofunc_mount_t mnt{};"),
              (statusd, "    mount.funcs = &reader_funcs;", "    mnt.funcs = &reader_funcs;"),
              (statusd, "        attrs[k].mount = &mount;", "        attrs[k].mount = &mnt;"),
              (statusd, anchor, "    { void* const m[] = {(void*)&::mount, (void*)&::mount, (void*)&::mount}; (void)m; }\n"
                                + anchor)),
             (statusd + " uses the name mount 3 time(s) other than in a call, the reviewed inventory lists 3",)),
        )
        for edits, expected in cases:
            with self.subTest(change=edits[-1][2]):
                sources = dict(c.sources)
                for path, old, new in edits:
                    sources[path] = self.swap(sources[path], old, new)
                found = inventory_problems(sources)
                for text in expected:
                    self.assertTrue(any(text in f for f in found), (text, found))

    def test_the_derivation_refuses_forms_it_cannot_read(self):
        """The reader of the code (Code) on in-memory copies of the sources: an open written without a space after the
        comma is read as before, and a channel or client in a form the reader cannot read is refused, not left out."""
        c = code()
        traffic, cell = "runtime/lwfc/lwfc_traffic.cpp", "runtime/lwfc/lwfc_cell.cpp"
        anchor = "    const int mlock_rc = qnx::lock_memory();"
        sources = dict(c.sources)
        sources[traffic] = self.swap(sources[traffic], "ch.open(ipc::kTrafficName, qnx::kServerFlags)",
                                     "ch.open(ipc::kTrafficName,qnx::kServerFlags)")
        self.assertEqual(Code(sources).attaches, c.attaches)
        for inserted in ("    qnx::NamedChannel spare;\n    qnx::NamedChannel& spare_ref = spare;\n"
                         '    (void)spare_ref.open("lwfc_cell_spare", qnx::kServerFlags);\n',
                         '    qnx::NamedChannel spare;\n    (void)spare.open("lwfc_cell_spare",qnx::kServerFlags);\n',
                         "    using namespace qnx;\n    Client peer(ipc::cell_service_name(kLift));\n"):
            with self.subTest(inserted=inserted):
                sources = dict(c.sources)
                sources[cell] = self.swap(sources[cell], anchor, inserted + anchor)
                with self.assertRaises(AssertionError):
                    Code(sources)

    def test_changes_leave_the_registered_build(self):
        """In-memory copies of the sources and of the registered build receipt: a source changed in its white space only,
        a source left out, a file added, another include path and a second source in a build command are each named."""
        c = code()
        _, _, receipt = registered_build()
        binaries = set(c.binary.values())
        gw, types = "runtime/lwfc/lwfc_gw.cpp", "include/lwfc/types.hpp"
        self.assertEqual(registered_source_problems(c.sources, receipt, binaries), [])
        changed, missing, added = dict(c.sources), dict(c.sources), dict(c.sources)
        changed[gw] = self.swap(changed[gw], "int port = ", "int port  = ")
        del missing[types]
        added["include/lwfc/qnx/extra.hpp"] = "#pragma once\n"
        flags, command = json.loads(json.dumps(receipt)), json.loads(json.dumps(receipt))
        flags["flags"].append("-Iinclude/loadwise")
        command["commands"]["lwfc_gw"].insert(-4, "runtime/lwfc/lwfc_extra.cpp")
        for sources, tampered, expected in (
                (changed, receipt, gw + " differs from the registered build"),
                (missing, receipt, types + " is a source of the registered build that this test does not read"),
                (added, receipt, "include/lwfc/qnx/extra.hpp is read by this test but is no source of the registered build"),
                (c.sources, flags, "the build's preprocessor options"),
                (c.sources, command, "the build command of lwfc_gw is not one compile of runtime/lwfc/lwfc_gw.cpp")):
            with self.subTest(expected=expected):
                found = registered_source_problems(sources, tampered, binaries)
                self.assertTrue(any(expected in f for f in found), found)


@unittest.skipUnless(STUDY.is_dir(), "results/lwfc-policy is not in this checkout (CI's core job checks out a sparse tree)")
class Receipt(unittest.TestCase):
    """results/lwfc-policy: the compile receipt binds the current sources, and the README quotes the receipt and code."""

    @classmethod
    def setUpClass(cls):
        cls.receipt = json.loads((STUDY / "compile-receipt.json").read_text(encoding="utf-8"))
        cls.readme = (STUDY / "README.md").read_text(encoding="utf-8")

    def test_receipt_binds_the_current_sources(self):
        self.assertEqual(self.receipt["schema"], compile_policy.SCHEMA)
        self.assertEqual(self.receipt["status"], compile_policy.STATUS)
        self.assertEqual(self.receipt["sources"], compile_policy.source_digests())

    def test_every_variant_compiled_twice_to_identical_bytes(self):
        variants = self.receipt["variants"]
        self.assertEqual([v["id"] for v in variants], [v[0] for v in compile_policy.VARIANTS])
        for v, (variant_id, sources, mutable) in zip(variants, compile_policy.VARIANTS):
            with self.subTest(variant=variant_id):
                self.assertEqual(v["sources"], [compile_policy.rel(s) for s in sources])
                self.assertEqual(v["mutable"], mutable)
                self.assertEqual(v["argv"], compile_policy.argv(sources, mutable, variant_id + ".bin"))
                self.assertEqual(len(v["compiles"]), 2)
                self.assertTrue(v["identical"])
                for c in v["compiles"]:
                    self.assertEqual((c["exit"], c["stdout"], c["stderr"]), (0, "", ""))
                    self.assertEqual((c["bytes"], c["sha256"]), (v["bytes"], v["sha256"]))
        self.assertEqual(list(STUDY.rglob("*.bin")) + list(POLICY.rglob("*.bin")), [], "no compiled policy is kept")

    def test_tool_and_observations(self):
        tool = self.receipt["tool"]
        self.assertTrue(tool["package_size_matches"] and tool["package_sha512_matches"])
        self.assertRegex(tool["file"], r"^host/[a-z0-9]+/x86_64/usr/bin/secpolcompile(\.exe)?$")
        obs = self.receipt["observations"]
        for probe, prefix in (("name-prefix", "name:"), ("name-plus-prefix", "name+:")):
            self.assertNotEqual(obs[probe]["exit"], 0)
            self.assertIn("unknown prefix '%s'" % prefix, obs[probe]["stderr"])
        self.assertTrue(obs["crlf-source"]["same"])
        self.assertFalse(obs["addon-last"]["same"])
        self.assertNotRegex(json.dumps(self.receipt), r"[A-Za-z]:\\\\|/home/|/Users/|<tmp>")

    def test_readme_quotes_the_receipt_and_the_code(self):
        self.assertIn(compile_policy.readme_block(self.receipt), self.readme)
        self.assertIn(graph_block(code()), self.readme)
        self.assertIn(compile_policy.STATUS, self.readme)
        # limit 6: the number of root abilities that lwfc_super's LOCKDOWN denies, as the code counts and prints it (and as
        # every registered run recorded it, test_every_registered_run_locked_down_as_the_code_says)
        self.assertIn("among its %d root abilities" % code().denied_count_printed, self.readme)
        for phrase in ("Untyped root is outside the policy", "`--secpol=no` image route", "uid 0",
                       "NEW development VM", "owner's approval", "rover-8.0.6-v1", "default-permissive.secpol",
                       "lwfc-single.secpol", "secpol_posix_spawnattr_settypeid",
                       # the limits the review of lwfc/policy-floor added: same-uid /proc access, untyped non-root names
                       # under P1, ability inheritance, the image script, and what the derivation cannot see
                       "`/proc/<pid>/as` and `ctl`", "any untyped process, root or not", "`PROCMGR_AOP_INHERIT_NO`",
                       "`opt_secpol`", "### What the derivation cannot see", "`CALLS` and `PATH_LITERALS`",
                       # and the rules its confirmation review added; only two of the three policy headers carry the quote
                       "(`NON_CALLS`)", "`PINNED` fixes", "`ASSIGNED` requires", "pastes tokens fails outright",
                       "The headers of `lwfc.secpol` and `lwfc-single.secpol`, which the receipt binds",
                       # and the rules and the binding of its second confirmation review
                       "with the statement it stands in", "(`MACROS`)", "(`WRAPPERS`)", "This reading is lexical, not a compiler",
                       "binds the sources it reads to the registered build", "`registered_build`",
                       "`controller/qnx-build.json`", "fails the test, whatever its form"):
            self.assertIn(phrase, self.readme)
        quote = "a connection in the code has no rule"
        self.assertEqual([n for n in compile_policy.SOURCES if quote in (POLICY / n).read_text(encoding="utf-8")],
                         [compile_policy.PER_ROLE, compile_policy.SINGLE])


TOOL, FOUND_BY = compile_policy.find_tool()


@unittest.skipUnless(TOOL, "secpolcompile of the QNX SDP 8.0 is not installed here (GitHub CI has no SDP)")
class Compile(unittest.TestCase):
    """Two fresh compiles of every variant: identical to each other and, with the receipt's tool, to the receipt; with
    that tool the recorded compiler probes are repeated too."""

    def test_fresh_compiles(self):
        path = STUDY / "compile-receipt.json"
        receipt = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None
        same_tool = receipt is not None and receipt["tool"]["sha256"] == hashlib.sha256(TOOL.read_bytes()).hexdigest()
        recorded = {v["id"]: v for v in receipt["variants"]} if receipt else {}
        for variant_id, sources, mutable in compile_policy.VARIANTS:
            with self.subTest(variant=variant_id):
                try:
                    entry = compile_policy.compile_twice(TOOL, variant_id, sources, mutable)
                except compile_policy.LicenceError as error:
                    self.skipTest(str(error))
                self.assertTrue(entry["identical"], entry["compiles"])
                for c in entry["compiles"]:
                    self.assertEqual((c["exit"], c["stderr"]), (0, ""))
                if same_tool:
                    self.assertEqual((entry["bytes"], entry["sha256"]), (recorded[variant_id]["bytes"], recorded[variant_id]["sha256"]))

    def test_recorded_compiler_behaviour(self):
        """The probes behind the receipt's recorded compiler behaviour (the README quotes it), run again with its tool."""
        path = STUDY / "compile-receipt.json"
        if not path.is_file():
            self.skipTest("results/lwfc-policy is not in this checkout")
        receipt = json.loads(path.read_text(encoding="utf-8"))
        if receipt["tool"]["sha256"] != hashlib.sha256(TOOL.read_bytes()).hexdigest():
            self.skipTest("the installed secpolcompile is not the receipt's; its recorded behaviour may differ")
        try:
            fresh = [compile_policy.compile_twice(TOOL, *v) for v in compile_policy.VARIANTS if v[0] in ("p2-per-role", "p1-per-role")]
            self.assertEqual(compile_policy.observation_problems(receipt["observations"], TOOL, fresh), [])
            # A tampered in-memory copy of the recorded behaviour is named (the receipt file is not modified).
            tampered = json.loads(json.dumps(receipt["observations"]))
            tampered["name-prefix"]["exit"] = 0
            tampered["addon-last"]["sha256"] = compile_policy.sha256(b"")
            found = compile_policy.observation_problems(tampered, TOOL, fresh)
            self.assertEqual([f.split(":")[0] for f in found], ["observation name-prefix", "observation addon-last"], found)
        except compile_policy.LicenceError as error:
            self.skipTest(str(error))


if __name__ == "__main__":
    unittest.main()
