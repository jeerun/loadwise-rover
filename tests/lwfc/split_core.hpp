// The QNX process set of LWFC emulated in one host process for tests: the gateway logic of lwfc_gw, the request
// handling of lwfc_traffic and of the three lwfc_cell processes, connected by copies of the real IPC structures and
// the same sender checks (Authority with emulated pids) instead of MsgSend. It has Core's handle()/poll()/
// take_journal() interface, so tests/lwfc/plant_sim.hpp drives it. Simulated time; test-only, never QNX evidence.
#pragma once
#include <array>
#include <cstring>
#include <memory>
#include <string>
#include <vector>

#include "lwfc/qnx/gateway.hpp"
#include "lwfc/qnx/services.hpp"

namespace lwfc {
namespace sim {

class SplitCore {
public:
    // Emulated pids. The supervisor is the parent of lwfc_traffic and the only sender of the roster.
    static constexpr int kSuper = 100;

    explicit SplitCore(std::string run, TrafficConfig cfg = {})
        : cfg_(cfg), gw_(std::move(run), 114), traffic_(std::make_unique<ipc::TrafficService>(110, cfg)) {
        pid_[ipc::kRoleTraffic] = 110;
        for (int c = 0; c < C; ++c) {
            pid_[ipc::cell_role(c)] = 111 + c;
            cells_.emplace_back(c);
        }
        pid_[ipc::kRoleGw] = 114;
        pid_[ipc::kRoleStatusd] = 115;
    }

    int start(Ms now, const std::vector<std::string>* journal = nullptr) {
        int applied = traffic_->start(now, journal);
        roster(now);
        next_cell_ = next_traffic_ = now;
        next_status_ = now + 1000;
        return applied;
    }

    // The roster as lwfc_super sends it after every spawn and death.
    bool roster(Ms now, int sender = kSuper) {
        ipc::RosterMsg m = ipc::make<ipc::RosterMsg>(ipc::kRoster);
        for (int r = 0; r < ipc::kRoles; ++r) m.pid[r] = pid_[r];
        m.generation = ++generation_;
        if (!admit(m, sender, -1)) return false;
        ipc::RosterReply r;
        last_lost_ = traffic_->roster(now, m, r);
        return true;
    }

    std::vector<std::string> handle(Ms now, std::string_view datagram, const std::string& sender) {
        ipc::Gateway::Work w = gw_.accept(now, datagram, sender);
        switch (w.action) {
        case ipc::Gateway::Action::REPLY: return {w.reply};
        case ipc::Gateway::Action::VEHICLE: {
            ipc::VehObsReply r;
            if (!admit(w.vobs, pid_[ipc::kRoleGw], -1) || !traffic_->vehicle(now, w.vobs, r)) { gw_.lost("OWNER_REFUSED"); return {}; }
            return gw_.vehicle_reply(now, w, r);
        }
        case ipc::Gateway::Action::CELL: {
            if (!alive_[std::size_t(w.cell)]) { gw_.lost("OWNER_UNAVAILABLE"); return {}; }
            ipc::CellService& c = cells_[std::size_t(w.cell)];
            ipc::CellObsMsg m;
            std::memcpy(&m, &w.cobs, sizeof m);  // the copy MsgSend makes
            ipc::CellObsReply r;
            if (c.gw_pid() <= 0 || c.gw_pid() != pid_[ipc::kRoleGw] || !c.observe(now, m, r)) { gw_.lost("OWNER_REFUSED"); return {}; }
            if (r.changed) report(now, w.cell);
            return {gw_.cell_reply(w, r)};
        }
        case ipc::Gateway::Action::OP: {
            ipc::OpReply r;
            if (!admit(w.op, pid_[ipc::kRoleGw], -1)) { gw_.lost("OWNER_REFUSED"); return {}; }
            traffic_->op(now, w.op, r);
            return {gw_.op_reply(w, r)};
        }
        default: return {};
        }
    }

