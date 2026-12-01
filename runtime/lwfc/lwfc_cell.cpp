// lwfc_cell: one LWFC equipment cell as a QNX 8.0 server; the law is chosen by argv (spawned by lwfc_super at
// SCHED_RR 20 for door_f and lift_w, 18 for conveyor_b).
//
//   lwfc_cell <door_f|lift_w|conveyor_b> --run-id <id> [-U uid[:gid]] [--no-lockdown]
//
// The cell laws (include/lwfc/cells.hpp) are discrete factory-level interlocks; they do not replace or change the
// Gazebo-validated continuous laws of shipping_door.cpp, freight_berth.cpp or factory_handoff.cpp.
//
// Main thread: /dev/name/local/lwfc_cell_<name> on its own channel (_NTO_CHF_FIXED_PRIORITY | _NTO_CHF_DISCONNECT)
// and a 20 ms SIGEV_PULSE timer on CLOCK_MONOTONIC. Each release adopts the demand of the last report reply and
// steps the law (watchdog: more than 250 ms without an observation commands HOLD and reports FAULT/STALE_OBS). COBS
// requests come only from the lwfc_gw pid that lwfc_traffic names in its replies; they are answered at once with the
// cell command.
// Reporter thread: sends the cell state to lwfc_traffic by MsgSend under TimerTimeout(10 ms) after every release and
// at once after a state change, and hands the reply (the demand) to the main thread. A stalled lwfc_traffic therefore
// never delays an observation; the cell keeps its last adopted demand meanwhile.
//
// stdout: LWFC1 CELL <guest_ms> <READY|STATE|TRAFFIC_LOST|TRAFFIC_BACK|STATS|ERROR|STOP> lwfc_cell.<name> <pid> <detail>
// slog2:  buffer set "lwfc", buffer "<name>".
#include "lwfc/qnx/services.hpp"
#include "lwfc/qnx/qnx.hpp"

#include <pthread.h>
#include <string>

#include <sys/iomsg.h>

