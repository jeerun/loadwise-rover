// The frame handling of lwfc_gw, separated from sockets and message passing so the host tests run the same code.
// It checks every datagram (framing, run, site, pairing, per-sender sequence), turns an accepted VOBS, COBS or OP into
// the request for its owner process, and turns the owner's reply back into LWFC1 frames. It decides nothing about
// motion or equipment: a frame whose owner does not answer produces no reply, so the plant's lease runs out.
// Portable C++17, no OS calls; times are ms on the caller's clock.
#pragma once
#include <array>
#include <cstdint>
#include <map>
#include <string>
#include <string_view>
#include <vector>

#include "../protocol.hpp"
#include "msg.hpp"

namespace lwfc {
namespace ipc {

class Gateway {
public:
    static constexpr std::size_t kMaxPeers = 8;
    enum class Action { NONE, REPLY, VEHICLE, CELL, OP };
    struct Work {
        Action action = Action::NONE;
        std::string reply;   // REPLY: the READY frame
        std::string sender;
        std::uint64_t seq = 0;
        int veh = -1, cell = -1;
        VehObsMsg vobs{};
        CellObsMsg cobs{};
        OpMsg op{};
    };

    Gateway(std::string run, long long pid) : run_(std::move(run)), pid_(pid) {}

    Work accept(Ms now, std::string_view datagram, const std::string& sender) {
        (void)now;
        Work w;
        proto::Frame f;
        proto::Error err = proto::parse(datagram, f);
        if (err != proto::Error::NONE) return drop(w, proto::error_name(err));
        if (f.run != run_) return drop(w, "UNKNOWN_RUN");
        auto it = peers_.find(sender);
        if (f.type == proto::Type::HELLO) {
            if (f.site16 != site::site_sha256_16) return drop(w, "WRONG_SITE");
            if (it == peers_.end()) {
                if (peers_.size() >= kMaxPeers) return drop(w, "PEER_LIMIT");
                it = peers_.emplace(sender, Peer{}).first;
            }
            it->second = Peer{};
            it->second.paired = true;
            proto::Frame r;
            r.type = proto::Type::READY;
            r.run = run_;
            r.pid = pid_;
            w.action = Action::REPLY;
            w.reply = proto::format(r);
            return w;
        }
        if (f.type != proto::Type::VOBS && f.type != proto::Type::COBS && f.type != proto::Type::OP) return drop(w, "WRONG_DIRECTION");
        if (it == peers_.end() || !it->second.paired) return drop(w, "UNPAIRED");
        if (!it->second.gate.accept(f.seq)) return drop(w, "SEQUENCE");
        w.sender = sender;
        w.seq = f.seq;
        if (f.type == proto::Type::VOBS) {
            w.action = Action::VEHICLE;
            w.veh = f.veh;
            w.vobs = from_frame_vobs(f);
        } else if (f.type == proto::Type::COBS) {
            w.action = Action::CELL;
            w.cell = f.cell;
            w.cobs = from_frame_cobs(f);
        } else {
            w.action = Action::OP;
            w.op = op_msg(proto::format_op(f.op), kFromGateway);
        }
        return w;
    }

