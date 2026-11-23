// Two-wheel scout balance and fall-recovery law. Portable C++17 with no platform calls.
//
// It repeats, operation for operation, the registered host law:
//   gazebo_bridge/scout_live.py              Physics.control          (travel and handling torque)
//   gazebo_bridge/combined_recovery_trial.py CombinedPhysics.control  (fall, lever and wheel recovery)
// Units: seconds, metres, radians, newton metres. Gate angles stay in degrees as registered.
// Every double crosses the wire as its IEEE-754 bit pattern, so neither side converts decimals.
#pragma once

#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>

namespace loadwise::scout {

enum class Phase : int { handling = 0, fall, deploy, wheel_only, wheel_catch, recovered };

inline const char* phase_name(Phase phase) {
    switch (phase) {
        case Phase::handling: return "handling";
        case Phase::fall: return "fall";
        case Phase::deploy: return "deploy";
        case Phase::wheel_only: return "wheel_only";
        case Phase::wheel_catch: return "wheel_catch";
        case Phase::recovered: return "recovered";
    }
    return "invalid";
}

// CPython 3.12 and later add floats with Neumaier compensation. The host law uses sum(),
// so the same four products are added the same way here.
inline double python_sum4(const double terms[4]) {
    double total = 0.0 + terms[0];
    double carry = 0.0;
    for (int i = 1; i < 4; ++i) {
        const double x = terms[i];
        const double t = total + x;
        if (std::fabs(total) >= std::fabs(x)) carry += (total - t) + x;
        else carry += (x - t) + total;
        total = t;
    }
    if (carry != 0.0 && std::isfinite(carry)) total += carry;
    return total;
}

// min(hi, max(lo, x)) with Python's tie rules: each call keeps its first argument unless the second is strictly better.
inline double clamp_like_python(double x, double lo, double hi) {
    const double lower = (x > lo) ? x : lo;
    return (lower < hi) ? lower : hi;
}

constexpr int config_values = 22;
constexpr int input_values = 13;

struct Config {
    bool lever = true;
    double gain[4]{};
    double torque_limit_nm = 0.0, control_s = 0.0, disturbance_start_s = 0.0;
    double fallen_deg = 0.0, rest_rate_radps = 0.0, rest_gap_m = 0.0, rest_dwell_s = 0.0;
    double upright_deg = 0.0, stop_mps = 0.0, folded_rad = 0.0, body_clearance_m = 0.0;
    double pad_clearance_m = 0.0, tire_gap_abs_m = 0.0, hold_s = 0.0;
    double angle_limit_rad = 0.0, swing_rate_radps = 0.0, catch_deg = 0.0, retract_rate_radps = 0.0;

    // Wire order of the 22 numbers after the policy word.
    bool load(const double v[config_values]) {
        for (int i = 0; i < config_values; ++i) if (!std::isfinite(v[i])) return false;
        for (int i = 0; i < 4; ++i) gain[i] = v[i];
        torque_limit_nm = v[4]; control_s = v[5]; disturbance_start_s = v[6];
        fallen_deg = v[7]; rest_rate_radps = v[8]; rest_gap_m = v[9]; rest_dwell_s = v[10];
        upright_deg = v[11]; stop_mps = v[12]; folded_rad = v[13]; body_clearance_m = v[14];
        pad_clearance_m = v[15]; tire_gap_abs_m = v[16]; hold_s = v[17];
        angle_limit_rad = v[18]; swing_rate_radps = v[19]; catch_deg = v[20]; retract_rate_radps = v[21];
        // Physically meaningful ranges. A stop request needs a positive, bounded torque authority.
        return torque_limit_nm > 0.0 && torque_limit_nm <= 1.0 && control_s >= 0.001 && control_s <= 0.1 &&
               disturbance_start_s >= 0.0 && fallen_deg > 0.0 && fallen_deg <= 180.0 && rest_rate_radps > 0.0 &&
               rest_gap_m > 0.0 && rest_dwell_s > 0.0 && rest_dwell_s <= 10.0 && upright_deg > 0.0 && stop_mps > 0.0 &&
               folded_rad > 0.0 && body_clearance_m > 0.0 && pad_clearance_m > 0.0 && tire_gap_abs_m > 0.0 &&
               hold_s > 0.0 && hold_s <= 10.0 && angle_limit_rad > 0.0 && angle_limit_rad <= 3.2 &&
               swing_rate_radps > 0.0 && retract_rate_radps > 0.0 && catch_deg >= 0.0 && catch_deg <= 90.0;
    }
    long rest_ticks_needed() const { return static_cast<long>(std::ceil(rest_dwell_s / control_s)) + 1; }
    long hold_ticks_needed() const { return static_cast<long>(std::ceil(hold_s / control_s)) + 1; }
};

struct Input {
    std::uint64_t tick = 0;
    // Wire order after the tick: time, axle position and speed, Euler pitch, pitch rate, travel reference,
    // full-range pitch, shell and lever-pad floor gaps, largest tire gap, both hinge angles.
    double t = 0, x = 0, vx = 0, pitch_euler = 0, omega = 0, xref = 0, vref = 0;
    double pitch = 0, shell = 0, pad = 0, wheel_gap = 0, q_left = 0, q_right = 0;

