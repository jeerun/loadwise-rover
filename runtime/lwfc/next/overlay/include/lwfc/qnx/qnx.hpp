// QNX helpers shared by the LWFC processes: CLOCK_MONOTONIC and ClockCycles time, the parseable stdout line, the
// slog2 buffer set "lwfc", privilege drop with procmgr_ability, named channels with chosen flags, MsgSend clients
// bounded by TimerTimeout, and periodic SIGEV_PULSE timers. QNX 8.0 only.
//
// A process that defines IOFUNC_OCB_T (lwfc_statusd) must include <sys/iofunc.h> before this header.
#pragma once
#ifndef __QNXNTO__
#error "lwfc/qnx/qnx.hpp is for QNX targets only"
#endif

#include <atomic>
#include <cerrno>
#include <csignal>
#include <cstdarg>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>

#include <devctl.h>
#include <fcntl.h>
#include <sched.h>
#include <signal.h>
#include <time.h>
#include <unistd.h>

#include <sys/dispatch.h>
#include <sys/mman.h>
#include <sys/neutrino.h>
#include <sys/procfs.h>
#include <sys/procmgr.h>
#include <sys/siginfo.h>
#include <sys/slog2.h>
#include <sys/syspage.h>

#include "period.hpp"

namespace lwfc {
namespace qnx {

// ---- time --------------------------------------------------------------------------------------------------------
// Every LWFC process on the guest reads the same CLOCK_MONOTONIC; it is never compared with a host or simulated clock.
inline std::int64_t mono_ns() {
    timespec t{};
    clock_gettime(CLOCK_MONOTONIC, &t);
    return std::int64_t(t.tv_sec) * 1000000000LL + std::int64_t(t.tv_nsec);
}
inline std::int64_t mono_ms() { return mono_ns() / 1000000; }

class Cycles {
public:
    Cycles() : per_s_(double(SYSPAGE_ENTRY(qtime)->cycles_per_sec)) {}
    static std::uint64_t now() { return ClockCycles(); }
    std::uint64_t ns(std::uint64_t cycles) const { return per_s_ > 0 ? std::uint64_t(double(cycles) * 1e9 / per_s_) : 0; }
    double per_s() const { return per_s_; }

private:
    double per_s_;
};

// ---- stdout lines ------------------------------------------------------------------------------------------------
// One line per event, written with a single write() so lines of different processes sharing the supervisor's stdout
// never interleave:  LWFC1 <PROC> <guest_ms> <EVENT> <name> <pid> <detail>
// detail is one token (key=value pairs joined by commas, or '-').
// lwfc_super makes the shared stdout non-blocking (nonblocking_stdout), so a reader that stops draining it can never
// block a control loop in write(): a line that does not fit is dropped and counted in g_say_dropped (reported in the
// STATS, STOP and END lines); slog2 remains the complete log.
inline std::atomic<std::uint64_t> g_say_dropped{0};
inline bool nonblocking_stdout() {
    int flags = fcntl(STDOUT_FILENO, F_GETFL);
    return flags != -1 && fcntl(STDOUT_FILENO, F_SETFL, flags | O_NONBLOCK) != -1;
}
inline void say(const char* proc, const char* event, const char* name, long long pid, const char* fmt, ...)
    __attribute__((format(printf, 5, 6)));
inline void say(const char* proc, const char* event, const char* name, long long pid, const char* fmt, ...) {
    char detail[512];
    va_list ap;
    va_start(ap, fmt);
    int n = std::vsnprintf(detail, sizeof detail, fmt, ap);
    va_end(ap);
    if (n <= 0) std::strcpy(detail, "-");
    for (char* p = detail; *p; ++p)
        if (*p == ' ' || *p == '\n' || *p == '\t') *p = '_';
    char line[720];
    int len = std::snprintf(line, sizeof line, "LWFC1 %s %lld %s %s %lld %s\n", proc, (long long)mono_ms(), event, name, pid, detail);
    if (len <= 0) return;
    if (len >= int(sizeof line)) len = int(sizeof line) - 1;
    const char* p = line;
    const int saved = errno;  // callers print errno values after say(); keep them intact
    while (len > 0) {
        ssize_t w = write(STDOUT_FILENO, p, std::size_t(len));
        if (w < 0 && errno == EINTR) continue;
        if (w <= 0) {
            ++g_say_dropped;
            break;
        }
        p += w;
        len -= int(w);
    }
    errno = saved;
}

// ---- slog2 -------------------------------------------------------------------------------------------------------
// Each process registers its own buffer set named "lwfc" with one buffer named after its role:
//   slog2info -b lwfc
inline slog2_buffer_t g_log = nullptr;
inline bool open_log(const char* buffer_name) {
    slog2_buffer_set_config_t config{};
    config.buffer_set_name = "lwfc";
    config.num_buffers = 1;
    config.verbosity_level = SLOG2_INFO;
    config.buffer_config[0].buffer_name = buffer_name;
    config.buffer_config[0].num_pages = 4;
    if (slog2_register(&config, &g_log, 0) == -1) g_log = nullptr;
    return g_log != nullptr;
}
#define LWFC_NOTE(severity, ...)                                                       \
    do {                                                                               \
        if (::lwfc::qnx::g_log != nullptr) slog2f(::lwfc::qnx::g_log, 0, severity, __VA_ARGS__); \
    } while (0)

// ---- signals -----------------------------------------------------------------------------------------------------
inline volatile std::sig_atomic_t g_stop = 0;
inline void on_stop(int) { g_stop = 1; }
// SIGTERM, SIGINT and SIGHUP end the process in order (no SA_RESTART, so a blocked kernel call returns EINTR). A
// signal that was ignored when the process started (nohup, a background job) stays ignored.
inline void stop_on_signals() {
    struct sigaction a{};
    a.sa_handler = on_stop;
    sigemptyset(&a.sa_mask);
    for (int s : {SIGTERM, SIGINT, SIGHUP}) {
        struct sigaction old{};
        if (sigaction(s, nullptr, &old) == 0 && old.sa_handler == SIG_IGN && s != SIGTERM) continue;
        sigaction(s, &a, nullptr);
    }
    signal(SIGPIPE, SIG_IGN);
}

// A service process ends when the process that started it is gone, so a supervisor that was killed does not leave
// an orphaned set holding the names, the UDP port or /dev/lwfc.
class ParentWatch {
public:
    ParentWatch() : parent_(getppid()) {}
    bool gone() const { return getppid() != parent_; }
    pid_t parent() const { return parent_; }

private:
    pid_t parent_;
};

// ---- scheduling, memory, privileges ------------------------------------------------------------------------------
inline std::string sched_text() {
    sched_param p{};
    int policy = sched_getscheduler(0);
    sched_getparam(0, &p);
    const char* name = policy == SCHED_RR ? "RR" : policy == SCHED_FIFO ? "FIFO" : policy == SCHED_OTHER ? "OTHER" : "SPORADIC";
    return std::string(name) + std::to_string(p.sched_priority);
}
inline int own_priority() {
    sched_param p{};
    sched_getparam(0, &p);
    return p.sched_priority;
}

// mlockall() as the spec asks. The QNX 8.0 library reference states that in this release all memory is locked for the
// entire duration of a process, so the call does nothing and always returns 0; it is kept so the intent is explicit
// and the call stays correct on a release where it matters. Callers report its return code, nothing more.
inline int lock_memory() { return mlockall(MCL_CURRENT | MCL_FUTURE); }

struct User {
    uid_t uid = 0;
    gid_t gid = 0;
};
inline bool parse_user(const char* text, User& user) {
    char* end = nullptr;
    unsigned long uid = std::strtoul(text, &end, 10);
    if (end == text || uid == 0 || uid > 60000) return false;
    unsigned long gid = uid;
    if (*end == ':') {
        const char* start = end + 1;
        gid = std::strtoul(start, &end, 10);
        if (end == start || gid == 0 || gid > 60000) return false;
    }
    if (*end != '\0') return false;
    user.uid = uid_t(uid);
    user.gid = gid_t(gid);
    return true;
}

// runtime/scout_balance.cpp's pattern: once set up (channel created, name or path attached, socket bound, journal
// opened), give up root and deny and lock every process-manager ability for the rest of the process's life, except
// CHANNEL_CONNECT (a client must be able to name_open() a server again after the supervisor respawned it; the ability
// only matters for channels with a security type ID other than 0, which this set does not use) and PROT_EXEC and
// MAP_FIXED (the dynamic loader needs them to map a shared library later, as in the root path below). The supplementary
// groups inherited from the root session are replaced by the one group first. Without -U this is a no-op.
//
// The next build also leaves XPROCESS_QUERY allowed. Every client authenticates its server by the server's parent
// (parent_of() below), and on a QNX 8.0 guest the /proc/<pid>/ entries of a process that dropped root have no
// permission bit set: without the ability open() gives EPERM to a process of the same user, every client refuses every
// server and the set makes no decision (results/lwfc-nonroot). The ability lets the dropped user query another
// process; it gives no access to its memory and no control over it.
inline bool drop_root(const User& user) {
    if (user.uid == 0) return true;
    int r = procmgr_ability(0, PROCMGR_ADN_NONROOT | PROCMGR_AOP_ALLOW | PROCMGR_AID_CHANNEL_CONNECT,
                            PROCMGR_ADN_NONROOT | PROCMGR_AOP_ALLOW | PROCMGR_AID_PROT_EXEC,
                            PROCMGR_ADN_NONROOT | PROCMGR_AOP_ALLOW | PROCMGR_AID_MAP_FIXED,
                            PROCMGR_ADN_NONROOT | PROCMGR_AOP_ALLOW | PROCMGR_AID_XPROCESS_QUERY,
                            PROCMGR_ADN_NONROOT | PROCMGR_AOP_DENY | PROCMGR_AOP_LOCK | PROCMGR_AID_EOL);
    const gid_t groups[1] = {user.gid};
    if (r != EOK || setgroups(1, groups) == -1 || setgid(user.gid) == -1 || setuid(user.uid) == -1) return false;
    LWFC_NOTE(SLOG2_INFO, "process %d continues as user %u with its abilities locked", int(getpid()), unsigned(user.uid));
    return true;
}

// After setup every service process locks its abilities. With -U it continues as that user (drop_root). Without -U it
// stays root but denies and locks every root ability except PROT_EXEC and MAP_FIXED (left allowed for the dynamic
// loader) and CHANNEL_CONNECT (reconnecting to a respawned server). --no-lockdown keeps the abilities; it exists only
// to diagnose a lockdown problem.
enum class Abilities { KEPT, ROOT_LOCKED, DROPPED, FAILED };
inline const char* abilities_name(Abilities a) {
    static const char* n[] = {"kept", "root_locked", "dropped_to_user", "lock_failed"};
    return n[int(a)];
}
inline Abilities lock_abilities(const User& user, bool lockdown) {
    if (user.uid != 0) return drop_root(user) ? Abilities::DROPPED : Abilities::FAILED;
    if (!lockdown) return Abilities::KEPT;
    int r = procmgr_ability(0, PROCMGR_ADN_ROOT | PROCMGR_AOP_ALLOW | PROCMGR_AID_PROT_EXEC,
                            PROCMGR_ADN_ROOT | PROCMGR_AOP_ALLOW | PROCMGR_AID_MAP_FIXED,
                            PROCMGR_ADN_ROOT | PROCMGR_AOP_ALLOW | PROCMGR_AID_CHANNEL_CONNECT,
                            PROCMGR_ADN_ROOT | PROCMGR_AOP_DENY | PROCMGR_AOP_LOCK | PROCMGR_AID_EOL);
    if (r != EOK) {
        LWFC_NOTE(SLOG2_WARNING, "process %d could not lock its root abilities: %d", int(getpid()), r);
        return Abilities::FAILED;
    }
    LWFC_NOTE(SLOG2_INFO, "process %d stays root with its abilities denied and locked", int(getpid()));
    return Abilities::ROOT_LOCKED;
}

// ---- named server channel ----------------------------------------------------------------------------------------
// name_attach() on a channel this process created itself (dispatch_create_channel), so the flags are ours:
// _NTO_CHF_FIXED_PRIORITY (no priority inheritance from clients) and _NTO_CHF_DISCONNECT (a pulse when a client's
// connections are gone). _NTO_CHF_UNBLOCK is deliberately not set: a client whose TimerTimeout expires while it is
// REPLY-blocked is released by the kernel at once, so a stopped server can never hold a control client longer than
// its timeout (the same choice as runtime/governord.cpp). The pulse handler still answers _PULSE_CODE_UNBLOCK.
struct NamedChannel {
    int chid = -1;
    dispatch_t* dpp = nullptr;
    name_attach_t* attach = nullptr;
    bool open(const char* name, unsigned flags) {
        chid = ChannelCreate(flags);
        if (chid == -1) return false;
        dpp = dispatch_create_channel(chid, 0);
        if (dpp == nullptr) return false;
        attach = name_attach(dpp, name, 0);
        if (attach == nullptr) return false;
        chid = attach->chid;
        return true;
    }
    void close() {
        if (attach != nullptr) name_detach(attach, NAME_FLAG_DETACH_SAVEDPP);
        attach = nullptr;
    }
};
constexpr unsigned kServerFlags = _NTO_CHF_FIXED_PRIORITY | _NTO_CHF_DISCONNECT;

// The common pulse handling of a server loop. Returns true when the pulse was one of the kernel notifications.
inline bool kernel_pulse(const _pulse& p, std::uint64_t& disconnects) {
    if (p.code == _PULSE_CODE_DISCONNECT) {
        ConnectDetach(p.scoid);  // _NTO_CHF_DISCONNECT: the server must release the client's server connection
        ++disconnects;
        return true;
    }
    if (p.code == _PULSE_CODE_UNBLOCK) {
        // Replies are immediate, so no request is ever held; release the client in case one still waits.
        MsgError(rcvid_t(p.value.sival_long), ETIMEDOUT);
        return true;
    }
    return false;
}

// A periodic SIGEV_PULSE timer on CLOCK_MONOTONIC to this process's own channel. The cookie in the pulse value lets
// the loop ignore a pulse with the same code sent by anything else.
inline bool start_timer(int chid, int priority, int code, int cookie, std::uint64_t period_ns, timer_t& timer) {
    int coid = ConnectAttach(0, 0, chid, _NTO_SIDE_CHANNEL, 0);
    if (coid == -1) return false;
    sigevent ev{};
    SIGEV_PULSE_INIT(&ev, coid, priority, code, cookie);
    if (timer_create(CLOCK_MONOTONIC, &ev, &timer) == -1) return false;
    itimerspec it{};
    it.it_value.tv_sec = time_t(period_ns / 1000000000ULL);
    it.it_value.tv_nsec = long(period_ns % 1000000000ULL);
    it.it_interval = it.it_value;
    return timer_settime(timer, 0, &it, nullptr) != -1;
}
inline int pulse_cookie() { return int((ClockCycles() ^ std::uint64_t(getpid()) * 2654435761ULL) & 0x3fffffff) | 1; }

// The parent of another process, from DCMD_PROC_INFO on /proc/<pid>/ctl, or -1. As root this needs nothing more. A
// process that dropped root needs XPROCESS_QUERY (drop_root() keeps it allowed): the registered build relied on the
// /proc documentation's access for a process with the same user ID, but the entry of a dropped process has no
// permission bit set, so that access does not exist (the probe in results/lwfc-nonroot).
inline pid_t parent_of(pid_t pid) {
    if (pid <= 0) return -1;
    char path[48];
    std::snprintf(path, sizeof path, "/proc/%d/ctl", int(pid));
    int fd = ::open(path, O_RDONLY);
    if (fd == -1) return -1;
    procfs_info info{};
    int r = devctl(fd, DCMD_PROC_INFO, &info, sizeof info, nullptr);
    ::close(fd);
    return r == EOK && info.pid == pid ? info.parent : -1;
}

// ---- client of a named server ------------------------------------------------------------------------------------
// Every MsgSend is preceded by TimerTimeout on the SEND and REPLY states, so a stopped or busy server costs the
// caller at most the timeout. A connection whose server is gone (EBADF, ESRCH) is closed and opened again by name on
// the next call; ConnectServerInfo() records the pid of the process behind the name.
//
// The client also authenticates the server: /dev/name/local is open to any local process, so a name alone proves
// nothing. lwfc_super pins the exact pid it spawned (expect); every other LWFC client accepts only a server that
// lwfc_super spawned, i.e. whose parent is the client's own parent (sibling_of). Anything else is refused with EACCES
// before a single request is sent.
class Client {
public:
    enum Result { OK = 0 };
    explicit Client(std::string name) : name_(std::move(name)) {}
    ~Client() { close(); }
    Client(const Client&) = delete;
    Client& operator=(const Client&) = delete;

