#include "law.hpp"
#include "../runtime/test_wire_decimal.hpp"
#include <iostream>
#include <stdexcept>

namespace {
int passed = 0;
void check(bool value, const char* label) {
    if (!value) throw std::runtime_error(label);
    ++passed;
}
struct Command {
    std::string reason, steer, policy;
    double target, curvature, drive, brake, accel;
    bool infeasible;
};
Command command(loadwise::RouteGovernor& g, int now) {
    std::istringstream in(g.command(now));
    std::string version, type, id;
    int cmd, state, tick, elapsed, ttl;
    Command d{};
    check(static_cast<bool>(in >> version >> type >> id >> cmd >> state >> tick >> elapsed >> ttl >>
        d.target >> d.reason >> d.infeasible >> d.curvature >> d.drive >> d.brake >> d.accel >> d.steer >> d.policy)
        && version == "LW2" && type == "C" && id == "trial" && ttl == 100, "reply contract");
    return d;
}
std::string state(int seq, int tick, int probe, int generation, const std::string& profile,
                  const std::string& tail = ".8 0 1.05263 1.05 0") {
    return "LW2 S trial " + std::to_string(seq) + " " + std::to_string(tick) + " " +
        std::to_string(probe) + " 100 100 0 0 1 " + std::to_string(generation) + " " + profile +
        " 1 .8 4 3.15 " + tail;
}
Command curve(const std::string& profile, const std::string& mode) {
    loadwise::RouteGovernor g("trial", mode);
    check(g.hello("LW2 H trial " + mode) && !g.hello("LW1 H trial"), "versioned policy handshake");
    g.probe(1);
    g.receive(state(1, 1, 1, 1, profile), 4);
    check(command(g, 5).reason == "REARM", "first healthy state insufficient");
    g.receive(state(2, 2, 1, 1, profile), 9);
    return command(g, 10);
}
}
int main() try {
    const auto low = curve("low_centered", "adaptive");
    const auto raised = curve("raised_centered", "adaptive");
    const auto offset = curve("raised_offset", "adaptive");
    check(low.target > raised.target && raised.target > offset.target, "matched-mass geometric envelope");
    check(low.reason == "TURN" && raised.reason == "TURN" && offset.reason == "TURN", "turn interventions");
    check(low.curvature > 0 && offset.curvature > 0 &&
          (offset.curvature <= 1.05 || wire_decimal_matches(offset.curvature, 1.05)), "bounded curved output");
    const auto fixed_low = curve("low_centered", "conservative");
    const auto fixed_raised = curve("raised_offset", "conservative");
    check(fixed_low.target == fixed_raised.target && fixed_low.curvature == fixed_raised.curvature &&
          fixed_low.brake == fixed_raised.brake, "fixed envelope equal across profiles");
    const auto nominal = curve("raised_offset", "nominal");
    check(wire_decimal_matches(nominal.target, 3.15) && wire_decimal_matches(nominal.curvature, 1.05) &&
          nominal.steer == "NOMINAL",
          "nominal ablation preserves planner commands");
    loadwise::RouteGovernor g("trial", "adaptive");
    g.probe(1);
    g.receive(state(1, 1, 1, 1, "low_centered"), 3);
    g.receive(state(2, 2, 1, 1, "low_centered"), 8);
    auto stop = command(g, 181);
    check(stop.target == 0 && stop.reason == "STALE_SENSOR" && stop.curvature == 0 && stop.drive == 0 &&
          stop.brake == 2 && stop.steer == "STOP", "stale route stops both axes");
    g.probe(200);
    g.receive(state(3, 3, 2, 1, "low_centered"), 205);
    check(command(g, 205).reason == "REARM", "fresh data alone cannot rearm");
    g.receive(state(4, 4, 2, 2, "low_centered"), 207);
    g.receive(state(4, 4, 2, 2, "low_centered"), 209);
    check(command(g, 209).reason == "REARM", "duplicate cannot authorize motion");
    g.receive(state(5, 5, 2, 2, "low_centered"), 211);
    check(command(g, 211).reason == "TURN", "two new states rearm route");
    g.receive(state(6, 6, 2, 2, "low_centered", ".8 0 1 999 0"), 213);
    check(command(g, 214).reason == "INVALID", "invalid steering payload stops");
    std::cout << passed << " LW2 checks passed\n";
    return 0;
} catch (const std::exception& ex) {
    std::cerr << "FAIL " << ex.what() << '\n';
    return 1;
}
