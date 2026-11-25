// Shipping F station-guided carton transfer. Each decision uses one measured solver observation.
#include "shipping_pick_registration.inc"
#include <algorithm>
#include <array>
#include <cmath>
#include <iomanip>
#include <iostream>
#include <sstream>
#include <string>
#ifdef __QNXNTO__
#include <unistd.h>
#endif

namespace {
struct Sample {
    double t, clearance, reach, dreach, mast, dmast, box_x, box_y, bottom;
    int left, right, donor, receiver;
    std::string slot;
    bool valid() const {
        const std::array<double, 9> floats{t, clearance, reach, dreach, mast, dmast, box_x, box_y, bottom};
        const std::array<int, 4> contact{left, right, donor, receiver};
        return std::all_of(floats.begin(), floats.end(), [](double x) { return std::isfinite(x); })
            && std::all_of(contact.begin(), contact.end(), [](int x) { return x == 0 || x == 1; })
            && clearance >= 0. && clearance <= .5 && reach >= -.025 && reach <= reach_source + .08
            && std::abs(dreach) <= 1.5 && mast >= -.01 && mast <= mast_lift + .035
            && std::abs(dmast) <= 1. && std::abs(box_x) <= 100 && std::abs(box_y) <= 100
            && bottom >= -.01 && bottom <= 5.;
    }
};

enum class Phase { Check, Insert, Lift, Retract, Lower, Withdraw, Placed, Hold };
constexpr std::array<const char*, 7> phase_names{"CHECK","INSERT","LIFT","RETRACT","LOWER","WITHDRAW","PLACED"};

struct Transfer {
    Phase phase = Phase::Check;
    std::string refusal;
    double entered = 0., reach_ref = 0., mast_ref = 0.;
    double reach_stop = 0., mast_stop = 0.;
    bool loaded = false;

    void transition(Phase next, double t) { phase = next; entered = t; }
    void hold(const char* reason, const Sample& s) {
        refusal = reason;
        reach_stop = s.reach;
        mast_stop = s.mast;
        transition(Phase::Hold, s.t);
    }
    void observe(const Sample& s, bool open_channel) {
        if (phase == Phase::Hold || phase == Phase::Placed) return;
        if (s.slot != selected_slot) return hold("SLOT_HOLD", s);
        if (!open_channel || s.clearance < minimum_channel) return hold("CLEARANCE_HOLD", s);
        if (std::abs(s.box_x - source_x) > .045) return hold("ALIGNMENT_HOLD", s);
        const bool over_donor = std::abs(s.box_y-source_y) < .035;
        const bool over_receiver = std::abs(s.box_y-receiver_y) < .045;
        const bool at_rest = std::abs(s.bottom-support_top) <= .009;
        const bool both = s.left && s.right;
        const double age = s.t - entered;
        switch (phase) {
        case Phase::Check:
            if (!over_donor || !at_rest) return hold("ALIGNMENT_HOLD", s);
            if (s.t >= .25 && s.donor) transition(Phase::Insert, s.t);
            else if (s.t > 1.) hold("DONOR_HOLD", s);
            break;
        case Phase::Insert:
            if (!over_donor || !at_rest || !s.donor) return hold("DONOR_HOLD", s);
            if (std::abs(s.reach-reach_source) < .006 && std::abs(s.dreach) < .025)
                transition(Phase::Lift, s.t);
            else if (age > 8.) hold("INSERT_TIMEOUT_HOLD", s);
            break;
        case Phase::Lift:
            loaded = both;
            if (!over_donor) return hold("ALIGNMENT_HOLD", s);
            if (both && !s.donor && s.bottom > support_top+.045
                && std::abs(s.mast-mast_lift) < .006 && std::abs(s.dmast) < .025)
                transition(Phase::Retract, s.t);
            else if (age > 3.) hold("SUPPORT_HOLD", s);
            break;
        case Phase::Retract: {
            const double expected_y = source_y + s.reach - reach_source;
            if (!both || s.bottom < support_top+.03 || std::abs(s.box_y-expected_y) > .060)
                return hold("SUPPORT_HOLD", s);
            if (over_receiver && std::abs(s.reach-reach_receiver) < .006 && std::abs(s.dreach) < .025)
                transition(Phase::Lower, s.t);
            else if (age > 6.) hold("RETRACT_TIMEOUT_HOLD", s);
            break;
        }
        case Phase::Lower:
            if (!over_receiver || (!both && !s.receiver)) return hold("SUPPORT_HOLD", s);
            if (s.receiver) loaded = false;
            if (s.receiver && !s.left && !s.right && at_rest && std::abs(s.mast) < .004)
                transition(Phase::Withdraw, s.t);
            else if (age > 3.) hold("RECEIVER_HOLD", s);
            break;
        case Phase::Withdraw:
            if (!s.receiver || !over_receiver || !at_rest) return hold("RECEIVER_HOLD", s);
            if (std::abs(s.reach) < .006 && std::abs(s.dreach) < .025)
                transition(Phase::Placed, s.t);
            else if (age > 4.) hold("WITHDRAW_TIMEOUT_HOLD", s);
            break;
        default: break;
        }
    }

