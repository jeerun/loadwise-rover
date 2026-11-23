#include "protocol.hpp"
#include "test_wire_decimal.hpp"
#include <iostream>
#include <stdexcept>

namespace {
using loadwise::Governor;
using loadwise::Millis;
struct Decision {
    int cmd, state, tick, time, ttl, impossible;
    double target;
    std::string reason;
};
int checks = 0;
void require(bool condition, const char* message) {
    if (!condition) throw std::runtime_error(message);
    ++checks;
}
Decision decide(Governor& g, Millis now) {
    std::istringstream in(g.command(now));
    Decision d{};
    std::string ver, type, run;
    require(static_cast<bool>(in >> ver >> type >> run >> d.cmd >> d.state >> d.tick >>
        d.time >> d.ttl >> d.target >> d.reason >> d.impossible), "command field layout");
    return d;
}
std::string state(int seq, int tick, int probe, const std::string& body) {
    return "LW1 S trial " + std::to_string(seq) + " " + std::to_string(tick) + " " +
           std::to_string(probe) + " " + body;
}
}
int main() try {
    Governor g("trial", guardianlab::Mode::Adaptive);
    const std::string fresh = "20 20 0 0 1 1 low_centered 1 0.2 10 1.2";
    require(g.hello("LW1 H trial") && !g.hello("LW1 H last-run"), "session isolation");
    require(decide(g, 0).target == 0, "startup stop");
    require(g.probe(0) == "LW1 P trial 1", "first probe");
    g.receive(state(1, 1, 1, fresh), 4);
    require(decide(g, 5).reason == "REARM", "first healthy state insufficient");
    g.receive(state(1, 1, 1, fresh), 8);
    g.receive(state(2, 1, 1, fresh), 9);
    require(decide(g, 10).reason == "REARM", "duplicate seq or tick cannot rearm");
    g.probe(20);
    g.receive(state(2, 2, 2, fresh), 24);
    auto d = decide(g, 25);
    require(d.reason == "CLEAR" && wire_decimal_matches(d.target, 1.2) &&
            d.ttl == 100 && d.state == 2, "fresh motion");
    g.receive(state(1, 1, 2, "invalid"), 40);
    require(decide(g, 45).reason == "CLEAR", "out-of-order frame cannot change output");
    g.receive(state(3, 3, 2, "20 20 0 100 1 1 low_centered 1 0.2 10 1.2"), 65);
    require(decide(g, 100).reason == "STALE_PLANNER", "planner age includes probe transit plus hold");
    g.receive(state(4, 4, 1, fresh), 101);
    require(decide(g, 102).state == 3, "old probe cannot refresh state");
    g.probe(120);
    g.receive(state(4, 4, 3, fresh), 124);
    g.receive(state(5, 5, 3, fresh), 125);
    require(decide(g, 125).reason == "REARM", "post-fault original generation locked");
    const std::string next = "130 130 0 0 1 2 low_centered 1 1 0.55 1.2";
    g.receive(state(6, 6, 3, next), 130);
    g.receive(state(7, 7, 3, next), 131);
    // Constant-speed reaction would allow this observation: 0.25 + 0.131
    // + 1^2/(2*4.1667) = 0.501 < 0.55. Continued drive breaks that budget.
    d = decide(g, 131);
    require(d.reason == "BRAKE" && d.target == 0 && !d.impossible, "accelerated-delay violation");
    g.receive(state(8, 8, 3, "140 140 0 0 1 2 low_centered 1 4 0.35 1.2"), 132);
    d = decide(g, 132);
    require(d.reason == "BRAKE" && d.impossible, "infeasible immediate braking");
    g.receive(state(9, 9, 3, "nonsense"), 134);
    require(decide(g, 135).reason == "INVALID", "malformed identified fresh state stops");
    g.receive(state(10, 10, 3, "140 140 0 0 1 3 raised_offset 1 1 10 1"), 135);
    require(decide(g, 136).reason == "INVALID", "profile fixed for session");
    g.probe(200);
    const std::string healed = "220 220 0 0 1 4 low_centered 1 1 10 1.2";
    g.receive(state(11, 11, 4, healed), 205);
    g.receive(state(12, 12, 4, healed), 206);
    require(decide(g, 207).reason == "CLEAR", "explicit healthy recovery");
    require(decide(g, 380).reason == "STALE_SENSOR", "no traffic stops on governor clock");
    g.probe(400);
    g.receive(state(13, 13, 5, "420 170 0 0 1 5 low_centered 1 1 10 1.2"), 402);
    require(decide(g, 403).reason == "STALE_SENSOR", "freshly sent old simulated reading remains stale");
    std::cout << checks << " protocol checks passed\n";
    return 0;
} catch (const std::exception& ex) {
    std::cerr << "FAIL " << ex.what() << '\n';
    return 1;
}
