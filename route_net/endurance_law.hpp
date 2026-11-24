#pragma once
// Selected by law.hpp after the common route law has been defined.

namespace loadwise {
#include "endurance_config.inc"
class EnduranceLaw : public RouteLaw {
public:
    using RouteLaw::RouteLaw;
    static constexpr const char* version = "LW3";
    static std::string identity() { return std::string(" ") + model_id + " " + model_digest; }
    std::string hello_suffix() const { return RouteLaw::hello_suffix() + identity(); }
    bool read_tail(std::istream& in, Sample& s) const {
        std::string model, digest;
        return RouteLaw::read_tail(in, s) && (in >> model >> digest) &&
               model == model_id && digest == model_digest;
    }
    void write(std::ostream& out, const Sample& s, std::string_view profile,
               Millis age, const char* stop) const {
        RouteLaw::write(out, s, profile, age, stop);
        out << identity();
    }
};
using EnduranceGovernor = PeriodicGovernor<EnduranceLaw>;
} // namespace loadwise