    bool load(std::uint64_t number, const double v[input_values]) {
        for (int i = 0; i < input_values; ++i) if (!std::isfinite(v[i])) return false;
        tick = number;
        t = v[0]; x = v[1]; vx = v[2]; pitch_euler = v[3]; omega = v[4]; xref = v[5]; vref = v[6];
        pitch = v[7]; shell = v[8]; pad = v[9]; wheel_gap = v[10]; q_left = v[11]; q_right = v[12];
        // Reject values no floor-bound scout can report. The host then receives an error, not a torque.
        return t >= 0.0 && t <= 86400.0 && std::fabs(x) <= 100.0 && std::fabs(xref) <= 100.0 && std::fabs(vx) <= 50.0 &&
               std::fabs(vref) <= 50.0 && std::fabs(pitch_euler) <= 1.6 && std::fabs(pitch) <= 3.2 &&
               std::fabs(omega) <= 500.0 && std::fabs(shell) <= 10.0 && std::fabs(pad) <= 10.0 &&
               wheel_gap >= 0.0 && wheel_gap <= 10.0 && std::fabs(q_left) <= 7.0 && std::fabs(q_right) <= 7.0;
    }
};

struct Output {
    std::uint64_t tick = 0;
    double wheel_torque_nm = 0.0, hinge_target_rad = 0.0, anchor_m = 0.0;
    Phase phase = Phase::handling;
    bool has_settled = false, has_catch = false, has_recovered = false;
    double settled_s = 0.0, wheel_catch_s = 0.0, recovered_s = 0.0;
};

class Controller {
public:
    explicit Controller(const Config& config) : c_(config) {}

