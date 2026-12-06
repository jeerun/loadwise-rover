// lwfc_super: the LWFC supervisor on QNX 8.0 (SCHED_RR 30). It starts and keeps alive the factory control set.
//
//   lwfc_super --run-id <id> [--bin-dir <dir>] [--run-dir <dir>] [--bind <ipv4>] [--port 47210] [-U uid[:gid]]
//              [--no-record-inputs] [--sync w|none] [--duration-s <s>] [--no-lockdown]
//
// * LWFC_TYPED_SPAWN=1 in the environment (typed spawn): each child is spawned into its own security policy type with
//   secpol_posix_spawnattr_settypeid(NULL, attr, <derive name>, 0), the derive name being the role name without
//   "lwfc_" and with "." replaced by "_" (traffic, cell_door_f, cell_lift_w, cell_conveyor_b, gw, statusd), which the
//   derive_type rules of runtime/lwfc/policy/lwfc-roles.secpol map to lwfc_<derive name>_t. Start lwfc_super with
//   on -T lwfc_super_t. If the call fails the child is not spawned (fail closed: a service never runs with its parent's
//   wider type) and the failure counts toward the respawn back-off and latch. With no policy in force the call changes
//   nothing and the child inherits lwfc_super's type. Without LWFC_TYPED_SPAWN=1 every child inherits lwfc_super's
//   type (the registered runs, and lwfc-single.secpol). An environment variable rather than an option, so the
//   command-line contract (runtime/lwfc/contract.py, bound by the recorded runs) is unchanged:
//     LWFC_TYPED_SPAWN=1 on -T lwfc_super_t lwfc_super --run-id ...
//
// * posix_spawn of every entry of the static table (include/lwfc/qnx/supervision.hpp) with an explicit SCHED_RR
//   priority (POSIX_SPAWN_SETSCHEDULER | POSIX_SPAWN_SETSCHEDPARAM), an empty signal mask, default dispositions and
//   its own process group (a terminal interrupt reaches only lwfc_super, which then stops the set in order);
// * procmgr_event_notify(PROCMGR_EVENT_PROCESS_DEATH) with a registered, updateable pulse event: the pulse carries the
//   dead pid; waitpid() reaps it and gives the status. A 100 ms timer pulse also sweeps waitpid() and runs the
//   respawn deadlines;
// * respawn back-off 0.5 s, 1 s, 2 s; OUT_OF_SERVICE latch after 3 deaths in 60 s (SIGUSR1 clears the latches);
// * the roster (pid of every role) goes to lwfc_traffic after every spawn and death, by MsgSend under TimerTimeout,
//   only to the lwfc_traffic process this supervisor spawned (ConnectServerInfo pid check);
// * after setup it calls mlockall() (documented as a no-op in QNX 8.0, where all memory stays locked) and denies and
//   locks the 23 root abilities it never uses; it keeps root, spawn, priority, signal, wait and SETTYPEID (the System
//   Security Guide says a process without SETTYPEID "may not even spawn a process"). The changes are not inherited:
//   each child starts with the default abilities and locks its own after its setup (with -U it continues as that
//   user). --no-lockdown turns the lockdown off here and in every child, for diagnosis only;
// * SIGCHLD is set to SIG_DFL without SA_NOCLDWAIT at start: an ignored SIGCHLD inherited from the parent would stop
//   children from becoming zombies and waitpid() would never report a death;
// * the shared stdout is made non-blocking, so a reader that stops draining it cannot block any control loop (a line
//   that does not fit is dropped and counted; slog2 keeps everything).
//
// Binaries are taken from --bin-dir (default: the folder of this executable); the traffic journal lives in --run-dir
// (default: the bin folder), e.g. /tmp/lwfc-<run>/.
//
// The command line is the runner's contract (runtime/lwfc/contract.py, checked by tests/test_lwfc_contract.py):
// --port must be 1..65535 and is refused here, before anything is spawned, rather than by lwfc_gw after three deaths.
//
// stdout, one line per supervision event:
//   LWFC1 SUPER <guest_ms> <START|LOCKDOWN|SPAWN|SPAWN_FAILED|DEATH|OUT_OF_SERVICE|RESET|ROSTER|STOP|EXIT|END|ERROR> <name> <pid> <detail>
// <guest_ms> is this guest's CLOCK_MONOTONIC in ms. The children print LWFC1 TRAFFIC|CELL|GW|STATUSD lines on the
// same stdout. slog2: buffer set "lwfc", buffer "super".
#include "lwfc/qnx/supervision.hpp"
#include "lwfc/qnx/qnx.hpp"

