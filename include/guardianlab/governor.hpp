#ifndef GUARDIANLAB_GOVERNOR_HPP
#define GUARDIANLAB_GOVERNOR_HPP

#include <string_view>

namespace guardianlab {

enum class Mode { Adaptive, Conservative };
enum class Reason { Clear, Limit, Brake, StaleSensor, StalePlanner, Invalid };

// SI units throughout. Both ages must come from a single, appropriate clock
// domain; this portable module does not synchronize host and target clocks.
struct Observation {
    double velocity_mps = 0.0;
    double clearance_m = 0.0;
    double nominal_speed_mps = 0.0;
    double base_mass_kg = 0.0;
    double payload_mass_kg = 0.0;
    double brake_force_n = 0.0;
    double traction_mu = 0.0;
    double reaction_budget_s = 0.0;
    double margin_m = 0.0;
    double sensor_age_s = 0.0;
    double planner_age_s = 0.0;
    double stale_after_s = 0.0;
    double max_payload_kg = 0.0;
};

struct Decision {
    double target_speed_mps;
    double required_clearance_m;
    double allowed_speed_mps;
    double decel_mps2;
    Reason reason;
};

// A stop request, not an instantaneous or certified physical stop.
// Invalid/unrepresentable observations yield finite conservative outputs:
// target=allowed=decel=0 and required_clearance=largest finite double.
Decision invalid_decision() noexcept;
Decision evaluate(const Observation& observation, Mode mode = Mode::Adaptive) noexcept;
const char* reason_name(Reason reason) noexcept;

// Exactly thirteen whitespace-separated representable finite doubles.
// Domain validity is checked by evaluate(). On parse failure, output is not
// modified. The process starts in the standard C locale and does not change it.
bool parse_observation(std::string_view line, Observation& output);

}  // namespace guardianlab

#endif