    // Only a server with this pid is trusted (0: any). A different process behind the name is refused.
    void expect(pid_t pid) {
        if (pid != expect_) close();
        expect_ = pid;
    }
    // Only a server whose parent is this pid is trusted (0: no check).
    void sibling_of(pid_t parent) {
        if (parent != parent_) close();
        parent_ = parent;
    }
    pid_t server_pid() const { return server_; }
    std::uint64_t untrusted() const { return untrusted_; }
    bool connected() const { return coid_ != -1; }
    void close() {
        if (coid_ != -1) name_close(coid_);
        coid_ = -1;
        server_ = 0;
    }

    // 0 when the server replied; otherwise the errno: ETIMEDOUT, EPERM/EINVAL/ENOSYS (refused), ENOENT (no server),
    // EACCES (an unexpected process holds the name) or the transport error.
    int send(const void* msg, std::size_t bytes, void* reply, std::size_t reply_bytes, std::uint64_t timeout_ns,
             ipc::IpcStats& stats, const Cycles& cycles) {
        if (coid_ == -1) {
            coid_ = name_open(name_.c_str(), 0);
            if (coid_ == -1) {
                int e = errno;
                stats.failed();
                return e ? e : ENOENT;
            }
            _server_info info{};
            server_ = ConnectServerInfo(0, coid_, &info) == coid_ ? info.pid : 0;
            const pid_t server_parent = parent_ != 0 ? parent_of(server_) : 0;
            if ((expect_ != 0 && server_ != expect_) || (parent_ != 0 && (server_ == 0 || server_parent != parent_))) {
                if (untrusted_ < 5 || untrusted_ % 100 == 0)
                    LWFC_NOTE(SLOG2_WARNING, "refused the server behind %s: pid %d, parent %d (trusted: pid %d, parent %d); %llu so far",
                              name_.c_str(), int(server_), int(server_parent), int(expect_), int(parent_),
                              (unsigned long long)(untrusted_ + 1));
                const pid_t refused = server_;
                close();
                server_ = refused;  // kept for the caller's report
                ++untrusted_;
                stats.refused();
                return EACCES;
            }
        }
        // TimerTimeout arms the very next kernel call; nothing but the cycle counter sits between it and MsgSend.
        if (TimerTimeout(CLOCK_MONOTONIC, _NTO_TIMEOUT_SEND | _NTO_TIMEOUT_REPLY, nullptr, &timeout_ns, nullptr) == -1) {
            int e = errno;
            stats.failed();
            return e;
        }
        std::uint64_t before = ClockCycles();
        long rc = MsgSend(coid_, msg, bytes, reply, reply_bytes);
        int e = errno;
        std::uint64_t after = ClockCycles();
        if (rc != -1) {
            stats.replied(cycles.ns(after - before));
            return OK;
        }
        if (e == ETIMEDOUT) stats.timed_out();
        else if (e == EPERM || e == EINVAL || e == ENOSYS || e == EBADMSG) stats.refused();
        else {
            stats.failed();
            if (e != EINTR) close();  // EBADF, ESRCH, ...: the server is gone; open the name again next time
        }
        return e;
    }

private:
    std::string name_;
    int coid_ = -1;
    pid_t server_ = 0, expect_ = 0, parent_ = 0;
    std::uint64_t untrusted_ = 0;
};

} // namespace qnx
} // namespace lwfc