    std::vector<std::string> poll(Ms now) {
        std::vector<std::string> out;
        if (now >= next_cell_) {
            for (int c = 0; c < C; ++c)
                if (alive_[std::size_t(c)]) {
                    cells_[std::size_t(c)].tick(now);
                    report(now, c);
                }
            next_cell_ = now - next_cell_ > 100 ? now + ipc::kCellPeriodMs : next_cell_ + ipc::kCellPeriodMs;
        }
        if (now >= next_traffic_) {
            traffic_->tick(now);
            next_traffic_ = now - next_traffic_ > 250 ? now + ipc::kTrafficPeriodMs : next_traffic_ + ipc::kTrafficPeriodMs;
        }
        if (now >= next_status_) {
            ipc::StatusMsg m = ipc::make<ipc::StatusMsg>(ipc::kStatus);
            ipc::StatusReply r;
            if (admit(m, pid_[ipc::kRoleGw], -1) && traffic_->status(now, m, r)) out.push_back(gw_.status_frame(r));
            next_status_ = now + 1000;
        }
        return out;
    }

    // An operator line written to /dev/lwfc/control (sender: lwfc_statusd).
    ipc::OpReply control(Ms now, const std::string& line, int sender = -1) {
        ipc::OpMsg m = ipc::op_msg(line, ipc::kFromControlFile);
        ipc::OpReply r{};
        if (!admit(m, sender < 0 ? pid_[ipc::kRoleStatusd] : sender, -1)) {
            ipc::put(r.reason, "EPERM");
            return r;
        }
        traffic_->op(now, m, r);
        return r;
    }

    // Process faults as lwfc_super sees them.
    void kill_cell(Ms now, int c) {
        alive_[std::size_t(c)] = false;
        pid_[ipc::cell_role(c)] = 0;
        roster(now);
    }
    void respawn_cell(Ms now, int c) {
        cells_[std::size_t(c)] = ipc::CellService(c);
        alive_[std::size_t(c)] = true;
        pid_[ipc::cell_role(c)] = next_pid_++;
        roster(now);
    }
    // lwfc_traffic killed and respawned: the new process recovers from the journal lines written so far.
    int restart_traffic(Ms now, const std::vector<std::string>& journal) {
        pid_[ipc::kRoleTraffic] = next_pid_++;
        traffic_ = std::make_unique<ipc::TrafficService>(pid_[ipc::kRoleTraffic], cfg_);
        int applied = traffic_->start(now, &journal);
        roster(now);
        return applied;
    }

    std::vector<std::string> take_journal() { return traffic_->take_journal(); }
    ipc::TrafficService& service() { return *traffic_; }
    Traffic& traffic() { return traffic_->traffic(); }
    const CellLaw& cell(int c) const { return cells_[std::size_t(c)].law(); }
    ipc::Gateway& gateway() { return gw_; }
    std::uint64_t dropped() const { return gw_.dropped(); }
    std::uint64_t refused() const { return refused_; }
    int last_lost() const { return last_lost_; }
    int pid(int role) const { return pid_[role]; }

private:
    // The checks of the QNX server loop: exact size for the type, header, and the sender registered for the role.
    template <class M> bool admit(const M& m, int sender, int claimed_cell) {
        unsigned char buf[ipc::kMaxRequest];
        std::memcpy(buf, &m, sizeof m);
        std::uint16_t type;
        std::memcpy(&type, buf, sizeof type);
        ipc::Header h;
        std::memcpy(&h, buf, sizeof h);
        bool ok = type > ipc::kSystemMax && ipc::request_size(type) == sizeof m && ipc::header_ok(h, ipc::Type(type)) &&
                  traffic_->authority().may_send(type, sender, claimed_cell, kSuper);
        if (!ok) ++refused_;
        return ok;
    }
    void report(Ms now, int c) {
        ipc::CellReportMsg m = cells_[std::size_t(c)].report(ipc::PeriodSummary{}, ipc::IpcSummary{});
        ipc::CellReportReply r;
        if (admit(m, pid_[ipc::cell_role(c)], m.cell) && traffic_->cell(now, m, r)) cells_[std::size_t(c)].accept(r);
    }

    TrafficConfig cfg_;
    ipc::Gateway gw_;
    std::unique_ptr<ipc::TrafficService> traffic_;
    std::vector<ipc::CellService> cells_;
    std::array<bool, C> alive_{true, true, true};
    std::array<int, ipc::kRoles> pid_{};
    int next_pid_ = 120, last_lost_ = 0;
    std::uint32_t generation_ = 0;
    std::uint64_t refused_ = 0;
    Ms next_cell_ = 0, next_traffic_ = 0, next_status_ = 0;
};

} // namespace sim
} // namespace lwfc
