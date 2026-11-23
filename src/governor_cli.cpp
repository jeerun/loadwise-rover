#include "guardianlab/governor.hpp"

#include <iomanip>
#include <iostream>
#include <limits>
#include <locale>
#include <string>

namespace {
void help(std::ostream& out) {
    out << "Usage: governor_cli [adaptive|conservative]\n"
        << "Portable research governor; host validation is not QNX validation.\n"
        << "One observation per line: 13 finite doubles, whitespace separated.\n"
        << "velocity_mps clearance_m nominal_speed_mps base_mass_kg payload_mass_kg "
        << "brake_force_n traction_mu reaction_budget_s margin_m sensor_age_s "
        << "planner_age_s stale_after_s max_payload_kg\n"
        << "Output: target_speed_mps required_clearance_m allowed_speed_mps "
        << "decel_mps2 REASON\n"
        << "Modes: adaptive uses actual payload; conservative uses maximum payload.\n"
        << "Ages at or above stale_after_s request a stop. Empty lines are ignored.\n"
        << "Malformed/invalid input returns finite INVALID output; processing continues.\n";
}
}  // namespace

int main(int argc, char** argv) {
    guardianlab::Mode mode = guardianlab::Mode::Adaptive;
    if (argc == 2 && std::string(argv[1]) == "--help") {
        help(std::cout);
        return 0;
    }
    if (argc > 2) {
        help(std::cerr);
        return 2;
    }
    if (argc == 2) {
        const std::string arg = argv[1];
        if (arg == "conservative") mode = guardianlab::Mode::Conservative;
        else if (arg != "adaptive") {
            help(std::cerr);
            return 2;
        }
    }

    std::cout.imbue(std::locale::classic());
    std::cout << std::setprecision(std::numeric_limits<double>::max_digits10);
    std::string line;
    while (std::getline(std::cin, line)) {
        if (line.find_first_not_of(" \t\r\n\f\v") == std::string::npos) continue;
        guardianlab::Observation observation;
        const auto result = guardianlab::parse_observation(line, observation)
            ? guardianlab::evaluate(observation, mode)
            : guardianlab::invalid_decision();
        std::cout << result.target_speed_mps << ' '
                  << result.required_clearance_m << ' '
                  << result.allowed_speed_mps << ' '
                  << result.decel_mps2 << ' '
                  << guardianlab::reason_name(result.reason) << '\n' << std::flush;
        if (!std::cout) return 1;
    }
    return std::cin.bad() ? 1 : 0;
}