    Output step(const Input& in) {
        // Travel and handling: Physics.control.
        const double handling[4] = {c_.gain[0] * (in.x - in.xref), c_.gain[1] * (in.vx - in.vref),
                                    c_.gain[2] * in.pitch_euler, c_.gain[3] * in.omega};
        double torque = clamp_like_python(-python_sum4(handling) / 2, -c_.torque_limit_nm, c_.torque_limit_nm);

        // Fall and recovery: CombinedPhysics.control.
        const double angle = in.pitch * (180.0 / 3.141592653589793);
        if (in.t >= c_.disturbance_start_s && phase_ == Phase::handling) phase_ = Phase::fall;
        if (phase_ == Phase::fall) {
            const bool resting = std::fabs(angle) >= c_.fallen_deg && std::fabs(in.omega) <= c_.rest_rate_radps &&
                                 in.shell <= c_.rest_gap_m;
            rest_ticks_ = resting ? rest_ticks_ + 1 : 0;
            if (rest_ticks_ >= c_.rest_ticks_needed()) {
                out_.has_settled = true; out_.settled_s = in.t;
                anchor_ = in.x;
                sign_ = angle >= 0 ? 1.0 : -1.0;
                phase_ = c_.lever ? Phase::deploy : Phase::wheel_only;
            }
        }
        if (phase_ == Phase::deploy) {
            const double swung = std::fabs(hinge_) + c_.control_s * c_.swing_rate_radps;
            hinge_ = sign_ * ((swung < c_.angle_limit_rad) ? swung : c_.angle_limit_rad);
            if (sign_ * angle <= c_.catch_deg) {
                out_.has_catch = true; out_.wheel_catch_s = in.t;
                phase_ = Phase::wheel_catch;
                anchor_ = in.x;
            }
        }
        if (phase_ == Phase::wheel_catch || phase_ == Phase::recovered) {
            const double folded = std::fabs(hinge_) - c_.control_s * c_.retract_rate_radps;
            hinge_ = sign_ * ((folded > 0.0) ? folded : 0.0);
        }
        if (phase_ != Phase::handling) {
            double wheel = 0.0;
            if (phase_ == Phase::wheel_catch || phase_ == Phase::wheel_only || phase_ == Phase::recovered) {
                const double recovery[4] = {c_.gain[0] * (in.x - anchor_), c_.gain[1] * in.vx,
                                            c_.gain[2] * in.pitch, c_.gain[3] * in.omega};
                wheel = clamp_like_python(-python_sum4(recovery) / 2, -c_.torque_limit_nm, c_.torque_limit_nm);
            }
            torque = wheel;
            const double left = std::fabs(in.q_left), right = std::fabs(in.q_right);
            const bool upright = std::fabs(angle) <= c_.upright_deg && std::fabs(in.vx) <= c_.stop_mps &&
                                 ((left > right) ? left : right) <= c_.folded_rad && in.shell >= c_.body_clearance_m &&
                                 in.pad >= c_.pad_clearance_m && in.wheel_gap <= c_.tire_gap_abs_m;
            hold_ticks_ = (upright && out_.has_settled) ? hold_ticks_ + 1 : 0;
            if (hold_ticks_ >= c_.hold_ticks_needed() && !out_.has_recovered) {
                out_.has_recovered = true; out_.recovered_s = in.t;
                phase_ = Phase::recovered;
            }
        }
        out_.tick = in.tick;
        out_.wheel_torque_nm = torque;
        out_.hinge_target_rad = hinge_;
        out_.anchor_m = anchor_;
        out_.phase = phase_;
        return out_;
    }

private:
    Config c_;
    Phase phase_ = Phase::handling;
    double hinge_ = 0.0, anchor_ = 0.0, sign_ = -1.0;
    long rest_ticks_ = 0, hold_ticks_ = 0;
    Output out_{};
};

// ---- Wire helpers -------------------------------------------------------------------------------

inline bool parse_bits(const char* token, double& value) {
    if (std::strlen(token) != 16) return false;
    std::uint64_t bits = 0;
    for (int i = 0; i < 16; ++i) {
        const char ch = token[i];
        const int digit = (ch >= '0' && ch <= '9') ? ch - '0' : (ch >= 'a' && ch <= 'f') ? ch - 'a' + 10 : -1;
        if (digit < 0) return false;
        bits = (bits << 4) | static_cast<std::uint64_t>(digit);
    }
    std::memcpy(&value, &bits, sizeof(value));
    return true;
}

inline void print_bits(char out[17], double value) {
    std::uint64_t bits = 0;
    std::memcpy(&bits, &value, sizeof(bits));
    std::snprintf(out, 17, "%016llx", static_cast<unsigned long long>(bits));
}

inline bool parse_tick(const char* token, std::uint64_t& tick) {
    const std::size_t length = std::strlen(token);
    if (length == 0 || length > 9 || token[0] == '0') return false;
    tick = 0;
    for (std::size_t i = 0; i < length; ++i) {
        if (token[i] < '0' || token[i] > '9') return false;
        tick = tick * 10 + static_cast<std::uint64_t>(token[i] - '0');
    }
    return true;
}

// "LWSCMD1 <tick> <torque> <hinge> <anchor> <phase> <settled|-> <catch|-> <recovered|->"
inline int format_command(char* line, std::size_t size, const Output& out) {
    char torque[17], hinge[17], anchor[17], settled[17] = "-", caught[17] = "-", recovered[17] = "-";
    print_bits(torque, out.wheel_torque_nm);
    print_bits(hinge, out.hinge_target_rad);
    print_bits(anchor, out.anchor_m);
    if (out.has_settled) print_bits(settled, out.settled_s);
    if (out.has_catch) print_bits(caught, out.wheel_catch_s);
    if (out.has_recovered) print_bits(recovered, out.recovered_s);
    return std::snprintf(line, size, "LWSCMD1 %llu %s %s %s %s %s %s %s", static_cast<unsigned long long>(out.tick),
                         torque, hinge, anchor, phase_name(out.phase), settled, caught, recovered);
}

}  // namespace loadwise::scout
