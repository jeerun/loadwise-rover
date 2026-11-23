#include <algorithm>
#include <cmath>
#include <cstdint>
#include <iomanip>
#include <iostream>
#include <locale>
#include <sstream>
#include <string>

int main() {
    std::cin.imbue(std::locale::classic());
    std::cout << std::setprecision(17);
    constexpr double stroke_limit_m = 0.035;
    constexpr double increment_m = 0.030 * 0.020;
    double reference_m = 0.0;
    std::uint64_t expected_tick = 1;
    char line[192];
    while (std::cin.getline(line, sizeof(line))) {
        if (std::cin.eof()) {
            std::cout << "LWERR1" << std::endl;
            return 2;
        }
        std::istringstream in(std::string(line, static_cast<std::size_t>(std::cin.gcount()-1)));
        std::string type, extra;
        std::uint64_t tick = 0;
        double front_z = 0.0, rear_z = 0.0;
        if (!(in >> type >> tick >> front_z >> rear_z) || type != "LWAXLE1" ||
            tick != expected_tick || (in >> extra) || !std::isfinite(front_z) ||
            !std::isfinite(rear_z) || std::abs(front_z) > 2.0 || std::abs(rear_z) > 2.0) {
            std::cout << "LWERR1" << std::endl;
            return 2;
        }
        const double target = std::clamp((rear_z-front_z)/2.0, -stroke_limit_m, stroke_limit_m);
        reference_m += std::clamp(target-reference_m, -increment_m, increment_m);
        std::cout << "LWEXT1 " << tick << ' ' << reference_m << ' ' << -reference_m << std::endl;
        if (!std::cout) return 1;
        ++expected_tick;
    }
    if (!std::cin.eof()) {
        std::cout << "LWERR1" << std::endl;
        return 2;
    }
    return 0;
}
