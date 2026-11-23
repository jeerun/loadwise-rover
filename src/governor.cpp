#include "guardianlab/governor.hpp"

#include <algorithm>
#include <array>
#include <cerrno>
#include <cmath>
#include <cstdlib>
#include <limits>
#include <locale>
#include <sstream>
#include <string>

namespace guardianlab {
namespace {

constexpr long double kGravityMps2 = 9.80665L;
constexpr double kMaximum = std::numeric_limits<double>::max();

std::array<double, 13> values(const Observation& o) noexcept {
    return {{o.velocity_mps, o.clearance_m, o.nominal_speed_mps,
             o.base_mass_kg, o.payload_mass_kg, o.brake_force_n, o.traction_mu,
             o.reaction_budget_s, o.margin_m, o.sensor_age_s, o.planner_age_s,
             o.stale_after_s, o.max_payload_kg}};
}

bool valid(const Observation& o) noexcept {
    for (double value : values(o)) {
        if (!std::isfinite(value)) return false;
    }
    return o.velocity_mps >= 0.0 && o.nominal_speed_mps >= 0.0 &&
           o.base_mass_kg > 0.0 && o.payload_mass_kg >= 0.0 &&
           o.brake_force_n > 0.0 && o.traction_mu > 0.0 &&
           o.reaction_budget_s >= 0.0 && o.margin_m >= 0.0 &&
           o.sensor_age_s >= 0.0 && o.planner_age_s >= 0.0 &&
           o.stale_after_s > 0.0 && o.max_payload_kg >= o.payload_mass_kg;
}

bool representable_nonnegative(long double value) noexcept {
    return std::isfinite(value) && value >= 0.0L &&
           value <= static_cast<long double>(kMaximum);
}

// Avoid rounding a computed physical limit upward into a less conservative
// command. Tests near a boundary must not rely on a generous epsilon.
double round_down(long double value) noexcept {
    double rounded = static_cast<double>(value);
    if (static_cast<long double>(rounded) > value) {
        rounded = std::nextafter(rounded, 0.0);
    }
    return rounded;
}

double round_up(long double value) noexcept {
    double rounded = static_cast<double>(value);
    if (static_cast<long double>(rounded) < value) {
        rounded = std::nextafter(rounded, kMaximum);
    }
    return rounded;
}

}  // namespace

Decision invalid_decision() noexcept {
    return {0.0, kMaximum, 0.0, 0.0, Reason::Invalid};
}

Decision evaluate(const Observation& o, Mode mode) noexcept {
    if (!valid(o) || (mode != Mode::Adaptive && mode != Mode::Conservative)) {
        return invalid_decision();
    }

    const long double mass = static_cast<long double>(o.base_mass_kg) +
        (mode == Mode::Adaptive ? o.payload_mass_kg : o.max_payload_kg);
    const long double tau = static_cast<long double>(o.reaction_budget_s) +
                            o.sensor_age_s;
    if (!representable_nonnegative(mass) || mass <= 0.0L ||
        !representable_nonnegative(tau)) {
        return invalid_decision();
    }

    const long double force_limit = static_cast<long double>(o.brake_force_n) / mass;
    const long double traction_limit = static_cast<long double>(o.traction_mu) * kGravityMps2;
    // Overflow in an intermediate calculation is rejected, even if a later
    // min() might otherwise hide it on a platform with a narrower long double.
    if (!std::isfinite(force_limit) || !std::isfinite(traction_limit)) {
        return invalid_decision();
    }
    const long double raw_decel = std::min(force_limit, traction_limit);
    if (!representable_nonnegative(raw_decel) || raw_decel <= 0.0L) {
        return invalid_decision();
    }
    const double decel = round_down(raw_decel);
    if (!(decel > 0.0) || !std::isfinite(decel)) return invalid_decision();

    const long double a = decel;
    const long double velocity = o.velocity_mps;
    const long double required = static_cast<long double>(o.margin_m) +
        velocity * tau + (velocity * velocity) / (2.0L * a);
    if (!representable_nonnegative(required)) return invalid_decision();

    const long double available = std::max(
        0.0L, static_cast<long double>(o.clearance_m) - o.margin_m);
    long double bound = 0.0L;
    if (available > 0.0L) {
        // Rationalized positive quadratic root. Unlike sqrt(b*b+c)-b,
        // this preserves a small positive bound when reaction time is large.
        const long double b = a * tau;
        const long double c = 2.0L * a * available;
        if (!std::isfinite(b) || !std::isfinite(c)) return invalid_decision();
        const long double denominator = std::hypot(b, std::sqrt(c)) + b;
        if (!std::isfinite(denominator) || denominator <= 0.0L) {
            return invalid_decision();
        }
        bound = c / denominator;
    }
    if (!representable_nonnegative(bound)) return invalid_decision();

    Decision result{0.0, round_up(required), round_down(bound), decel, Reason::Clear};

    // At the stale threshold, request a stop. Invalid input has precedence;
    // if both streams are stale, report the sensor reason first.
    if (o.sensor_age_s >= o.stale_after_s) {
        result.reason = Reason::StaleSensor;
    } else if (o.planner_age_s >= o.stale_after_s) {
        result.reason = Reason::StalePlanner;
    } else if (o.velocity_mps > result.allowed_speed_mps) {
        result.reason = Reason::Brake;
    } else {
        result.target_speed_mps = std::min(o.nominal_speed_mps, result.allowed_speed_mps);
        result.reason = o.nominal_speed_mps > result.allowed_speed_mps
                            ? Reason::Limit : Reason::Clear;
    }
    return result;
}

const char* reason_name(Reason reason) noexcept {
    switch (reason) {
        case Reason::Clear: return "CLEAR";
        case Reason::Limit: return "LIMIT";
        case Reason::Brake: return "BRAKE";
        case Reason::StaleSensor: return "STALE_SENSOR";
        case Reason::StalePlanner: return "STALE_PLANNER";
        case Reason::Invalid: return "INVALID";
    }
    return "INVALID";
}

bool parse_observation(std::string_view line, Observation& output) {
    std::istringstream stream{std::string(line)};
    stream.imbue(std::locale::classic());
    std::array<double, 13> parsed{};
    std::string token;
    for (double& value : parsed) {
        if (!(stream >> token)) return false;
        char* end = nullptr;
        errno = 0;
        value = std::strtod(token.c_str(), &end);
        if (end != token.c_str() + token.size() || end == token.c_str() ||
            !std::isfinite(value) || (errno == ERANGE && value == 0.0)) {
            return false;
        }
    }
    if (stream >> token) return false;
    output = {parsed[0], parsed[1], parsed[2], parsed[3], parsed[4], parsed[5],
              parsed[6], parsed[7], parsed[8], parsed[9], parsed[10], parsed[11],
              parsed[12]};
    return true;
}

}  // namespace guardianlab
