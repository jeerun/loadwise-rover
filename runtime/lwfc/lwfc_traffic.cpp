// lwfc_traffic: the LWFC traffic manager as a QNX 8.0 server (spawned by lwfc_super at SCHED_RR 22).
//
//   lwfc_traffic --run-id <id> --run-dir <dir> [--no-record-inputs] [--sync w|none] [-U uid[:gid]]
//                [--no-lockdown]
//
// It registers /dev/name/local/lwfc_traffic on its own channel (_NTO_CHF_FIXED_PRIORITY | _NTO_CHF_DISCONNECT),
// ticks on a 50 ms SIGEV_PULSE timer on CLOCK_MONOTONIC and serves the requests of include/lwfc/qnx/msg.hpp:
//   roster (lwfc_super), VOBS and status (lwfc_gw), cell reports (lwfc_cell), operator lines (lwfc_gw, lwfc_statusd)
//   and the /dev/lwfc text views (lwfc_statusd).
// A request is accepted only with the exact size, a valid header and a sender pid that the roster registered for its
// role; anything else gets MsgError (EBADMSG, EPERM, EINVAL, ENOSYS).
//
// Write-ahead journal <run-dir>/traffic.journal (record format: include/lwfc/journal.hpp). Every record the request
// or tick produced is written with write() before the reply is sent; a batch that holds a W record is also
// fdatasync()ed first (--sync w, the default). If the journal cannot be written, or a required fdatasync() fails, the
// process exits before replying (exit 4), and lwfc_super respawns it. At start the journal is recovered with Traffic::start(): orders, assignments, handling
// progress, inventory, closures and ESTOP come back; leases do not (every vehicle holds until it re-syncs). A torn
// last record is cut off. With input records (the default) the journal replays bit for bit on a host build
// (lwfc_host --replay). All times are this guest's CLOCK_MONOTONIC in ms.
//
// stdout: LWFC1 TRAFFIC <guest_ms> <READY|ROSTER|CELL_LOST|OP|STATS|ERROR|STOP> lwfc_traffic <pid> <detail>
// slog2:  buffer set "lwfc", buffer "traffic".
#include "lwfc/qnx/journal_file.hpp"
#include "lwfc/qnx/services.hpp"
#include "lwfc/qnx/qnx.hpp"

#include <string>
#include <vector>

#include <sys/iomsg.h>
#include <sys/stat.h>

namespace {
using namespace lwfc;

constexpr int kTickCode = _PULSE_CODE_MINAVAIL + 1;
constexpr Ms kStatsEveryMs = 10000;
const char* const kName = "lwfc_traffic";

struct Args {
    std::string run, dir;
    bool record_inputs = true, sync = true;
    bool lockdown = true;
    qnx::User user;
};

bool parse_args(int argc, char** argv, Args& a) {
    for (int i = 1; i < argc; ++i) {
        std::string k = argv[i];
        const char* v = i + 1 < argc ? argv[i + 1] : nullptr;
        if (k == "--run-id" && v) { a.run = v; ++i; }
        else if (k == "--run-dir" && v) { a.dir = v; ++i; }
        else if (k == "--no-record-inputs") a.record_inputs = false;
        else if (k == "--sync" && v && (std::string(v) == "w" || std::string(v) == "none")) { a.sync = std::string(v) == "w"; ++i; }
        else if (k == "-U" && v) { if (!qnx::parse_user(v, a.user)) return false; ++i; }
        else if (k == "--no-lockdown") a.lockdown = false;
        else return false;
    }
    return proto::detail::ident(a.run, 64) && !a.dir.empty() && a.dir[0] == '/';
}

// The journal file: recovered at start, then append-only.
class JournalFile {
public:
    explicit JournalFile(bool sync) : sync_(sync) {}

    bool load(const std::string& path, ipc::JournalScan& scan) {
        path_ = path;
        int fd = ::open(path.c_str(), O_RDONLY | O_CREAT, 0640);
        if (fd == -1) return false;
        std::string bytes;
        char buf[65536];
        for (;;) {
            ssize_t n = ::read(fd, buf, sizeof buf);
            if (n < 0 && errno == EINTR) continue;
            if (n < 0) { ::close(fd); return false; }
            if (n == 0) break;
            bytes.append(buf, std::size_t(n));
        }
        ::close(fd);
        size_ = bytes.size();
        scan = ipc::scan_journal(bytes);
        return true;
    }

