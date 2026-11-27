// Independent drive and mast decisions for two floor pallets on one physics clock.
#include "twin_mobile_registration.inc"
#include <algorithm>
#include <array>
#include <cmath>
#include <cstring>
#include <iomanip>
#include <iostream>
#include <sstream>
#include <string>
#ifdef __QNXNTO__
#include <unistd.h>
#endif

namespace {
struct Observation {
    double x, y, speed, yaw, q, dq, pallet_x, pallet_y, bottom;
    int left, right, floor;
    bool read(std::istream& in) {
        if (!(in >> x >> y >> speed >> yaw >> q >> dq >> pallet_x >> pallet_y >> bottom
                 >> left >> right >> floor)) return false;
        for (double value : {x, y, speed, yaw, q, dq, pallet_x, pallet_y, bottom})
            if (!std::isfinite(value) || std::abs(value) > 10.) return false;
        return std::abs(speed) < 2. && q >= -.015 && q <= mast_travel + .015
            && std::abs(dq) < 1.2 && (left == 0 || left == 1) && (right == 0 || right == 1)
            && (floor == 0 || floor == 1);
    }
};

enum class Phase { Check, Approach, Lift, Carry, Lower, Withdraw, Parked, Hold };
const char* names[] = {"CHECK", "APPROACH", "LIFT", "CARRY", "LOWER", "WITHDRAW", "PARKED"};

struct Governor {
    const int lane;
    Phase phase = Phase::Check;
    const char* reason = nullptr;
    double entered = 0., reference = 0., goal_x = start_x, stop_q = 0.;
    bool loaded_at_hold = false;
    explicit Governor(int index) : lane(index) {}

    void enter(Phase next, double t) { phase = next; entered = t; }
    void hold(const char* fault, const Observation& s, double t) {
        reason = fault;
        goal_x = s.x;
        stop_q = std::clamp(s.q, 0., mast_travel);
        loaded_at_hold = s.left && s.right && !s.floor;
        enter(Phase::Hold, t);
    }
    void update(const Observation& s, double t) {
        if (phase == Phase::Hold) return;
        const double age = t - entered;
        const double fork_offset = pallet_x0 - pick_x;
        const bool centred = std::abs(s.pallet_y - lane_y[lane]) <= .045;
        const bool stopped = std::abs(s.speed) < .020;
        const bool steady = std::abs(s.dq) < .033;
        const bool seated = s.left && s.right;
        const bool carried = std::abs(s.pallet_x - s.x - fork_offset) <= .065;
        const bool over_receiver = std::abs(s.pallet_x - setdown_x - fork_offset) <= .065;
        if (!centred) return hold("OFFSET_HOLD", s, t);
        if (std::abs(s.y-lane_y[lane]) > .05 || std::abs(s.yaw) > .08)
            return hold("LANE_HOLD", s, t);
        switch (phase) {
        case Phase::Check:
        case Phase::Approach:
            if (std::abs(s.pallet_x-pallet_x0) > .045 || s.bottom > .012)
                return hold("STOCK_HOLD", s, t);
            if (phase == Phase::Check) {
                if (t >= .30 && s.floor && stopped) enter(Phase::Approach, t);
                else if (t > 1.) hold("FLOOR_HOLD", s, t);
            } else if (std::abs(s.x - pick_x) < .010 && stopped && s.floor)
                enter(Phase::Lift, t);
            else if (age > 8.) hold("APPROACH_TIMEOUT", s, t);
            break;
        case Phase::Lift:
            if (std::abs(s.x-pick_x) > .035 || !carried) return hold("PICK_POSITION_HOLD", s, t);
            if (seated && !s.floor && s.bottom >= lift_height[lane]-.050
                && std::abs(s.q-lift_height[lane]) < .008 && steady) enter(Phase::Carry, t);
            else if (age > 4.8) hold("FORK_SUPPORT_HOLD", s, t);
            break;
        case Phase::Carry:
            if (!seated || !carried || s.floor || s.bottom < lift_height[lane]-.080)
                return hold("CARRY_SUPPORT_HOLD", s, t);
            if (std::abs(s.x-setdown_x) < .010 && stopped && over_receiver) enter(Phase::Lower, t);
            else if (age > 9.) hold("CARRY_TIMEOUT", s, t);
            break;
        case Phase::Lower:
            if (!over_receiver || (!seated && !s.floor)) return hold("RECEIVER_HOLD", s, t);
            if (s.floor && !s.left && !s.right && std::abs(s.bottom) < .008 && s.q < .008 && steady)
                enter(Phase::Withdraw, t);
            else if (age > 4.8) hold("SETDOWN_TIMEOUT", s, t);
            break;
        case Phase::Withdraw:
        case Phase::Parked:
            if (!over_receiver || !s.floor || std::abs(s.bottom) > .008 || s.left || s.right)
                return hold("RECEIVER_HOLD", s, t);
            if (phase == Phase::Withdraw) {
                if (std::abs(s.x-park_x) < .010 && stopped) enter(Phase::Parked, t);
                else if (age > 8.) hold("WITHDRAW_TIMEOUT", s, t);
            }
            break;
        default: break;
        }
    }
    void reply(const Observation& s) {
        double goal_q = 0.;
        switch (phase) {
        case Phase::Check: goal_x = start_x; break;
        case Phase::Approach: goal_x = pick_x; break;
        case Phase::Lift: goal_x = pick_x; goal_q = lift_height[lane]; break;
        case Phase::Carry: goal_x = setdown_x; goal_q = lift_height[lane]; break;
        case Phase::Lower: goal_x = setdown_x; break;
        case Phase::Withdraw: case Phase::Parked: goal_x = park_x; break;
        case Phase::Hold: goal_q = stop_q; break;
        }
        const double velocity = std::clamp(1.8*(goal_x-s.x), -.22, .22);
        const bool on_forks = phase == Phase::Carry || (phase == Phase::Lower && !s.floor) || loaded_at_hold;
        const double tractive = (velocity-s.speed)*(truck_mass+(on_forks?payload_mass:0.))/.15;
        const double cap = tractive*s.speed < 0. ? brake_limit : drive_limit;
        const double drive = std::clamp(tractive, -cap, cap);

        reference += std::clamp(goal_q-reference, -.15*period, .15*period);
        const double load_fraction = (phase == Phase::Lift || phase == Phase::Carry || phase == Phase::Lower)
            ? std::clamp((reference-.019)/.026, 0., 1.) : (loaded_at_hold?1.:0.);
        const double mast = std::clamp((fork_mass+payload_mass*load_fraction)*gravity
            + 8500.*(reference-s.q) - 550.*s.dq, -mast_limit, mast_limit);
        std::cout << ' ' << (reason ? reason : names[static_cast<unsigned>(phase)]) << ' ' << goal_x
                  << ' ' << reference << ' ' << drive << ' ' << mast;
    }
};
}

