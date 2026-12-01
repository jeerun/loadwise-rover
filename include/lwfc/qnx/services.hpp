// The request handling of lwfc_traffic and lwfc_cell, separated from the QNX transport so the host tests run the
// same code. lwfc_traffic.cpp and lwfc_cell.cpp own MsgReceive, timers, the journal file and the reply; these classes
// decide what a request means and what the reply says. Portable C++17, no OS calls; every call takes the time in ms
// on the caller's clock (CLOCK_MONOTONIC of the guest on QNX, simulated time in the host tests).
#pragma once
#include <array>
#include <cstdint>
#include <cstdio>
#include <string>
#include <vector>

#include "../cells.hpp"
#include "../traffic.hpp"
#include "msg.hpp"
#include "period.hpp"

namespace lwfc {
namespace ipc {

// Which process may send which request. The supervisor registers the pid of every role; a request from any other
// pid is refused. Only the supervisor (the parent of lwfc_traffic) may send the roster.
class Authority {
public:
    void set(const RosterMsg& m) {
        for (int r = 0; r < kRoles; ++r) pid_[r] = m.pid[r];
        generation_ = m.generation;
    }
    int pid(int role) const { return pid_[role]; }
    std::uint32_t generation() const { return generation_; }
    bool may_send(std::uint16_t type, int sender, int claimed_cell, int parent) const {
        if (sender <= 0) return false;
        switch (type) {
        case kRoster: return parent > 0 && sender == parent;
        case kVehObs:
        case kStatus: return sender == pid_[kRoleGw];
        case kCellReport: return claimed_cell >= 0 && claimed_cell < C && sender == pid_[cell_role(claimed_cell)];
        case kOp: return sender == pid_[kRoleGw] || sender == pid_[kRoleStatusd];
        case kText: return sender == pid_[kRoleStatusd];
        default: return false;
        }
    }

private:
    std::array<int, kRoles> pid_{};
    std::uint32_t generation_ = 0;
};

struct JournalStats {
    std::uint64_t lines = 0, bytes = 0, writes = 0, syncs = 0, sync_max_us = 0, sync_failures = 0;
    int recovered = 0;
    std::string recovery_error;
};

inline std::string summary_fields(const PeriodSummary& p) {
    char b[200];
    std::snprintf(b, sizeof b, "%u %llu %u %u %u %u %llu %u %u %u", p.period_us / 1000, (unsigned long long)p.ticks, p.p50_us,
                  p.p95_us, p.max_us, p.min_us, (unsigned long long)p.overruns, p.work_p50_us, p.work_p95_us, p.work_max_us);
    return b;
}
inline std::string summary_fields(const IpcSummary& s) {
    char b[200];
    std::snprintf(b, sizeof b, "%llu %llu %llu %llu %llu %u %u %u", (unsigned long long)s.sent, (unsigned long long)s.replied,
                  (unsigned long long)s.timeouts, (unsigned long long)s.refused, (unsigned long long)s.failed, s.p50_us, s.p95_us,
                  s.max_us);
    return b;
}

// lwfc_traffic: the traffic manager behind its requests.
class TrafficService {
public:
    explicit TrafficService(long long self_pid, TrafficConfig cfg = TrafficConfig{}) : self_(self_pid), traffic_(cfg) {}

    int start(Ms now, const std::vector<std::string>* journal) { return traffic_.start(now, journal); }
    Traffic& traffic() { return traffic_; }
    const Traffic& traffic() const { return traffic_; }
    const Authority& authority() const { return authority_; }
    std::vector<std::string> take_journal() { return traffic_.take_journal(); }
    void tick(Ms now) { traffic_.tick(now); }
    void set_own_period(const PeriodSummary& p) { own_period_ = p; }
    JournalStats& journal_stats() { return journal_; }

    // Roster from the supervisor. A cell whose registered process disappeared (pid changed) is reported to the
    // traffic manager as UNKNOWN at once, through the ordinary cell_report() input, so vehicles that depend on it
    // hold at the next tick instead of after the 250 ms report age limit. Returns the mask of such cells.
    int roster(Ms now, const RosterMsg& m, RosterReply& r) {
        int lost = 0;
        for (int c = 0; c < C; ++c) {
            int before = authority_.pid(cell_role(c)), after = m.pid[cell_role(c)];
            if (before != 0 && after != before) {
                lost |= 1 << c;
                filter_[c] = Filter{};
                traffic_.cell_report(now, c, CellState::UNKNOWN, 0);
            }
            if (after != before) cell_seen_[c] = CellSeen{};
        }
        authority_.set(m);
        r = RosterReply{};
        r.traffic_pid = int(self_);
        r.generation = m.generation;
        r.incarnation = traffic_.incarnation();
        r.lost_cells = lost;
        return lost;
    }

