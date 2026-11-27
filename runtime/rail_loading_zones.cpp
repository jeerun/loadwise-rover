// Commissioning controller for the three end-fed roller zones on a parked RT1.
#include "rail_loading_model.inc"
#include <algorithm>
#include <cmath>
#include <iomanip>
#include <iostream>
#include <sstream>
#include <string>
#include <unistd.h>

struct Observation {
    int seq, bay, occupied, locked, supported, clear, latched;
    double kg, x, speed, age;
};

struct Controller {
    int secured = 0, active = 0;
    double active_mass = 0;
    bool awaiting_latch = false;

    std::string command(const Observation& o, double& request) {
        if (o.age > max_age_ms) return "STALE";
        if (!o.locked) return "BERTH_UNLOCKED";
        if (!o.supported) return "NO_SUPPORT";
        if (!o.clear) return "PUSHER_EXTENDED";
        if (o.kg <= 0 || o.kg > capacities[o.bay - 1]) return "UNIT_MASS";
        if (o.occupied != secured) return "OCCUPANCY_MISMATCH";
        if ((secured & ((1 << o.bay) - 1)) != 0) return "PATH_OCCUPIED";
        if (active && (o.bay != active || std::abs(o.kg - active_mass) > 1e-6))
            return "ACTIVE_UNIT_CHANGED";
        if (!active && (std::abs(o.x) > tolerance || std::abs(o.speed) > stopped))
            return "ENTRY_POSITION";
        const double distance = targets[o.bay - 1] - o.x;
        if (o.x < -tolerance || distance < -tolerance || o.speed < -stopped ||
            o.speed > vmax + 1e-6) return "POSITION_OR_SPEED";
        if (o.latched && !awaiting_latch) return "UNEXPECTED_LATCH";
        active = o.bay;
        active_mass = o.kg;
        if (std::abs(distance) <= tolerance && std::abs(o.speed) <= stopped) {
            if (awaiting_latch && o.latched) {
                secured |= 1 << (o.bay - 1);
                active = 0;
                awaiting_latch = false;
                return "SECURED";
            }
            awaiting_latch = true;
            return "CAPTURE";
        }
        if (awaiting_latch) return "CAPTURE_DRIFT";
        const double margin = accel * interval;
        request = std::min(vmax, std::max(0., std::sqrt(margin*margin + 2*accel*std::max(0.,distance)) - margin));
        return "INDEX";
    }
};

int main(int argc, char** argv) {
    if (argc != 2 || std::string(argv[1]) != model_id) return 6;
    std::cout << "LWZONE1 READY " << model_id << ' ' << getpid() << std::endl;
    Controller state;
    int last = 0;
    for (std::string line; std::getline(std::cin,line);) {
        std::istringstream in(line);
        std::string magic, tail;
        Observation o{};
        const bool parsed = line.size() < 255 &&
            (in >> magic >> o.seq >> o.bay >> o.kg >> o.x >> o.speed >> o.occupied >>
             o.locked >> o.supported >> o.clear >> o.latched >> o.age) && !(in >> tail);
        if (!parsed || magic != "LWZONE1" || o.seq != last + 1 || o.bay < 1 || o.bay > 3 ||
            o.occupied < 0 || o.occupied > 7 || o.locked < 0 || o.locked > 1 ||
            o.supported < 0 || o.supported > 1 || o.clear < 0 || o.clear > 1 ||
            o.latched < 0 || o.latched > 1 || !std::isfinite(o.kg) || !std::isfinite(o.x) ||
            !std::isfinite(o.speed) || !std::isfinite(o.age) || o.age < 0) {
            std::cout << "LWZONE1 STOP INVALID" << std::endl;
            continue;
        }
        last = o.seq;
        double request = 0;
        const auto reason = state.command(o,request);
        std::cout << "LWZONE1 " << last << ' ' << reason << ' ' << std::setprecision(12)
                  << request << ' ' << state.secured << std::endl;
    }
}
