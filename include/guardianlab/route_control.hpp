#pragma once

#include <algorithm>
#include <array>
#include <cmath>
#include <string_view>

namespace guardianlab::route {
struct Speed {
    double target, drive, brake;
    const char* reason;
    bool infeasible;
};
struct Steering {
    double curvature;
    const char* reason;
};

template<std::size_t N>
bool finite(const std::array<double, N>& values) {
    return std::all_of(values.begin(), values.end(), [](double x) {
        return std::isfinite(x) && std::abs(x) < 1e5;
    });
}

constexpr double g = 9.80665;
constexpr double reserve = 0.03; // Shrink each supported edge by 3 cm.
constexpr double share = 0.65;   // Allocate each axis at most 65% of each physical limit.

// Distance to transition from v to vend after an active acceleration survives a delay.
inline double speed_before(double distance, double vend, double accel, double brake, double delay) {
    const double inner = vend*vend + 2*brake*std::max(0.0, distance)
                       + brake*(accel + brake)*delay*delay;
    return std::max(0.0, std::sqrt(inner) - (accel + brake)*delay);
}

// Limit the signed curvature of the tracking command at its possible delivery speed.
// A rectangle bounds the support point, while the deliberately inscribed operating
// ellipse shares the reserve between simultaneous longitudinal and lateral motion.
inline Steering steer(std::string_view mode, const std::array<double, 12>& values) {
    const auto [v, curvature, ax, previous_ax, max_drive, delay, cx, cy, height,
                half_length, half_width, mu] = values;
    bool valid = finite(values) && (mode == "nominal" || mode == "adaptive" || mode == "conservative")
            && v >= 0 && max_drive > 0 && delay >= 0 && delay < 1 && mu > 0.01 && height >= 0.05
            && half_length > std::abs(cx)+reserve && half_width > std::abs(cy)+reserve;
    if (!valid) return {0, "INVALID"};
    if (mode == "nominal") return {curvature, "NOMINAL"};
    const double speed = v + delay*max_drive;
    const double demand = speed*speed*std::abs(curvature);
    const double edge = half_width + (curvature >= 0 ? cy : -cy);
    const double traction = mu*g;
    double operational = g*(edge-reserve)/height;
    double hard = g*edge/height;
    for (double acceleration : {previous_ax, ax}) {
        const double longitudinal_edge = half_length + (acceleration >= 0 ? cx : -cx);
        const double usage = acceleration*height/(g*(longitudinal_edge-reserve));
        const double side_budget = g*(edge-reserve)/height * std::sqrt(std::max(0., 1-usage*usage));
        const double tire_budget = std::sqrt(std::max(0., traction*traction-acceleration*acceleration));
        operational = std::min({operational, side_budget, tire_budget});
        hard = std::min(hard,tire_budget);
        if (std::abs(acceleration)*height > g*longitudinal_edge) hard = 0;
    }
    const double governed = demand > operational && speed > 0 ?
        std::copysign(operational/(speed*speed), curvature) : curvature;
    const char* reason = demand > hard ? "STEER_REQUEST_INFEASIBLE" :
                         demand > operational ? "STEER_LIMIT" : "CLEAR";
    return {governed, reason};
}

inline Speed speed(std::string_view mode, const std::array<double, 16>& values) {
    const auto [v, nominal, left, to_turn, curvature, mass, cx, cy, h, length, width, mu,
                drive, brakes, delay, worst_height] = values;
    const bool fixed = mode == "conservative";
    bool valid = finite(values) && (mode == "adaptive" || fixed || mode == "nominal")
            && v >= 0 && nominal >= 0 && mass >= 1 && h >= 0.05 && worst_height >= h
            && length > std::abs(cx) + reserve && width > std::abs(cy) + reserve
            && mu > 0.01 && drive > 0 && brakes > 0 && delay >= 0 && delay < 1;
    if (!valid) {
        // Declared v1 profiles can sustain a 2 m/s² controlled brake on flat ground.
        return {0, 0, 2, "INVALID", true};
    }
    const double accel = drive / mass;
    const double decel = brakes / mass;
    if (mode == "nominal") {
        return {nominal, accel, decel, "NOMINAL", false};
    }

    // Caller supplies extreme COM offset toward the outside of this turn in fixed mode.
    const double height = fixed ? worst_height : h;
    const double lateral_edge = width + (curvature >= 0 ? cy : -cy) - reserve;
    const double longitudinal_accel = std::min({accel, share*mu*g, share*g*(length+cx-reserve)/height});
    const double longitudinal_brake = std::min({decel, share*mu*g, share*g*(length-cx-reserve)/height});
    const double lateral = share * std::min(mu*g, g*lateral_edge/height);
    double target = nominal;
    const char* reason = "CLEAR";
    bool turn_infeasible = false;
    if (curvature != 0) {
        const double corner = std::sqrt(lateral/std::abs(curvature));
        const double corner_bound = to_turn <= 0 ? corner :
            std::max(corner, speed_before(to_turn, corner, accel, longitudinal_brake, delay));
        if (corner_bound < target) { target = corner_bound; reason = "TURN"; }
        // Distinguish exhaustion of the physical support/traction bound from the
        // earlier planning intervention at the shrunken operating bound.
        const double hard_lateral = std::min(mu*g, g*(lateral_edge+reserve)/height);
        const double physical_corner = std::sqrt(hard_lateral/std::abs(curvature));
        const double physical_entry = to_turn <= 0 ? physical_corner :
            std::max(physical_corner, speed_before(to_turn, physical_corner, accel, longitudinal_brake, delay));
        turn_infeasible = v > physical_entry + 1e-6;
    }
    // Positive acceleration is still possible under the previous command throughout delay.
    const double dock = speed_before(left - 0.12, 0, accel, longitudinal_brake, delay);
    if (dock < target) { target = dock; reason = "DOCK"; }
    const bool infeasible = turn_infeasible || left <= 0 || v > speed_before(left, 0, accel, longitudinal_brake, delay) + 1e-6;
    if (infeasible) { target = 0; reason = "INFEASIBLE"; }
    return {target, longitudinal_accel, longitudinal_brake, reason, infeasible};
}
} // namespace guardianlab::route
