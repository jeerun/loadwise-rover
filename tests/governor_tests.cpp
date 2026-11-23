#include "guardianlab/governor.hpp"

#include <algorithm>
#include <cmath>
#include <cstdlib>
#include <iostream>
#include <limits>
#include <string>

namespace {
int checks = 0;

void expect(bool condition, const std::string& message) {
    ++checks;
    if (!condition) {
        std::cerr << "FAIL: " << message << '\n';
        std::exit(1);
    }
}

void near(double actual, double expected, const std::string& message) {
    expect(std::abs(actual - expected) <= 1e-12 * std::max(1.0, std::abs(expected)), message);
}

guardianlab::Observation normal() {
    return {1.0, 10.0, 2.0, 10.0, 0.0, 20.0, 1.0, 0.2,
            0.1, 0.0, 0.0, 0.5, 10.0};
}

void finite_stop(const guardianlab::Decision& d, const std::string& message) {
    expect(d.target_speed_mps == 0.0, message + ": stop requested");
    expect(std::isfinite(d.target_speed_mps) && std::isfinite(d.required_clearance_m) &&
           std::isfinite(d.allowed_speed_mps) && std::isfinite(d.decel_mps2),
           message + ": finite output");
}

void test_nominal_and_speed_bound() {
    auto o = normal();
    auto d = guardianlab::evaluate(o);
    expect(d.reason == guardianlab::Reason::Clear, "normal mission accepted");
    near(d.target_speed_mps, 2.0, "nominal request retained");
    near(d.decel_mps2, 2.0, "fixed-force braking");
    near(d.required_clearance_m, 0.55, "reaction plus braking plus margin");

    // Exactly representable stopping boundary: v=1, a=1, tau=0, d=0.5.
    o = {1.0, 0.5, 1.0, 10.0, 0.0, 10.0, 1.0, 0.0,
         0.0, 0.0, 0.0, 1.0, 10.0};
    d = guardianlab::evaluate(o);
    expect(d.reason == guardianlab::Reason::Clear, "exact speed boundary accepted");
    near(d.allowed_speed_mps, 1.0, "boundary speed is one");
    o.velocity_mps = std::nextafter(1.0, 2.0);
    d = guardianlab::evaluate(o);
    expect(d.reason == guardianlab::Reason::Brake, "one ULP above limit brakes");
    finite_stop(d, "boundary braking");
    o.velocity_mps = 0.25;
    o.nominal_speed_mps = 3.0;
    d = guardianlab::evaluate(o);
    expect(d.reason == guardianlab::Reason::Limit, "future command capped");
    near(d.target_speed_mps, 1.0, "limited target equals bound");
    o.clearance_m = -1.0;
    d = guardianlab::evaluate(o);
    expect(d.reason == guardianlab::Reason::Brake, "negative clearance brakes moving body");
    finite_stop(d, "negative clearance");
}

void test_stale_data() {
    auto o = normal();
    o.sensor_age_s = o.stale_after_s;
    auto d = guardianlab::evaluate(o);
    expect(d.reason == guardianlab::Reason::StaleSensor, "sensor exact stale boundary");
    finite_stop(d, "stale sensor");
    o.sensor_age_s = 0.0;
    o.planner_age_s = o.stale_after_s;
    d = guardianlab::evaluate(o);
    expect(d.reason == guardianlab::Reason::StalePlanner, "planner exact stale boundary");
    finite_stop(d, "stale planner");
    o.sensor_age_s = o.stale_after_s;
    expect(guardianlab::evaluate(o).reason == guardianlab::Reason::StaleSensor,
           "sensor reason has precedence if both stale");
    o = normal();
    o.sensor_age_s = std::nextafter(o.stale_after_s, 0.0);
    expect(guardianlab::evaluate(o).reason == guardianlab::Reason::Clear,
           "immediately below stale boundary remains usable");
}

void test_mass_traction_and_reaction() {
    auto empty = normal();
    auto full = empty;
    full.payload_mass_kg = full.max_payload_kg;
    const auto e = guardianlab::evaluate(empty);
    const auto f = guardianlab::evaluate(full);
    expect(f.decel_mps2 < e.decel_mps2, "payload lowers force-limited deceleration");
    expect(f.required_clearance_m > e.required_clearance_m, "payload raises stopping distance");
    expect(f.allowed_speed_mps < e.allowed_speed_mps, "payload lowers speed bound");
    const auto c = guardianlab::evaluate(empty, guardianlab::Mode::Conservative);
    near(c.decel_mps2, f.decel_mps2, "conservative assumes full payload");
    near(c.allowed_speed_mps, f.allowed_speed_mps, "conservative matches full-payload bound");

    empty.brake_force_n = full.brake_force_n = 10000.0;
    empty.traction_mu = full.traction_mu = 0.1;
    const auto te = guardianlab::evaluate(empty);
    const auto tf = guardianlab::evaluate(full);
    near(te.decel_mps2, 0.980665, "traction cap respected");
    near(te.decel_mps2, tf.decel_mps2, "payload does not always worsen traction-limited braking");

    auto slow = normal();
    slow.reaction_budget_s += 0.5;
    const auto s = guardianlab::evaluate(slow);
    expect(s.required_clearance_m > e.required_clearance_m, "reaction budget increases clearance");
    expect(s.allowed_speed_mps < e.allowed_speed_mps, "reaction budget reduces speed bound");
}

void test_invalid_and_extreme() {
    auto o = normal();
    o.payload_mass_kg = o.max_payload_kg + 1.0;
    auto d = guardianlab::evaluate(o);
    expect(d.reason == guardianlab::Reason::Invalid, "payload capacity enforced");
    finite_stop(d, "over-capacity input");

    double guardianlab::Observation::* fields[] = {
        &guardianlab::Observation::velocity_mps, &guardianlab::Observation::clearance_m,
        &guardianlab::Observation::nominal_speed_mps, &guardianlab::Observation::base_mass_kg,
        &guardianlab::Observation::payload_mass_kg, &guardianlab::Observation::brake_force_n,
        &guardianlab::Observation::traction_mu, &guardianlab::Observation::reaction_budget_s,
        &guardianlab::Observation::margin_m, &guardianlab::Observation::sensor_age_s,
        &guardianlab::Observation::planner_age_s, &guardianlab::Observation::stale_after_s,
        &guardianlab::Observation::max_payload_kg};
    for (auto field : fields) {
        o = normal();
        o.*field = std::numeric_limits<double>::quiet_NaN();
        d = guardianlab::evaluate(o);
        expect(d.reason == guardianlab::Reason::Invalid, "nonfinite input rejected in every field");
        finite_stop(d, "nonfinite input");
    }
    for (auto field : fields) {
        if (field == &guardianlab::Observation::clearance_m) continue;
        o = normal();
        o.*field = -1.0;
        expect(guardianlab::evaluate(o).reason == guardianlab::Reason::Invalid,
               "negative physical input rejected");
    }
    for (auto field : {&guardianlab::Observation::base_mass_kg,
                       &guardianlab::Observation::brake_force_n,
                       &guardianlab::Observation::traction_mu,
                       &guardianlab::Observation::stale_after_s}) {
        o = normal();
        o.*field = 0.0;
        expect(guardianlab::evaluate(o).reason == guardianlab::Reason::Invalid,
               "zero positive-only parameter rejected");
    }
    o = normal();
    o.velocity_mps = std::numeric_limits<double>::max();
    d = guardianlab::evaluate(o);
    expect(d.reason == guardianlab::Reason::Invalid, "unrepresentable stopping distance rejected");
    finite_stop(d, "derived overflow");
    o = normal();
    o.base_mass_kg = o.payload_mass_kg = o.max_payload_kg = std::numeric_limits<double>::max();
    d = guardianlab::evaluate(o);
    expect(d.reason == guardianlab::Reason::Invalid, "mass addition overflow rejected");
    finite_stop(d, "mass overflow");
    o = normal();
    o.brake_force_n = std::numeric_limits<double>::denorm_min();
    d = guardianlab::evaluate(o);
    expect(d.reason == guardianlab::Reason::Invalid, "unrepresentable deceleration rejected");
    finite_stop(d, "deceleration underflow");

    // A subtractive quadratic formula rounds this speed bound to zero.
    o = {0.0, 1.0, 1.0, 1.0, 0.0, 1.0, 1.0, 1e16,
         0.0, 0.0, 0.0, 1.0, 0.0};
    d = guardianlab::evaluate(o);
    expect(d.reason == guardianlab::Reason::Limit, "large reaction time still produces a bound");
    expect(d.allowed_speed_mps > 0.0 && d.allowed_speed_mps <= 1e-16,
           "stable quadratic root retains small positive limit");
    expect(guardianlab::evaluate(normal(), static_cast<guardianlab::Mode>(42)).reason ==
               guardianlab::Reason::Invalid, "invalid mode rejected");
}

void test_parser() {
    const std::string good = "1 10 2 10 0 20 1 0.2 0.1 0 0 0.5 10";
    guardianlab::Observation o;
    expect(guardianlab::parse_observation(good, o), "exact contract parses");
    near(o.max_payload_kg, 10.0, "thirteenth field preserved");
    expect(guardianlab::parse_observation("\t" + good + "  \r", o), "surrounding whitespace accepted");
    for (const std::string& bad : {std::string(""), std::string("1 2"), good + " 7",
                                  good + " comment", std::string("nan ") + good.substr(2),
                                  std::string("inf ") + good.substr(2),
                                  std::string("1e999 ") + good.substr(2),
                                  std::string("1e-999 ") + good.substr(2),
                                  std::string("1x ") + good.substr(2)}) {
        const auto previous = o;
        expect(!guardianlab::parse_observation(bad, o), "malformed input rejected");
        expect(o.max_payload_kg == previous.max_payload_kg &&
               o.velocity_mps == previous.velocity_mps, "failed parse preserves output");
    }
    std::string embedded_null = good;
    embedded_null.insert(1, 1, '\0');
    expect(!guardianlab::parse_observation(embedded_null, o), "embedded NUL rejected");
    expect(guardianlab::parse_observation(good, o), "parsing recovers after malformed line");
}
}  // namespace

int main() {
    test_nominal_and_speed_bound();
    test_stale_data();
    test_mass_traction_and_reaction();
    test_invalid_and_extreme();
    test_parser();
    std::cout << "C++ governor: " << checks << " checks passed (host only).\n";
    return 0;
}