namespace {
using namespace lwfc;

constexpr int kTickCode = _PULSE_CODE_MINAVAIL + 1;
constexpr Ms kStatsEveryMs = 10000;
constexpr Ms kRetryAfterFailureMs = 100;

struct Args {
    int cell = -1;
    std::string run;
    bool lockdown = true;
    qnx::User user;
};

bool parse_args(int argc, char** argv, Args& a) {
    if (argc < 2) return false;
    a.cell = cell_index(argv[1]);
    for (int i = 2; i < argc; ++i) {
        std::string k = argv[i];
        const char* v = i + 1 < argc ? argv[i + 1] : nullptr;
        if (k == "--run-id" && v) { a.run = v; ++i; }
        else if (k == "-U" && v) { if (!qnx::parse_user(v, a.user)) return false; ++i; }
        else if (k == "--no-lockdown") a.lockdown = false;
        else return false;
    }
    return a.cell >= 0 && proto::detail::ident(a.run, 64);
}

// State shared by the main thread and the reporter thread, under one mutex.
struct Shared {
    pthread_mutex_t mu = PTHREAD_MUTEX_INITIALIZER;
    pthread_cond_t cv = PTHREAD_COND_INITIALIZER;
    bool kick = false, stop = false;
    ipc::CellReportMsg report{};       // main -> reporter
    ipc::CellReportReply reply{};      // reporter -> main
    bool have_reply = false;
    ipc::IpcSummary ipc{};             // reporter's MsgSend statistics
    int last_error = 0;
    std::uint64_t untrusted = 0;       // lwfc_traffic servers refused because lwfc_super did not spawn them
};

struct Reporter {
    Shared* shared;
    const qnx::Cycles* cycles;
    const char* name;
    pid_t self;
    pid_t parent;
};

void* reporter_main(void* arg) {
    Reporter& rp = *static_cast<Reporter*>(arg);
    Shared& s = *rp.shared;
    qnx::Client traffic(ipc::kTrafficName);
    traffic.sibling_of(rp.parent);  // only an lwfc_traffic that lwfc_super spawned gets reports and gives demands
    ipc::IpcStats stats;
    std::uint64_t sends = 0;
    Ms retry_at = 0;
    bool reachable = false;
    for (;;) {
        pthread_mutex_lock(&s.mu);
        while (!s.kick && !s.stop) pthread_cond_wait(&s.cv, &s.mu);
        if (s.stop) {
            pthread_mutex_unlock(&s.mu);
            break;
        }
        ipc::CellReportMsg msg = s.report;
        s.kick = false;
        pthread_mutex_unlock(&s.mu);
        if (qnx::mono_ms() < retry_at) continue;  // back off after a failure instead of retrying every release

        ipc::CellReportReply r{};
        int e = traffic.send(&msg, sizeof msg, &r, sizeof r, ipc::kControlTimeoutNs, stats, *rp.cycles);
        ++sends;
        retry_at = e ? qnx::mono_ms() + kRetryAfterFailureMs : 0;
        const bool refresh = sends % 10 == 1 || e;
        ipc::IpcSummary summary{};
        if (refresh) summary = stats.summary();  // outside the lock: it walks the histogram
        pthread_mutex_lock(&s.mu);
        if (!e) {
            s.reply = r;
            s.have_reply = true;
        }
        s.last_error = e;
        s.untrusted = traffic.untrusted();
        if (refresh) s.ipc = summary;
        pthread_mutex_unlock(&s.mu);
        if (e && reachable) {
            reachable = false;
            qnx::say("CELL", "TRAFFIC_LOST", rp.name, rp.self, "errno=%d,traffic_pid=%d,timeout_ms=10,untrusted=%llu", e,
                     int(traffic.server_pid()), (unsigned long long)traffic.untrusted());
            LWFC_NOTE(SLOG2_WARNING, "%s: report to lwfc_traffic failed (errno %d); keeping the last adopted demand", rp.name, e);
        } else if (!e && !reachable) {
            reachable = true;
            qnx::say("CELL", "TRAFFIC_BACK", rp.name, rp.self, "traffic_pid=%d", int(traffic.server_pid()));
        }
    }
    return nullptr;
}

std::string period_detail(const ipc::PeriodSummary& p) {
    char b[300];
    std::snprintf(b, sizeof b, "period_ms=%u,ticks=%llu,p50_us=%u,p95_us=%u,max_us=%u,min_us=%u,overruns=%llu,work_p50_us=%u,"
                  "work_p95_us=%u,work_max_us=%u",
                  p.period_us / 1000, (unsigned long long)p.ticks, p.p50_us, p.p95_us, p.max_us, p.min_us,
                  (unsigned long long)p.overruns, p.work_p50_us, p.work_p95_us, p.work_max_us);
    return b;
}

}  // namespace