    // Keep the applied lines only (a torn tail is cut), then open for appending.
    bool cut_and_open(const ipc::JournalScan& scan, int applied, bool& cut) {
        auto keep = ipc::keep_prefix(scan, applied);
        cut = keep.first != size_ || keep.second;
        if (cut) {
            int fd = ::open(path_.c_str(), O_WRONLY);
            if (fd == -1 || ftruncate(fd, off_t(keep.first)) == -1) { if (fd != -1) ::close(fd); return false; }
            if (keep.second && pwrite(fd, "\n", 1, off_t(keep.first)) != 1) { ::close(fd); return false; }
            fsync(fd);
            ::close(fd);
        }
        fd_ = ::open(path_.c_str(), O_WRONLY | O_APPEND);
        return fd_ != -1;
    }

    // Write every record, then fdatasync when the batch holds a W record. false: the journal is not durable (a failed
    // write or a failed fdatasync); the caller must not reply.
    bool append(const std::vector<std::string>& lines, ipc::JournalStats& st, const qnx::Cycles& cycles) {
        if (lines.empty()) return true;
        std::string out;
        bool w = false;
        for (const auto& l : lines) {
            out += l;
            out += '\n';
            w = w || l.find(" W ") != std::string::npos;
        }
        const char* p = out.data();
        std::size_t left = out.size();
        while (left) {
            ssize_t n = ::write(fd_, p, left);
            if (n < 0 && errno == EINTR) continue;
            if (n <= 0) return false;
            p += n;
            left -= std::size_t(n);
        }
        ++st.writes;
        st.lines += lines.size();
        st.bytes += out.size();
        if (w && sync_) {
            std::uint64_t c0 = ClockCycles();
            int r = fdatasync(fd_);
            std::uint64_t us = cycles.ns(ClockCycles() - c0) / 1000;
            if (r == -1) {
                const int e = errno;
                ++st.sync_failures;
                LWFC_NOTE(SLOG2_CRITICAL, "fdatasync on the journal failed: errno %d", e);
                errno = e;
                return false;
            } else {
                ++st.syncs;
                if (us > st.sync_max_us) st.sync_max_us = us;
            }
        }
        return true;
    }

private:
    bool sync_;
    std::string path_;
    std::size_t size_ = 0;
    int fd_ = -1;
};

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
        std::fprintf(stderr, "usage: lwfc_traffic --run-id <id> --run-dir </abs/dir> [--no-record-inputs] [--sync w|none] "
                             "[-U uid[:gid]] [--no-lockdown]\n");
        return 2;
    }
    const pid_t self = getpid();
    const qnx::ParentWatch parent;
    qnx::stop_on_signals();
    qnx::open_log("traffic");
    qnx::Cycles cycles;

    TrafficConfig cfg;
    cfg.record_inputs = args.record_inputs;
    ipc::TrafficService svc(self, cfg);
    ipc::JournalStats& jst = svc.journal_stats();

    // ---- the name first: only the process that holds /dev/name/local/lwfc_traffic may touch the journal ------------
    qnx::NamedChannel ch;
    if (!ch.open(ipc::kTrafficName, qnx::kServerFlags)) {
        qnx::say("TRAFFIC", "ERROR", kName, self, "name_attach,errno=%d", errno);
        return 3;
    }

    // ---- recover the journal, then append ------------------------------------------------------------------------
    // Requests that arrive meanwhile wait on the channel; their senders' TimerTimeouts bound the wait.
    const std::string journal_path = args.dir + "/traffic.journal";
    JournalFile journal(args.sync);
    ipc::JournalScan scan;
    if (!journal.load(journal_path, scan)) {
        qnx::say("TRAFFIC", "ERROR", kName, self, "journal_open,errno=%d", errno);
        return 3;
    }
    Ms now = qnx::mono_ms();
    int applied = svc.start(now, scan.lines.empty() ? nullptr : &scan.lines);
    jst.recovered = applied;
    jst.recovery_error = svc.traffic().recovery_error();
    bool cut = false;
    if (!journal.cut_and_open(scan, applied, cut)) {
        qnx::say("TRAFFIC", "ERROR", kName, self, "journal_cut,errno=%d", errno);
        return 3;
    }
    if (!journal.append(svc.take_journal(), jst, cycles)) {
        qnx::say("TRAFFIC", "ERROR", kName, self, "journal_write,errno=%d", errno);
        return 3;
    }

    // ---- tick timer ------------------------------------------------------------------------------------------------
    const int cookie = qnx::pulse_cookie();
    timer_t timer{};
    if (!qnx::start_timer(ch.chid, qnx::own_priority(), kTickCode, cookie, std::uint64_t(ipc::kTrafficPeriodMs) * 1000000ULL, timer)) {
        qnx::say("TRAFFIC", "ERROR", kName, self, "timer,errno=%d", errno);
        return 3;
    }
    const int mlock_rc = qnx::lock_memory();  // a documented no-op in QNX 8.0
    const qnx::Abilities abilities = qnx::lock_abilities(args.user, args.lockdown);
    if (abilities == qnx::Abilities::FAILED && args.user.uid != 0) {  // never continue as root after -U failed
        qnx::say("TRAFFIC", "ERROR", kName, self, "drop_root,errno=%d", errno);
        return 3;
    }
    qnx::say("TRAFFIC", "READY", kName, self,
             "sched=%s,chid=%d,period_ms=%d,journal=%s,recovered_lines=%d,recovery=%s,torn_tail_cut=%d,incarnation=%u,"
             "record_inputs=%d,sync=%s,mlockall_rc=%d,abilities=%s,uid=%u,parent=%d",
             qnx::sched_text().c_str(), ch.chid, ipc::kTrafficPeriodMs, journal_path.c_str(), applied,
             jst.recovery_error.empty() ? "COMPLETE" : jst.recovery_error.c_str(), cut ? 1 : 0, svc.traffic().incarnation(),
             args.record_inputs ? 1 : 0, args.sync ? "w" : "none", mlock_rc, qnx::abilities_name(abilities), unsigned(getuid()), int(getppid()));
    LWFC_NOTE(SLOG2_INFO, "lwfc_traffic %d ready (%s): %d journal lines recovered, incarnation %u", int(self),
              qnx::sched_text().c_str(), applied, svc.traffic().incarnation());

    auto persist = [&] {
        if (!journal.append(svc.take_journal(), jst, cycles)) {
            // Write-ahead: nothing may be published that the journal does not hold. Exit before replying.
            qnx::say("TRAFFIC", "ERROR", kName, self, "journal_write,errno=%d", errno);
            LWFC_NOTE(SLOG2_CRITICAL, "journal write failed (errno %d): exiting before the reply", errno);
            _exit(4);
        }
    };

    ipc::PeriodStats period(std::uint64_t(ipc::kTrafficPeriodMs) * 1000000ULL);
    std::uint64_t refused = 0, disconnects = 0, foreign_pulses = 0;
    Ms next_stats = qnx::mono_ms() + kStatsEveryMs;
    auto refuse = [&](rcvid_t rcvid, int err, const char* why, const _msg_info& info, unsigned type) {
        MsgError(rcvid, err);
        if (refused++ < 20 || refused % 1000 == 0)
            LWFC_NOTE(SLOG2_WARNING, "refused %s: type 0x%x, %lld bytes from pid %d (%llu refused so far)", why, type,
                      (long long)info.srcmsglen, int(info.pid), (unsigned long long)refused);
    };
    auto stats_line = [&](const char* event) {
        int done = 0;
        for (const auto& o : svc.traffic().orders()) done += o.state == OrderState::DONE;
        qnx::say("TRAFFIC", event, kName, self,
                 "%s,journal_lines=%llu,journal_syncs=%llu,sync_max_us=%llu,sync_failures=%llu,refused=%llu,disconnects=%llu,"
                 "foreign_pulses=%llu,orders=%zu,done=%d,estop=%d,all_synced=%d,journal_bytes=%llu,say_dropped=%llu",
                 period_detail(period.summary()).c_str(), (unsigned long long)jst.lines, (unsigned long long)jst.syncs,
                 (unsigned long long)jst.sync_max_us, (unsigned long long)jst.sync_failures, (unsigned long long)refused,
                 (unsigned long long)disconnects, (unsigned long long)foreign_pulses, svc.traffic().orders().size(), done,
                 svc.traffic().estopped() ? 1 : 0, svc.traffic().all_synced() ? 1 : 0, (unsigned long long)jst.bytes,
                 (unsigned long long)qnx::g_say_dropped.load());
    };

    alignas(8) unsigned char buf[ipc::kMaxRequest + 64];
    while (!qnx::g_stop) {
        _msg_info info{};
        rcvid_t rcvid = MsgReceive(ch.chid, buf, sizeof buf, &info);
        if (rcvid == -1) {
            if (errno == EINTR) continue;
            qnx::say("TRAFFIC", "ERROR", kName, self, "MsgReceive,errno=%d", errno);
            return 4;
        }
        now = qnx::mono_ms();
        if (rcvid == 0) {
            _pulse p{};
            std::memcpy(&p, buf, sizeof p);
            if (p.code == kTickCode && p.value.sival_int == cookie) {
                period.release(cycles.ns(ClockCycles()));
                svc.tick(now);
                persist();
                period.done(cycles.ns(ClockCycles()));
                if (now >= next_stats) {
                    svc.set_own_period(period.summary());
                    stats_line("STATS");
                    next_stats = now + kStatsEveryMs;
                } else if (period.intervals() % 20 == 0) {
                    svc.set_own_period(period.summary());
                }
                if (parent.gone()) {
                    qnx::say("TRAFFIC", "ORPHANED", kName, self, "parent=%d", int(parent.parent()));
                    qnx::g_stop = 1;
                }
            } else if (!qnx::kernel_pulse(p, disconnects)) {
                ++foreign_pulses;
            }
            continue;
        }
        if (info.msglen < 2) { refuse(rcvid, EBADMSG, "a short message", info, 0); continue; }
        std::uint16_t type;
        std::memcpy(&type, buf, sizeof type);
        if (type == _IO_CONNECT) { MsgReply(rcvid, EOK, nullptr, 0); continue; }  // name_open() by a client
        if (type <= ipc::kSystemMax) {
            if (type == _IO_DEVCTL && info.msglen >= 8) {  // seen once per lwfc_super name_open on the guest; record which
                std::int32_t dcmd = 0;
                std::memcpy(&dcmd, buf + 4, sizeof dcmd);
                LWFC_NOTE(SLOG2_INFO, "devctl 0x%x from pid %d answered ENOSYS", unsigned(dcmd), int(info.pid));
            }
            refuse(rcvid, ENOSYS, "a system message", info, type);
            continue;
        }
        const std::size_t need = ipc::request_size(type);
        if (!need || std::size_t(info.msglen) != need || std::size_t(info.srcmsglen) != need) {
            refuse(rcvid, EBADMSG, "a message of the wrong size", info, type);
            continue;
        }
        ipc::Header h;
        std::memcpy(&h, buf, sizeof h);
        if (!ipc::header_ok(h, ipc::Type(type))) { refuse(rcvid, EBADMSG, "a bad header", info, type); continue; }
        int claimed_cell = -1;
        if (type == ipc::kCellReport) {
            ipc::CellReportMsg m;
            std::memcpy(&m, buf, sizeof m);
            claimed_cell = m.cell;
        }
        if (!svc.authority().may_send(type, info.pid, claimed_cell, getppid())) {
            refuse(rcvid, EPERM, "an unregistered sender", info, type);
            continue;
        }
        switch (type) {
        case ipc::kRoster: {
            ipc::RosterMsg m;
            std::memcpy(&m, buf, sizeof m);
            if (!ipc::roster_ok(m)) { refuse(rcvid, EINVAL, "a bad roster", info, type); break; }
            ipc::RosterReply r;
            int lost = svc.roster(now, m, r);
            persist();
            MsgReply(rcvid, EOK, &r, sizeof r);
            qnx::say("TRAFFIC", "ROSTER", kName, self, "generation=%u,door_f=%d,lift_w=%d,conveyor_b=%d,gw=%d,statusd=%d,lost=%d",
                     m.generation, m.pid[ipc::kRoleDoor], m.pid[ipc::kRoleLift], m.pid[ipc::kRoleConveyor], m.pid[ipc::kRoleGw],
                     m.pid[ipc::kRoleStatusd], lost);
            for (int c = 0; c < C; ++c)
                if (lost & (1 << c)) {
                    qnx::say("TRAFFIC", "CELL_LOST", kName, self, "cell=%s,state_reported=UNKNOWN", site::cells[c].name);
                    LWFC_NOTE(SLOG2_WARNING, "cell %s lost its process: its state is UNKNOWN until the new process reports",
                              site::cells[c].name);
                }
            break;
        }
        case ipc::kVehObs: {
            ipc::VehObsMsg m;
            std::memcpy(&m, buf, sizeof m);
            ipc::VehObsReply r;
            if (!svc.vehicle(now, m, r)) { refuse(rcvid, EINVAL, "an out-of-range VOBS", info, type); break; }
            persist();
            MsgReply(rcvid, EOK, &r, sizeof r);
            break;
        }
        case ipc::kCellReport: {
            ipc::CellReportMsg m;
            std::memcpy(&m, buf, sizeof m);
            ipc::CellReportReply r;
            if (!svc.cell(now, m, r)) { refuse(rcvid, EINVAL, "an invalid cell report", info, type); break; }
            persist();
            MsgReply(rcvid, EOK, &r, sizeof r);
            break;
        }
        case ipc::kOp: {
            ipc::OpMsg m;
            std::memcpy(&m, buf, sizeof m);
            ipc::OpReply r;
            svc.op(now, m, r);
            persist();
            MsgReply(rcvid, EOK, &r, sizeof r);
            std::string line = ipc::terminated(m.line) ? ipc::get(m.line) : std::string("?");
            qnx::say("TRAFFIC", "OP", kName, self, "from=%s,sender=%d,result=%s,reason=%s,line=%s",
                     m.source == ipc::kFromControlFile ? "dev_lwfc_control" : "lwfc_gw", int(info.pid),
                     r.accepted ? "ACCEPTED" : "REJECTED", ipc::get(r.reason).c_str(), line.c_str());
            LWFC_NOTE(SLOG2_INFO, "operator line from pid %d: '%s' -> %s %s", int(info.pid), line.c_str(),
                      r.accepted ? "ACCEPTED" : "REJECTED", ipc::get(r.reason).c_str());
            break;
        }
        case ipc::kText: {
            ipc::TextMsg m;
            std::memcpy(&m, buf, sizeof m);
            if (m.which < 0 || m.which >= ipc::kTextKinds) { refuse(rcvid, EINVAL, "an unknown text view", info, type); break; }
            svc.set_own_period(period.summary());
            std::string text = svc.text(now, m.which);
            ipc::TextReplyHeader th{};
            th.truncated = text.size() > ipc::kTextMax ? 1 : 0;
            if (th.truncated) text.resize(ipc::kTextMax);
            th.length = int(text.size());
            iov_t iov[2];
            SETIOV(&iov[0], &th, sizeof th);
            SETIOV(&iov[1], text.data(), text.size());
            MsgReplyv(rcvid, EOK, iov, 2);
            break;
        }
        case ipc::kStatus: {
            ipc::StatusMsg m;
            std::memcpy(&m, buf, sizeof m);
            ipc::StatusReply r;
            if (!svc.status(now, m, r)) { refuse(rcvid, EINVAL, "a bad status request", info, type); break; }
            MsgReply(rcvid, EOK, &r, sizeof r);
            break;
        }
        default:
            refuse(rcvid, ENOSYS, "an unknown request", info, type);
            break;
        }
    }
    persist();
    svc.set_own_period(period.summary());
    stats_line("STOP");
    LWFC_NOTE(SLOG2_INFO, "lwfc_traffic %d stopping after %llu ticks", int(self), (unsigned long long)svc.traffic().ticks());
    timer_delete(timer);
    ch.close();
    return 0;
}