int main(int argc, char** argv) {
    if (argc != 3) return 6;
    const std::string run = argv[1], world = argv[2];
    if (run.empty() || run.size() > 80 || run.find_first_not_of("abcdefghijklmnopqrstuvwxyz0123456789-") != std::string::npos
        || std::find(worlds.begin(), worlds.end(), world) == worlds.end()) return 6;
#ifdef __QNXNTO__
    const int pid = getpid();
#else
    const int pid = 0;
#endif
    std::cout << std::setprecision(17) << "LWTM1 READY " << run << ' ' << world << ' ' << pid << std::endl;
    Governor bays[] = {Governor(0), Governor(1)};
    int previous = 0;
    char line[1536];
    while (std::cin.getline(line, sizeof line)) {
        if (std::cin.eof() || std::cin.gcount() != static_cast<std::streamsize>(std::strlen(line)+1)) return 3;
        std::istringstream input(line);
        std::string prefix, id, digest, trailing;
        int seq;
        double time;
        Observation sample[2]{};
        if (!(input >> prefix >> id >> digest >> seq >> time) || prefix!="LWTM1" || id!=run || digest!=world
            || seq!=previous+1 || seq>samples || !std::isfinite(time) || std::abs(time-seq*period)>1e-8
            || !sample[0].read(input) || !sample[1].read(input) || input>>trailing) return 3;
        std::cout << "LWTM1 C " << run << ' ' << seq;
        for (int i=0; i<2; ++i) { bays[i].update(sample[i], time); bays[i].reply(sample[i]); }
        std::cout << std::endl;
        previous = seq;
    }
    if (!std::cin.eof() || previous != samples) return 3;
    std::cout << "LWTM1 END " << run << ' ' << previous << std::endl;
}