    void command(const Sample& s, std::ostream& out) {
        double reach_goal = 0., mast_goal = 0.;
        if (phase == Phase::Hold) {
            reach_goal = reach_stop;
            mast_goal = mast_stop;
        } else {
            if (phase == Phase::Insert || phase == Phase::Lift) reach_goal = reach_source;
            if (phase == Phase::Retract || phase == Phase::Lower) reach_goal = reach_receiver;
            if (phase == Phase::Lift || phase == Phase::Retract) mast_goal = mast_lift;
        }
        const double vy = std::clamp((reach_goal-reach_ref)/period, -reach_slew, reach_slew);
        const double vz = std::clamp((mast_goal-mast_ref)/period, -mast_slew, mast_slew);
        reach_ref += vy*period;
        mast_ref += vz*period;
        const double fy = std::clamp(1400.*(reach_ref-s.reach)+250.*(vy-s.dreach), -reach_cap, reach_cap);
        const double support = (fork_mass+(loaded ? payload_mass : 0.))*gravity;
        const double fz = std::clamp(support+13000.*(mast_ref-s.mast)+820.*(vz-s.dmast), -mast_cap, mast_cap);
        out << (phase == Phase::Hold ? refusal.c_str() : phase_names[static_cast<unsigned>(phase)])
            << ' ' << reach_ref << ' ' << mast_ref << ' ' << fy << ' ' << fz;
    }
};
}

int main(int argc, char** argv) {
    if (argc != 3) return 6;
    const std::string run = argv[1], model = argv[2];
    if (run.empty() || run.size()>80 || run.find_first_not_of("0123456789abcdefghijklmnopqrstuvwxyz-")!=std::string::npos)
        return 6;
    auto registration = std::find_if(models.begin(),models.end(),[&](const Registration& x) { return model == x.digest; });
    if (registration == models.end()) return 6;
#ifdef __QNXNTO__
    const int pid = getpid();
#else
    const int pid = 0;
#endif
    std::cout << std::setprecision(17) << "LWSP1 READY " << run << ' ' << model << ' ' << pid << std::endl;
    Transfer station;
    int previous = 0;
    for (std::string line; std::getline(std::cin,line);) {
        std::istringstream input(line);
        std::string tag, id, digest, trailing;
        int seq;
        Sample s{};
        if (line.size()>600 || !(input>>tag>>id>>digest>>seq>>s.t>>s.slot>>s.clearance
            >>s.reach>>s.dreach>>s.mast>>s.dmast>>s.box_x>>s.box_y>>s.bottom>>s.left>>s.right>>s.donor>>s.receiver)
            || (input>>trailing) || tag!="LWSP1" || id!=run || digest!=model
            || seq!=previous+1 || seq>samples || std::abs(s.t-seq*period)>1e-8 || !s.valid()) return 3;
        station.observe(s, registration->open_channel);
        std::cout << "LWSP1 C " << run << ' ' << seq << ' ';
        station.command(s,std::cout);
        std::cout << std::endl;
        previous = seq;
    }
    std::cout << "LWSP1 END " << run << ' ' << previous << std::endl;
}