#include <climits>
#include <string>
#include <vector>

#include <secpol/secpol.h>
#include <spawn.h>
#include <sys/wait.h>

extern char** environ;

namespace {
using namespace lwfc;

constexpr int kDeathCode = _PULSE_CODE_MINAVAIL + 2;
constexpr int kTickCode = _PULSE_CODE_MINAVAIL + 1;
constexpr std::uint64_t kSweepNs = 100000000ULL;
constexpr Ms kStopGraceMs = 2000;
const char* const kName = "lwfc_super";

volatile std::sig_atomic_t g_reset = 0;
void on_reset(int) { g_reset = 1; }

struct Args {
    std::string run, bin_dir, run_dir, bind = "0.0.0.0", port = "47210", user_text;
    bool record_inputs = true, sync = true, lockdown = true, typed_spawn = false;
    double duration_s = 0;
    qnx::User user;
};

bool parse_args(int argc, char** argv, Args& a) {
    for (int i = 1; i < argc; ++i) {
        std::string k = argv[i];
        const char* v = i + 1 < argc ? argv[i + 1] : nullptr;
        if (k == "--run-id" && v) { a.run = v; ++i; }
        else if (k == "--bin-dir" && v) { a.bin_dir = v; ++i; }
        else if (k == "--run-dir" && v) { a.run_dir = v; ++i; }
        else if (k == "--bind" && v) { a.bind = v; ++i; }
        else if (k == "--port" && v) { a.port = v; ++i; }
        else if (k == "-U" && v) { if (!qnx::parse_user(v, a.user)) return false; a.user_text = v; ++i; }
        else if (k == "--no-record-inputs") a.record_inputs = false;
        else if (k == "--sync" && v && (std::string(v) == "w" || std::string(v) == "none")) { a.sync = std::string(v) == "w"; ++i; }
        else if (k == "--duration-s" && v) { a.duration_s = std::atof(v); ++i; }
        else if (k == "--no-lockdown") a.lockdown = false;
        else return false;
    }
    if (a.port.empty() || a.port.find_first_not_of("0123456789") != std::string::npos || a.port.size() > 5) return false;
    const long port = std::strtol(a.port.c_str(), nullptr, 10);
    if (port < 1 || port > 65535) return false;
    return proto::detail::ident(a.run, 64) && a.duration_s >= 0;
}

struct Child {
    const super::Entry* entry = nullptr;
    pid_t pid = 0;
    Ms started = 0, respawn_at = -1;
    int spawns = 0;
    super::RestartPolicy policy;
    const char* name() const { return ipc::role_names[entry->role]; }
};

// The derive_type name of a role for typed spawn (LWFC_TYPED_SPAWN=1): lwfc_cell.door_f -> cell_door_f, lwfc_gw -> gw.
std::string derive_name(const char* role_name) {
    std::string n = role_name;
    if (n.rfind("lwfc_", 0) == 0) n.erase(0, 5);
    for (char& ch : n)
        if (ch == '.') ch = '_';
    return n;
}

std::string status_text(int status) {
    if (WIFEXITED(status)) return "exit:" + std::to_string(WEXITSTATUS(status));
    if (WIFSIGNALED(status)) return "signal:" + std::to_string(WTERMSIG(status));
    return "status:" + std::to_string(status);
}

}  // namespace