    // The owner's reply to a VOBS: the ROUTE frame when the version is new to this sender or 1 s old, then the VCMD.
    std::vector<std::string> vehicle_reply(Ms now, const Work& w, const VehObsReply& r) {
        std::vector<std::string> out;
        auto it = peers_.find(w.sender);
        if (it == peers_.end() || w.veh < 0 || w.veh >= V) return out;
        Peer& peer = it->second;
        if (r.motion < 0 || r.motion >= Names<Motion>::count || r.task_cmd < 0 || r.task_cmd >= Names<TaskCmd>::count ||
            r.end_node < -1 || r.end_node >= N || r.route_len < 0 || r.route_len > int(kMaxRoute) || !terminated(r.reason)) {
            ++drops_["BAD_OWNER_REPLY"];
            return out;
        }
        if (r.route_version && r.route_version == r.vehicle_route_version && r.route_len >= 2 &&
            (peer.route_sent[w.veh] != r.route_version || now - peer.route_at[w.veh] >= 1000)) {
            proto::Frame rt;
            rt.type = proto::Type::ROUTE;
            rt.run = run_;
            rt.veh = w.veh;
            rt.route_version = r.route_version;
            bool ok = true;
            for (int k = 0; k < r.route_len; ++k) {
                if (r.route[k] < 0 || r.route[k] >= N) ok = false;
                else rt.route.push_back(r.route[k]);
            }
            std::string text = ok ? proto::format(rt) : std::string();
            if (checked(text)) {
                out.push_back(text);
                peer.route_sent[w.veh] = r.route_version;
                peer.route_at[w.veh] = now;
            }
        }
        proto::Frame v;
        v.type = proto::Type::VCMD;
        v.run = run_;
        v.seq = w.seq;
        v.veh = w.veh;
        v.motion = Motion(r.motion);
        v.end_node = v.motion == Motion::GO ? r.end_node : -1;
        v.speed_limit = v.motion == Motion::GO ? r.speed : 0;
        v.valid_ms = r.valid_ms;
        v.reason = get(r.reason);
        v.route_version = r.route_version;
        v.task_cmd = TaskCmd(r.task_cmd);
        if (v.motion == Motion::GO && v.end_node < 0) { ++drops_["BAD_OWNER_REPLY"]; return out; }
        std::string text = proto::format(v);
        if (checked(text)) out.push_back(text);
        return out;
    }

    std::string cell_reply(const Work& w, const CellObsReply& r) {
        if (w.cell < 0 || w.cell >= C || r.command < 0 || r.command >= Names<CellCmd>::count || !terminated(r.reason)) {
            ++drops_["BAD_OWNER_REPLY"];
            return {};
        }
        proto::Frame c;
        c.type = proto::Type::CCMD;
        c.run = run_;
        c.seq = w.seq;
        c.cell = w.cell;
        c.command = CellCmd(r.command);
        c.valid_ms = r.valid_ms;
        c.reason = get(r.reason);
        std::string text = proto::format(c);
        return checked(text) ? text : std::string();
    }

    std::string op_reply(const Work& w, const OpReply& r) {
        if (!terminated(r.reason)) {
            ++drops_["BAD_OWNER_REPLY"];
            return {};
        }
        proto::Frame a;
        a.type = proto::Type::OPACK;
        a.run = run_;
        a.seq = w.seq;
        a.accepted = r.accepted != 0;
        a.reason = get(r.reason);
        std::string text = proto::format(a);
        return checked(text) ? text : std::string();
    }

    // The owner did not answer (timeout, refusal, no process): count it; nothing is sent, so the plant's lease runs out.
    void lost(const char* why) { ++drops_[why]; }

    std::string status_frame(const StatusReply& r) const {
        proto::Frame s;
        s.type = proto::Type::STATUS;
        s.run = run_;
        s.guest_ms = r.guest_ms;
        s.pid = r.traffic_pid;
        s.tick_count = r.ticks;
        s.estop = r.estop != 0;
        return proto::format(s);
    }

    std::vector<std::string> paired_senders() const {
        std::vector<std::string> out;
        for (const auto& kv : peers_)
            if (kv.second.paired) out.push_back(kv.first);
        return out;
    }
    const std::map<std::string, std::uint64_t>& drops() const { return drops_; }
    std::uint64_t dropped() const {
        std::uint64_t n = 0;
        for (const auto& kv : drops_) n += kv.second;
        return n;
    }
    const std::string& run() const { return run_; }

private:
    struct Peer {
        bool paired = false;
        proto::SeqGate gate;
        std::array<std::uint32_t, V> route_sent{};
        std::array<Ms, V> route_at{};
    };
    Work& drop(Work& w, const char* why) {
        ++drops_[why];
        w.action = Action::NONE;
        return w;
    }
    // The gateway never emits a frame that its own parser would reject.
    bool checked(const std::string& text) {
        proto::Frame back;
        if (!text.empty() && proto::parse(text, back) == proto::Error::NONE) return true;
        ++drops_["BAD_OWNER_REPLY"];
        return false;
    }

    std::string run_;
    long long pid_;
    std::map<std::string, Peer> peers_;
    std::map<std::string, std::uint64_t> drops_;
};

} // namespace ipc
} // namespace lwfc
