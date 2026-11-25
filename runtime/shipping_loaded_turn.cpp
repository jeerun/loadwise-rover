// Govern a curve request using observed reach-truck speed and mast position.
// The host applies finite drive, steering and lift efforts between decisions.
#include "loaded_turn_models.inc"
#include <algorithm>
#include <array>
#include <cmath>
#include <iomanip>
#include <iostream>
#include <limits>
#include <sstream>
#include <string>
#ifdef __QNXNTO__
#include <unistd.h>
#endif

namespace {
constexpr double stopped_speed = 0.022;
constexpr double steady_mast_rate = 0.035;
constexpr double travel_tolerance = 0.020;
constexpr unsigned settle_readings = 10;

double transport_tolerance(double limit) {
    // The host's 17-digit spelling of 2/3 rounds above the compiled constant
    // on the guest. Normalize only four representable double steps at the bound.
    return 4. * (std::nextafter(limit, std::numeric_limits<double>::infinity()) - limit);
}
double canonical_request(double value, double limit) {
    return std::abs(std::abs(value) - limit) <= transport_tolerance(limit)
        ? std::copysign(limit, value) : value;
}
struct Observation {
    double time, request_speed, request_curve, speed, mast, mast_rate;
    bool valid() const {
        const std::array<double,6> fields{time, request_speed, request_curve, speed, mast, mast_rate};
        return std::all_of(fields.begin(), fields.end(), [](double x){ return std::isfinite(x); })
            && request_speed >= 0. && request_speed <= max_speed + transport_tolerance(max_speed)
            && std::abs(request_curve) <= max_curve + transport_tolerance(max_curve)
            && std::abs(speed) <= 2. && mast >= -0.015 && mast <= mast_limit + 0.015
            && std::abs(mast_rate) <= 1.;
    }
};
struct Decision {
    const char *reason;
    double speed, curve, mast;
};
struct Governor {
    double frozen_height;
    bool started = false;
    bool braking = false;
    unsigned settled_readings = 0;
    explicit Governor(double start_height): frozen_height(start_height) {}
    Decision evaluate(const Observation& s) {
        const bool request = s.request_speed > 0. || s.request_curve != 0.;
        const bool at_travel = std::abs(s.mast - travel_height) <= travel_tolerance;
        if (at_travel && std::abs(s.mast_rate) <= steady_mast_rate)
            settled_readings = std::min(settle_readings, settled_readings + 1);
        else
            settled_readings = 0;
        if (!started && !request) return {"STAND_BY", 0., 0., frozen_height};
        started = true;
        if (settled_readings < settle_readings) {
            if (std::abs(s.speed) > stopped_speed) {
                if (!braking) frozen_height = std::clamp(s.mast, 0., mast_limit);
                braking = true;
                return {"BRAKE_FOR_LOWER", 0., 0., frozen_height};
            }
            braking = false;
            return {"SET_TRAVEL_HEIGHT", 0., 0., travel_height};
        }
        braking = false;
        return {request ? "ADMIT" : "STOP", canonical_request(s.request_speed, max_speed),
                canonical_request(s.request_curve, max_curve), travel_height};
    }
};
}

int main(int argc, char **argv) {
    if (argc != 3) return 6;
    const std::string run = argv[1], signature = argv[2];
    if (run.empty() || run.size() > 80 || run.find_first_not_of("abcdefghijklmnopqrstuvwxyz0123456789-") != std::string::npos) return 6;
    auto model = std::find_if(models.begin(), models.end(), [&](const auto& m){ return signature == m.digest; });
    if (model == models.end()) return 6;
#ifdef __QNXNTO__
    const int pid = getpid();
#else
    const int pid = 0;
#endif
    std::cout << std::setprecision(17) << "LWLT1 READY " << run << ' ' << signature << ' ' << pid << std::endl;
    Governor governor(model->height);
    unsigned previous = 0;
    double last_height = model->height;
    auto reply = [&](unsigned seq, const Decision& d) {
        std::cout << "LWLT1 C " << run << ' ' << seq << ' ' << d.reason << ' ' << d.speed << ' ' << d.curve << ' ' << d.mast << std::endl;
    };
    auto invalid = [&](const char* reason) {
        reply(previous + 1, {reason, 0., 0., last_height});
        return 3;
    };
    std::array<char,512> line{};
    while (std::cin.getline(line.data(), line.size())) {
        Observation s{};
        std::string prefix, id, digest, extra;
        unsigned seq;
        std::istringstream input(line.data());
        if (!(input >> prefix >> id >> digest >> seq >> s.time >> s.request_speed >> s.request_curve >> s.speed >> s.mast >> s.mast_rate)
                || input >> extra || !s.valid()) return invalid("INVALID_OBSERVATION");
        if (prefix != "LWLT1" || id != run || digest != signature) return invalid("IDENTITY_MISMATCH");
        if (seq != previous+1 || seq > total_samples || std::abs(s.time - seq*period) > 1e-8) return invalid("STALE_OBSERVATION");
        last_height = std::clamp(s.mast, 0., mast_limit);
        reply(seq, governor.evaluate(s));
        previous = seq;
    }
    if (!std::cin.eof()) return invalid("INVALID_OBSERVATION");
    std::cout << "LWLT1 END " << run << ' ' << previous << std::endl;
    return 0;
}