int main(int argc, char** argv) {
    Args args;
    if (!parse_args(argc, argv, args)) {
        std::fprintf(stderr, "usage: lwfc_super --run-id <id> [--bin-dir <dir>] [--run-dir <dir>] [--bind <ipv4>] [--port 47210] "
                             "[-U uid[:gid]] [--no-record-inputs] [--sync w|none] [--duration-s <s>] [--no-lockdown]\n");
        return 2;
    }
    const char* typed = std::getenv("LWFC_TYPED_SPAWN");
    args.typed_spawn = typed != nullptr && std::string(typed) == "1";
    const pid_t self = getpid();
    if (args.bin_dir.empty()) {
        char real[PATH_MAX];
        if (realpath(argv[0], real) == nullptr) {
            std::fprintf(stderr, "lwfc_super: cannot resolve the bin folder; pass --bin-dir\n");
            return 2;
        }
        std::string p = real;
        args.bin_dir = p.substr(0, p.rfind('/'));
    }
    if (args.run_dir.empty()) args.run_dir = args.bin_dir;
    if (args.bin_dir.empty() || args.bin_dir[0] != '/' || args.run_dir[0] != '/') {
        std::fprintf(stderr, "lwfc_super: --bin-dir and --run-dir must be absolute\n");
        return 2;
    }
    for (const auto& e : super::table) {
        std::string path = args.bin_dir + "/" + e.binary;
        if (access(path.c_str(), X_OK) != 0) {
            qnx::say("SUPER", "ERROR", kName, self, "missing_binary=%s", e.binary);
            return 3;
        }
    }
    if (access(args.run_dir.c_str(), W_OK) != 0) {
        qnx::say("SUPER", "ERROR", kName, self, "run_dir_not_writable");
        return 3;
    }

    qnx::stop_on_signals();
    struct sigaction ra{};
    ra.sa_handler = on_reset;
    sigemptyset(&ra.sa_mask);
    sigaction(SIGUSR1, &ra, nullptr);
    // Supervision needs zombies: an inherited SIG_IGN or SA_NOCLDWAIT for SIGCHLD would make waitpid() blind.
    struct sigaction ca{};
    ca.sa_handler = SIG_DFL;
    ca.sa_flags = 0;
    sigemptyset(&ca.sa_mask);
    const bool sigchld_ok = sigaction(SIGCHLD, &ca, nullptr) == 0;
    const bool stdout_nonblocking = qnx::nonblocking_stdout();
    qnx::open_log("super");
    qnx::Cycles cycles;

    sched_param sp{};
    sp.sched_priority = super::kSuperPriority;
    bool prio_ok = sched_setscheduler(0, SCHED_RR, &sp) != -1;

    // A private channel: only this process can attach to it (the death and timer pulses come through it).
    int chid = ChannelCreate(_NTO_CHF_PRIVATE | _NTO_CHF_FIXED_PRIORITY);
    int coid = chid == -1 ? -1 : ConnectAttach(0, 0, chid, _NTO_SIDE_CHANNEL, 0);
    if (coid == -1) {
        qnx::say("SUPER", "ERROR", kName, self, "channel,errno=%d", errno);
        return 3;
    }
    sigevent death{};
    SIGEV_PULSE_INIT(&death, coid, super::kSuperPriority, kDeathCode, 0);
    SIGEV_MAKE_UPDATEABLE(&death);  // the process manager puts the dead pid into the pulse value
    bool death_notify = MsgRegisterEvent(&death, SYSMGR_COID) == 0 && procmgr_event_notify(PROCMGR_EVENT_PROCESS_DEATH, &death) != -1;
    int death_errno = death_notify ? 0 : errno;
    const int cookie = qnx::pulse_cookie();
    timer_t timer{};
    if (!qnx::start_timer(chid, super::kSuperPriority, kTickCode, cookie, kSweepNs, timer)) {
        qnx::say("SUPER", "ERROR", kName, self, "timer,errno=%d", errno);
        return 3;
    }
    qnx::say("SUPER", "START", kName, self, "run=%s,sched=%s,priority_set=%d,death_notify=%d,death_errno=%d,sweep_ms=100,"
             "record_inputs=%d,sync=%s,user=%s,sigchld_default=%d,stdout_nonblocking=%d,port=%s%s",
             args.run.c_str(), qnx::sched_text().c_str(), prio_ok ? 1 : 0, death_notify ? 1 : 0, death_errno,
             args.record_inputs ? 1 : 0, args.sync ? "w" : "none", args.user_text.empty() ? "root" : args.user_text.c_str(),
             sigchld_ok ? 1 : 0, stdout_nonblocking ? 1 : 0, args.port.c_str(), args.typed_spawn ? ",typed_spawn=1" : "");
    LWFC_NOTE(SLOG2_INFO, "lwfc_super %d supervises run %s (%s)", int(self), args.run.c_str(), qnx::sched_text().c_str());

    const int mlock_rc = qnx::lock_memory();  // a documented no-op in QNX 8.0
    if (args.lockdown) {
        // Root abilities this supervisor never needs: denied and locked for its own lifetime only (not inherited).
        int r = procmgr_ability(0, PROCMGR_ADN_ROOT | PROCMGR_AOP_DENY | PROCMGR_AOP_LOCK | PROCMGR_AID_IO,
                                PROCMGR_ADN_ROOT | PROCMGR_AOP_DENY | PROCMGR_AOP_LOCK | PROCMGR_AID_INTERRUPT,
                                PROCMGR_ADN_ROOT | PROCMGR_AOP_DENY | PROCMGR_AOP_LOCK | PROCMGR_AID_MEM_PHYS,
                                PROCMGR_ADN_ROOT | PROCMGR_AOP_DENY | PROCMGR_AOP_LOCK | PROCMGR_AID_MEM_ADD,
                                PROCMGR_ADN_ROOT | PROCMGR_AOP_DENY | PROCMGR_AOP_LOCK | PROCMGR_AID_MEM_SPECIAL,
                                PROCMGR_ADN_ROOT | PROCMGR_AOP_DENY | PROCMGR_AOP_LOCK | PROCMGR_AID_REBOOT,
                                PROCMGR_ADN_ROOT | PROCMGR_AOP_DENY | PROCMGR_AOP_LOCK | PROCMGR_AID_CLOCKSET,
                                PROCMGR_ADN_ROOT | PROCMGR_AOP_DENY | PROCMGR_AOP_LOCK | PROCMGR_AID_CHROOT,
                                PROCMGR_ADN_ROOT | PROCMGR_AOP_DENY | PROCMGR_AOP_LOCK | PROCMGR_AID_MOUNTIFS,
                                PROCMGR_ADN_ROOT | PROCMGR_AOP_DENY | PROCMGR_AOP_LOCK | PROCMGR_AID_PATHSPACE,
                                PROCMGR_ADN_ROOT | PROCMGR_AOP_DENY | PROCMGR_AOP_LOCK | PROCMGR_AID_POWER,
                                PROCMGR_ADN_ROOT | PROCMGR_AOP_DENY | PROCMGR_AOP_LOCK | PROCMGR_AID_SWAP,
                                PROCMGR_ADN_ROOT | PROCMGR_AOP_DENY | PROCMGR_AOP_LOCK | PROCMGR_AID_CONFSET,
                                PROCMGR_ADN_ROOT | PROCMGR_AOP_DENY | PROCMGR_AOP_LOCK | PROCMGR_AID_RSRCDBMGR,
                                PROCMGR_ADN_ROOT | PROCMGR_AOP_DENY | PROCMGR_AOP_LOCK | PROCMGR_AID_CPUMODE,
                                PROCMGR_ADN_ROOT | PROCMGR_AOP_DENY | PROCMGR_AOP_LOCK | PROCMGR_AID_XPROCESS_DEBUG,
                                PROCMGR_ADN_ROOT | PROCMGR_AOP_DENY | PROCMGR_AOP_LOCK | PROCMGR_AID_XPROCESS_MEM_READ,
                                PROCMGR_ADN_ROOT | PROCMGR_AOP_DENY | PROCMGR_AOP_LOCK | PROCMGR_AID_XPROCESS_ABLE,
                                PROCMGR_ADN_ROOT | PROCMGR_AOP_DENY | PROCMGR_AOP_LOCK | PROCMGR_AID_ABLE_CREATE,
                                PROCMGR_ADN_ROOT | PROCMGR_AOP_DENY | PROCMGR_AOP_LOCK | PROCMGR_AID_SERVER_MONITOR,
                                PROCMGR_ADN_ROOT | PROCMGR_AOP_DENY | PROCMGR_AOP_LOCK | PROCMGR_AID_HYP,
                                PROCMGR_ADN_ROOT | PROCMGR_AOP_DENY | PROCMGR_AOP_LOCK | PROCMGR_AID_MAC_POLICY,
                                PROCMGR_ADN_ROOT | PROCMGR_AOP_DENY | PROCMGR_AOP_LOCK | PROCMGR_AID_PRIVREG,
                                PROCMGR_AID_EOL);
        qnx::say("SUPER", "LOCKDOWN", kName, self, "denied_root_abilities=23,kept=spawn,setuid,setgid,priority,signal,"
                 "settypeid,result=%d,mlockall_rc=%d", r, mlock_rc);
    }

    std::vector<Child> children(ipc::kRoles);
    for (int k = 0; k < ipc::kRoles; ++k) children[std::size_t(k)].entry = &super::table[k];
    qnx::Client traffic(ipc::kTrafficName);
    ipc::IpcStats roster_stats;
    std::uint32_t generation = 0;
    bool roster_dirty = false, stopping = false;
    std::uint64_t notices = 0, foreign_pulses = 0;
    const Ms t0 = qnx::mono_ms();

    auto send_roster = [&]() {
        Child& t = children[ipc::kRoleTraffic];
        if (!roster_dirty || t.pid == 0) return;
        ipc::RosterMsg m = ipc::make<ipc::RosterMsg>(ipc::kRoster);
        for (int k = 0; k < ipc::kRoles; ++k) m.pid[k] = children[std::size_t(k)].pid;
        m.generation = generation;
        ipc::RosterReply r{};
        traffic.expect(t.pid);  // only the lwfc_traffic this supervisor spawned gets the roster
        int e = traffic.send(&m, sizeof m, &r, sizeof r, ipc::kRosterTimeoutNs, roster_stats, cycles);
        if (e) return;  // retried on the next sweep (ENOENT until the new lwfc_traffic has attached its name)
        roster_dirty = false;
        qnx::say("SUPER", "ROSTER", ipc::role_names[ipc::kRoleTraffic], t.pid, "generation=%u,incarnation=%u,lost_cells=%d",
                 r.generation, r.incarnation, r.lost_cells);
    };
    auto mark_roster = [&] {
        ++generation;
        roster_dirty = true;
    };

    auto spawn = [&](Child& c) {
        const super::Entry& e = *c.entry;
        std::string path = args.bin_dir + "/" + e.binary;
        std::vector<std::string> av = {path};
        if (e.cell) av.push_back(e.cell);
        av.insert(av.end(), {"--run-id", args.run});
        if (e.role == ipc::kRoleTraffic) {
            av.insert(av.end(), {"--run-dir", args.run_dir, "--sync", args.sync ? "w" : "none"});
            if (!args.record_inputs) av.push_back("--no-record-inputs");
        }
        if (e.role == ipc::kRoleGw) av.insert(av.end(), {"--bind", args.bind, "--port", args.port});
        if (!args.user_text.empty()) av.insert(av.end(), {"-U", args.user_text});
        if (!args.lockdown) av.push_back("--no-lockdown");
        std::vector<char*> cargv;
        for (auto& s : av) cargv.push_back(&s[0]);
        cargv.push_back(nullptr);

        posix_spawnattr_t attr;
        posix_spawnattr_init(&attr);
        posix_spawnattr_setflags(&attr, POSIX_SPAWN_SETSCHEDULER | POSIX_SPAWN_SETSCHEDPARAM | POSIX_SPAWN_SETSIGMASK |
                                             POSIX_SPAWN_SETSIGDEF | POSIX_SPAWN_SETPGROUP);
        posix_spawnattr_setschedpolicy(&attr, SCHED_RR);
        sched_param p{};
        p.sched_priority = e.priority;
        posix_spawnattr_setschedparam(&attr, &p);
        sigset_t none, defaults;
        sigemptyset(&none);
        posix_spawnattr_setsigmask(&attr, &none);
        sigemptyset(&defaults);
        for (int s : {SIGTERM, SIGINT, SIGHUP, SIGUSR1, SIGCHLD, SIGPIPE}) sigaddset(&defaults, s);
        posix_spawnattr_setsigdefault(&attr, &defaults);
        posix_spawnattr_setpgroup(&attr, 0);
        const std::string type = args.typed_spawn ? derive_name(c.name()) : std::string();
        pid_t pid = 0;
        int rc = 0;
        if (args.typed_spawn && secpol_posix_spawnattr_settypeid(nullptr, &attr, type.c_str(), 0) != 0) {
            rc = errno ? errno : EPERM;  // fail closed: never start the child with lwfc_super's type
            qnx::say("SUPER", "TYPE_FAILED", c.name(), 0, "derive=%s,errno=%d", type.c_str(), rc);
        } else {
            rc = posix_spawn(&pid, path.c_str(), nullptr, &attr, cargv.data(), environ);
        }
        posix_spawnattr_destroy(&attr);
        Ms now = qnx::mono_ms();
        ++c.spawns;
        if (rc != 0) {
            super::Decision d = c.policy.died(now, now);
            qnx::say("SUPER", "SPAWN_FAILED", c.name(), 0, "errno=%d,attempt=%d,deaths_60s=%d,backoff_ms=%d", rc, c.spawns,
                     d.deaths_in_window, d.latch ? -1 : d.backoff_ms);
            LWFC_NOTE(SLOG2_ERROR, "posix_spawn of %s failed: errno %d", c.name(), rc);
            if (d.latch) {
                c.respawn_at = -1;
                qnx::say("SUPER", "OUT_OF_SERVICE", c.name(), 0, "deaths_60s=%d", d.deaths_in_window);
            } else {
                c.respawn_at = now + d.backoff_ms;
            }
            return;
        }
        c.pid = pid;
        c.started = now;
        c.respawn_at = -1;
        qnx::say("SUPER", "SPAWN", c.name(), pid, "binary=%s,policy=RR,priority=%d,attempt=%d,pgroup=own%s%s", e.binary,
                 e.priority, c.spawns, type.empty() ? "" : ",derive=", type.c_str());
        LWFC_NOTE(SLOG2_INFO, "spawned %s as pid %d at SCHED_RR %d (attempt %d)", c.name(), int(pid), e.priority, c.spawns);
        if (e.role == ipc::kRoleTraffic) traffic.expect(pid);
        mark_roster();
    };

    auto died = [&](pid_t pid, int status) {
        for (auto& c : children) {
            if (c.pid != pid) continue;
            Ms now = qnx::mono_ms();
            c.pid = 0;
            mark_roster();
            if (stopping) {
                qnx::say("SUPER", "EXIT", c.name(), pid, "status=%s,uptime_ms=%lld", status_text(status).c_str(), (long long)(now - c.started));
                return;
            }
            super::Decision d = c.policy.died(now, c.started);
            qnx::say("SUPER", "DEATH", c.name(), pid, "status=%s,uptime_ms=%lld,deaths_60s=%d,consecutive=%d,action=%s,backoff_ms=%d",
                     status_text(status).c_str(), (long long)(now - c.started), d.deaths_in_window, d.consecutive,
                     d.latch ? "out_of_service" : "respawn", d.latch ? -1 : d.backoff_ms);
            LWFC_NOTE(SLOG2_WARNING, "%s (pid %d) ended with %s after %lld ms", c.name(), int(pid), status_text(status).c_str(),
                      (long long)(now - c.started));
            if (d.latch) {
                c.respawn_at = -1;
                qnx::say("SUPER", "OUT_OF_SERVICE", c.name(), pid, "deaths_60s=%d,clear_with=SIGUSR1", d.deaths_in_window);
                LWFC_NOTE(SLOG2_CRITICAL, "%s latched OUT_OF_SERVICE after %d deaths in 60 s", c.name(), d.deaths_in_window);
            } else {
                c.respawn_at = now + d.backoff_ms;
            }
            send_roster();  // tell lwfc_traffic now, so a lost cell is held at its next tick
            return;
        }
    };
    auto reap = [&] {
        for (;;) {
            int status = 0;
            pid_t pid = waitpid(-1, &status, WNOHANG);
            if (pid <= 0) break;
            died(pid, status);
        }
    };

    for (auto& c : children) spawn(c);
    send_roster();

    alignas(8) unsigned char buf[256];
    while (!qnx::g_stop) {
        _msg_info info{};
        rcvid_t rcvid = MsgReceive(chid, buf, sizeof buf, &info);
        if (rcvid == -1) {
            if (errno == EINTR) continue;
            qnx::say("SUPER", "ERROR", kName, self, "MsgReceive,errno=%d", errno);
            break;
        }
        if (rcvid > 0) {  // nothing sends messages to a private channel; refuse anything that does
            MsgError(rcvid, ENOSYS);
            continue;
        }
        _pulse p{};
        std::memcpy(&p, buf, sizeof p);
        if (p.code == kDeathCode) {
            ++notices;  // any process of the system; only our children are reaped
            reap();
        } else if (p.code == kTickCode && p.value.sival_int == cookie) {
            reap();
            Ms now = qnx::mono_ms();
            if (g_reset) {
                g_reset = 0;
                int cleared = 0;
                for (auto& c : children)
                    if (c.policy.latched()) {
                        c.policy.reset();
                        if (c.pid == 0) c.respawn_at = now;
                        ++cleared;
                    }
                qnx::say("SUPER", "RESET", kName, self, "latches_cleared=%d", cleared);
            }
            for (auto& c : children)
                if (c.pid == 0 && c.respawn_at >= 0 && now >= c.respawn_at) spawn(c);
            send_roster();
            if (args.duration_s > 0 && now - t0 >= Ms(args.duration_s * 1000)) break;
        } else {
            ++foreign_pulses;
        }
    }

    // Orderly stop, last spawned first: SIGTERM, a grace period, then SIGKILL.
    stopping = true;
    for (int k = ipc::kRoles - 1; k >= 0; --k) {
        Child& c = children[std::size_t(k)];
        if (c.pid == 0) continue;
        pid_t pid = c.pid;
        qnx::say("SUPER", "STOP", c.name(), pid, "signal=TERM");
        kill(pid, SIGTERM);
        Ms deadline = qnx::mono_ms() + kStopGraceMs;
        while (c.pid != 0 && qnx::mono_ms() < deadline) {
            timespec nap{0, 20000000};
            nanosleep(&nap, nullptr);
            reap();
        }
        if (c.pid != 0) {
            qnx::say("SUPER", "STOP", c.name(), pid, "signal=KILL,after_ms=%lld", (long long)kStopGraceMs);
            kill(pid, SIGKILL);
            int status = 0;
            if (waitpid(pid, &status, 0) == pid) died(pid, status);
        }
    }
    if (death_notify) procmgr_event_notify(0, &death);  // flags 0: disarm
    ipc::IpcSummary rs = roster_stats.summary();
    qnx::say("SUPER", "END", kName, self, "uptime_ms=%lld,death_notices=%llu,foreign_pulses=%llu,roster_sends=%llu,roster_failures=%llu,"
             "say_dropped=%llu",
             (long long)(qnx::mono_ms() - t0), (unsigned long long)notices, (unsigned long long)foreign_pulses,
             (unsigned long long)rs.sent, (unsigned long long)(rs.sent - rs.replied), (unsigned long long)qnx::g_say_dropped.load());
    LWFC_NOTE(SLOG2_INFO, "lwfc_super %d stopped the set", int(self));
    return 0;
}