    // VOBS forwarded by the gateway. false: the request content is invalid (refused, nothing changes).
    bool vehicle(Ms now, const VehObsMsg& m, VehObsReply& r) {
        proto::Frame f;
        if (!to_frame(m, f)) return false;
        traffic_.vehicle_obs(now, f);
        const Permit& p = traffic_.permit(f.veh);
        const auto& v = traffic_.vehicle(f.veh);
        std::memset(&r, 0, sizeof r);
        r.motion = int(p.motion);
        r.end_node = p.motion == Motion::GO ? p.end_node : -1;
        r.speed = p.motion == Motion::GO ? p.speed : 0;
        r.valid_ms = p.valid_ms;
        r.task_cmd = int(p.task);
        r.route_version = p.route_version;
        r.vehicle_route_version = v.route_version;
        r.route_len = v.route.size() <= kMaxRoute ? int(v.route.size()) : 0;
        for (int k = 0; k < r.route_len; ++k) r.route[k] = std::int16_t(v.route[std::size_t(k)]);
        put(r.reason, p.reason);
        return true;
    }

    // State report of a cell process; the reply carries the cell's demand and the gateway pid the cell may trust.
    // As in Core::report_cell, the traffic manager sees a report when the state or adopted epoch changed, and at
    // least every 100 ms as a heartbeat.
    bool cell(Ms now, const CellReportMsg& m, CellReportReply& r) {
        if (!cell_report_ok(m)) return false;
        int c = m.cell;
        CellState st = CellState(m.state);
        Filter& f = filter_[c];
        if (!(f.at >= 0 && f.state == st && f.epoch == m.epoch && now - f.at < 100)) {
            f = {st, m.epoch, now};
            traffic_.cell_report(now, c, st, m.epoch);
        }
        CellSeen& s = cell_seen_[c];
        s.at = now;
        s.state = st;
        s.command = CellCmd(m.command);
        s.adopted = Want(m.adopted);
        s.epoch = m.epoch;
        s.reason = get(m.reason);
        s.period = m.period;
        s.ipc = m.ipc;
        Demand d = traffic_.demand(c);
        r = CellReportReply{};
        r.want = int(d.want);
        r.epoch = d.epoch;
        r.reset = d.reset;
        r.gw_pid = authority_.pid(kRoleGw);
        return true;
    }

    // One operator line from the gateway (OP frame) or the resource manager (/dev/lwfc/control).
    void op(Ms now, const OpMsg& m, OpReply& r) {
        r = OpReply{};
        proto::Op o;
        proto::Error e = op_of(m, o);
        if (e != proto::Error::NONE) {
            r.accepted = 0;
            put(r.reason, std::string("BAD_LINE:") + proto::error_name(e));
            return;
        }
        OpResult res = traffic_.op(now, o);
        r.accepted = res.accepted ? 1 : 0;
        put(r.reason, res.reason);
    }

    bool status(Ms now, const StatusMsg& m, StatusReply& r) {
        if (!header_ok(m.h, kStatus)) return false;
        gw_ = m;
        gw_at_ = now;
        r = StatusReply{};
        r.guest_ms = now;
        r.ticks = traffic_.ticks();
        r.traffic_pid = int(self_);
        r.estop = traffic_.estopped() ? 1 : 0;
        r.all_synced = traffic_.all_synced() ? 1 : 0;
        r.incarnation = traffic_.incarnation();
        return true;
    }

