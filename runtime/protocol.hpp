#pragma once
#include "session.hpp"
#include "guardianlab/governor.hpp"

namespace loadwise {
class BrakingLaw {
    guardianlab::Mode mode_;
public:
    using Mode = guardianlab::Mode;
    using Sample = State;
    static constexpr const char* version = "LW1";
    explicit BrakingLaw(Mode mode) : mode_(mode) {}
    std::string hello_suffix() const { return {}; }
    bool read_tail(std::istream&, State&) const { return true; }
    void write(std::ostream& out, const State& s, const std::string&, Millis sensor, const char* stop) const {
        constexpr double drive = 120.0 / 48.0, brake = 200.0 / 48.0, margin = 0.25;
        bool infeasible = s.valid && s.speed*s.speed/(2*brake) + margin > s.clearance;
        if (stop) {
            out << "0 " << stop << ' ' << infeasible;
            return;
        }
        // Evaluate the starter envelope at v + A*tau. An extra A*tau^2/2 of
        // clearance converts this into the accelerating-delay inequality.
        const double tau = (sensor + ttl_ms + period_ms) / 1000.;
        const double dv = drive * tau;
        guardianlab::Observation o{s.speed + dv, s.clearance + 0.5*dv*tau,
            s.nominal + dv, 18, 30, 200, .90, tau, margin, 0, 0, 1, 30};
        const auto d = guardianlab::evaluate(o, mode_);
        out << std::min(s.nominal, std::max(0., d.target_speed_mps - dv)) << ' '
            << guardianlab::reason_name(d.reason) << ' ' << infeasible;
    }
};
using Governor = PeriodicGovernor<BrakingLaw>;
} // namespace loadwise