int main(int argc, char** argv) {
    Args args;
    if (!parse_args(argc, argv, args)) {
        std::fprintf(stderr, "usage: lwfc_cell <door_f|lift_w|conveyor_b> --run-id <id> [-U uid[:gid]] [--no-lockdown]\n");
        return 2;
    }
    const pid_t self = getpid();
    const qnx::ParentWatch parent;
    const std::string label = std::string("lwfc_cell.") + site::cells[args.cell].name;
    const char* name = label.c_str();
    qnx::stop_on_signals();
    qnx::open_log(site::cells[args.cell].name);
    qnx::Cycles cycles;
    ipc::CellService svc(args.cell);

    qnx::NamedChannel ch;
    const std::string service = ipc::cell_service_name(args.cell);
    if (!ch.open(service.c_str(), qnx::kServerFlags)) {
        qnx::say("CELL", "ERROR", name, self, "name_attach,errno=%d", errno);
        return 3;
    }
    const int cookie = qnx::pulse_cookie();
    timer_t timer{};
    if (!qnx::start_timer(ch.chid, qnx::own_priority(), kTickCode, cookie, std::uint64_t(ipc::kCellPeriodMs) * 1000000ULL, timer)) {
        qnx::say("CELL", "ERROR", name, self, "timer,errno=%d", errno);
        return 3;
    }
    Shared shared;
    Reporter rp{&shared, &cycles, name, self, parent.parent()};
    pthread_t reporter{};
    if (pthread_create(&reporter, nullptr, reporter_main, &rp) != 0) {
        qnx::say("CELL", "ERROR", name, self, "pthread_create");
        return 3;
    }
    pthread_setname_np(reporter, "reporter");
    const int mlock_rc = qnx::lock_memory();  // a documented no-op in QNX 8.0
    const qnx::Abilities abilities = qnx::lock_abilities(args.user, args.lockdown);
    if (abilities == qnx::Abilities::FAILED && args.user.uid != 0) {  // never continue as root after -U failed
        qnx::say("CELL", "ERROR", name, self, "drop_root,errno=%d", errno);
        return 3;
    }
    qnx::say("CELL", "READY", name, self, "sched=%s,chid=%d,service=%s,period_ms=%d,watchdog_ms=250,mlockall_rc=%d,abilities=%s,uid=%u",
             qnx::sched_text().c_str(), ch.chid, service.c_str(), ipc::kCellPeriodMs, mlock_rc, qnx::abilities_name(abilities), unsigned(getuid()));
    LWFC_NOTE(SLOG2_INFO, "%s %d ready (%s), 20 ms period", name, int(self), qnx::sched_text().c_str());

    ipc::PeriodStats period(std::uint64_t(ipc::kCellPeriodMs) * 1000000ULL);
    ipc::PeriodSummary summary{};
    std::uint64_t refused = 0, disconnects = 0, foreign_pulses = 0, observations = 0, bad_replies = 0;
    Ms next_stats = qnx::mono_ms() + kStatsEveryMs;
    CellState last_state = svc.law().state();

    // Called with the mutex held: queue the current state for the reporter.
    auto queue_report = [&] {
        shared.report = svc.report(summary, shared.ipc);
        shared.kick = true;
        pthread_cond_signal(&shared.cv);
    };
    auto note_state = [&] {
        if (svc.law().state() == last_state) return;
        qnx::say("CELL", "STATE", name, self, "from=%s,to=%s,reason=%s,command=%s,adopted=%s,epoch=%u", lwfc::name(last_state),
                 lwfc::name(svc.law().state()), svc.law().reason().c_str(), lwfc::name(svc.law().command()),
                 lwfc::name(svc.law().adopted()), svc.law().epoch());
        LWFC_NOTE(SLOG2_INFO, "%s: %s -> %s (%s)", name, lwfc::name(last_state), lwfc::name(svc.law().state()),
                  svc.law().reason().c_str());
        last_state = svc.law().state();
    };
    auto refuse = [&](rcvid_t rcvid, int err, const char* why, const _msg_info& info) {
        MsgError(rcvid, err);
        if (refused++ < 20 || refused % 1000 == 0)
            LWFC_NOTE(SLOG2_WARNING, "%s refused %s: %lld bytes from pid %d", name, why, (long long)info.srcmsglen, int(info.pid));
    };
    auto stats_line = [&](const char* event) {
        pthread_mutex_lock(&shared.mu);
        ipc::IpcSummary i = shared.ipc;
        const std::uint64_t untrusted = shared.untrusted;
        pthread_mutex_unlock(&shared.mu);
        qnx::say("CELL", event, name, self,
                 "%s,state=%s,observations=%llu,refused=%llu,disconnects=%llu,foreign_pulses=%llu,bad_replies=%llu,"
                 "reports=%llu,report_timeouts=%llu,report_failures=%llu,report_p95_us=%u,report_max_us=%u,untrusted=%llu,"
                 "unanswered=%llu,untimely_readings=%llu,say_dropped=%llu",
                 period_detail(period.summary()).c_str(), lwfc::name(svc.law().state()), (unsigned long long)observations,
                 (unsigned long long)refused, (unsigned long long)disconnects, (unsigned long long)foreign_pulses,
                 (unsigned long long)bad_replies, (unsigned long long)i.replied, (unsigned long long)i.timeouts,
                 (unsigned long long)(i.failed + i.refused), i.p95_us, i.max_us, (unsigned long long)untrusted,
                 (unsigned long long)svc.law().unanswered(), (unsigned long long)svc.law().untimely(),
                 (unsigned long long)qnx::g_say_dropped.load());
    };

    alignas(8) unsigned char buf[ipc::kMaxRequest + 64];
    while (!qnx::g_stop) {
        _msg_info info{};
        rcvid_t rcvid = MsgReceive(ch.chid, buf, sizeof buf, &info);
        if (rcvid == -1) {
            if (errno == EINTR) continue;
            qnx::say("CELL", "ERROR", name, self, "MsgReceive,errno=%d", errno);
            break;
        }
        Ms now = qnx::mono_ms();
        if (rcvid == 0) {
            _pulse p{};
            std::memcpy(&p, buf, sizeof p);
            if (p.code == kTickCode && p.value.sival_int == cookie) {
                period.release(cycles.ns(ClockCycles()));
                if (period.intervals() % 10 == 0) summary = period.summary();
                pthread_mutex_lock(&shared.mu);
                if (shared.have_reply) {
                    if (!svc.accept(shared.reply)) ++bad_replies;
                    shared.have_reply = false;
                }
                svc.tick(now);
                queue_report();
                pthread_mutex_unlock(&shared.mu);
                note_state();
                period.done(cycles.ns(ClockCycles()));
                if (now >= next_stats) {
                    stats_line("STATS");
                    next_stats = now + kStatsEveryMs;
                }
                if (parent.gone()) {
                    qnx::say("CELL", "ORPHANED", name, self, "parent=%d", int(parent.parent()));
                    qnx::g_stop = 1;
                }
            } else if (!qnx::kernel_pulse(p, disconnects)) {
                ++foreign_pulses;
            }
            continue;
        }
        if (info.msglen < 2) { refuse(rcvid, EBADMSG, "a short message", info); continue; }
        std::uint16_t type;
        std::memcpy(&type, buf, sizeof type);
        if (type == _IO_CONNECT) { MsgReply(rcvid, EOK, nullptr, 0); continue; }  // name_open() by the gateway
        if (type != ipc::kCellObs) { refuse(rcvid, type <= ipc::kSystemMax ? ENOSYS : EBADMSG, "an unexpected type", info); continue; }
        if (std::size_t(info.msglen) != sizeof(ipc::CellObsMsg) || std::size_t(info.srcmsglen) != sizeof(ipc::CellObsMsg)) {
            refuse(rcvid, EBADMSG, "a message of the wrong size", info);
            continue;
        }
        if (svc.gw_pid() <= 0 || info.pid != svc.gw_pid()) { refuse(rcvid, EPERM, "a sender that is not the registered gateway", info); continue; }
        ipc::CellObsMsg m;
        std::memcpy(&m, buf, sizeof m);
        ipc::CellObsReply r;
        pthread_mutex_lock(&shared.mu);
        bool ok = svc.observe(now, m, r);
        if (ok && r.changed) queue_report();  // a state change goes to lwfc_traffic at once, not at the next release
        pthread_mutex_unlock(&shared.mu);
        if (!ok) { refuse(rcvid, EINVAL, "an invalid observation", info); continue; }
        ++observations;
        // A failed reply (the gateway's 10 ms TimerTimeout expired, so the kernel released it and this rcvid is gone)
        // never reached the plant: the law must not count the next reading as one taken under this command.
        if (MsgReply(rcvid, EOK, &r, sizeof r) == -1) {
            pthread_mutex_lock(&shared.mu);
            svc.unanswered(now);
            pthread_mutex_unlock(&shared.mu);
        }
        note_state();
    }
    pthread_mutex_lock(&shared.mu);
    shared.stop = true;
    pthread_cond_signal(&shared.cv);
    pthread_mutex_unlock(&shared.mu);
    pthread_join(reporter, nullptr);
    stats_line("STOP");
    LWFC_NOTE(SLOG2_INFO, "%s %d stopping", name, int(self));
    timer_delete(timer);
    ch.close();
    return 0;
}