    // Text of /dev/lwfc/fleet, /dev/lwfc/cells and /dev/lwfc/orders.
    std::string text(Ms now, int which) const {
        if (which == kTextFleet) return traffic_.fleet_text(now);
        if (which == kTextOrders) return traffic_.orders_text();
        std::string s = traffic_.cells_text(now);
        char b[400];
        s += "# cell_process cell pid state command adopted epoch reason report_age_ms\n";
        for (int c = 0; c < C; ++c) {
            const CellSeen& k = cell_seen_[c];
            std::snprintf(b, sizeof b, "cell_process %s %d %s %s %s %u %s %s\n", site::cells[c].name, authority_.pid(cell_role(c)),
                          k.at >= 0 ? name(k.state) : "-", k.at >= 0 ? name(k.command) : "-", k.at >= 0 ? name(k.adopted) : "-",
                          k.epoch, k.at >= 0 && !k.reason.empty() ? k.reason.c_str() : "-",
                          k.at >= 0 ? std::to_string(now - k.at).c_str() : "-");
            s += b;
        }
        s += "# period process pid period_ms ticks p50_us p95_us max_us min_us overruns work_p50_us work_p95_us work_max_us\n";
        s += "period lwfc_traffic " + std::to_string(self_) + " " + summary_fields(own_period_) + "\n";
        for (int c = 0; c < C; ++c)
            if (cell_seen_[c].at >= 0)
                s += std::string("period ") + role_names[cell_role(c)] + " " + std::to_string(authority_.pid(cell_role(c))) + " " +
                     summary_fields(cell_seen_[c].period) + "\n";
        s += "# ipc client server sent replied timeouts refused failed p50_us p95_us max_us\n";
        for (int c = 0; c < C; ++c)
            if (cell_seen_[c].at >= 0)
                s += std::string("ipc ") + role_names[cell_role(c)] + " lwfc_traffic " + summary_fields(cell_seen_[c].ipc) + "\n";
        if (gw_at_ >= 0) {
            s += "ipc lwfc_gw lwfc_traffic " + summary_fields(gw_.to_traffic) + "\n";
            s += "ipc lwfc_gw lwfc_cell " + summary_fields(gw_.to_cells) + "\n";
            std::snprintf(b, sizeof b,
                          "# gateway pid paired rx tx dropped suppressed report_age_ms\ngateway %d %d %llu %llu %llu %llu %lld\n",
                          authority_.pid(kRoleGw), gw_.paired, (unsigned long long)gw_.rx, (unsigned long long)gw_.tx,
                          (unsigned long long)gw_.dropped, (unsigned long long)gw_.sends_suppressed, (long long)(now - gw_at_));
            s += b;
        }
        std::snprintf(b, sizeof b,
                      "# journal recovered_lines lines bytes writes syncs sync_max_us sync_failures recovery\n"
                      "journal %d %llu %llu %llu %llu %llu %llu %s\n",
                      journal_.recovered, (unsigned long long)journal_.lines, (unsigned long long)journal_.bytes,
                      (unsigned long long)journal_.writes, (unsigned long long)journal_.syncs, (unsigned long long)journal_.sync_max_us,
                      (unsigned long long)journal_.sync_failures, journal_.recovery_error.empty() ? "COMPLETE" : journal_.recovery_error.c_str());
        s += b;
        return s;
    }

private:
    struct Filter {
        CellState state = CellState::UNKNOWN;
        std::uint32_t epoch = 0;
        Ms at = -1;
    };
    struct CellSeen {
        Ms at = -1;
        CellState state = CellState::UNKNOWN;
        CellCmd command = CellCmd::HOLD;
        Want adopted = Want::KEEP;
        std::uint32_t epoch = 0;
        std::string reason;
        PeriodSummary period{};
        IpcSummary ipc{};
    };
    long long self_;
    Traffic traffic_;
    Authority authority_;
    std::array<Filter, C> filter_{};
    std::array<CellSeen, C> cell_seen_{};
    PeriodSummary own_period_{};
    StatusMsg gw_{};
    Ms gw_at_ = -1;
    JournalStats journal_;
};

// lwfc_cell: one cell law behind its requests.
class CellService {
public:
    explicit CellService(int cell, CellTiming timing = {}) : law_(cell, timing) {}

    int cell() const { return law_.cell(); }
    const CellLaw& law() const { return law_; }
    int gw_pid() const { return gw_pid_; }
    bool has_traffic() const { return replies_ > 0; }

    // COBS forwarded by the gateway. false: invalid content. r.changed tells the caller to report at once.
    bool observe(Ms now, const CellObsMsg& m, CellObsReply& r) {
        if (!cell_obs_ok(m, law_.cell())) return false;
        law_.observe(now, Sensor(m.sensor), m.obstruction != 0, m.fault != 0);
        r = CellObsReply{};
        r.command = int(law_.command());
        r.valid_ms = law_.valid_ms();
        r.state = int(law_.state());
        r.epoch = law_.epoch();
        r.changed = law_.state() != reported_state_ || law_.epoch() != reported_epoch_;
        put(r.reason, law_.reason());
        return true;
    }

    // The reply to the last observation could not be delivered (MsgReply failed: the gateway's TimerTimeout expired).
    void unanswered(Ms now) { law_.unanswered(now); }

    // The periodic step: adopt the demand of the last report reply, then run the watchdog and travel timeouts.
    void tick(Ms now) {
        if (pending_) {
            law_.set_demand(now, demand_);
            pending_ = false;
        }
        law_.step(now);
    }

    CellReportMsg report(const PeriodSummary& period, const IpcSummary& ipc) {
        CellReportMsg m = make<CellReportMsg>(kCellReport);
        m.cell = law_.cell();
        m.state = int(law_.state());
        m.command = int(law_.command());
        m.adopted = int(law_.adopted());
        m.epoch = law_.epoch();
        m.period = period;
        m.ipc = ipc;
        put(m.reason, law_.reason());
        reported_state_ = law_.state();
        reported_epoch_ = law_.epoch();
        return m;
    }

    // Reply of lwfc_traffic to a report. false: the reply names a demand this cell kind cannot take.
    bool accept(const CellReportReply& r) {
        if (r.want < 0 || r.want >= Names<Want>::count || !want_valid(law_.kind(), Want(r.want)) || r.gw_pid < 0) return false;
        demand_ = Demand{Want(r.want), r.epoch, r.reset};
        pending_ = true;
        gw_pid_ = r.gw_pid;
        ++replies_;
        return true;
    }

private:
    CellLaw law_;
    Demand demand_{};
    bool pending_ = false;
    int gw_pid_ = 0;
    std::uint64_t replies_ = 0;
    CellState reported_state_ = CellState::UNKNOWN;
    std::uint32_t reported_epoch_ = 0;
};

} // namespace ipc
} // namespace lwfc
