// LWROUTE1 line protocol. See sim/README.md. This interface is separate from GuardianLab v0.1.
#include <algorithm>
#include <array>
#include <cmath>
#include <iomanip>
#include <iostream>
#include <sstream>
#include <string>

namespace {
constexpr double g = 9.80665;
constexpr double reserve = 0.03; // Shrink each supported edge by 3 cm.
constexpr double share = 0.65;   // Allocate each axis at most 65% of each physical limit.

// Distance to transition from v to vend after an active acceleration survives a delay.
double speed_before(double distance, double vend, double accel, double brake, double delay) {
    const double inner = vend*vend + 2*brake*std::max(0.0, distance)
                       + brake*(accel + brake)*delay*delay;
    return std::max(0.0, std::sqrt(inner) - (accel + brake)*delay);
}

// Limit the signed curvature of the tracking command at its possible delivery speed.
// A rectangle bounds the support point, while the deliberately inscribed operating
// ellipse shares the reserve between simultaneous longitudinal and lateral motion.
void steer(std::istringstream& in) {
    std::string mode, extra;
    std::array<double, 12> values{};
    bool valid = bool(in >> mode);
    for (double& value : values)
        valid = bool(in >> value) && valid && std::isfinite(value) && std::abs(value) < 1e5;
    const auto [v, curvature, ax, previous_ax, max_drive, delay, cx, cy, height,
                half_length, half_width, mu] = values;
    valid = valid && !(in >> extra) && (mode == "nominal" || mode == "adaptive" || mode == "conservative")
            && v >= 0 && max_drive > 0 && delay >= 0 && delay < 1 && mu > 0.01 && height >= 0.05
            && half_length > std::abs(cx)+reserve && half_width > std::abs(cy)+reserve;
    if (!valid) { std::cout << "0 INVALID\n" << std::flush; return; }
    if (mode == "nominal") { std::cout << curvature << " NOMINAL\n" << std::flush; return; }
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
    std::cout << governed << ' ' << reason << '\n' << std::flush;
}

void decide(const std::string& line) {
    std::istringstream in(line);
    std::string version, mode, extra;
    std::array<double, 16> values{};
    in >> version;
    if (version == "LWSTEER1") { steer(in); return; }
    bool valid = bool(in >> mode) && version == "LWROUTE1";
    for (double& value : values) {
        valid = bool(in >> value) && valid && std::isfinite(value) && std::abs(value) < 1e5;
    }
    const auto [v, nominal, left, to_turn, curvature, mass, cx, cy, h, length, width, mu,
                drive, brakes, delay, worst_height] = values;
    const bool fixed = mode == "conservative";
    valid = valid && !(in >> extra) && (mode == "adaptive" || fixed || mode == "nominal")
            && v >= 0 && nominal >= 0 && mass >= 1 && h >= 0.05 && worst_height >= h
            && length > std::abs(cx) + reserve && width > std::abs(cy) + reserve
            && mu > 0.01 && drive > 0 && brakes > 0 && delay >= 0 && delay < 1;
    if (!valid) {
        // Declared v1 profiles can sustain a 2 m/s² controlled brake on flat ground.
        std::cout << "0 0 2 INVALID 1\n" << std::flush;
        return;
    }
    const double accel = drive / mass;
    const double decel = brakes / mass;
    if (mode == "nominal") {
        std::cout << nominal << ' ' << accel << ' ' << decel << " NOMINAL 0\n" << std::flush;
        return;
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
    std::cout << target << ' ' << longitudinal_accel << ' ' << longitudinal_brake << ' '
              << reason << ' ' << infeasible << '\n' << std::flush;
}
} // namespace

int main() {
    std::cout << std::setprecision(12);
    for (std::string line; std::getline(std::cin, line); ) {
        if (!line.empty()) decide(line);
    }
}

