// LWROUTE1 / LWSTEER1 stdin replay interface. The network service shares the same decisions.
#include "../include/guardianlab/route_control.hpp"
#include <iomanip>
#include <iostream>
#include <sstream>
#include <string>

template<std::size_t N>
bool read_values(std::istringstream& in, std::array<double, N>& values) {
    for (auto& value : values) if (!(in >> value)) return false;
    std::string extra;
    return !(in >> extra);
}

int main() {
    std::cout << std::setprecision(12);
    for (std::string line; std::getline(std::cin, line); ) {
        if (line.empty()) continue;
        std::istringstream in(line);
        std::string version, mode;
        in >> version >> mode;
        if (version == "LWSTEER1") {
            std::array<double, 12> values{};
            const auto result = read_values(in, values) ? guardianlab::route::steer(mode, values) :
                guardianlab::route::Steering{0, "INVALID"};
            std::cout << result.curvature << ' ' << result.reason << '\n';
        } else {
            std::array<double, 16> values{};
            const auto result = version == "LWROUTE1" && read_values(in, values) ?
                guardianlab::route::speed(mode, values) : guardianlab::route::Speed{0, 0, 2, "INVALID", true};
            std::cout << result.target << ' ' << result.drive << ' ' << result.brake << ' '
                      << result.reason << ' ' << result.infeasible << '\n';
        }
        std::cout << std::flush;
    }
}
