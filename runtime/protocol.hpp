#pragma once

#include "guardianlab/governor.hpp"
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <iomanip>
#include <limits>
#include <sstream>
#include <stdexcept>
#include <string>

namespace loadwise {
using Millis = std::int64_t;
constexpr int period_ms = 20;
constexpr int ttl_ms = 100;
constexpr int stale_ms = 180;
constexpr int packet_size = 384;
constexpr int seq_limit = 2147483647;

struct State {
    int seq = 0, tick = 0, probe = 0, generation = 0;
    Millis sim = 0, measured = 0, sensor_age = 0, planner_age = 0, probe_sent = 0;
    double speed = 0, clearance = 0, nominal = 0;
    bool valid = false;
};

class Governor {
    std::string run_, profile_;
    guardianlab::Mode mode_;
    State state_;
    std::array<Millis, 8> probes_{};
    int probe_ = 0, command_ = 0, blocked_through_ = 0;
    int healthy_generation_ = 0, healthy_seq_ = 0, healthy_count_ = 0;
    bool armed_ = false;

    void disarm() {
        armed_ = false;
        blocked_through_ = std::max(blocked_through_, state_.generation);
        healthy_count_ = 0;
        healthy_seq_ = 0;
    }
    bool is_fresh(Millis now) const {
        const auto age = now - state_.probe_sent;
        return sensor_age(now) < stale_ms && state_.planner_age + age < stale_ms;
    }
    Millis sensor_age(Millis now) const {
        return std::max(state_.sensor_age, state_.sim - state_.measured) + now - state_.probe_sent;
    }
public:
    Governor(std::string run, guardianlab::Mode mode) : run_(std::move(run)), mode_(mode) {}
    bool hello(const std::string& data) const { return data == "LW1 H " + run_; }
    std::string probe(Millis now) {
        if (probe_ == seq_limit) throw std::runtime_error("session sequence exhausted");
        ++probe_;
        probes_[probe_ % probes_.size()] = now;
        return "LW1 P " + run_ + " " + std::to_string(probe_);
    }
    void receive(const std::string& data, Millis now) {
        std::istringstream in(data);
        std::string version, type, run, profile, extra;
        State s;
        if (!(in >> version >> type >> run >> s.seq >> s.tick >> s.probe) ||
            version != "LW1" || type != "S" || run != run_ || s.seq <= state_.seq ||
            s.tick <= state_.tick || s.probe < 1 || s.probe > probe_ ||
            probe_ - s.probe >= static_cast<int>(probes_.size())) return;
        s.probe_sent = probes_[s.probe % probes_.size()];
        if (now - s.probe_sent >= ttl_ms) return;
        int validity = 0, profile_version = 0;
        s.valid = static_cast<bool>(in >> s.sim >> s.measured >> s.sensor_age >> s.planner_age >>
            validity >> s.generation >> profile >> profile_version >> s.speed >> s.clearance >> s.nominal);
        s.valid = s.valid && !(in >> extra) && validity == 1 && s.generation > 0 &&
            s.sim >= state_.sim && s.sim <= seq_limit && s.measured >= 0 && s.measured <= s.sim &&
            s.sensor_age >= 0 && s.sensor_age <= seq_limit && s.planner_age >= 0 && s.planner_age <= seq_limit &&
            (profile == "low_centered" || profile == "raised_centered" || profile == "raised_offset") &&
            profile_version == 1 && (profile_.empty() || profile == profile_) &&
            std::isfinite(s.speed) && std::isfinite(s.nominal) && std::isfinite(s.clearance) &&
            s.speed >= 0 && s.speed <= 20 && s.nominal >= 0 && s.nominal <= 20 &&
            std::abs(s.clearance) <= 10000;
        // A fault on the previously active state must latch even if new UDP
        // data arrives after a long scheduler pause, before the next decision.
        if (state_.valid && !is_fresh(now)) disarm();
        if (!s.valid) {
            s.generation = std::max(state_.generation, s.generation);
            s.sim = state_.sim;
        } else if (profile_.empty()) profile_ = profile;
        state_ = s;
        if (!s.valid || !is_fresh(now)) disarm();
        else if (s.generation != healthy_generation_) {
            armed_ = false;
            healthy_count_ = 0;
        }
        if (s.valid && is_fresh(now) && s.generation > blocked_through_) {
            healthy_generation_ = s.generation;
            if (s.seq != healthy_seq_) {
                healthy_seq_ = s.seq;
                healthy_count_ = std::min(2, healthy_count_ + 1);
            }
            armed_ = healthy_count_ == 2;
        } else armed_ = false;
    }
    std::string command(Millis now) {
        if (command_ == seq_limit) throw std::runtime_error("session sequence exhausted");
        ++command_;
        const char* reason = "INVALID";
        double target = 0;
        bool infeasible = false;
        if (state_.valid) {
            constexpr double drive = 120.0 / 48.0, brake = 200.0 / 48.0, margin = 0.25;
            infeasible = state_.speed * state_.speed / (2 * brake) + margin > state_.clearance;
            const auto sensor = sensor_age(now);
            if (!is_fresh(now)) {
                reason = sensor >= stale_ms ? "STALE_SENSOR" : "STALE_PLANNER";
                disarm();
            } else if (!armed_) reason = "REARM";
            else {
                // Evaluate the starter's v*tau + v^2/(2*a) at v + A*tau.
                // Adding A*tau^2/2 to clearance yields the accelerating-delay inequality.
                const double tau = (sensor + ttl_ms + period_ms) / 1000.;
                const double dv = drive * tau;
                guardianlab::Observation o{state_.speed + dv, state_.clearance + 0.5 * dv * tau,
                    state_.nominal + dv, 18, 30, 200, 0.90, tau, margin, 0, 0, 1, 30};
                const auto decision = guardianlab::evaluate(o, mode_);
                target = std::min(state_.nominal, std::max(0., decision.target_speed_mps - dv));
                reason = guardianlab::reason_name(decision.reason);
            }
        }
        std::ostringstream out;
        out << std::setprecision(15) << "LW1 C " << run_ << ' ' << command_ << ' ' << state_.seq
            << ' ' << state_.tick << ' ' << now << ' ' << ttl_ms << ' ' << target << ' '
            << reason << ' ' << infeasible;
        return out.str();
    }
};
} // namespace loadwise
