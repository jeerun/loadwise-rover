#pragma once

#include "../runtime/session.hpp"
#include "guardianlab/route_control.hpp"

namespace loadwise {
struct Profile {
    std::string_view id;
    double cx, cy, height, half_length, half_width, mass, mu, drive_force, brake_force;
};
#include "route_profiles.inc"

struct RouteState : State {
    double forward = 0, to_turn = 0, route_curvature = 0, requested_curvature = 0, previous_ax = 0;
};
class RouteLaw {
    std::string mode_;

    const Profile& select(std::string_view name) const {
        for (const auto& p : profiles) if (p.id == name) return p;
        throw std::runtime_error("unrecognized profile after validation");
    }
    double outside_offset(const Profile& selected, double curvature) const {
        double cy = selected.cy;
        if (mode_ == "conservative") for (const auto& p : profiles)
            cy = curvature >= 0 ? std::min(cy, p.cy) : std::max(cy, p.cy);
        return cy;
    }
public:
    using Mode = std::string;
    using Sample = RouteState;
    static constexpr const char* version = "LW2";
    explicit RouteLaw(Mode mode) : mode_(std::move(mode)) {}
    std::string hello_suffix() const { return " " + mode_; }
    bool read_tail(std::istream& in, RouteState& s) const {
        if (!(in >> s.forward >> s.to_turn >> s.route_curvature >> s.requested_curvature >> s.previous_ax))
            return false;
        return std::abs(s.forward) <= 20 && std::abs(s.to_turn) <= 10000 &&
            std::abs(s.route_curvature) <= 2 && std::abs(s.requested_curvature) <= 2 &&
            std::abs(s.previous_ax) <= 5 && std::abs(s.forward) <= s.speed + 1e-5;
    }
    void write(std::ostream& out, const RouteState& s, std::string_view name,
               Millis sensor_age, const char* stop) const {
        if (stop) {
            out << "0 " << stop << " 0 0 0 2 -2 STOP " << mode_;
            return;
        }
        const auto& p = select(name);
        double highest = p.height;
        for (const auto& other : profiles) highest = std::max(highest, other.height);
        const double tau = (sensor_age + ttl_ms + period_ms) / 1000.;
        const auto speed = guardianlab::route::speed(mode_, {s.speed, s.nominal, s.clearance,
            s.to_turn, s.route_curvature, p.mass, p.cx, outside_offset(p, s.route_curvature), p.height,
            p.half_length, p.half_width, p.mu, p.drive_force, p.brake_force, tau, highest});
        const double accel = std::clamp((speed.target - s.forward) / .06, -speed.brake, speed.drive);
        const auto steering = guardianlab::route::steer(mode_, {s.speed, s.requested_curvature, accel,
            s.previous_ax, p.drive_force / p.mass, tau, p.cx, outside_offset(p, s.requested_curvature),
            mode_ == "conservative" ? highest : p.height, p.half_length, p.half_width, p.mu});
        out << speed.target << ' ' << speed.reason << ' ' << speed.infeasible << ' ' << steering.curvature
            << ' ' << speed.drive << ' ' << speed.brake << ' ' << accel << ' ' << steering.reason << ' ' << mode_;
    }
};
} // namespace loadwise

#ifdef LOADWISE_ENDURANCE
#include "endurance_law.hpp"
namespace loadwise { using RouteGovernor = EnduranceGovernor; }
#else
namespace loadwise { using RouteGovernor = PeriodicGovernor<RouteLaw>; }
#endif
