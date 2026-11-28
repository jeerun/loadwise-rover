// LWFC single-process controller: the traffic manager, the three cell laws and the LWFC1 frame handling in one
// object. The host stand-in (runtime/lwfc/lwfc_host.cpp) and the in-process tests use it; on QNX the same pieces
// run as separate processes. Portable C++17, no OS calls; the caller supplies the clock and the transport.
#pragma once
#include <array>
#include <cstdint>
#include <map>
#include <string>
#include <string_view>
#include <vector>

#include "cells.hpp"
#include "protocol.hpp"
#include "traffic.hpp"

namespace lwfc {

class Core {
public:
    Core(std::string run_id, long long pid, TrafficConfig tcfg = {}, CellTiming timing = {})
        : run_(std::move(run_id)), pid_(pid), traffic_(tcfg), cells_{CellLaw(0, timing), CellLaw(1, timing), CellLaw(2, timing)},
          tick_ms_(tcfg.tick_ms) {}

    int start(Ms now, const std::vector<std::string>* journal = nullptr) {
        int applied = traffic_.start(now, journal);
        next_cell_ = now;
        next_traffic_ = now;
        next_status_ = now + 1000;
        return applied;
    }

    // One datagram from an opaque sender key; returns the reply frames in send order. Persist take_journal() first.
    std::vector<std::string> handle(Ms now, std::string_view datagram, const std::string& sender) {
        proto::Frame f;
        proto::Error err = proto::parse(datagram, f);
        if (err != proto::Error::NONE) return drop(proto::error_name(err));
        if (f.run != run_) return drop("UNKNOWN_RUN");
        if (f.type == proto::Type::HELLO) {
            if (f.site16 != site::site_sha256_16) return drop("WRONG_SITE");
            // One plant per run (proto::Pairing): a HELLO from another sender is refused while the paired plant is
            // heard from, so a second sender can never move a lease.
            if (!pairing_.hello(now, sender)) return drop("FOREIGN_SENDER");
            peer_ = Peer{};
            proto::Frame r;
            r.type = proto::Type::READY;
            r.run = run_;
            r.pid = pid_;
            return {proto::format(r)};
        }
        if (f.type != proto::Type::VOBS && f.type != proto::Type::COBS && f.type != proto::Type::OP) return drop("WRONG_DIRECTION");
        if (!pairing_.is_paired(sender)) return drop("UNPAIRED");
        Peer& peer = peer_;
        if (!peer.gate.accept(f.seq)) return drop("SEQUENCE");
        pairing_.heard(now);
        std::vector<std::string> out;
        proto::Frame r;
        r.run = run_;
        r.seq = f.seq;
        if (f.type == proto::Type::VOBS) {
            traffic_.vehicle_obs(now, f);
            const Permit& p = traffic_.permit(f.veh);
            const auto& v = traffic_.vehicle(f.veh);
            if (p.route_version && p.route_version == v.route_version && v.route.size() >= 2 &&
                (peer.route_sent[f.veh] != p.route_version || now - peer.route_at[f.veh] >= 1000)) {
                proto::Frame rt;
                rt.type = proto::Type::ROUTE;
                rt.run = run_;
                rt.veh = f.veh;
                rt.route_version = p.route_version;
                rt.route = v.route;
                out.push_back(proto::format(rt));
                peer.route_sent[f.veh] = p.route_version;
                peer.route_at[f.veh] = now;
            }
            r.type = proto::Type::VCMD;
            r.veh = f.veh;
            r.motion = p.motion;
            r.end_node = p.motion == Motion::GO ? p.end_node : -1;
            r.speed_limit = p.motion == Motion::GO ? p.speed : 0;
            r.valid_ms = p.valid_ms;
            r.reason = p.reason;
            r.route_version = p.route_version;
            r.task_cmd = p.task;
        } else if (f.type == proto::Type::COBS) {
            CellLaw& c = cells_[f.cell];
            c.observe(now, f.sensor, f.obstruction, f.fault);
            report_cell(now, f.cell);
            r.type = proto::Type::CCMD;
            r.cell = f.cell;
            r.command = c.command();
            r.valid_ms = c.valid_ms();
            r.reason = c.reason();
        } else {
            OpResult res = traffic_.op(now, f.op);
            r.type = proto::Type::OPACK;
            r.accepted = res.accepted;
            r.reason = res.reason;
        }
        out.push_back(proto::format(r));
        return out;
    }

    // Run the 20 ms cell tick and the traffic tick when due. Returns STATUS frames (once per second) to broadcast.
    std::vector<std::string> poll(Ms now) {
        std::vector<std::string> out;
        if (now >= next_cell_) {
            for (int c = 0; c < C; ++c) {
                cells_[c].step(now);
                report_cell(now, c);
            }
            next_cell_ = now - next_cell_ > 100 ? now + 20 : next_cell_ + 20;
        }
        if (now >= next_traffic_) {
            traffic_.tick(now);
            for (int c = 0; c < C; ++c) {
                cells_[c].set_demand(now, traffic_.demand(c));
                report_cell(now, c);
            }
            next_traffic_ = now - next_traffic_ > 250 ? now + tick_ms_ : next_traffic_ + tick_ms_;
        }
        if (now >= next_status_) {
            proto::Frame s;
            s.type = proto::Type::STATUS;
            s.run = run_;
            s.guest_ms = now;
            s.pid = pid_;
            s.tick_count = traffic_.ticks();
            s.estop = traffic_.estopped();
            out.push_back(proto::format(s));
            next_status_ = now + 1000;
        }
        return out;
    }

    std::vector<std::string> take_journal() { return traffic_.take_journal(); }
    Traffic& traffic() { return traffic_; }
    const Traffic& traffic() const { return traffic_; }
    CellLaw& cell(int c) { return cells_[c]; }
    const std::map<std::string, std::uint64_t>& drops() const { return drops_; }
    std::uint64_t dropped() const {
        std::uint64_t n = 0;
        for (const auto& kv : drops_) n += kv.second;
        return n;
    }
    std::vector<std::string> paired_senders() const {
        if (pairing_.paired().empty()) return {};
        return {pairing_.paired()};
    }
    const proto::Pairing& pairing() const { return pairing_; }
    const std::string& run() const { return run_; }

private:
    struct Peer {
        proto::SeqGate gate;
        std::array<std::uint32_t, V> route_sent{};
        std::array<Ms, V> route_at{};
    };
    // A cell reports to traffic when its state or adopted epoch changes, and at least every 100 ms as a heartbeat
    // (traffic treats a report older than cell_report_stale_ms as unknown).
    void report_cell(Ms now, int c) {
        Reported& r = reported_[c];
        if (r.at >= 0 && r.state == cells_[c].state() && r.epoch == cells_[c].epoch() && now - r.at < 100) return;
        r = {cells_[c].state(), cells_[c].epoch(), now};
        traffic_.cell_report(now, c, r.state, r.epoch);
    }
    std::vector<std::string> drop(const char* why) {
        ++drops_[why];
        return {};
    }

    std::string run_;
    long long pid_;
    Traffic traffic_;
    std::array<CellLaw, C> cells_;
    int tick_ms_;
    proto::Pairing pairing_;
    Peer peer_;
    std::map<std::string, std::uint64_t> drops_;
    struct Reported {
        CellState state = CellState::UNKNOWN;
        std::uint32_t epoch = 0;
        Ms at = -1;
    };
    std::array<Reported, C> reported_{};
    Ms next_cell_ = 0, next_traffic_ = 0, next_status_ = 0;
};

} // namespace lwfc
