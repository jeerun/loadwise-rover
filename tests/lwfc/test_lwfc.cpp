// LWFC portable core tests: archived square-dispatch reproduction, LWFC1 protocol, journal, cell laws, and an
// in-process kinematic shift on simulated time (12 orders, 5 vehicles, 3 cells) with every spec invariant checked.
// Usage: test_lwfc <square_dispatch_fixture.txt>   (written by runtime/lwfc/build_lwfc.py)
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <functional>
#include <iostream>
#include <map>
#include <memory>
#include <random>
#include <set>
#include <sstream>
#include <string>
#include <vector>

#include "lwfc/admission.hpp"
#include "lwfc/core.hpp"
#include "lwfc/journal.hpp"
#include "lwfc/protocol.hpp"
#include "lwfc/replay.hpp"
#include "plant_sim.hpp"

using namespace lwfc;

static int g_checks = 0, g_failures = 0;
#define CHECK(cond, msg)                                                                     \
    do {                                                                                     \
        ++g_checks;                                                                          \
        if (!(cond)) {                                                                       \
            ++g_failures;                                                                    \
            std::cout << "FAIL " << __LINE__ << ": " << msg << std::endl;                    \
        }                                                                                    \
    } while (0)

// The suite also compiles against the core of release/rc1 (68bddd6), so that its regressions can be shown to fail
// there (runtime/lwfc/README.md, "Regressions against release/rc1"). That core has no progress watchdog and no reply
// timing in its cell laws: these shims set or read them when the core under test has them, and do nothing otherwise.
namespace compat {
template <class C> auto watchdog(C& c, int w, int l, int) -> decltype(c.watchdog_ms = w, c.livelock_ms = l, void()) {
    c.watchdog_ms = w;
    c.livelock_ms = l;
}
template <class C> void watchdog(C&, int, int, long) {}
template <class C> auto book(C& c, int open, int total, int) -> decltype(c.max_book = total, void()) {
    c.max_orders = open;
    c.max_book = total;
}
template <class C> void book(C& c, int open, int, long) { c.max_orders = open; }
template <class T> auto old_rule(T& t, int) -> decltype(t.reply_rule = false, void()) { t.reply_rule = false; }
template <class T> void old_rule(T&, long) {}
template <class L> auto unanswered(L& l, Ms t, int) -> decltype(l.unanswered(t), void()) { l.unanswered(t); }
template <class L> void unanswered(L&, Ms, long) {}
template <class L> auto untimely(const L& l, int) -> decltype(std::uint64_t(l.untimely())) { return l.untimely(); }
template <class L> std::uint64_t untimely(const L&, long) { return 0; }
template <class L> auto max_response(const L& l, int) -> decltype(Ms(l.max_response_ms())) { return l.max_response_ms(); }
template <class L> Ms max_response(const L&, long) { return 0; }
}  // namespace compat

// ---------------------------------------------------------------------------------------------------------------
static void test_admission(const char* fixture) {
    std::ifstream in(fixture);
    CHECK(bool(in), "fixture readable: " << fixture);
    std::string line, run, request;
    int last = 0, replies = 0, matched = 0;
    std::set<std::string> reasons;
    while (std::getline(in, line)) {
        if (line.rfind("RUN ", 0) == 0) run = line.substr(4);
        else if (line.rfind("REQ ", 0) == 0) request = line.substr(4);
        else if (line.rfind("REP ", 0) == 0) {
            ++replies;
            adm::Request r{};
            int seq = 0;
            bool ok = adm::parse_request(request, run, last, r, seq);
            CHECK(ok, "archived request parses: " << request);
            if (!ok) continue;
            last = seq;
            adm::Answer a = adm::judge(r);
            std::string got = adm::format_reply(run, seq, a), want = line.substr(4);
            reasons.insert(adm::reasons[a.reason]);
            if (got == want) ++matched;
            else std::cout << "  want " << want << "\n  got  " << got << "\n";
        }
    }
    CHECK(replies == 186, "fixture has 186 archived replies, found " << replies);
    CHECK(matched == replies, "every archived reply reproduced bit for bit: " << matched << "/" << replies);
    CHECK(reasons.size() == 6, "fixture covers six reasons, found " << reasons.size());
    std::cout << "admission: " << matched << "/" << replies << " archived square-dispatch replies reproduced" << std::endl;
}

// ---------------------------------------------------------------------------------------------------------------
// Regression (first guest pilot): the QNX 8.0 guest's strtod() is not correctly rounded (8384 of the 60001 inputs
// 0.000..60.000 one ULP off), so a VOBS parsed to other doubles on the guest than on the host. The LWFC1 decimal parser
// must give the correctly rounded value on every platform: checked against bit patterns computed off-line (they hold
// on any IEEE 754 platform) and, on this host whose strtod is correctly rounded, against strtod for a sweep.
static void test_decimal_parse() {
    struct Bits { const char* text; std::uint64_t bits; };
    const Bits known[] = {{"39.611", 0x4043ce353f7ced91ULL}, {"0.0433", 0x3fa62b6ae7d566cfULL}, {"0.009", 0x3f826e978d4fdf3bULL},
                          {"0.05", 0x3fa999999999999aULL}, {"-1.5", 0xbff8000000000000ULL}, {"123456.123456789", 0x40fe2401f9add374ULL}};
    for (const Bits& k : known) {
        double v = 0;
        std::uint64_t got = 0;
        bool ok = proto::detail::decimal(k.text, -1e6, 1e6, v);
        std::memcpy(&got, &v, sizeof got);
        CHECK(ok && got == k.bits, "decimal " << k.text << " is correctly rounded: 0x" << std::hex << got << std::dec);
    }
    int differ = 0;
    for (int i = 0; i <= 60000; ++i) {
        char buf[32];
        std::snprintf(buf, sizeof buf, "%d.%03d", i / 1000, i % 1000);
        double a = 0, b = std::strtod(buf, nullptr);
        proto::detail::decimal(buf, 0, 100, a);
        differ += std::memcmp(&a, &b, sizeof a) != 0;
    }
    CHECK(differ == 0, "decimal equals the correctly rounded strtod of this host for 0.000..60.000: " << differ << " differ");
}

static void test_protocol() {
    using proto::Error;
    using proto::Frame;
    const std::vector<std::string> good = {
        "LWFC1 HELLO run-1 3a60e281ecc19627",
        "LWFC1 READY run-1 4242",
        "LWFC1 VOBS run-1 7 CV1 outbound - 0 39.6 1.5 0 0 - IDLE",
        "LWFC1 VOBS run-1 8 FL2 hi_a shelf_dock 0.25 36.6 14.38 1.5708 0.93 pallet MOVING",
        "LWFC1 COBS run-1 9 door_f CLOSING 1 0",
        "LWFC1 COBS run-1 10 conveyor_b STOPPED_LOADED 0 0",
        "LWFC1 OP run-1 11 ORDER O-7 storage packing pallet",
        "LWFC1 OP run-1 12 CLOSE outbound_court",
        "LWFC1 OP run-1 13 ESTOP",
        "LWFC1 OPACK run-1 13 ACCEPTED ESTOP",
        "LWFC1 VCMD run-1 7 CV1 GO ship 1.15 300 GRANTED 1048577 NONE",
        "LWFC1 VCMD run-1 8 FL2 HOLD - 0 300 ZONE_HELD_BY:CV1 0 PICK",
        "LWFC1 ROUTE run-1 CV1 1048577 outbound e_turn ship",
        "LWFC1 CCMD run-1 9 door_f OPEN 300 OBSTRUCTION",
        "LWFC1 STATUS run-1 123456 77 2469 0",
    };
    for (const auto& s : good) {
        Frame f;
        Error e = proto::parse(s, f);
        CHECK(e == Error::NONE, "parses: " << s << " -> " << proto::error_name(e));
        CHECK(proto::format(f) == s, "round trip: " << s << " -> " << proto::format(f));
    }
    Frame f;
    CHECK(proto::parse("LWFC1 HELLO run-1 3a60e281ecc19627\n", f) == Error::NONE, "one trailing LF tolerated");
    const std::vector<std::pair<std::string, Error>> bad = {
        {"", Error::FRAMING},
        {"LWFC1  HELLO run-1 3a60e281ecc19627", Error::FRAMING},
        {"LWFC1 HELLO run-1 3a60e281ecc19627 ", Error::FRAMING},
        {"LWFC1\tHELLO run-1 3a60e281ecc19627", Error::FRAMING},
        {"LWFC1 HELLO run-1 3a60e281ecc19627\r\n", Error::FRAMING},
        {"LWFC2 HELLO run-1 3a60e281ecc19627", Error::MAGIC},
        {"LWFC1 HELLO run/1 3a60e281ecc19627", Error::RANGE},
        {"LWFC1 HELLO run-1 3A60E281ECC19627", Error::RANGE},
        {"LWFC1 BOGUS run-1 1", Error::TYPE},
        {"LWFC1 VOBS run-1 7 CV1 outbound - 0 39.6 1.5 0 0 - IDLE extra", Error::FIELDS},
        {"LWFC1 VOBS run-1 0 CV1 outbound - 0 39.6 1.5 0 0 - IDLE", Error::RANGE},
        {"LWFC1 VOBS run-1 07 CV1 outbound - 0 39.6 1.5 0 0 - IDLE", Error::RANGE},
        {"LWFC1 VOBS run-1 7 CV9 outbound - 0 39.6 1.5 0 0 - IDLE", Error::ENTITY},
        {"LWFC1 VOBS run-1 7 CV1 nowhere - 0 39.6 1.5 0 0 - IDLE", Error::ENTITY},
        {"LWFC1 VOBS run-1 7 CV1 outbound ef_gate 0.5 39.6 1.5 0 0 - MOVING", Error::RANGE},
        {"LWFC1 VOBS run-1 7 CV1 outbound - 1.5 39.6 1.5 0 0 - IDLE", Error::RANGE},
        {"LWFC1 VOBS run-1 7 CV1 outbound - nan 39.6 1.5 0 0 - IDLE", Error::RANGE},
        {"LWFC1 VOBS run-1 7 CV1 outbound - 1e-1 39.6 1.5 0 0 - IDLE", Error::RANGE},
        {"LWFC1 VOBS run-1 7 CV1 outbound - +0 39.6 1.5 0 0 - IDLE", Error::RANGE},
        {"LWFC1 VOBS run-1 7 CV1 outbound - 0 139.6 1.5 0 0 - IDLE", Error::RANGE},
        {"LWFC1 VOBS run-1 7 CV1 outbound - 0 39.6 1.5 9 0 - IDLE", Error::RANGE},
        {"LWFC1 VOBS run-1 7 CV1 outbound - 0 39.6 1.5 0 0 box IDLE", Error::RANGE},
        {"LWFC1 VOBS run-1 7 CV1 outbound - 0 39.6 1.5 0 0 - FLYING", Error::RANGE},
        {"LWFC1 COBS run-1 9 door_f HOME 0 0", Error::RANGE},
        {"LWFC1 COBS run-1 9 door_f OPEN 2 0", Error::RANGE},
        {"LWFC1 COBS run-1 9 crane CLOSED 0 0", Error::ENTITY},
        {"LWFC1 OP run-1 11 ORDER O-7 storage nowhere pallet", Error::ENTITY},
        {"LWFC1 OP run-1 11 ORDER O-7 storage packing crate", Error::RANGE},
        {"LWFC1 OP run-1 11 CLOSE nowhere", Error::ENTITY},
        {"LWFC1 OP run-1 11 ESTOP now", Error::FIELDS},
        {"LWFC1 OP run-1 11 REBOOT", Error::TYPE},
        {"LWFC1 VCMD run-1 7 CV1 GO - 1.15 300 GRANTED 1 NONE", Error::RANGE},
        {"LWFC1 VCMD run-1 7 CV1 HOLD ship 0 300 WAIT 1 NONE", Error::RANGE},
        {"LWFC1 VCMD run-1 7 CV1 HOLD - 0 0 WAIT 1 NONE", Error::RANGE},
        {"LWFC1 ROUTE run-1 CV1 5 outbound ship", Error::RANGE},
        {"LWFC1 ROUTE run-1 CV1 0 outbound e_turn", Error::RANGE},
        {"LWFC1 CCMD run-1 9 door_f RAISE 300 X", Error::RANGE},
        {"LWFC1 STATUS run-1 -5 77 1 0", Error::RANGE},
    };
    for (const auto& [s, want] : bad) {
        Error e = proto::parse(s, f);
        CHECK(e == want, "rejects " << s << " as " << proto::error_name(want) << ", got " << proto::error_name(e));
    }
    CHECK(proto::parse(std::string(600, 'A'), f) == Error::FRAMING, "rejects a frame over 512 bytes");
    proto::Op op;
    CHECK(proto::parse_op_line("ORDER A1 conveyor shipping case\n", op) == Error::NONE && op.kind == proto::OpKind::ORDER &&
              proto::format_op(op) == "ORDER A1 conveyor shipping case",
          "control line parses like /dev/lwfc/control");
    proto::SeqGate gate;
    CHECK(gate.accept(5) && !gate.accept(5) && !gate.accept(4) && gate.accept(6), "sequence must strictly increase");
}

// ---------------------------------------------------------------------------------------------------------------
static void test_journal_format() {
    journal::Record r;
    r.seq = 41;
    r.ms = 120050;
    r.cls = 'W';
    r.fields = {"ORDER", "O1", "conveyor", "shipping", "case"};
    std::string line = journal::format(r);
    journal::Record back;
    CHECK(journal::parse(line, back) && back.seq == 41 && back.ms == 120050 && back.cls == 'W' && back.fields == r.fields,
          "journal record round trip: " << line);
    std::string torn = line.substr(0, line.size() - 3);
    CHECK(!journal::parse(torn, back), "torn record rejected");
    std::string flipped = line;
    flipped[12] = flipped[12] == '0' ? '1' : '0';
    CHECK(!journal::parse(flipped, back), "corrupted record rejected by checksum");
}

// ---------------------------------------------------------------------------------------------------------------
// Drive a cell law like lwfc_cell: 20 ms ticks, one observation every 100 ms, from `from` up to `to` (exclusive).
static void hold_sensor(CellLaw& law, Ms from, Ms to, Sensor s, bool obstruction = false, bool fault = false) {
    for (Ms t = from; t < to; t += 20) {
        if (t % 100 == 0) law.observe(t, s, obstruction, fault);
        law.step(t);
    }
}

static void test_cells() {
    // Door: CLOSED -> OPENING -> OPEN_LOCKED -> CLOSING -> (obstruction) JAM_HOLD -> clear 3 s -> CLOSING -> CLOSED
    CellLaw door(kDoor);
    CHECK(door.state() == CellState::UNKNOWN && door.command() == CellCmd::HOLD, "door holds before observing");
    hold_sensor(door, 0, 200, Sensor::CLOSED);
    CHECK(door.state() == CellState::CLOSED && door.command() == CellCmd::HOLD, "door without a demand only holds");
    door.set_demand(200, {Want::OPEN, 7, 0});
    CHECK(door.state() == CellState::OPENING && door.command() == CellCmd::OPEN && door.epoch() == 7, "door opens on demand");
    hold_sensor(door, 200, 3200, Sensor::OPENING);
    CHECK(door.state() == CellState::OPENING, "door opening while travelling");
    hold_sensor(door, 3200, 3400, Sensor::OPEN);
    CHECK(door.state() == CellState::OPEN_LOCKED && door.command() == CellCmd::OPEN, "door locks open on the open sensor");
    door.set_demand(3400, {Want::CLOSE, 8, 0});
    CHECK(door.state() == CellState::CLOSING && door.command() == CellCmd::CLOSE && door.epoch() == 8, "door closes on demand");
    hold_sensor(door, 3400, 4000, Sensor::CLOSING);
    hold_sensor(door, 4000, 4200, Sensor::CLOSING, true);
    CHECK(door.state() == CellState::JAM_HOLD && door.command() == CellCmd::OPEN, "obstruction while closing reopens");
    hold_sensor(door, 4200, 5000, Sensor::OPENING, true);
    hold_sensor(door, 5000, 7900, Sensor::OPEN);
    CHECK(door.state() == CellState::JAM_HOLD, "door stays jammed until clear for 3 s");
    hold_sensor(door, 7900, 8100, Sensor::OPEN);
    CHECK(door.state() == CellState::CLOSING, "door closes again after a 3 s clear interval");
    hold_sensor(door, 8100, 9000, Sensor::CLOSING);
    hold_sensor(door, 9000, 9200, Sensor::CLOSED);
    CHECK(door.state() == CellState::CLOSED, "door closed");
    door.set_demand(9200, {Want::OPEN, 9, 0});
    hold_sensor(door, 9200, 13300, Sensor::CLOSED);
    CHECK(door.state() == CellState::FAULT && door.reason() == "OPEN_TIMEOUT" && door.command() == CellCmd::HOLD,
          "door open timeout latches FAULT: " << door.reason());
    hold_sensor(door, 13300, 13500, Sensor::OPEN);
    CHECK(door.state() == CellState::FAULT, "FAULT is latched");
    door.set_demand(13500, {Want::OPEN, 9, 1});
    CHECK(door.state() == CellState::OPEN_LOCKED, "a reset re-derives the state from the sensor");
    hold_sensor(door, 13500, 13600, Sensor::CLOSING);
    CHECK(door.state() == CellState::FAULT && door.reason() == "SENSOR_MISMATCH", "an open-locked door that moves faults");
    door.set_demand(13600, {Want::OPEN, 9, 2});
    hold_sensor(door, 13600, 13700, Sensor::OPEN);
    door.step(13980);
    CHECK(door.state() == CellState::FAULT && door.reason() == "STALE_OBS" && door.command() == CellCmd::HOLD,
          "watchdog: two missed observations hold the door: " << door.reason());
    hold_sensor(door, 14000, 14100, Sensor::OPEN);
    CHECK(door.state() == CellState::OPEN_LOCKED, "observations resumed: state re-derived");
    hold_sensor(door, 14100, 14200, Sensor::OPEN, false, true);
    CHECK(door.state() == CellState::FAULT && door.reason() == "FAULT_INPUT", "fault input faults the door");

    // Lift: HOME_LOCKED -> MOVING -> RAISED -> MOVING -> HOME_LOCKED; obstruction while moving faults.
    CellLaw lift(kLift);
    hold_sensor(lift, 0, 100, Sensor::HOME);
    lift.set_demand(100, {Want::HOME, 3, 0});
    CHECK(lift.state() == CellState::HOME_LOCKED && lift.command() == CellCmd::LOWER, "lift locked home");
    lift.set_demand(100, {Want::RAISE, 4, 0});
    CHECK(lift.state() == CellState::MOVING && lift.command() == CellCmd::RAISE, "lift raises");
    hold_sensor(lift, 100, 4100, Sensor::MOVING);
    hold_sensor(lift, 4100, 4200, Sensor::RAISED);
    CHECK(lift.state() == CellState::RAISED, "lift raised");
    lift.set_demand(4200, {Want::HOME, 5, 0});
    hold_sensor(lift, 4200, 6000, Sensor::MOVING);
    hold_sensor(lift, 6000, 8200, Sensor::MOVING);
    hold_sensor(lift, 8200, 8300, Sensor::HOME);
    CHECK(lift.state() == CellState::HOME_LOCKED, "lift home");
    lift.set_demand(8300, {Want::RAISE, 6, 0});
    hold_sensor(lift, 8300, 8500, Sensor::MOVING, true);
    CHECK(lift.state() == CellState::FAULT && lift.reason() == "OBSTRUCTION", "lift obstruction faults");
    CellLaw lift2(kLift);
    hold_sensor(lift2, 0, 100, Sensor::HOME);
    lift2.set_demand(100, {Want::RAISE, 1, 0});
    hold_sensor(lift2, 100, 5300, Sensor::MOVING);
    CHECK(lift2.state() == CellState::FAULT && lift2.reason() == "TRAVEL_TIMEOUT", "lift travel timeout");
    // A cell (re)started while its lift is mid-travel: never trusted as locked, holds until a demand, then takes the
    // demand's direction; the travel timeout counts from that adoption (a respawn alone never latches a FAULT).
    CellLaw lift3(kLift);
    hold_sensor(lift3, 0, 6000, Sensor::MOVING);
    CHECK(lift3.state() == CellState::MOVING && lift3.command() == CellCmd::HOLD,
          "a lift found mid-travel is not trusted and holds without a demand: " << name(lift3.state()) << " " << lift3.reason());
    lift3.set_demand(6000, {Want::HOME, 11, 0});
    CHECK(lift3.state() == CellState::MOVING && lift3.command() == CellCmd::LOWER, "the HOME demand gives the direction");
    hold_sensor(lift3, 6000, 10000, Sensor::MOVING);
    CHECK(lift3.state() == CellState::MOVING, "no travel timeout 4 s after the adoption (10 s after the start)");
    hold_sensor(lift3, 10000, 10200, Sensor::HOME);
    CHECK(lift3.state() == CellState::HOME_LOCKED && lift3.epoch() == 11, "locked only on the HOME sensor");
    CellLaw lift4(kLift);
    hold_sensor(lift4, 0, 200, Sensor::MOVING);
    lift4.set_demand(200, {Want::RAISE, 12, 0});
    hold_sensor(lift4, 200, 5300, Sensor::MOVING);
    CHECK(lift4.state() == CellState::FAULT && lift4.reason() == "TRAVEL_TIMEOUT", "travel after the adoption is still timed");
    // The same for the door: a door cell respawned while the door was opening.
    CellLaw door2(kDoor);
    hold_sensor(door2, 0, 4500, Sensor::OPENING);
    CHECK(door2.state() == CellState::OPENING && door2.command() == CellCmd::HOLD, "a door found opening holds without a demand");
    door2.set_demand(4500, {Want::OPEN, 13, 0});
    hold_sensor(door2, 4500, 7000, Sensor::OPENING);
    CHECK(door2.state() == CellState::OPENING && door2.command() == CellCmd::OPEN, "no OPEN_TIMEOUT from the time before the demand");
    hold_sensor(door2, 7000, 7200, Sensor::OPEN);
    CHECK(door2.state() == CellState::OPEN_LOCKED && door2.epoch() == 13, "the respawned door locks open for the adopted epoch");

    // Regression (review of lwfc/integrated, finding 1): a CLOSE then OPEN demand flip between two readings. The reading
    // that arrived before the flip still says OPEN although the cell answered it with CLOSE, and the plant then closes.
    // The law used to lock open on that stale reading (random stream 3089: OPEN_LOCKED while the plant door was at 0.993
    // and closing, then a GO through it). A travel now completes only on a reading taken after the cell answered one
    // reading of that travel with the travel's command.
    for (bool plant_closed : {true, false}) {
        const char* how = plant_closed ? " (the plant executed the CLOSE)" : " (the CLOSE never reached the plant)";
        CellLaw door3(kDoor);
        hold_sensor(door3, 0, 200, Sensor::OPEN);
        door3.set_demand(200, {Want::OPEN, 21, 0});
        hold_sensor(door3, 200, 300, Sensor::OPEN);
        CHECK(door3.state() == CellState::OPEN_LOCKED && door3.command() == CellCmd::OPEN, "door open and locked" << how);
        door3.set_demand(340, {Want::CLOSE, 22, 0});
        door3.observe(400, Sensor::OPEN, false, false);
        CHECK(door3.state() == CellState::CLOSING && door3.command() == CellCmd::CLOSE, "the reading at 400 ms is answered CLOSE" << how);
        door3.set_demand(400, {Want::OPEN, 23, 0});
        door3.step(420);
        CHECK(door3.state() == CellState::OPENING && door3.command() == CellCmd::OPEN && door3.epoch() == 23,
              "the OPEN reading answered CLOSE never locks the door open" << how << ": " << name(door3.state()));
        hold_sensor(door3, 420, 500, Sensor::OPEN);
        CHECK(door3.state() == CellState::OPENING, "no lock between readings" << how << ": " << name(door3.state()));
        hold_sensor(door3, 500, 600, plant_closed ? Sensor::CLOSING : Sensor::OPEN);
        CHECK(door3.state() == CellState::OPENING, "the first reading after the flip was sampled under the CLOSE" << how << ": "
                                                                                                          << name(door3.state()));
        if (plant_closed) hold_sensor(door3, 600, 3500, Sensor::OPENING);
        Ms open_at = plant_closed ? 3500 : 600;
        if (!plant_closed) {
            // Reply timing (review of release/rc1, finding 6): the law cannot know that its CLOSE (the reply at 400 ms)
            // never reached the plant, and it has not timed a response yet (the CLOSE never showed), so its reply window
            // is reply_window_initial_ms (2000 ms). Until no CLOSE has been sent for that long an OPEN reading may have
            // been sampled before that CLOSE arrived, so it does not lock (UNTIMELY_READING). The 68bddd6 law locked on
            // the reading at 600 ms. (With the plant executing the CLOSE, the CLOSING reading at 500 ms timed it, and the
            // 500 ms window applies.)
            hold_sensor(door3, 600, 2400, Sensor::OPEN);
            CHECK(door3.state() == CellState::OPENING && door3.reason() == "UNTIMELY_READING" && compat::untimely(door3, 0) == 18,
                  "no lock while a CLOSE sent 200..1900 ms earlier may still be on its way" << how << ": " << name(door3.state()) << " "
                                                                                           << door3.reason() << " " << compat::untimely(door3, 0));
            open_at = 2400;
        }
        hold_sensor(door3, open_at, open_at + 100, Sensor::OPEN);
        CHECK(door3.state() == CellState::OPEN_LOCKED && door3.epoch() == 23, "the door locks open on a reading taken under OPEN" << how);
    }
    // The same for the lift: a RAISE then HOME flip must not lock HOME on the HOME reading answered RAISE.
    CellLaw lift5(kLift);
    hold_sensor(lift5, 0, 200, Sensor::HOME);
    lift5.set_demand(200, {Want::HOME, 31, 0});
    hold_sensor(lift5, 200, 300, Sensor::HOME);
    lift5.set_demand(340, {Want::RAISE, 32, 0});
    lift5.observe(400, Sensor::HOME, false, false);
    CHECK(lift5.state() == CellState::MOVING && lift5.command() == CellCmd::RAISE, "the HOME reading at 400 ms is answered RAISE");
    lift5.set_demand(400, {Want::HOME, 33, 0});
    lift5.step(420);
    CHECK(lift5.state() == CellState::MOVING && lift5.command() == CellCmd::LOWER,
          "the HOME reading answered RAISE never locks the lift home: " << name(lift5.state()));
    hold_sensor(lift5, 420, 600, Sensor::MOVING);
    CHECK(lift5.state() == CellState::MOVING, "the lift is still travelling");
    // Reply timing: the HOME readings at 600..800 ms come less than reply_window_ms (500 ms) after the RAISE sent at
    // 400 ms and do not lock; the one at 900 ms does. The MOVING reading at 500 ms timed the response to that RAISE (a
    // clean start: no RAISE before it) at 100 ms. The 68bddd6 law locked at 600 ms.
    hold_sensor(lift5, 600, 900, Sensor::HOME);
    CHECK(lift5.state() == CellState::MOVING && lift5.reason() == "UNTIMELY_READING" && compat::untimely(lift5, 0) == 3 &&
              compat::max_response(lift5, 0) == 100,
          "no lock within 500 ms of the RAISE: " << name(lift5.state()) << " " << lift5.reason() << " " << compat::untimely(lift5, 0)
                                                 << " " << compat::max_response(lift5, 0));
    hold_sensor(lift5, 900, 1000, Sensor::HOME);
    CHECK(lift5.state() == CellState::HOME_LOCKED && lift5.epoch() == 33, "the lift locks home on a reading taken under LOWER");

    // Conveyor: RUNNING -> STOPPING -> STOPPED_EMPTY -> (pick wanted) re-index -> STOPPING -> STOPPED_LOADED.
    CellLaw conv(kConveyor);
    hold_sensor(conv, 0, 100, Sensor::RUNNING);
    conv.set_demand(100, {Want::RUN, 1, 0});
    CHECK(conv.state() == CellState::RUNNING && conv.command() == CellCmd::RUN, "conveyor runs");
    conv.set_demand(600, {Want::STOP_PICK, 2, 0});
    hold_sensor(conv, 600, 2000, Sensor::RUNNING);
    CHECK(conv.state() == CellState::RUNNING, "conveyor indexes at least 2 s before stopping");
    hold_sensor(conv, 2000, 2200, Sensor::RUNNING);
    CHECK(conv.state() == CellState::STOPPING && conv.command() == CellCmd::STOP, "conveyor stopping");
    hold_sensor(conv, 2200, 3700, Sensor::RUNNING);
    // Reply timing: this law has timed no response yet, so the stop locks only reply_window_initial_ms (2000 ms) after
    // the last RUN reply (the reading at 1900 ms). The STOPPED_EMPTY readings at 3700 and 3800 ms do not lock (the
    // 68bddd6 law locked at 3700 ms); the one at 3900 ms does.
    hold_sensor(conv, 3700, 3900, Sensor::STOPPED_EMPTY);
    CHECK(conv.state() == CellState::STOPPING && conv.reason() == "UNTIMELY_READING",
          "no stop lock within 2 s of the last RUN before a timed response: " << name(conv.state()) << " " << conv.reason());
    // The re-index RUN is answered to the STOPPED_EMPTY reading at 4000 ms; the belt shows RUNNING from 4100 ms, which
    // times that response (100 ms), so later locks use the 500 ms window.
    hold_sensor(conv, 3900, 4100, Sensor::STOPPED_EMPTY);
    CHECK(conv.state() == CellState::RUNNING && conv.reason() == "INDEX_FOR_PICK", "an empty stop re-indexes for a pick");
    hold_sensor(conv, 4100, 6000, Sensor::RUNNING);
    CHECK(compat::max_response(conv, 0) == 100, "the re-index run timed its response: " << compat::max_response(conv, 0));
    hold_sensor(conv, 6000, 7400, Sensor::RUNNING);
    hold_sensor(conv, 7400, 7500, Sensor::STOPPED_LOADED);
    CHECK(conv.state() == CellState::STOPPED_LOADED && conv.command() == CellCmd::STOP, "conveyor stopped loaded");
    conv.set_demand(7500, {Want::RUN, 3, 0});
    CHECK(conv.state() == CellState::RUNNING, "conveyor runs again after the pick");
    CellLaw conv2(kConveyor);
    hold_sensor(conv2, 0, 100, Sensor::RUNNING);
    conv2.set_demand(100, {Want::STOP_PLACE, 1, 0});
    hold_sensor(conv2, 100, 4800, Sensor::RUNNING);
    CHECK(conv2.state() == CellState::FAULT && conv2.reason() == "STOP_TIMEOUT", "conveyor stop timeout: " << conv2.reason());
}

// ---------------------------------------------------------------------------------------------------------------
struct Scenario {
    std::string name;
    std::vector<std::pair<Ms, std::string>> ops;  // operator lines at sim times
    std::vector<Ms> conveyor_cases;
    Ms obstruct_from = -1, obstruct_to = -1;       // door obstruction window
    Ms silent_from = -1, silent_to = -1;           // one vehicle stops reporting
    int silent_veh = -1;
    Ms restart_at = -1;                            // traffic manager restarted from its journal
    Ms end_ms = 900000;
    Ms stall_ms = 180000;                          // no order completed for this long: reported as a deadlock
    bool record_inputs = false;                    // journal I records for the bit-for-bit replay test
    bool tolerate_cell_faults = false;             // the scenario injects cell faults or cell restarts under a guarded lease
    std::vector<std::pair<std::string, std::string>> start_at;  // vehicle id -> start node (default: its home)
    std::function<void(Ms, Core&, sim::Plant&)> probe;
    // A breach the scenario caused (it moved a vehicle without a permit): may_breach(vehicle, reason) says whether that
    // breach of that vehicle is expected. Any other breach is a violation. While a vehicle is breached or re-syncing, a
    // trusted vehicle may hold a zone conflicting with its zones only under a STOP permit.
    std::function<bool(int, const std::string&)> may_breach;
    bool quiet = false;                            // no fleet dump when the scenario ends incomplete
    int watchdog_ms = -1, livelock_ms = -1;        // >= 0: override the traffic manager's progress watchdog (recovery stress)
};

struct Result {
    bool all_done = false, stalled = false;
    Ms done_ms = -1, max_gap = 0;  // max_gap: the longest time without an order completing (simulated ms)
    // max_still: the longest time with an assigned order pending, no ESTOP in force, no vehicle changing its physical
    // zone in the plant and no pick or place recorded (simulated ms; plant-side measure, independent of the watchdog).
    Ms max_still = 0;
    int violations = 0, done = 0, orders = 0, door_crossings = 0, conveyor_picks = 0, lift_places = 0, lift_up = 0, hard_stops = 0;
    std::set<int> vehicles_used;
    std::vector<std::string> journal;
    std::string first_violation;
    double min_separation = 1e9;
    std::uint64_t drops = 0;
    std::vector<int> final_zone;          // plant physical zone of each vehicle at the end
    std::vector<std::string> final_reason; // permit reason of each vehicle at the end
};

static int count_records(const std::vector<std::string>& journal, const std::string& type, const std::string& station = "") {
    int n = 0;
    for (const auto& l : journal) {
        journal::Record r;
        if (journal::parse(l, r) && r.fields[0] == type && (station.empty() || r.fields.back() == station)) ++n;
    }
    return n;
}

static Result run(const Scenario& sc) {
    Result res;
    TrafficConfig cfg;
    cfg.record_inputs = sc.record_inputs;
    if (sc.watchdog_ms >= 0) compat::watchdog(cfg, sc.watchdog_ms, sc.livelock_ms, 0);
    auto core = std::make_unique<Core>("lwfc-sim", 0, cfg);
    core->start(0);
    sim::Plant plant(core.get());
    plant.cell(kConveyor).arrivals = sc.conveyor_cases;
    for (const auto& [veh, node] : sc.start_at) plant.vehicle(vehicle_index(veh)).node = node_index(node);
    plant.hello(0);
    std::size_t next_op = 0;
    int gate = -1;
    for (int e = 0; e < E; ++e)
        if (guarded(kDoor, e)) gate = e;
    std::vector<int> last_zone(V, -1);
    std::uint64_t last_tick = 0;
    Ms last_progress = 0, last_move = 0;
    std::size_t journal_seen = 0;
    int last_done = 0;
    auto violate = [&](Ms now, const std::string& what) {
        if (!res.violations) res.first_violation = "t=" + std::to_string(now) + " " + what;
        ++res.violations;
    };
    const Geometry& g = geometry();
    auto trusted = [](const Traffic::Vehicle& v) { return v.synced && !v.breach; };
    for (Ms now = sim::kStepMs; now <= sc.end_ms; now += sim::kStepMs) {
        if (sc.restart_at >= 0 && now == sc.restart_at) {
            auto lines = plant.journal();
            core = std::make_unique<Core>("lwfc-sim", 0, cfg);
            int applied = core->start(now, &lines);
            CHECK(applied == int(lines.size()) && core->traffic().recovery_error().empty(),
                  "journal fully applied on restart: " << applied << "/" << lines.size() << " " << core->traffic().recovery_error());
            plant.attach(core.get());
            plant.hello(now);
        }
        if (sc.obstruct_from >= 0) plant.cell(kDoor).obstruction = now >= sc.obstruct_from && now < sc.obstruct_to;
        if (sc.silent_veh >= 0) plant.set_silent(sc.silent_veh, now >= sc.silent_from && now < sc.silent_to);
        while (next_op < sc.ops.size() && sc.ops[next_op].first <= now) {
            const std::string& line = sc.ops[next_op].second;
            std::string ack = plant.op(now, line);
            CHECK(ack.rfind("ACCEPTED", 0) == 0, sc.name << ": op accepted: " << line << " -> " << ack);
            if (line == "ESTOP") {
                bool all_stop = true;
                for (int i = 0; i < V; ++i) all_stop = all_stop && core->traffic().permit(i).motion == Motion::STOP;
                if (!all_stop) violate(now, "ESTOP did not set every permit to STOP");
            }
            ++next_op;
        }
        plant.step(now);
        if (sc.probe) sc.probe(now, *core, plant);

        // ---- invariants -------------------------------------------------------------------------------------------
        const Traffic& t = core->traffic();
        for (int i = 0; i < V; ++i)
            for (int j = i + 1; j < V; ++j) {
                const auto &vi = t.vehicle(i), &vj = t.vehicle(j);
                // Two trusted leases never conflict. Against an untrusted vehicle's zones (an injected breach, or its
                // re-sync after RESUME) only a STOPped trusted vehicle may hold a conflicting zone.
                if (!trusted(vi) && !trusted(vj)) continue;
                if (!trusted(vi) || !trusted(vj)) {
                    const int u = trusted(vi) ? i : j;
                    if (t.permit(u).motion == Motion::STOP) continue;
                }
                for (int zi : vi.zones)
                    for (int zj : vj.zones)
                        if (g.conflict(site::fleet[i].cls, zi, site::fleet[j].cls, zj))
                            violate(now, std::string("zone conflict ") + site::fleet[i].id + ":" + zone_name(zi) + " " +
                                             site::fleet[j].id + ":" + zone_name(zj));
            }
        // Every hold or stop carries a reason, and only a GO says GRANTED.
        for (int i = 0; i < V; ++i) {
            const Permit& pm = t.permit(i);
            if ((pm.motion == Motion::GO) != (pm.reason == "GRANTED") || pm.reason.empty())
                violate(now, std::string(site::fleet[i].id) + " " + name(pm.motion) + " with reason '" + pm.reason + "'");
        }
        bool gate_leased = false, approach_leased = false;
        for (int i = 0; i < V; ++i)
            for (int z : t.vehicle(i).zones)
                if (z >= N) {
                    gate_leased = gate_leased || guarded(kDoor, z - N);
                    approach_leased = approach_leased || guarded(kLift, z - N);
                }
        // A cell fault (or a cell process restart) under a guarded lease is the injected fault itself; the vehicles that
        // lease the guarded edge must hold, which the permit and separation checks cover.
        auto faulted = [&](int c) {
            CellState s = core->cell(c).state();
            return sc.tolerate_cell_faults && (plant.cell(c).fault || s == CellState::FAULT || s == CellState::UNKNOWN);
        };
        if (gate_leased && !faulted(kDoor) && (core->cell(kDoor).state() != CellState::OPEN_LOCKED || plant.cell(kDoor).pos < 1))
            violate(now, std::string("gate leased while door ") + name(core->cell(kDoor).state()));
        if (gate_leased && t.demand(kDoor).want == Want::CLOSE) violate(now, "door close demanded under a gate lease");
        if (approach_leased && !faulted(kLift) && (core->cell(kLift).state() != CellState::HOME_LOCKED || plant.cell(kLift).pos > 0))
            violate(now, std::string("lift approach leased while lift ") + name(core->cell(kLift).state()));
        int conveyor_node = site::destinations[site::cells[kConveyor].station].node;
        for (int i = 0; i < V; ++i) {
            const sim::VehiclePlant& p = plant.vehicle(i);
            const Permit& pm = t.permit(i);
            if (t.ticks() != last_tick && pm.task != TaskCmd::NONE && t.vehicle(i).zones == std::vector<int>{conveyor_node}) {
                CellState need = pm.task == TaskCmd::PICK ? CellState::STOPPED_LOADED : CellState::STOPPED_EMPTY;
                // (A cell restart injected in this step leaves the law UNKNOWN before traffic hears of it; the belt
                // itself must then still be stopped.)
                bool law_ok = core->cell(kConveyor).state() == need ||
                              (sc.tolerate_cell_faults && core->cell(kConveyor).state() == CellState::UNKNOWN && !plant.cell(kConveyor).running);
                if (t.cell_view(kConveyor).state != need || !law_ok)
                    violate(now, std::string("conveyor handle permit in ") + name(core->cell(kConveyor).state()));
            }
            int pz = plant.physical_zone(i);
            const auto& zones = t.vehicle(i).zones;
            // (A vehicle the scenario moves without a permit is outside its lease until the manager has observed it.)
            if (t.vehicle(i).synced && !t.vehicle(i).breach && std::find(zones.begin(), zones.end(), pz) == zones.end() &&
                !(sc.may_breach && sc.may_breach(i, "OUTSIDE_LEASE")))
                violate(now, std::string(site::fleet[i].id) + " outside its lease at " + zone_name(pz));
            if (t.vehicle(i).breach && !(sc.may_breach && sc.may_breach(i, t.vehicle(i).breach_reason)))
                violate(now, std::string(site::fleet[i].id) + " breach " + t.vehicle(i).breach_reason);
            if (pz == N + gate && last_zone[i] != pz) ++res.door_crossings;
            if (pz != last_zone[i]) last_move = now;
            last_zone[i] = pz;
            for (int j = i + 1; j < V; ++j) {
                const sim::VehiclePlant& q = plant.vehicle(j);
                double d = std::hypot(p.x - q.x, p.y - q.y), need = site::disc_radius_m[p.cls] + site::disc_radius_m[q.cls];
                res.min_separation = std::min(res.min_separation, d - need);
                if (d < need - 0.1) violate(now, std::string("disc overlap ") + site::fleet[i].id + " " + site::fleet[j].id);
            }
        }
        last_tick = t.ticks();
        int done = 0;
        bool assigned = false;
        for (const auto& o : t.orders()) {
            done += o.state == OrderState::DONE;
            assigned = assigned || o.state == OrderState::ASSIGNED;
        }
        if (done != last_done) { last_done = done; last_progress = now; }
        const auto& jl = plant.journal();
        for (; journal_seen < jl.size(); ++journal_seen)
            if (jl[journal_seen].find(" W PICKED ") != std::string::npos || jl[journal_seen].find(" W PLACED ") != std::string::npos)
                last_move = now;
        if (!assigned || t.estopped()) last_move = now;
        res.max_still = std::max(res.max_still, now - last_move);
        res.done = done;
        res.orders = int(t.orders().size());
        if (res.orders && done == res.orders && next_op == sc.ops.size() && t.lift_load() == 0 &&
            t.demand(kLift).want == Want::HOME && core->cell(kLift).state() == CellState::HOME_LOCKED) {
            res.all_done = true;
            res.done_ms = now;
            break;
        }
        res.max_gap = std::max(res.max_gap, now - last_progress);
        if (now - last_progress > sc.stall_ms) {
            violate(now, "no order completed for " + std::to_string(sc.stall_ms / 1000) + " s (deadlock?)");
            res.stalled = true;
            if (!sc.quiet) std::cout << t.fleet_text(now) << t.orders_text() << t.cells_text(now);
            break;
        }
    }
    for (int i = 0; i < V; ++i) {
        res.final_zone.push_back(plant.physical_zone(i));
        res.final_reason.push_back(core->traffic().permit(i).reason);
    }
    for (int i = 0; i < V; ++i) res.hard_stops += plant.vehicle(i).hard_stops;
    for (const auto& o : core->traffic().orders())
        if (o.veh >= 0) res.vehicles_used.insert(o.veh);
    res.journal = plant.journal();
    res.conveyor_picks = count_records(res.journal, "PICKED", "conveyor");
    res.lift_places = count_records(res.journal, "PLACED", "storage");
    res.lift_up = plant.cell(kLift).raised_total;
    res.drops = core->dropped();
    if (!res.all_done && !sc.quiet)
        std::cout << core->traffic().fleet_text(sc.end_ms) << core->traffic().orders_text() << core->traffic().cells_text(sc.end_ms);
    return res;
}

static Scenario shift_a() {
    Scenario s;
    s.name = "shift";
    s.conveyor_cases = {0, 45000};
    s.ops = {{0, "ORDER O01 packing shipping pallet"},  {1000, "ORDER O02 conveyor shipping case"},
             {2000, "ORDER O03 dispatch packing case"},  {3000, "ORDER O04 service dispatch none"},
             {5000, "ORDER O05 storage packing pallet"}, {30000, "ORDER O06 shipping storage case"},
             {40000, "ORDER O07 conveyor dispatch case"}, {60000, "ORDER O08 dispatch storage pallet"},
             {70000, "ORDER O09 dispatch shipping case"}, {80000, "CLOSE outbound_court"},
             {90000, "ORDER O10 storage conveyor case"},  {100000, "ORDER O11 dispatch service none"},
             {110000, "ORDER O12 shipping packing pallet"}, {130000, "ESTOP"},
             {135000, "RESUME"},                           {200000, "OPEN outbound_court"}};
    return s;
}

static void report(const Result& r, const std::string& name) {
    std::cout << name << ": orders " << r.done << "/" << r.orders << " done_ms " << r.done_ms << " violations " << r.violations
              << " door_crossings " << r.door_crossings << " conveyor_picks " << r.conveyor_picks << " lift_places "
              << r.lift_places << " lift_raised " << r.lift_up << " vehicles " << r.vehicles_used.size() << " min_disc_gap_m "
              << r.min_separation << " hard_stops " << r.hard_stops << " drops " << r.drops << " journal " << r.journal.size()
              << (r.first_violation.empty() ? "" : " first: " + r.first_violation) << std::endl;
}

static void test_shift() {
    Result a = run(shift_a());
    report(a, "shift");
    CHECK(a.all_done && a.orders == 12, "the registered 12-order shift completes");
    CHECK(a.violations == 0, "no invariant violation in the shift: " << a.first_violation);
    CHECK(a.vehicles_used.size() == 5, "all five vehicles served orders");
    CHECK(a.door_crossings >= 3, "at least three door crossings");
    CHECK(a.conveyor_picks == 2, "two conveyor pickups");
    CHECK(a.lift_places == 2 && a.lift_up == 2, "two lift deliveries raised");
    CHECK(count_records(a.journal, "TRUNCATE") + count_records(a.journal, "CLOSE") >= 1, "closure recorded");
    CHECK(a.drops == 0, "no frame dropped in the shift");
    Result b = run(shift_a());
    CHECK(a.journal == b.journal, "the shift is deterministic: identical journals (" << a.journal.size() << " lines)");
    std::ofstream("lwfc_shift_journal.txt") << [&] { std::string s; for (auto& l : a.journal) s += l + "\n"; return s; }();
}

static void test_recovery() {
    Scenario s = shift_a();
    s.name = "recovery";
    s.restart_at = 52000;
    Result r = run(s);
    report(r, "recovery");
    CHECK(r.all_done && r.orders == 12, "the shift completes after a traffic restart from the journal");
    CHECK(r.violations == 0, "no invariant violation across the restart: " << r.first_violation);
    CHECK(count_records(r.journal, "BOOT") == 2, "two incarnations booted");
    CHECK(count_records(r.journal, "DONE") == 12 && count_records(r.journal, "ASSIGN") == 12, "each order assigned and done exactly once");
    int resyncs = 0;
    for (const auto& l : r.journal) resyncs += l.find(" D RESYNC ") != std::string::npos;
    CHECK(resyncs == 2 * V, "every vehicle re-synced after the restart");
    // Torn tail: a truncated last record is ignored, earlier state is kept.
    auto lines = r.journal;
    lines.resize(40);
    lines.back() = lines.back().substr(0, lines.back().size() / 2);
    Traffic t;
    int applied = t.start(0, &lines);
    CHECK(applied == 39 && !t.recovery_error().empty(), "recovery stops at a torn record: " << applied << " " << t.recovery_error());
}

static Scenario random_stream(unsigned seed, bool conveyor_pickups, bool restart);

// Regression: the fault-base orders of results/lwfc/shift-f.json with a traffic restart. Without DETOUR_CANCEL a restart
// between 15.5 s and 28 s left FL1 waiting for CV1, whose eviction detour target (infeed) CV2 had meanwhile taken by
// returning home (22 of 111 restart times from 5 s to 60 s deadlocked; found by the host stand-in run of traffic-kill).
// Since idle vehicles yield a home that is another vehicle's stop (test_livelock_streams), CV2 no longer returns into
// the target and these six restarts complete without reaching DETOUR_CANCEL (a sweep of 111 restart times from 5 s to
// 60 s: 0 cancels, 0 failures). Random order stream 178 still takes a detour target (one DETOUR_CANCEL among the 360
// random streams in 7 streams, measured with this core), so it keeps the cancellation itself under test.
static void test_detour_target_taken() {
    int cancelled = 0;
    {
        Scenario s = random_stream(178, false, false);
        Result r = run(s);
        report(r, s.name + " (detour target taken)");
        int c = count_records(r.journal, "DETOUR_CANCEL");
        CHECK(c > 0 && r.all_done && r.violations == 0, "random stream 178 cancels a taken detour and completes: cancels " << c << ", "
                                                            << r.done << "/" << r.orders << " " << r.first_violation);
        cancelled += c;
    }
    for (Ms restart : {Ms(15500), Ms(18000), Ms(20500), Ms(23000), Ms(25500), Ms(28000)}) {
        Scenario s;
        s.name = "detour-target-taken";
        s.conveyor_cases = {0};
        s.ops = {{0, "ORDER F01 dispatch shipping case"}, {1000, "ORDER F02 conveyor dispatch case"},
                 {2000, "ORDER F03 packing shipping pallet"}, {3000, "ORDER F04 storage packing pallet"}};
        s.restart_at = restart;
        s.end_ms = 500000;
        Result r = run(s);
        CHECK(r.all_done && r.violations == 0, "fault-base orders complete after a restart at " << restart << " ms: " << r.done << "/"
                                                   << r.orders << " " << r.first_violation);
        cancelled += count_records(r.journal, "DETOUR_CANCEL");
    }
    CHECK(cancelled > 0, "a detour whose target was taken was cancelled at least once");
}

// An order stream at simulated times; one production case is scheduled per "conveyor ... case" pickup, 20 s apart.
static Scenario stream(const std::string& name, std::vector<std::pair<Ms, std::string>> ops, Ms end_ms = 1500000) {
    Scenario s;
    s.name = name;
    std::stable_sort(ops.begin(), ops.end(), [](const auto& a, const auto& b) { return a.first < b.first; });
    int picks = 0;
    for (const auto& op : ops) {
        std::istringstream in(op.second);
        std::string kind, id, from, to, load;
        in >> kind >> id >> from >> to >> load;
        picks += kind == "ORDER" && from == "conveyor" && load == "case";
    }
    for (int k = 0; k < picks; ++k) s.conveyor_cases.push_back(Ms(k) * 20000);
    s.ops = std::move(ops);
    s.end_ms = end_ms;
    return s;
}

// Regression (review of lwfc/host, safety finding 2): eviction/return livelocks found in random order streams with no
// fault. A vehicle waiting for the door lost its stop every cycle to the idle vehicle it had evicted, which returned
// home in the same tick (seed 53: 27 eviction/return pairs by 1500 s, 6/10 orders). Fixed by the one-tick corridor
// reservation of a vehicle that waits only for the door or the lift, and by idle vehicles yielding their home while it
// is another vehicle's stop.
static void test_livelock_streams() {
    std::vector<Scenario> cases = {
        stream("seed-53", {{3000, "ORDER R1 storage shipping case"}, {14000, "ORDER R2 storage shipping case"},
                           {32000, "ORDER R4 dispatch storage case"}, {45000, "ORDER R7 storage packing case"},
                           {59000, "ORDER R9 shipping packing case"}, {98000, "ORDER R5 packing shipping none"},
                           {103000, "ORDER R3 service dispatch none"}, {106000, "ORDER R8 dispatch packing none"},
                           {113000, "ORDER R6 dispatch shipping case"}, {117000, "ORDER R0 packing service none"}}),
        stream("seed-169", {{5000, "ORDER R0 shipping packing case"}, {11000, "ORDER R8 dispatch packing case"},
                            {19000, "ORDER R1 shipping storage case"}, {33000, "ORDER R12 dispatch storage case"},
                            {44000, "ORDER R4 dispatch packing case"}, {51000, "ORDER R2 storage packing case"},
                            {54000, "ORDER R9 dispatch service none"}, {57000, "ORDER R6 dispatch storage none"},
                            {72000, "ORDER R11 dispatch packing none"}, {73000, "ORDER R10 packing shipping pallet"},
                            {77000, "ORDER R3 packing dispatch none"}, {79000, "ORDER R7 dispatch service none"},
                            {118000, "ORDER R5 dispatch packing pallet"}}),
        stream("seed-1028", {{6000, "ORDER R2 storage packing none"}, {11000, "ORDER R0 conveyor dispatch none"},
                             {44000, "ORDER R8 shipping dispatch pallet"}, {45000, "ORDER R1 storage dispatch pallet"},
                             {45000, "ORDER R4 dispatch packing pallet"}, {51000, "ORDER R3 packing dispatch case"},
                             {68000, "ORDER R9 shipping packing pallet"}, {81000, "ORDER R6 dispatch packing pallet"},
                             {97000, "ORDER R7 shipping storage case"}, {107000, "ORDER R5 conveyor dispatch case"}}),
        stream("seed-1070", {{26000, "ORDER R1 conveyor packing none"}, {36000, "ORDER R2 storage shipping case"},
                             {40000, "ORDER R3 conveyor storage case"}, {47000, "ORDER R13 packing storage case"},
                             {51000, "ORDER R8 shipping storage pallet"}, {56000, "ORDER R7 conveyor packing none"},
                             {67000, "ORDER R5 conveyor storage none"}, {68000, "ORDER R12 shipping storage none"},
                             {70000, "ORDER R6 storage packing none"}, {85000, "ORDER R9 dispatch packing none"},
                             {92000, "ORDER R10 packing storage pallet"}, {92000, "ORDER R11 conveyor dispatch none"},
                             {109000, "ORDER R0 conveyor dispatch none"}, {110000, "ORDER R4 storage dispatch pallet"}}),
        stream("seed-1076", {{1000, "ORDER R8 storage dispatch pallet"}, {3000, "ORDER R9 dispatch shipping none"},
                             {13000, "ORDER R0 dispatch service none"}, {29000, "ORDER R3 service packing none"},
                             {43000, "ORDER R1 storage shipping pallet"}, {63000, "ORDER R2 storage dispatch case"},
                             {67000, "ORDER R5 service dispatch none"}, {82000, "ORDER R10 conveyor packing case"},
                             {98000, "ORDER R4 conveyor packing case"}, {101000, "ORDER R7 storage shipping case"},
                             {106000, "ORDER R6 conveyor storage none"}}),
    };
    for (const auto& s : cases) {
        Result r = run(s);
        report(r, s.name);
        int evictions = count_records(r.journal, "DETOUR");
        CHECK(r.all_done && r.violations == 0, s.name << ": the order stream completes: " << r.done << "/" << r.orders << " "
                                                     << r.first_violation);
        CHECK(evictions <= 2 * r.orders, s.name << ": detours stay bounded: " << evictions);
    }
}

// Random order streams (the review's generator: 8-16 orders between 0 and 120 s; mt19937 is specified by the C++
// standard, so every platform builds the same streams). No fault is injected; every stream must complete.
static Scenario random_stream(unsigned seed, bool conveyor_pickups, bool restart) {
    struct Combo { std::string from, to, load; };
    std::vector<Combo> combos;
    const char* loads[] = {"case", "pallet", "none"};
    for (int a = 0; a < S; ++a)
        for (int b = 0; b < S; ++b) {
            std::string fa = site::destinations[a].key, tb = site::destinations[b].key;
            if (a == b || (!conveyor_pickups && fa == "conveyor") || tb == "conveyor") continue;
            for (const char* l : loads) {
                LoadKind lk;
                parse_token(l, lk);
                bool any = false;
                for (int c = 0; c < kClasses; ++c) any = any || Traffic::compatible(c, a, b, lk);
                if (any) combos.push_back({fa, tb, l});
            }
        }
    std::mt19937 rng(seed);
    Scenario s;
    s.name = std::string(conveyor_pickups ? "random-conveyor-" : "random-") + (restart ? "restart-" : "") + std::to_string(seed);
    int orders = 8 + int(rng() % 9), picks = 0;
    for (int i = 0; i < orders; ++i) {
        const Combo& c = combos[rng() % combos.size()];
        Ms at = Ms(rng() % 120) * 1000;
        picks += c.from == "conveyor" && c.load == "case";
        s.ops.push_back({at, "ORDER R" + std::to_string(i) + " " + c.from + " " + c.to + " " + c.load});
    }
    std::stable_sort(s.ops.begin(), s.ops.end(), [](const auto& a, const auto& b) { return a.first < b.first; });
    for (int i = 0; i < picks; ++i) s.conveyor_cases.push_back(Ms(i) * 20000);
    if (restart) s.restart_at = 5000 + Ms(rng() % 110) * 1000;
    s.end_ms = 1500000;
    // Liveness, not throughput: the whole-route corridor rule serialises traffic, and a stream of many shipping orders
    // can go longer than the registered shift's 180 s without a completion (seeds 36, 37, 43 and 154 of this generator:
    // 195.8, 180.7, 184.4 and 190.3 s, all completing by 873 s). 300 s without any completion counts as a deadlock.
    s.stall_ms = 300000;
    return s;
}

static void test_random_streams() {
    struct Kind { unsigned seed0; int n; bool conveyor, restart; };
    int total = 0, complete = 0;
    Ms worst_gap = 0;
    std::string worst;
    // 3001..3100: no conveyor pickups with a traffic restart, a combination the suite did not run before the review of
    // lwfc/integrated (it holds seed 3007, the restart deadlock, and seed 3089, the door reversal, with its restart).
    for (const Kind& k : {Kind{1, 200, false, false}, Kind{1001, 100, true, false}, Kind{2001, 60, true, true}, Kind{3001, 100, false, true}}) {
        for (int j = 0; j < k.n; ++j) {
            Scenario s = random_stream(k.seed0 + unsigned(j), k.conveyor, k.restart);
            Result r = run(s);
            ++total;
            bool ok = r.all_done && r.violations == 0;
            complete += ok;
            if (r.max_gap > worst_gap) { worst_gap = r.max_gap; worst = s.name; }
            if (!ok) {
                report(r, s.name);
                for (const auto& op : s.ops) std::cout << "   op " << op.first << " " << op.second << std::endl;
            }
        }
    }
    std::cout << "random streams: " << complete << "/" << total << " complete without a violation; longest time without a "
              << "completion " << worst_gap << " ms (" << worst << ")" << std::endl;
    CHECK(complete == total, "every random order stream completes without a violation: " << complete << "/" << total);
}

// ---------------------------------------------------------------------------------------------------------------
// Chaos streams for the liveness campaign and its named regressions. Bits 1..64 are the generator of the review of
// release/rc1 (its scratch adv.cpp chaos_stream(), unchanged, so the review's seeds reproduce): 1 conveyor pickups,
// 2 a traffic restart (random_stream's), 4 aisle closures, 8 ESTOP/RESUME, 16 one vehicle silent (stale
// observations), 32 a door obstruction, 64 a late traffic restart. Bits added here, injected through the probe:
// 128 a cell fault input (door, lift or conveyor) for 1-4 s, then RESUME; 256 a cell process restart (a fresh law);
// 512 a vehicle moved without a permit to a free node, RESUME 5-15 s later; 1024 the same into another vehicle's lease,
// RESUME, and when the two still conflict an operator moves it to a free node and gives RESUME again; 2048 the same as
// 1024 but nobody clears the conflict; 4096 recovery stress: the progress watchdog fires after 3 s without motion
// (and 60 s without an order step) instead of 30 s and 300 s, so recovery mode runs most of the time.
enum ChaosBit : int { kConveyorBit = 1, kRestartBit = 2, kClosureBit = 4, kEstopBit = 8, kSilentBit = 16, kObstructBit = 32,
                      kLateRestartBit = 64, kCellFaultBit = 128, kCellRestartBit = 256, kBreachFreeBit = 512,
                      kBreachClearedBit = 1024, kBreachLeftBit = 2048, kRecoveryStressBit = 4096 };

struct ChaosLog {  // what the probe injected (for the report)
    int fault_cell = -1, restart_cell = -1, intruder = -1, other = -1, clears = 0;
    Ms breach_at = -1;
    bool breached = false, faulted = false, cell_restarted = false;
    std::string text;
};

// A node where vehicle b may be put without a permit: at least `gap` m of disc clearance from every other vehicle in
// the plant, and either free of every other vehicle's zones (free) or conflicting with a trusted vehicle's lease.
static int breach_target(const Core& core, sim::Plant& plant, int b, bool free, double gap, std::mt19937& rng, int* other) {
    const Traffic& t = core.traffic();
    const Geometry& g = geometry();
    std::vector<int> nodes;
    for (int n = 0; n < N; ++n) nodes.push_back(n);
    std::shuffle(nodes.begin(), nodes.end(), rng);
    for (int y : nodes) {
        if (y == plant.vehicle(b).node) continue;
        // Only a node this class could stand at: one with a route of sufficient width to its home (a forklift never
        // fits into the scout bay).
        adm::Answer a{};
        std::array<bool, E> open{};
        int home = site::destinations[site::fleet[b].home].node;
        if (y != home && !adm::route_to(y, home, site::fleet[b].cls, true, open, true, true, a)) continue;
        bool clear = true;
        int hit = -1;
        for (int o = 0; o < V && clear; ++o) {
            if (o == b) continue;
            const auto& op = plant.vehicle(o);
            double d = std::hypot(op.x - site::nodes[y].x, op.y - site::nodes[y].y);
            if (d < site::disc_radius_m[op.cls] + site::disc_radius_m[site::fleet[b].cls] + gap) clear = false;
            for (int w : t.vehicle(o).zones)
                if (g.conflict(site::fleet[b].cls, y, site::fleet[o].cls, w)) {
                    if (free || !t.vehicle(o).synced || t.vehicle(o).breach) clear = false;
                    else if (hit < 0) hit = o;
                }
        }
        if (!clear || (!free && hit < 0)) continue;
        if (other) *other = hit;
        return y;
    }
    return -1;
}

static void teleport(sim::Plant& plant, int b, int y) {
    auto& p = plant.vehicle(b);
    p.node = y;
    p.next = -1;
    p.dist = 0;
    p.v = 0;
    p.route.clear();
    p.version = 0;
    p.at = -1;
}

static Scenario chaos_stream(unsigned seed, int variant, std::shared_ptr<ChaosLog> log = nullptr) {
    Scenario s = random_stream(seed, (variant & 1) != 0, (variant & 2) != 0);
    std::mt19937 rng(seed * 2654435761u ^ unsigned(variant * 40503));
    if (variant & 4) {
        int n = 1 + int(rng() % 3);
        for (int k = 0; k < n; ++k) {
            int e = int(rng() % E);
            Ms t = Ms(rng() % 300) * 1000 + Ms(rng() % 50) * 20, d = Ms(10 + rng() % 50) * 1000;
            s.ops.push_back({t, std::string("CLOSE ") + site::edges[e].key});
            s.ops.push_back({t + d, std::string("OPEN ") + site::edges[e].key});
        }
    }
    if (variant & 8) {
        int n = 1 + int(rng() % 2);
        for (int k = 0; k < n; ++k) {
            Ms t = Ms(rng() % 300) * 1000 + Ms(rng() % 50) * 20;
            s.ops.push_back({t, "ESTOP"});
            s.ops.push_back({t + 2000 + Ms(rng() % 400) * 20, "RESUME"});
        }
    }
    if (variant & 16) {
        s.silent_veh = int(rng() % V);
        s.silent_from = Ms(rng() % 300) * 1000 + Ms(rng() % 50) * 20;
        s.silent_to = s.silent_from + 300 + Ms(rng() % 150) * 20;
    }
    if (variant & 32) {
        s.obstruct_from = Ms(rng() % 300) * 1000;
        s.obstruct_to = s.obstruct_from + 500 + Ms(rng() % 200) * 20;
    }
    if (variant & 64) s.restart_at = 20 * Ms(1 + rng() % 30000);
    std::stable_sort(s.ops.begin(), s.ops.end(), [](const auto& a, const auto& b) { return a.first < b.first; });
    s.name += "-v" + std::to_string(variant);
    s.stall_ms = 300000;
    if (variant & kRecoveryStressBit) {
        s.watchdog_ms = 3000;
        s.livelock_ms = 60000;
    }
    if (!(variant & ~127 & ~kRecoveryStressBit)) return s;

    // ---- probe injections (bits 128..2048) --------------------------------------------------------------------
    if (!log) log = std::make_shared<ChaosLog>();
    std::mt19937 prng(seed * 40503u ^ unsigned(variant) * 2654435761u);
    struct Plan {
        Ms fault_at = -1, fault_until = -1, fault_resume = -1, cell_restart_at = -1, breach_at = -1, resume_at = -1, clear_at = -1;
        int fault_cell = -1, restart_cell = -1, kind = 0, intruder = -1;
    };
    auto plan = std::make_shared<Plan>();
    if (variant & kCellFaultBit) {
        plan->fault_cell = int(prng() % C);
        plan->fault_at = 20 * Ms(500 + prng() % 12000);           // 10..250 s
        plan->fault_until = plan->fault_at + 20 * Ms(50 + prng() % 150);  // 1..4 s
        plan->fault_resume = plan->fault_until + 20 * Ms(25 + prng() % 125);
        s.tolerate_cell_faults = true;
    }
    if (variant & kCellRestartBit) {
        plan->restart_cell = int(prng() % C);
        plan->cell_restart_at = 20 * Ms(500 + prng() % 12000);
        s.tolerate_cell_faults = true;
    }
    plan->kind = variant & kBreachLeftBit ? 3 : variant & kBreachClearedBit ? 2 : variant & kBreachFreeBit ? 1 : 0;
    if (plan->kind) {
        plan->breach_at = 20 * Ms(500 + prng() % 12000);
        // The intruder may be breached for any reason. Another vehicle only for RESYNC_CONFLICT: after a traffic
        // restart the claims of the intruder and of the vehicle it stands against come in vehicle order, and the
        // manager cannot know which of the two moved without a permit.
        s.may_breach = [plan](int veh, const std::string& why) {
            return plan->intruder >= 0 && (veh == plan->intruder || why == "RESYNC_CONFLICT");
        };
    }
    auto rng2 = std::make_shared<std::mt19937>(prng());
    s.probe = [plan, log, rng2](Ms now, Core& core, sim::Plant& plant) {
        Plan& p = *plan;
        if (p.fault_cell >= 0) {
            if (now == p.fault_at) {
                plant.cell(p.fault_cell).fault = true;
                log->faulted = true;
                log->fault_cell = p.fault_cell;
                log->text += std::string(" fault ") + site::cells[p.fault_cell].name + "@" + std::to_string(now) + ".." + std::to_string(p.fault_until);
            }
            if (now == p.fault_until) plant.cell(p.fault_cell).fault = false;
            if (now == p.fault_resume) plant.op(now, "RESUME");
        }
        if (p.restart_cell >= 0 && now == p.cell_restart_at) {
            core.cell(p.restart_cell) = CellLaw(p.restart_cell);
            log->cell_restarted = true;
            log->restart_cell = p.restart_cell;
            log->text += std::string(" cell-restart ") + site::cells[p.restart_cell].name + "@" + std::to_string(now);
        }
        if (!p.kind) return;
        const Traffic& t = core.traffic();
        if (p.intruder < 0 && now >= p.breach_at && now < p.breach_at + 60000 && now % 100 == 40) {
            std::vector<int> order;
            for (int b = 0; b < V; ++b) order.push_back(b);
            std::shuffle(order.begin(), order.end(), *rng2);
            for (int b : order) {
                const auto& pv = plant.vehicle(b);
                const auto& tv = t.vehicle(b);
                if (pv.v != 0 || pv.next >= 0 || pv.handling != TaskCmd::NONE || !tv.synced || tv.breach || tv.zones.size() != 1) continue;
                int other = -1;
                int y = breach_target(core, plant, b, p.kind == 1, 1.5, *rng2, &other);
                if (y < 0) continue;
                teleport(plant, b, y);
                p.intruder = b;
                p.resume_at = now + 20 * Ms(250 + (*rng2)() % 500);  // 5..15 s
                log->breached = true;
                log->intruder = b;
                log->other = other;
                log->breach_at = now;
                log->text += std::string(" breach ") + site::fleet[b].id + "->" + site::nodes[y].key + "@" + std::to_string(now) +
                             (other >= 0 ? std::string(" into ") + site::fleet[other].id : std::string(""));
                break;
            }
            return;
        }
        if (p.intruder < 0) return;
        if (now == p.resume_at) {
            plant.op(now, "RESUME");
            p.clear_at = p.kind == 2 && log->clears < 3 ? now + 3000 : -1;
        }
        if (now == p.clear_at) {
            // Still in conflict (after a traffic restart the vehicle it stands against may be the breached one): the
            // operator moves the intruder to a free node, then gives RESUME.
            const auto& tv = t.vehicle(p.intruder);
            bool conflict = tv.breach || !tv.synced || tv.intruders;
            for (int o = 0; o < V; ++o) conflict = conflict || t.vehicle(o).breach || !t.vehicle(o).synced;
            if (conflict) {
                int y = breach_target(core, plant, p.intruder, true, 1.5, *rng2, nullptr);
                if (y >= 0) {
                    teleport(plant, p.intruder, y);
                    ++log->clears;
                    log->text += std::string(" cleared->") + site::nodes[y].key + "@" + std::to_string(now);
                }
                p.resume_at = now + 2000;
            }
            p.clear_at = -1;
        }
    };
    return s;
}

static int count_fields(const std::vector<std::string>& journal, const std::string& a, const std::string& b = "") {
    int n = 0;
    for (const auto& l : journal) {
        journal::Record r;
        if (journal::parse(l, r) && r.fields[0] == a && (b.empty() || (r.fields.size() > 1 && r.fields[1] == b))) ++n;
    }
    return n;
}

// A stream that ends without completing is documented when it ends in an occupancy conflict that nobody cleared: after
// the last RESUME the manager recorded OCCUPANCY_CONFLICT <x> <zone> <y> <zone> for a pair that includes the intruder,
// x holds STOP LEASE_BREACH:RESYNC_CONFLICT at the end, and x and y stand in conflicting zones in the plant. Only a
// RESUME ends a breach: a traffic restart restores it from its W BREACH record (review of lwfc/liveness, finding 1), so
// a restart after the conflict is no boundary. (Before that fix a restart forgot the breach, the boundary included the
// last BOOT, and after it the two re-synced in vehicle order and the second to claim was breached, whichever had moved
// without a permit: all 130 such streams of the first breach-left campaign.) Either vehicle of the pair may be x: a
// restart can still breach the second claimant of a pair whose conflict the journal does not record (leases are not
// journalled).
static bool documented_occupancy(const Result& r, const ChaosLog& log) {
    if (log.intruder < 0) return false;
    const Geometry& g = geometry();
    std::size_t last = 0;
    for (std::size_t k = 0; k < r.journal.size(); ++k)
        if (r.journal[k].find(" W RESUME ") != std::string::npos) last = k;
    for (std::size_t k = last; k < r.journal.size(); ++k) {
        journal::Record rec;
        if (!journal::parse(r.journal[k], rec) || rec.fields[0] != "OCCUPANCY_CONFLICT" || rec.fields.size() != 5) continue;
        const int x = vehicle_index(rec.fields[1]), y = vehicle_index(rec.fields[3]);
        if (x < 0 || y < 0 || (x != log.intruder && y != log.intruder)) continue;
        const int zx = r.final_zone[std::size_t(x)], zy = r.final_zone[std::size_t(y)];
        if (zx >= 0 && zy >= 0 && g.conflict(site::fleet[x].cls, zx, site::fleet[y].cls, zy) &&
            r.final_reason[std::size_t(x)] == "LEASE_BREACH:RESYNC_CONFLICT")
            return true;
    }
    return false;
}

// The liveness campaign: `test_lwfc --campaign <seed0> <count> <variant|-1|-2>`. Variant -1 draws each stream's
// variant from its seed (bits 1..1024; see chaos_stream), -2 the same with bit 2048 (a breach into a lease that nobody
// clears) as well. Every stream must complete, or end documented (bit 2048 only), with no safety violation. Prints one
// line per stream that did not complete and a summary line.
static int campaign(unsigned seed0, int count, int variant_arg) {
    int streams = 0, complete = 0, documented = 0, failed = 0, unsafe = 0, with_recovery = 0;
    long long rec_enter = 0, rec_stuck = 0, rec_hold = 0, rec_go = 0, rec_move = 0, evict_stuck = 0, cycle_stuck = 0, occupancy = 0,
              cancels = 0, resync_cuts = 0, truncates = 0, intruded = 0, hard_stops = 0, breaches = 0, faults = 0, cell_restarts = 0,
              restarts = 0, clears = 0, rec_no_motion = 0, rec_no_step = 0;
    std::map<int, int> per_bit;
    Ms worst_still = 0, worst_gap = 0, worst_still_done = 0;
    std::string worst_still_name, worst_gap_name, worst_still_done_name;
    double min_gap = 1e9;
    for (int j = 0; j < count; ++j) {
        const unsigned seed = seed0 + unsigned(j);
        int variant = variant_arg;
        if (variant < 0) { std::mt19937 v(seed ^ 0x5bd1e995u); variant = int(v() & (variant_arg == -2 ? 4095u : 2047u)); }
        auto log = std::make_shared<ChaosLog>();
        Scenario s = chaos_stream(seed, variant, log);
        s.stall_ms = 900000;
        s.end_ms = 4000000;
        s.quiet = true;
        Result r = run(s);
        ++streams;
        for (int b = 1; b <= 4096; b <<= 1) if (variant & b) ++per_bit[b];
        const int safety = r.violations - (r.stalled ? 1 : 0);
        const bool ok = r.all_done && r.violations == 0;
        const bool doc = !ok && safety == 0 && (variant & kBreachLeftBit) && documented_occupancy(r, *log);
        complete += ok;
        documented += doc;
        if (safety > 0) ++unsafe;
        rec_enter += count_fields(r.journal, "RECOVERY", "ENTER");
        int no_motion = 0, no_step = 0;
        for (const auto& l : r.journal) {
            no_motion += l.find(" D RECOVERY ENTER NO_MOTION ") != std::string::npos;
            no_step += l.find(" D RECOVERY ENTER NO_ORDER_STEP ") != std::string::npos;
        }
        rec_no_motion += no_motion;
        rec_no_step += no_step;
        if (ok && (no_motion || no_step))
            std::cout << "RECOVERED " << s.name << " no_motion " << no_motion << " no_order_step " << no_step << " done_ms " << r.done_ms
                      << " |" << log->text << std::endl;
        with_recovery += count_fields(r.journal, "RECOVERY", "ENTER") > 0;
        rec_stuck += count_fields(r.journal, "RECOVERY", "STUCK");
        rec_hold += count_fields(r.journal, "RECOVERY", "HOLD");
        rec_go += count_fields(r.journal, "RECOVERY", "GO");
        rec_move += count_fields(r.journal, "RECOVERY", "MOVE");
        evict_stuck += count_fields(r.journal, "EVICT_STUCK");
        cycle_stuck += count_fields(r.journal, "CYCLE_STUCK");
        occupancy += count_fields(r.journal, "OCCUPANCY_CONFLICT");
        cancels += count_fields(r.journal, "DETOUR_CANCEL");
        resync_cuts += count_fields(r.journal, "RESYNC_CUT");
        truncates += count_fields(r.journal, "TRUNCATE");
        intruded += count_fields(r.journal, "INTRUDED");
        restarts += count_fields(r.journal, "BOOT") - 1;
        hard_stops += r.hard_stops;
        breaches += log->breached;
        faults += log->faulted;
        cell_restarts += log->cell_restarted;
        clears += log->clears;
        min_gap = std::min(min_gap, r.min_separation);
        if (r.max_still > worst_still) { worst_still = r.max_still; worst_still_name = s.name; }
        if (ok && r.max_still > worst_still_done) { worst_still_done = r.max_still; worst_still_done_name = s.name; }
        if (r.max_gap > worst_gap) { worst_gap = r.max_gap; worst_gap_name = s.name; }
        if (!ok && !doc) ++failed;
        if (!ok) {
            std::cout << (doc ? "DOCUMENTED " : "FAILED ") << s.name << " orders " << r.done << "/" << r.orders << " violations "
                      << r.violations << " stalled " << r.stalled << " max_still " << r.max_still << " first: " << r.first_violation
                      << " |" << log->text << " | reasons";
            for (int i = 0; i < V; ++i) std::cout << " " << site::fleet[i].id << ":" << r.final_reason[std::size_t(i)];
            std::cout << std::endl;
        }
    }
    std::cout << "CAMPAIGN seed0=" << seed0 << " count=" << count << " variant=" << variant_arg << " streams=" << streams
              << " complete=" << complete << " documented=" << documented << " failed=" << failed << " unsafe_streams=" << unsafe
              << " max_still_ms=" << worst_still << " max_still_stream=" << worst_still_name << " max_still_completed_ms=" << worst_still_done
              << " max_still_completed_stream=" << worst_still_done_name << " max_no_completion_ms=" << worst_gap
              << " max_no_completion_stream=" << worst_gap_name << " min_disc_gap_m=" << min_gap << " hard_stops=" << hard_stops
              << " streams_with_recovery=" << with_recovery << " recovery_enter=" << rec_enter << " recovery_enter_no_motion=" << rec_no_motion
              << " recovery_enter_no_order_step=" << rec_no_step << " recovery_go=" << rec_go
              << " recovery_move=" << rec_move << " recovery_stuck=" << rec_stuck << " recovery_hold=" << rec_hold
              << " evict_stuck=" << evict_stuck << " cycle_stuck=" << cycle_stuck << " occupancy_conflict=" << occupancy
              << " detour_cancel=" << cancels << " resync_cut=" << resync_cuts << " truncate=" << truncates << " intruded=" << intruded
              << " traffic_restarts=" << restarts << " breaches=" << breaches << " cleared=" << clears << " cell_faults=" << faults
              << " cell_restarts=" << cell_restarts;
    for (const auto& [bit, n] : per_bit) std::cout << " bit" << bit << "=" << n;
    std::cout << std::endl;
    return failed || unsafe ? 1 : 0;
}

// Regression (safety finding 4): a drop at conveyor_b while a production case waits at the pick point. The drop used to
// demand STOP_PLACE forever while the idle carrier at the station was evicted and came back every ~50 s. Now the drop
// first asks for one index run, then waits with CONVEYOR_LOADED (no eviction) until a pickup has taken the case.
static void test_conveyor_drop() {
    int cv1 = vehicle_index("CV1");
    std::string reason_at_150s;
    Scenario a = stream("conveyor-drop-loaded", {{0, "ORDER A dispatch conveyor case"}}, 200000);
    a.conveyor_cases = {0};
    a.probe = [&](Ms now, Core& core, sim::Plant&) {
        if (now == 150000) reason_at_150s = core.traffic().permit(cv1).reason;
    };
    Result r = run(a);
    report(r, a.name);
    CHECK(!r.all_done && r.done == 0, "a drop cannot complete while a production case occupies the belt");
    CHECK(reason_at_150s == "CONVEYOR_LOADED", "the drop vehicle holds with CONVEYOR_LOADED: " << reason_at_150s);
    CHECK(count_records(r.journal, "DETOUR") <= 1, "no eviction churn while the belt is loaded: " << count_records(r.journal, "DETOUR"));
    int loaded = 0;
    for (const auto& l : r.journal) loaded += l.find(" D CONVEYOR LOADED ") != std::string::npos;
    CHECK(loaded == 1, "the loaded belt is recorded once: " << loaded);

    Scenario b = stream("conveyor-drop-then-pickup", {{0, "ORDER A dispatch conveyor case"}, {60000, "ORDER B conveyor shipping case"}});
    b.conveyor_cases = {0};
    Result q = run(b);
    report(q, b.name);
    CHECK(q.all_done && q.violations == 0, "the drop completes after a pickup has taken the production case: " << q.first_violation);
    CHECK(count_records(q.journal, "DETOUR") <= 4, "evictions stay bounded: " << count_records(q.journal, "DETOUR"));

    Scenario c = stream("conveyor-drop-empty", {{0, "ORDER A dispatch conveyor case"}}, 200000);
    Result e = run(c);
    CHECK(e.all_done && e.violations == 0, "a drop on an empty belt completes: " << e.first_violation);
}

// Regression (safety finding 1): after a lease breach the vehicle's real position was not protected, so another vehicle
// was granted a corridor through it (minimum disc gap -1.46 m). SC1 is put at e_turn without a permit; CV1's order
// needs e_turn. CV1 must never lease a zone that conflicts with SC1's observed position until SC1 has re-synced.
static void test_breach_protects_position() {
    TrafficConfig cfg;
    Core core("lwfc-sim", 0, cfg);
    core.start(0);
    sim::Plant plant(&core);
    plant.hello(0);
    int sc1 = vehicle_index("SC1"), cv1 = vehicle_index("CV1"), e_turn = node_index("e_turn");
    const Geometry& g = geometry();
    bool breached = false, conflict = false, done = false;
    double min_gap = 1e9;
    for (Ms now = 20; now <= 120000 && !done; now += 20) {
        if (now == 2000) {
            auto& p = plant.vehicle(sc1);
            p.node = e_turn;
            p.next = -1;
            p.dist = 0;
            p.v = 0;
        }
        if (now == 3000) plant.op(now, "ORDER T1 dispatch shipping case");
        if (now == 20000) plant.op(now, "RESUME");
        plant.step(now);
        const Traffic& t = core.traffic();
        breached = breached || t.vehicle(sc1).breach;
        if (!t.vehicle(sc1).synced || t.vehicle(sc1).breach)
            for (int w : t.vehicle(cv1).zones)
                conflict = conflict || g.conflict(site::fleet[cv1].cls, w, site::fleet[sc1].cls, e_turn);
        const auto &a = plant.vehicle(cv1), &b = plant.vehicle(sc1);
        min_gap = std::min(min_gap, std::hypot(a.x - b.x, a.y - b.y) - site::disc_radius_m[a.cls] - site::disc_radius_m[b.cls]);
        done = !t.orders().empty() && t.orders()[0].state == OrderState::DONE;
    }
    CHECK(breached, "SC1 moved without a permit is a lease breach");
    CHECK(!conflict, "no corridor is granted through the position of a breached or re-syncing vehicle");
    CHECK(min_gap >= -0.1, "the vehicles never overlap: min disc gap " << min_gap);
    CHECK(done, "after RESUME SC1 re-syncs where it is and the order completes");
}

// Regression (review of lwfc/integrated, finding 2): a breach INTO a corridor granted earlier. CV1 drives under GO on
// outbound_approach e_turn ef_gate ship; SC1 is then put, stationary, at a node of that corridor. The breach blocked
// only new grants, so CV1 kept its GO and drove into SC1 (minimum disc gap -1.46 m). Now, in the observation that
// records the breach, every lease that conflicts with SC1's observed position is cut before it (or the holder gets
// STOP when its own position conflicts), and the holder is held until SC1 has re-synced after RESUME.
static void test_breach_into_lease() {
    Core core("lwfc-sim", 0, TrafficConfig{});
    core.start(0);
    sim::Plant plant(&core);
    plant.hello(0);
    const int sc1 = vehicle_index("SC1"), cv1 = vehicle_index("CV1");
    const Geometry& g = geometry();
    Ms injected = -1, breached = -1;
    int target = -1, conflicts = 0;
    double min_gap = 1e9;
    bool done = false;
    std::string cv1_at_breach, first_conflict;
    for (Ms now = 20; now <= 200000 && !done; now += 20) {
        const Traffic& t = core.traffic();
        if (now == 1000) plant.op(now, "ORDER T1 dispatch shipping case");
        if (injected < 0 && t.permit(cv1).motion == Motion::GO && plant.vehicle(cv1).v > 0.5 && t.vehicle(cv1).zones.size() >= 3) {
            const auto& z = t.vehicle(cv1).zones;
            for (std::size_t k = 2; k < z.size() && target < 0; ++k)
                if (z[k] < N) target = z[k];
            if (target >= 0) {
                auto& p = plant.vehicle(sc1);
                p.node = target;
                p.next = -1;
                p.dist = 0;
                p.v = 0;
                injected = now;
            }
        }
        if (breached >= 0 && now == breached + 10000) plant.op(now, "RESUME");
        plant.step(now);
        const auto& b = t.vehicle(sc1);
        if (b.breach) {
            if (breached < 0) { breached = now; cv1_at_breach = t.permit(cv1).reason; }
            std::vector<int> at = b.edge < 0 ? std::vector<int>{b.node} : std::vector<int>{N + b.edge, b.node, other_end(b.edge, b.node)};
            for (int u = 0; u < V; ++u) {
                if (u == sc1 || t.permit(u).motion == Motion::STOP) continue;
                for (int w : t.vehicle(u).zones)
                    for (int a : at)
                        if (g.conflict(site::fleet[u].cls, w, site::fleet[sc1].cls, a)) {
                            if (!conflicts++) first_conflict = "t=" + std::to_string(now) + " " + site::fleet[u].id + " " +
                                                               name(t.permit(u).motion) + " leases " + zone_name(w);
                        }
            }
        }
        const auto &pa = plant.vehicle(cv1), &pb = plant.vehicle(sc1);
        min_gap = std::min(min_gap, std::hypot(pa.x - pb.x, pa.y - pb.y) - site::disc_radius_m[pa.cls] - site::disc_radius_m[pb.cls]);
        done = !t.orders().empty() && t.orders()[0].state == OrderState::DONE;
    }
    std::cout << "breach-into-lease: SC1 put at " << (target >= 0 ? site::nodes[target].key : "-") << " at " << injected
              << " ms, breach at " << breached << " ms, CV1 then " << cv1_at_breach << "; min disc gap " << min_gap << " m; INTRUDED "
              << count_records(plant.journal(), "INTRUDED") << ", INTRUSION_CLEAR " << count_records(plant.journal(), "INTRUSION_CLEAR")
              << std::endl;
    CHECK(injected >= 0 && breached >= injected, "SC1 put inside CV1's GO corridor is a lease breach");
    CHECK(cv1_at_breach == "ZONE_INTRUDED:SC1", "CV1 is held in the same observation that records the breach: " << cv1_at_breach);
    CHECK(conflicts == 0, "while SC1 is breached only a STOP permit may lease a zone conflicting with its observed position: "
                              << conflicts << " " << first_conflict);
    CHECK(min_gap >= -0.1, "the vehicles never overlap: min disc gap " << min_gap);
    CHECK(count_records(plant.journal(), "INTRUDED") >= 1 && count_records(plant.journal(), "INTRUSION_CLEAR") >= 1,
          "the intrusion and its end are recorded");
    CHECK(done, "after RESUME SC1 re-syncs, CV1 is released and the order completes");
}

// Regression (review of lwfc/integrated, finding 3): after a traffic restart a wait-for cycle between vehicles that all
// have orders deadlocked for good. In random stream 3007 (no conveyor pickups, restart at 102 s) CV2 at ship waits for
// FL2 at outbound and FL2 for CV2; CV2 (the lowest id) had no parking node, so detour() gave up silently and the stream
// ended at 4/13 orders. Now every member of the cycle is tried. The stream without its restart completed before too.
// A cycle that no member can leave is reported with D CYCLE_STUCK and HOLD CYCLE_STUCK:<veh>, and resolves when the
// aisles reopen. Here CV2 at ship and FL2 at outbound want each other's node; shipping_east, outbound_west and
// outbound_court (too narrow for a forklift anyway) are closed, so neither has anywhere to go until 30 s.
static void test_restart_cycle() {
    {
        Scenario s = random_stream(3007, false, true);
        Result r = run(s);
        report(r, s.name + " (restart " + std::to_string(s.restart_at) + ")");
        int cycles = 0;
        for (const auto& l : r.journal) cycles += l.find(" D DETOUR ") != std::string::npos && l.find(" CYCLE ") != std::string::npos;
        CHECK(s.restart_at == 102000 && r.all_done && r.violations == 0,
              "random stream 3007 completes across its restart at 102 s: " << r.done << "/" << r.orders << " " << r.first_violation);
        CHECK(cycles >= 1, "its wait-for cycle is broken by a detour: " << cycles);
    }
    Scenario s;
    s.name = "cycle-stuck";
    s.start_at = {{"CV2", "ship"}, {"FL2", "outbound"}, {"CV1", "infeed"}};
    s.ops = {{0, "CLOSE shipping_east"}, {0, "CLOSE outbound_west"}, {0, "CLOSE outbound_court"},
             {0, "ORDER A shipping dispatch none"}, {0, "ORDER B dispatch shipping none"},
             {30000, "OPEN shipping_east"}, {30000, "OPEN outbound_west"}, {30000, "OPEN outbound_court"}};
    s.end_ms = 300000;
    std::string cv2_reason, fl2_reason;
    s.probe = [&](Ms now, Core& core, sim::Plant&) {
        if (now == 20000) {
            cv2_reason = core.traffic().permit(vehicle_index("CV2")).reason;
            fl2_reason = core.traffic().permit(vehicle_index("FL2")).reason;
        }
    };
    Result r = run(s);
    report(r, s.name);
    int stuck = count_records(r.journal, "CYCLE_STUCK"), cycles = 0;
    for (const auto& l : r.journal) cycles += l.find(" D DETOUR ") != std::string::npos && l.find(" CYCLE ") != std::string::npos;
    CHECK(cv2_reason == "CYCLE_STUCK:FL2" && fl2_reason == "CYCLE_STUCK:CV2",
          "a cycle no member can leave holds with CYCLE_STUCK: " << cv2_reason << " " << fl2_reason);
    CHECK(stuck == 1, "the stuck cycle is recorded once while it lasts: " << stuck);
    CHECK(cycles >= 1 && r.all_done && r.violations == 0,
          "after the aisles reopen a member detours and both orders complete: " << r.done << "/" << r.orders << " " << r.first_violation);
}

// Regression (review of lwfc/integrated, finding 1): random stream 3089 (no conveyor pickups, no restart). Traffic
// demanded CLOSE after 3 s idle and OPEN again 40 ms later; door_f locked open on the reading taken before the plant
// executed the CLOSE, CV2 got GO on ef_gate with the door at 0.98 and closing, the door then faulted and the stream
// ended at 0/10 orders with 14100 samples of a gate lease under a door that was not fully open.
static void test_door_reversal_stream() {
    Scenario s = random_stream(3089, false, false);
    Result r = run(s);
    report(r, s.name);
    CHECK(r.all_done && r.violations == 0, "random stream 3089 completes with no gate lease under a moving door: " << r.done << "/"
                                               << r.orders << " " << r.first_violation);
}

// Regression (safety finding 3): a second UDP sender that knew the run id paired with HELLO and moved CV1's lease with a
// false VOBS. Now the HELLO is refused while the paired plant is heard from, and CV1's lease is unchanged.
static void test_second_sender() {
    Core core("lwfc-sim", 0);
    core.start(0);
    sim::Plant plant(&core);
    plant.hello(0);
    int cv1 = vehicle_index("CV1");
    bool tried = false;
    for (Ms now = 20; now <= 30000 && !tried; now += 20) {
        if (now == 1000) plant.op(now, "ORDER T1 dispatch shipping case");
        plant.step(now);
        const Traffic& t = core.traffic();
        if (t.vehicle(cv1).zones.size() > 3 && t.permit(cv1).motion == Motion::GO) {
            auto before = t.vehicle(cv1).zones;
            auto ready = core.handle(now, std::string("LWFC1 HELLO lwfc-sim ") + site::site_sha256_16, "intruder");
            auto r = core.handle(now, "LWFC1 VOBS lwfc-sim 999999 CV1 ship - 0 46.3 1.5 0 0 case MOVING", "intruder");
            CHECK(ready.empty() && r.empty(), "the second sender gets neither READY nor VCMD");
            CHECK(t.vehicle(cv1).zones == before && !t.vehicle(cv1).breach, "CV1's lease is unchanged");
            CHECK(core.drops().count("FOREIGN_SENDER") && core.drops().at("FOREIGN_SENDER") == 1 && core.drops().count("UNPAIRED") && core.drops().at("UNPAIRED") == 1, "drops counted by reason");
            tried = true;
        }
    }
    CHECK(tried, "the spoof was attempted under a GO");
}

static void test_replay() {
    for (Ms restart : {Ms(-1), Ms(52000)}) {
        Scenario s = shift_a();
        s.name = restart < 0 ? "replay" : "replay-restart";
        s.record_inputs = true;
        s.restart_at = restart;
        Result r = run(s);
        report(r, s.name);
        CHECK(r.all_done && r.violations == 0, s.name << ": shift with input records completes: " << r.first_violation);
        ReplayResult rr = replay(r.journal);
        std::cout << s.name << ": incarnations " << rr.incarnations << " inputs " << rr.inputs << " compared " << rr.compared
                  << " mismatches " << rr.mismatches << " unrecorded " << rr.unrecorded << std::endl;
        CHECK(rr.ok() && rr.compared == r.journal.size() && rr.unrecorded == 0 && !rr.torn_tail,
              s.name << ": every recorded record reproduced bit for bit: " << rr.first_mismatch);
        CHECK(rr.incarnations == (restart < 0 ? 1 : 2), s.name << ": incarnations replayed");
        // A recorded decision that this build would not make is found (the altered line keeps a valid checksum).
        auto altered = r.journal;
        for (auto& l : altered) {
            journal::Record rec;
            if (journal::parse(l, rec) && rec.cls == 'D' && rec.fields[0] == "PERMIT" && rec.fields[2] == "GO") {
                rec.fields[2] = "HOLD";
                l = journal::format(rec);
                break;
            }
        }
        ReplayResult bad = replay(altered);
        CHECK(bad.mismatches == 1, s.name << ": one altered decision detected, mismatches " << bad.mismatches);
    }
}

static void test_obstruction() {
    Scenario s;
    s.name = "obstruction";
    s.ops = {{0, "ORDER X1 dispatch shipping case"}};
    // CV1 crosses at once; the door starts closing 3 s after the gate lease ends. Obstruct while it closes.
    Ms closing_seen = -1, jam_seen = -1, closed_after = -1;
    s.probe = [&](Ms now, Core& core, sim::Plant& plant) {
        CellState st = core.cell(kDoor).state();
        if (st == CellState::CLOSING && closing_seen < 0) closing_seen = now;
        if (st == CellState::JAM_HOLD && jam_seen < 0) jam_seen = now;
        if (jam_seen >= 0 && st == CellState::CLOSED && closed_after < 0) closed_after = now;
        if (closing_seen >= 0 && jam_seen < 0 && now >= closing_seen + 500) plant.cell(kDoor).obstruction = true;
        if (jam_seen >= 0 && now >= jam_seen + 2000) plant.cell(kDoor).obstruction = false;
    };
    s.ops.push_back({40000, "ORDER X2 shipping dispatch case"});
    s.end_ms = 120000;
    Result r = run(s);
    report(r, "obstruction");
    CHECK(closing_seen >= 0 && jam_seen > closing_seen, "obstruction during CLOSING entered JAM_HOLD");
    CHECK(closed_after > jam_seen + 2000 + 3000 - 40, "door closed only after the obstruction cleared for 3 s");
    CHECK(r.all_done && r.violations == 0, "crossings before and after the jam complete: " << r.first_violation);
}

static void test_door_fault() {
    Scenario s;
    s.name = "door-fault";
    s.ops = {{0, "ORDER F1 dispatch shipping case"}};
    s.tolerate_cell_faults = true;
    s.end_ms = 120000;
    Ms injected = -1, held = -1;
    bool moving_in_gate_while_faulted = false;
    int cv1 = vehicle_index("CV1"), gate = edge_index("ef_gate");
    s.probe = [&](Ms now, Core& core, sim::Plant& plant) {
        const auto& zones = core.traffic().vehicle(cv1).zones;
        bool in_gate = std::find(zones.begin(), zones.end(), N + gate) != zones.end();
        if (injected < 0 && in_gate && plant.vehicle(cv1).v > 0.3) { plant.cell(kDoor).fault = true; injected = now; }
        if (injected >= 0 && held < 0 && core.traffic().permit(cv1).reason == "DOOR_NOT_OPEN") held = now;
        if (injected >= 0 && held >= 0 && now > held + 1500 && plant.vehicle(cv1).v > 0 && core.cell(kDoor).state() == CellState::FAULT)
            moving_in_gate_while_faulted = true;
        if (injected >= 0 && now == injected + 3000) plant.cell(kDoor).fault = false;
        if (injected >= 0 && now == injected + 3500) plant.op(now, "RESUME");
    };
    Result r = run(s);
    report(r, "door-fault");
    CHECK(injected >= 0 && held >= injected && held - injected <= 200,
          "a door fault under a gate lease holds the crossing vehicle within one observation and tick: " << held - injected << " ms");
    CHECK(!moving_in_gate_while_faulted, "the vehicle came to rest while the door was faulted");
    CHECK(r.all_done && r.violations == 0, "the crossing completes after RESUME clears the latched fault: " << r.first_violation);
}

static void test_estop_and_stale() {
    Scenario s;
    s.name = "estop";
    s.ops = {{0, "ORDER E1 packing shipping pallet"}, {500, "ORDER E2 conveyor shipping case"}, {8000, "ESTOP"}};
    s.conveyor_cases = {0};
    bool checked = false, stopped = false;
    s.probe = [&](Ms now, Core& core, sim::Plant& plant) {
        if (now == 8000 + 40) {
            bool all = true;
            for (int i = 0; i < V; ++i) all = all && core.traffic().permit(i).motion == Motion::STOP;
            CHECK(all, "every permit STOP within one tick of ESTOP");
            checked = true;
        }
        if (now == 8000 + 2000) {
            bool still = true;
            for (int i = 0; i < V; ++i) still = still && plant.vehicle(i).v == 0;
            stopped = still;
        }
    };
    s.ops.push_back({12000, "RESUME"});
    Result r = run(s);
    report(r, "estop");
    CHECK(checked && stopped, "ESTOP checked and every vehicle stationary 2 s later");
    CHECK(r.all_done && r.violations == 0, "orders complete after RESUME: " << r.first_violation);

    Scenario st;
    st.name = "stale";
    st.ops = {{0, "ORDER S1 packing shipping pallet"}, {0, "ORDER S2 dispatch packing case"}};
    st.silent_veh = vehicle_index("FL1");
    st.silent_from = 6000;
    st.silent_to = 7000;
    bool held = false, others = false;
    st.probe = [&](Ms now, Core& core, sim::Plant&) {
        if (now == 6600) {
            held = core.traffic().permit(st.silent_veh).reason == "STALE_OBS";
            others = core.traffic().permit(vehicle_index("CV1")).reason != "STALE_OBS";
        }
    };
    Result q = run(st);
    report(q, "stale");
    CHECK(held && others, "a silent vehicle is held with STALE_OBS while the others are not");
    CHECK(q.all_done && q.violations == 0, "orders complete after the observations resume: " << q.first_violation);
}

static void test_ops_and_forgery() {
    Core core("run-x", 0);
    core.start(0);
    auto send = [&](const std::string& s, const std::string& who = "a") { return core.handle(10, s, who); };
    CHECK(send("LWFC1 VOBS run-x 1 CV1 outbound - 0 39.6 1.5 0 0 - IDLE").empty(), "unpaired sender dropped");
    CHECK(send("LWFC1 HELLO run-x 0000000000000000").empty(), "wrong site rejected");
    CHECK(send("LWFC1 HELLO run-y 3a60e281ecc19627").empty(), "unknown run rejected");
    auto ready = send("LWFC1 HELLO run-x 3a60e281ecc19627");
    CHECK(ready.size() == 1 && ready[0] == "LWFC1 READY run-x 0", "pairing answered");
    CHECK(send("LWFC1 VOBS run-x 5 CV1 outbound - 0 39.6 1.5 0 0 - IDLE").size() == 1, "paired VOBS answered");
    CHECK(send("LWFC1 VOBS run-x 5 CV1 outbound - 0 39.6 1.5 0 0 - IDLE").empty(), "replayed sequence dropped");
    CHECK(send("LWFC1 VOBS run-x 6 CV1 outbound - 0 39.6 1.5 0 0 - IDLE", "b").empty(), "forged sender dropped");
    CHECK(send("LWFC1 VCMD run-x 7 CV1 GO ship 1.15 300 GRANTED 1 NONE").empty(), "guest-to-host frame from the host dropped");
    auto op = [&](const std::string& l, std::uint64_t seq) { return send("LWFC1 OP run-x " + std::to_string(seq) + " " + l); };
    CHECK(op("ORDER A storage packing pallet", 10) == std::vector<std::string>{"LWFC1 OPACK run-x 10 ACCEPTED QUEUED"}, "order accepted");
    CHECK(op("ORDER A storage packing pallet", 11) == std::vector<std::string>{"LWFC1 OPACK run-x 11 REJECTED DUPLICATE_ID"}, "duplicate id");
    CHECK(op("ORDER B service shipping case", 12) == std::vector<std::string>{"LWFC1 OPACK run-x 12 REJECTED INCOMPATIBLE"}, "incompatible");
    CHECK(op("ORDER C conveyor conveyor case", 13) == std::vector<std::string>{"LWFC1 OPACK run-x 13 REJECTED SAME_STATION"}, "same station");
    CHECK(op("ORDER D conveyor packing pallet", 14) == std::vector<std::string>{"LWFC1 OPACK run-x 14 REJECTED INCOMPATIBLE"}, "no forklift at conveyor");
    CHECK(core.drops().at("UNPAIRED") == 2 && core.drops().at("SEQUENCE") == 1 && core.drops().at("WRONG_SITE") == 1 &&
              core.drops().at("UNKNOWN_RUN") == 1 && core.drops().at("WRONG_DIRECTION") == 1,
          "drops counted by reason");
    CHECK(send("LWFC1 HELLO run-x 3a60e281ecc19627", "b").empty() && core.drops().count("FOREIGN_SENDER") && core.drops().at("FOREIGN_SENDER") == 1,
          "a second sender cannot pair while the plant is heard from");
    CHECK(core.handle(3000, "LWFC1 HELLO run-x 3a60e281ecc19627", "b").size() == 1 && core.pairing().takeovers() == 1,
          "a plant on a new socket pairs once the old one has been silent for 2 s");

    // A plant that moves a vehicle without a permit is stopped with a lease breach.
    Core c2("run-z", 0);
    c2.start(0);
    c2.handle(0, "LWFC1 HELLO run-z 3a60e281ecc19627", "p");
    std::uint64_t seq = 0;
    for (Ms t = 0; t <= 200; t += 100) {
        for (int i = 0; i < V; ++i) {
            const site::Node& n = site::nodes[site::destinations[site::fleet[i].home].node];
            c2.handle(t, "LWFC1 VOBS run-z " + std::to_string(++seq) + " " + site::fleet[i].id + " " + n.key + " - 0 " +
                             proto::detail::num(n.x, 3) + " " + proto::detail::num(n.y, 3) + " 0 0 - IDLE", "p");
        }
        c2.poll(t);
    }
    CHECK(c2.traffic().all_synced(), "fleet synced after two fresh observations");
    c2.handle(250, "LWFC1 VOBS run-z " + std::to_string(++seq) + " CV1 outbound outbound_approach 0.3 40.05 1.5 0 0.5 - MOVING", "p");
    CHECK(c2.traffic().permit(0).motion == Motion::STOP && c2.traffic().permit(0).reason == "LEASE_BREACH:OUTSIDE_LEASE",
          "unpermitted motion is a lease breach: " << c2.traffic().permit(0).reason);
}

// ---------------------------------------------------------------------------------------------------------------
// Regressions of the review of release/rc1 (the seeds and cases of its scratch adv.cpp; chaos_stream() reproduces its
// streams). Each one deadlocked or breached an obeying vehicle with the core of 68bddd6.
static void test_review_rc1_streams() {
    struct Case { unsigned seed; int variant; const char* finding; const char* record; };
    const Case cases[] = {
        {20588, 0, "1, a detour whose route is blocked (no fault)", "DETOUR_CANCEL"},
        {20624, 0, "1, a detour whose route is blocked (no fault)", "DETOUR_CANCEL"},
        {30906, 1, "1, a detour whose route is blocked (conveyor pickups, no fault)", "DETOUR_CANCEL"},
        {62189, 65, "4, an idle evictee boxed in at store (late restart)", "EVICT_STUCK"},
        {61688, 64, "4, an idle evictee boxed in at store (late restart)", "EVICT_STUCK"},
        {51131, 3, "5, the conveyor turn after a restart", ""},
        {62927, 65, "5, a wait-for cycle through the conveyor turn (late restart)", ""},
    };
    for (const Case& c : cases) {
        Scenario s = chaos_stream(c.seed, c.variant);
        Result r = run(s);
        report(r, s.name);
        CHECK(r.all_done && r.violations == 0, s.name << " (finding " << c.finding << ") completes: " << r.done << "/" << r.orders << " "
                                                      << r.first_violation);
        if (*c.record) CHECK(count_records(r.journal, c.record) >= 1, s.name << " records " << c.record);
        CHECK(count_records(r.journal, "DETOUR") <= 2 * r.orders, s.name << ": detours stay bounded: " << count_records(r.journal, "DETOUR"));
    }
}

// Regression (review of release/rc1, finding 3, its `minimal 1` and `closeedge` cases): a CLOSE of the edge a vehicle has
// just rolled onto while VOBS still reports it at the node it left (up to 0.05 m past it). The closure cut it to that
// node and breached it at its next observation. Now the edge lies inside its stopping span and it clears the edge.
static void test_close_rolling() {
    int cv2 = vehicle_index("CV2");
    {
        Scenario s = stream("close-rolling", {{1000, "ORDER T1 conveyor shipping none"}}, 300000);
        Ms closed = -1;
        int edge = -1;
        s.probe = [&](Ms now, Core& core, sim::Plant& plant) {
            const auto& v = core.traffic().vehicle(cv2);
            const auto& p = plant.vehicle(cv2);
            if (closed < 0 && now % 100 == 0 && core.traffic().permit(cv2).motion == Motion::GO && v.zones.size() >= 3 && v.zones[0] < N &&
                v.zones[1] >= N && p.next >= 0 && p.node == v.zones[0] && N + edge_between(p.node, p.next) == v.zones[1] && p.v > 0.8 &&
                !guarded(kDoor, v.zones[1] - N)) {
                edge = v.zones[1] - N;
                plant.op(now, std::string("CLOSE ") + site::edges[edge].key);
                closed = now;
            }
            if (closed >= 0 && now == closed + 30000) plant.op(now, std::string("OPEN ") + site::edges[edge].key);
        };
        Result r = run(s);
        report(r, s.name);
        CHECK(closed >= 0, "the closure hit the edge CV2 was rolling onto");
        CHECK(r.all_done && r.violations == 0, "CV2 clears the closed edge it had entered, is never breached, and T1 completes: " << r.first_violation);
        CHECK(count_records(r.journal, "TRUNCATE") == 0, "its corridor is not cut inside its stopping span");
    }
    // The review's sweep: random streams, CLOSE of the edge a vehicle at > 0.8 m/s has just entered (which = 1) or of a
    // later edge of its corridor (which = 3, the control). No holder may be breached; the control is cut (TRUNCATE).
    for (int which : {1, 3}) {
        int tried = 0, complete = 0, truncates = 0;
        for (unsigned seed = 1; seed <= 60; ++seed) {
            Scenario s = random_stream(seed, false, false);
            s.name = "closeedge-" + std::to_string(which) + "-" + std::to_string(seed);
            s.quiet = true;
            std::mt19937 rng(seed);
            const Ms after = Ms(5 + rng() % 150) * 1000;
            int edge = -1;
            Ms closed = -1;
            s.probe = [&](Ms now, Core& core, sim::Plant& plant) {
                if (closed >= 0 && now == closed + 30000) plant.op(now, std::string("OPEN ") + site::edges[edge].key);
                if (closed >= 0 || now < after || now % 100 != 0) return;
                const Traffic& t = core.traffic();
                for (int u = 0; u < V; ++u) {
                    const auto& v = t.vehicle(u);
                    const auto& p = plant.vehicle(u);
                    if (!v.synced || v.breach || t.permit(u).motion != Motion::GO || p.v < 0.8) continue;
                    if (int(v.zones.size()) < which + 2 || v.zones[0] >= N || v.zones[1] < N) continue;
                    if (p.next < 0 || p.node != v.zones[0] || N + edge_between(p.node, p.next) != v.zones[1]) continue;
                    int z = v.zones[std::size_t(which)];
                    if (z < N || guarded(kDoor, z - N)) continue;
                    edge = z - N;
                    plant.op(now, std::string("CLOSE ") + site::edges[edge].key);
                    closed = now;
                    return;
                }
            };
            Result r = run(s);
            if (closed < 0) continue;
            ++tried;
            truncates += count_records(r.journal, "TRUNCATE");
            complete += r.all_done && r.violations == 0;
            if (!(r.all_done && r.violations == 0)) report(r, s.name);
        }
        std::cout << "closeedge which=" << which << ": " << complete << "/" << tried << " complete without a violation, TRUNCATE "
                  << truncates << std::endl;
        CHECK(tried >= 40 && complete == tried, "closeedge which=" << which << ": every stream completes and no holder is breached: "
                                                                   << complete << "/" << tried);
        if (which == 3) CHECK(truncates >= tried / 2, "the control closure of a later edge cuts corridors: " << truncates);
    }
}

// A lease breach for the intrusion regressions. pick() chooses when and where: it returns true with the intruder and
// the node it is put at (stationary, without a permit). RESUME follows 10 s after the breach. If the intruder still
// conflicts with a vehicle 3 s after a RESUME, the operator moves it to a free node and gives RESUME again (at most
// three times). Only the intruder may be breached.
struct BreachCase {
    std::function<bool(Ms, Core&, sim::Plant&, int&, int&)> pick;
    int intruder = -1, holder = -1, clears = 0;
    Ms injected = -1, resume_at = -1, clear_at = -1, first_resume = -1;
    std::string holder_at_breach;
    std::size_t holder_zones_at_breach = 0;
};
static Result run_breach(Scenario s, BreachCase& bc) {
    auto rng = std::make_shared<std::mt19937>(12345u);
    s.may_breach = [&bc](int veh, const std::string&) { return veh == bc.intruder; };
    s.probe = [&bc, rng, inner = s.probe](Ms now, Core& core, sim::Plant& plant) {
        if (inner) inner(now, core, plant);
        const Traffic& t = core.traffic();
        if (bc.injected < 0) {
            int b = -1, y = -1;
            if (bc.pick(now, core, plant, b, y)) {
                bc.intruder = b;
                teleport(plant, b, y);
                bc.injected = now;
            }
            return;
        }
        if (bc.resume_at < 0 && t.vehicle(bc.intruder).breach) {
            bc.resume_at = now + 10000;
            for (int u = 0; u < V; ++u)  // the holder: the trusted vehicle the breach holds
                if (u != bc.intruder && t.permit(u).reason == std::string("ZONE_INTRUDED:") + site::fleet[bc.intruder].id) {
                    bc.holder = u;
                    bc.holder_at_breach = std::string(name(t.permit(u).motion)) + " " + t.permit(u).reason;
                    bc.holder_zones_at_breach = t.vehicle(u).zones.size();
                    break;
                }
        }
        if (now == bc.resume_at) {
            plant.op(now, "RESUME");
            if (bc.first_resume < 0) bc.first_resume = now;
            bc.clear_at = bc.clears < 3 ? now + 3000 : -1;
        }
        if (now == bc.clear_at) {
            bc.clear_at = -1;
            const auto& tv = t.vehicle(bc.intruder);
            if (tv.breach || !tv.synced) {
                int y = breach_target(core, plant, bc.intruder, true, 1.5, *rng, nullptr);
                if (y >= 0) {
                    teleport(plant, bc.intruder, y);
                    ++bc.clears;
                }
                bc.resume_at = now + 2000;
            }
        }
    };
    s.quiet = true;
    return run(s);
}

// Regression (review of release/rc1, findings 2 and 3, its `minimal 0`, `minimal 2`, `intrude` and `stopfar` cases): a
// vehicle put without a permit inside another vehicle's stopping span. The holder used to keep its whole corridor (STOP
// path), so every re-sync of the intruder after RESUME was breached again for good; and a holder reported at a node
// while rolling past it was cut out of its own lease and breached. Now the holder gets STOP and its lease is cut to its
// stopping span; it is never breached. If the two still stand in conflicting zones after RESUME, the manager records
// OCCUPANCY_CONFLICT and keeps both stopped (no lease can resolve that); once the operator has moved the intruder and
// given RESUME, the order completes.
static void test_intrusion_span() {
    const int cv1 = vehicle_index("CV1"), cv2 = vehicle_index("CV2"), sc1 = vehicle_index("SC1");
    {  // minimal 0: SC1 put at ship while CV1 crosses ef_gate under GO
        BreachCase bc;
        bc.pick = [&](Ms now, Core& core, sim::Plant&, int& b, int& y) {
            const auto& v = core.traffic().vehicle(cv1);
            if (now % 100 || core.traffic().permit(cv1).motion != Motion::GO || v.zones.size() < 2 ||
                v.zones[0] != N + edge_index("ef_gate") || v.progress < 0.3)
                return false;
            b = sc1;
            y = v.zones[1];
            return true;
        };
        Scenario s = stream("intrusion-stop-ship", {{1000, "ORDER T1 dispatch shipping case"}}, 400000);
        Result r = run_breach(s, bc);
        report(r, s.name);
        CHECK(bc.injected >= 0 && bc.holder == cv1 && bc.holder_at_breach == "STOP ZONE_INTRUDED:SC1",
              "minimal 0: CV1 is stopped for SC1 at the breach: " << bc.holder_at_breach);
        CHECK(bc.holder_zones_at_breach <= 2, "minimal 0: CV1's lease is cut to its edge and that edge's far node: " << bc.holder_zones_at_breach);
        CHECK(count_records(r.journal, "OCCUPANCY_CONFLICT") >= 1, "minimal 0: SC1's re-sync against CV1's position is recorded as an occupancy conflict");
        CHECK(bc.clears == 1 && r.all_done && r.violations == 0,
              "minimal 0: after the operator moves SC1 and gives RESUME, T1 completes: clears " << bc.clears << " " << r.first_violation);
    }
    {  // minimal 2: CV1 put at the far node of the edge CV2 is rolling onto while still reported at the node it left
        BreachCase bc;
        const Geometry& g = geometry();
        bc.pick = [&](Ms now, Core& core, sim::Plant& plant, int& b, int& y) {
            const auto& v = core.traffic().vehicle(cv2);
            const auto& p = plant.vehicle(cv2);
            if (now % 100 || core.traffic().permit(cv2).motion != Motion::GO || v.zones.size() < 3 || v.zones[0] >= N ||
                v.zones[1] < N || v.zones[2] >= N || p.next != v.zones[2] || p.node != v.zones[0] || p.v <= 0.8 ||
                g.conflict(0, v.zones[0], 0, v.zones[2]) || core.traffic().vehicle(cv1).zones.size() != 1 || plant.vehicle(cv1).v != 0)
                return false;
            b = cv1;
            y = v.zones[2];
            return true;
        };
        Scenario s = stream("intrusion-rolling", {{1000, "ORDER T1 conveyor shipping none"}}, 400000);
        Result r = run_breach(s, bc);
        report(r, s.name);
        CHECK(bc.injected >= 0 && bc.holder == cv2 && bc.holder_at_breach == "STOP ZONE_INTRUDED:CV1",
              "minimal 2: CV2 (reported at the node it rolls past) gets STOP, is not cut out of its lease: " << bc.holder_at_breach);
        CHECK(r.all_done && r.violations == 0, "minimal 2: CV2 is never breached and T1 completes after the operator clears: " << r.first_violation);
    }
    // The review's sweeps on random streams: `intrude` (an idle vehicle put at the far node of the edge a vehicle has just
    // rolled onto; order 0: intruder index lower than the holder's, 1: higher) and `stopfar` (a holder mid-way along an
    // edge of 6 m or more, the intruder at its far node).
    const Geometry& g = geometry();
    for (int mode : {0, 1, 2}) {
        int tried = 0, complete = 0, stopped = 0, occupancy = 0, clears = 0;
        for (unsigned seed = 1; seed <= (mode == 2 ? 60u : 80u); ++seed) {
            Scenario s = random_stream(seed, false, false);
            s.name = std::string(mode == 2 ? "stopfar-" : "intrude-") + std::to_string(mode) + "-" + std::to_string(seed);
            std::mt19937 rng(seed ^ (mode == 2 ? 0x51ed270bu : 0x9e3779b9u));
            const Ms after = Ms(5 + rng() % 150) * 1000;
            BreachCase bc;
            bc.pick = [&, mode, after](Ms now, Core& core, sim::Plant& plant, int& b, int& y) {
                if (now < after || now % 100 != 0) return false;
                const Traffic& t = core.traffic();
                for (int u = 0; u < V; ++u) {
                    const auto& v = t.vehicle(u);
                    const auto& p = plant.vehicle(u);
                    if (!v.synced || v.breach || t.permit(u).motion != Motion::GO) continue;
                    int x = -1;
                    if (mode < 2) {
                        if (p.v < 0.8 || v.zones.size() < 3 || v.zones[0] >= N || v.zones[1] < N || v.zones[2] >= N) continue;
                        if (p.next < 0 || p.node != v.zones[0] || p.next != v.zones[2]) continue;
                        x = v.zones[0];
                        y = v.zones[2];
                    } else {
                        if (p.v < 0.5 || v.zones.size() < 2 || v.zones[0] < N) continue;
                        double len = site::edges[v.zones[0] - N].length;
                        if (len < 6 || v.progress < 0.25 || v.progress > 0.6) continue;
                        y = v.zones[1];
                    }
                    for (int k = 0; k < V; ++k) {
                        if (k == u || (mode == 0 && k > u) || (mode == 1 && k < u)) continue;
                        const auto& kv = t.vehicle(k);
                        const auto& kp = plant.vehicle(k);
                        if (!kv.synced || kv.breach || kp.v != 0 || kp.next >= 0 || kv.zones.size() != 1 || kp.handling != TaskCmd::NONE) continue;
                        if (x >= 0 && g.conflict(site::fleet[u].cls, x, site::fleet[k].cls, y)) continue;
                        bool clear = true;
                        for (int o = 0; o < V && clear; ++o) {
                            if (o == u || o == k) continue;
                            const auto& op = plant.vehicle(o);
                            if (std::hypot(op.x - site::nodes[y].x, op.y - site::nodes[y].y) <
                                site::disc_radius_m[op.cls] + site::disc_radius_m[site::fleet[k].cls] + 0.5)
                                clear = false;
                            for (int w : t.vehicle(o).zones)
                                if (g.conflict(site::fleet[o].cls, w, site::fleet[k].cls, y)) clear = false;
                        }
                        // the intruder must keep disc clearance from the holder too (the breach itself never overlaps)
                        if (std::hypot(p.x - site::nodes[y].x, p.y - site::nodes[y].y) < site::disc_radius_m[p.cls] + site::disc_radius_m[site::fleet[k].cls] + 0.3)
                            clear = false;
                        if (!clear) continue;
                        b = k;
                        return true;
                    }
                }
                return false;
            };
            Result r = run_breach(s, bc);
            if (bc.injected < 0) continue;
            ++tried;
            const bool ok = r.all_done && r.violations == 0;
            complete += ok;
            stopped += bc.holder_at_breach.rfind("STOP ", 0) == 0;
            occupancy += count_records(r.journal, "OCCUPANCY_CONFLICT") > 0;
            clears += bc.clears;
            if (!ok) report(r, s.name);
        }
        const char* label = mode == 0 ? "intrude order=0" : mode == 1 ? "intrude order=1" : "stopfar";
        std::cout << label << ": " << complete << "/" << tried << " complete without a violation (no holder breached); holder STOP "
                  << stopped << ", occupancy conflicts " << occupancy << ", operator clears " << clears << std::endl;
        CHECK(tried >= 40 && complete == tried, label << ": every breach case completes after RESUME (and the operator's clearing): "
                                                      << complete << "/" << tried);
    }
}

// The progress watchdog and recovery mode on the streams of the liveness campaign that needed it with the default
// thresholds (30 s without motion): aisle closures holding vehicles that others wait for. Recovery enters, moves one
// vehicle at a time, exits at the next order step, and the streams complete. Then the same machinery under stress: the
// watchdog fires after 3 s, so recovery mode runs most of the time; every stream must still complete without a violation.
static void test_recovery_mode() {
    for (const auto& [seed, variant] : std::vector<std::pair<unsigned, int>>{{101802, 69}, {102296, 38}}) {
        Scenario s = chaos_stream(seed, variant);
        Result r = run(s);
        report(r, s.name);
        CHECK(count_fields(r.journal, "RECOVERY", "ENTER") >= 1 && count_fields(r.journal, "RECOVERY", "MOVE") >= 1 &&
                  count_fields(r.journal, "RECOVERY", "GO") >= 1,
              s.name << ": the watchdog enters recovery, which moves a blocker and then gives the leader its corridor");
        int exits = 0;
        for (const auto& l : r.journal) exits += l.find(" D RECOVERY EXIT PROGRESS ") != std::string::npos;
        CHECK(exits >= 1 && r.all_done && r.violations == 0, s.name << ": recovery exits at the next order step and the stream completes: "
                                                                    << r.first_violation);
    }
    int complete = 0, total = 0;
    long long episodes = 0;
    for (unsigned seed = 1; seed <= 80; ++seed) {
        Scenario s = chaos_stream(seed, kRecoveryStressBit | (seed % 2 ? kConveyorBit : 0) | (seed % 3 == 0 ? kRestartBit : 0));
        s.quiet = true;
        Result r = run(s);
        ++total;
        complete += r.all_done && r.violations == 0;
        episodes += count_fields(r.journal, "RECOVERY", "ENTER");
        if (!(r.all_done && r.violations == 0)) report(r, s.name);
    }
    std::cout << "recovery stress (watchdog 3 s): " << complete << "/" << total << " complete without a violation, " << episodes
              << " recovery episodes" << std::endl;
    CHECK(complete == total && episodes >= total, "recovery stress: every stream completes: " << complete << "/" << total);
}

// Regression for the progress watchdog: an aisle closed for a long time (here until 1000 s) holds a vehicle whose order
// needs it, at rest on the only way of another vehicle's order. That vehicle has an order, so it is not evicted, and it
// waits for nobody, so no wait-for cycle forms: the normal rules wait for the reopening. In random stream 125 with
// packing_dock closed at 28 s, FL1 (R5 to packing) holds AISLE_CLOSED where FL2 (R3 to storage) must pass. After 30 s
// without motion recovery mode moves FL1 aside (D RECOVERY MOVE FL1 lo_a FL2), FL2 drives (D RECOVERY GO), the order
// step ends recovery, and the orders that do not need the aisle complete before it reopens; the rest hold with
// AISLE_CLOSED, which recovery reports (D RECOVERY HOLD FL1 AISLE_CLOSED). Orders done before the reopening, measured
// with this core: 8, 4 and 5; with the watchdog disabled, and with the core of release/rc1: 4, 1 and 2.
static void test_watchdog_closure() {
    struct Case { unsigned seed; const char* edge; Ms close_at; int done_with_watchdog; };
    const Case cases[] = {{125, "packing_dock", 28000, 8}, {122, "packing_dock", 70000, 4}, {13, "shelf_dock", 43000, 5}};
    for (const Case& c : cases) {
        for (bool watchdog : {true, false}) {
            Scenario s = random_stream(c.seed, false, false);
            s.name = std::string("closed-") + c.edge + "-" + std::to_string(c.seed) + (watchdog ? "" : "-no-watchdog");
            s.ops.push_back({c.close_at, std::string("CLOSE ") + c.edge});
            s.ops.push_back({1000000, std::string("OPEN ") + c.edge});
            std::stable_sort(s.ops.begin(), s.ops.end(), [](const auto& a, const auto& b) { return a.first < b.first; });
            s.stall_ms = 2000000;  // the closure itself holds orders for up to 1000 s
            s.end_ms = 2500000;
            s.quiet = true;
            if (!watchdog) s.watchdog_ms = s.livelock_ms = 1000000000;
            int done_at_reopen = 0;
            s.probe = [&done_at_reopen](Ms now, Core& core, sim::Plant&) {
                if (now != 999980) return;
                for (const auto& o : core.traffic().orders()) done_at_reopen += o.state == OrderState::DONE;
            };
            Result r = run(s);
            report(r, s.name + " (done before the reopening: " + std::to_string(done_at_reopen) + ")");
            CHECK(r.all_done && r.violations == 0, s.name << " completes after the reopening: " << r.first_violation);
            if (!watchdog) continue;
            CHECK(done_at_reopen >= c.done_with_watchdog, s.name << ": the orders that do not need the closed aisle complete before it "
                                                                 << "reopens: " << done_at_reopen << " < " << c.done_with_watchdog);
            CHECK(count_fields(r.journal, "RECOVERY", "MOVE") >= 1 && count_fields(r.journal, "RECOVERY", "HOLD") >= 1,
                  s.name << ": recovery moves the vehicle held by the closure and reports the hold");
        }
    }
}

// ---- review of lwfc/liveness ------------------------------------------------------------------------------------
// Regression (finding 1): a lease breach survives a traffic restart. SC1, idle at scout_bay, is moved without a permit at
// 2 s and breached (STOP LEASE_BREACH:OUTSIDE_LEASE); the traffic manager restarts from its journal at 5 s. Before, the
// restarted instance had forgotten the breach and gave SC1 GO at 5.1 s without any RESUME (the review's `brmin`). Now the
// W BREACH record restores it: SC1 is located under STOP (D RESYNC_BREACHED) and gets GO only after a RESUME, here at
// 20 s. The sweep: random streams in which an idle vehicle is breached at a random time and the manager restarts 5 s
// later, with no RESUME at all (the review's `brrand`: before, the breached vehicle got GO in 244 of 244 such streams).
static void test_breach_restart() {
    const int sc1 = vehicle_index("SC1");
    for (bool resume : {false, true}) {
        Scenario s;
        s.name = resume ? "breach-restart-resume" : "breach-restart";
        if (resume) s.ops = {{20000, "RESUME"}};
        s.end_ms = 60000;
        s.stall_ms = 1000000;
        s.quiet = true;
        s.restart_at = 5000;
        s.may_breach = [sc1](int veh, const std::string&) { return veh == sc1; };
        auto first_go = std::make_shared<Ms>(-1);
        auto after_restart = std::make_shared<std::string>();
        auto put = std::make_shared<int>(-1);
        s.probe = [=](Ms now, Core& core, sim::Plant& plant) {
            const Traffic& t = core.traffic();
            if (now == 2000) {
                std::mt19937 rng(7);
                *put = breach_target(core, plant, sc1, true, 1.5, rng, nullptr);
                if (*put >= 0) teleport(plant, sc1, *put);
            }
            if (now == 6000) *after_restart = std::string(name(t.permit(sc1).motion)) + " " + t.permit(sc1).reason;
            if (now > 2200 && *first_go < 0 && t.permit(sc1).motion == Motion::GO) *first_go = now;
        };
        Result r = run(s);
        report(r, s.name);
        int w_breach = 0, located = 0;
        for (const auto& l : r.journal) {
            w_breach += l.find(" W BREACH SC1 OUTSIDE_LEASE") != std::string::npos;
            located += l.find(" D RESYNC_BREACHED SC1 ") != std::string::npos;
        }
        CHECK(*put >= 0 && w_breach == 1 && located == 1 && *after_restart == "STOP LEASE_BREACH:OUTSIDE_LEASE",
              s.name << ": the breach is journalled and restored by the restart, SC1 located under STOP: W BREACH " << w_breach
                     << ", RESYNC_BREACHED " << located << ", permit at 6 s " << *after_restart);
        CHECK(r.violations == 0, s.name << ": no invariant violation: " << r.first_violation);
        if (resume) CHECK(*first_go > 20000, s.name << ": SC1 gets GO only after the RESUME at 20 s: " << *first_go << " ms");
        else CHECK(*first_go < 0, s.name << ": without a RESUME SC1 never gets GO again: first GO at " << *first_go << " ms");
    }
    int injected = 0, go = 0, unsafe = 0, stalled = 0;
    for (unsigned seed = 1; seed <= 80; ++seed) {
        Scenario s = random_stream(seed, false, false);
        s.name = "breach-restart-" + std::to_string(seed);
        std::mt19937 rng(seed * 7919u + 13u);
        const Ms T = 20000 + Ms(rng() % 100) * 1000;
        s.restart_at = T + 5000;
        s.stall_ms = 300000;
        s.end_ms = 1500000;
        s.quiet = true;
        struct St { int b = -1; Ms at = -1; bool go = false; };
        auto st = std::make_shared<St>();
        s.may_breach = [st](int veh, const std::string& why) { return veh == st->b || why == "RESYNC_CONFLICT"; };
        auto rng2 = std::make_shared<std::mt19937>(seed);
        s.probe = [st, T, rng2](Ms now, Core& core, sim::Plant& plant) {
            const Traffic& t = core.traffic();
            if (st->b < 0 && now >= T && now < T + 3000 && now % 100 == 40) {
                std::vector<int> order;
                for (int b = 0; b < V; ++b) order.push_back(b);
                std::shuffle(order.begin(), order.end(), *rng2);
                for (int b : order) {
                    const auto& pv = plant.vehicle(b);
                    const auto& tv = t.vehicle(b);
                    if (pv.v != 0 || pv.next >= 0 || pv.handling != TaskCmd::NONE || !tv.synced || tv.breach || tv.zones.size() != 1 ||
                        tv.order >= 0)
                        continue;
                    const int y = breach_target(core, plant, b, true, 1.5, *rng2, nullptr);
                    if (y < 0) continue;
                    teleport(plant, b, y);
                    st->b = b;
                    st->at = now;
                    break;
                }
            }
            if (st->b >= 0 && now > st->at + 300 && t.permit(st->b).motion == Motion::GO) st->go = true;
        };
        Result r = run(s);
        if (st->b < 0) continue;
        ++injected;
        go += st->go;
        stalled += r.stalled;
        unsafe += r.violations - (r.stalled ? 1 : 0) > 0;
    }
    std::cout << "breach then traffic restart, no RESUME: " << injected << " streams, breached vehicle given GO in " << go
              << ", stalled waiting for the RESUME " << stalled << ", streams with a safety violation " << unsafe << std::endl;
    CHECK(injected >= 40 && go == 0 && unsafe == 0,
          "a restart never lifts a breach: GO in " << go << " of " << injected << " streams, unsafe " << unsafe);
}

// Regression (findings 2, 4 and 6): recovery mode and corridor reservations next to a cell that cannot serve.
//  - door jam: A0 (dispatch->shipping) crosses the gate; from the moment door_f closes after it the doorway stays
//    obstructed (JAM_HOLD, never OPEN_LOCKED). A (dispatch->shipping, 30 s) waits DOOR_NOT_OPEN; B (packing->service, no
//    load, 70 s) needs neither cell. Before, recovery mode (entered after 30 s without motion) held the whole fleet
//    behind CV1, and B did not start before the end of the run; with the watchdog disabled B was done at 135.9 s. Now B
//    is done before the RESUME at 200 s with the watchdog too, and that RESUME ends recovery mode with its own reason
//    (finding 6: it was recorded as EXIT PROGRESS).
//  - lift fault: lift_w FAULT from 1 s to 190 s, latched until the RESUME at 200 s. A (dispatch->storage) evicts FL2 from
//    store, whose way out passes shelf_dock. Before, FL2 reserved that way out and B waited RESERVED_BY:FL2 (or, in
//    recovery mode, RECOVERY:CV1) until the RESUME: done at 308.9 s. Now a faulted lift gets no reservation.
static void test_recovery_cell_wait() {
    for (int which : {0, 1}) {
        for (bool watchdog : {true, false}) {
            Scenario s;
            s.name = std::string(which ? "door-jam" : "lift-fault") + (watchdog ? "" : "-no-watchdog");
            if (which == 0) s.ops = {{0, "ORDER A dispatch storage case"}, {70000, "ORDER B packing service none"}, {200000, "RESUME"}};
            else
                s.ops = {{0, "ORDER A0 dispatch shipping case"}, {30000, "ORDER A dispatch shipping case"},
                         {70000, "ORDER B packing service none"}, {200000, "RESUME"}};
            s.end_ms = 400000;
            s.stall_ms = 10000000;
            s.quiet = true;
            s.tolerate_cell_faults = true;
            if (!watchdog) s.watchdog_ms = s.livelock_ms = 1000000000;
            auto jam = std::make_shared<bool>(false);
            auto b_done = std::make_shared<Ms>(-1);
            s.probe = [which, jam, b_done](Ms now, Core& core, sim::Plant& plant) {
                if (which == 0) plant.cell(kLift).fault = now >= 1000 && now < 190000;
                else {
                    if (!*jam && now >= 1000 && core.cell(kDoor).state() == CellState::CLOSING) *jam = true;
                    plant.cell(kDoor).obstruction = *jam;  // the jam stays
                }
                for (const auto& o : core.traffic().orders())
                    if (o.id == "B" && o.state == OrderState::DONE && *b_done < 0) *b_done = now;
            };
            Result r = run(s);
            report(r, s.name + " (B done at " + std::to_string(*b_done) + " ms)");
            CHECK(*b_done >= 0 && *b_done < 200000, s.name << ": order B, which needs neither cell, is done before the RESUME at 200 s: "
                                                            << *b_done << " ms");
            CHECK(r.violations == 0, s.name << ": no invariant violation: " << r.first_violation);
            if (!watchdog) continue;
            int at_resume = 0, resume_exits = 0;
            for (const auto& l : r.journal) {
                journal::Record rec;
                if (!journal::parse(l, rec) || rec.ms != 200000 || rec.fields[0] != "RECOVERY" || rec.fields[1] != "EXIT") continue;
                ++at_resume;
                resume_exits += rec.fields[2] == "RESUME";
            }
            CHECK(count_fields(r.journal, "RECOVERY", "ENTER") >= 1 && at_resume >= 1 && resume_exits == at_resume,
                  s.name << ": recovery mode ran, and the RESUME at 200 s ended it as EXIT RESUME: " << resume_exits << " of " << at_resume);
        }
    }
}

// Regression (finding 5): the order book limits open orders, not every order of a run. With max_orders 4 and max_book
// 12: a fifth open order is refused ORDER_BOOK_FULL; once orders are done new ones are accepted, up to 12 in the journal;
// then ORDER is refused although no order is open, and a restart rebuilds the same book. Before, max_orders (256) counted
// done orders: after 256 orders every ORDER was refused for the rest of the run, which runtime/lwfc/README.md did not say.
static void test_order_book() {
    TrafficConfig cfg;
    compat::book(cfg, 4, 12, 0);
    auto core = std::make_unique<Core>("lwfc-sim", 0, cfg);
    core->start(0);
    sim::Plant plant(core.get());
    plant.hello(0);
    auto open = [&] {
        int n = 0;
        for (const auto& o : core->traffic().orders()) n += o.state != OrderState::DONE;
        return n;
    };
    int accepted = 0, next = 0;
    std::string fifth, extra;
    Ms now = 20;
    for (; now <= 7200000; now += 20) {
        plant.step(now);
        if (now % 1000) continue;
        if (now == 5000) { fifth = plant.op(now, "ORDER X5 packing dispatch none"); continue; }
        if (accepted < 12 && (now <= 4000 || (now > 5000 && open() < 4))) {
            const std::string ack = plant.op(now, "ORDER B" + std::to_string(next) + (next % 2 ? " dispatch packing none" : " packing dispatch none"));
            ++next;
            accepted += ack.rfind("ACCEPTED", 0) == 0;
        }
        if (accepted == 12 && open() == 0) {
            extra = plant.op(now, "ORDER EXTRA1 dispatch packing none");
            break;
        }
    }
    auto full = [](const std::string& ack) { return ack.rfind("REJECTED", 0) == 0 && ack.find("ORDER_BOOK_FULL") != std::string::npos; };
    CHECK(full(fifth), "a fifth open order is refused: " << fifth);
    CHECK(accepted == 12 && next == 12 && full(extra), "orders are accepted while fewer than four are open, up to twelve in the book; "
                                                       "then ORDER is refused: accepted " << accepted << " of " << next << ", " << extra);
    auto lines = plant.journal();
    auto again = std::make_unique<Core>("lwfc-sim", 0, cfg);
    const int applied = again->start(now + 100, &lines);
    plant.attach(again.get());
    plant.hello(now + 100);
    const std::string after = plant.op(now + 200, "ORDER EXTRA2 dispatch packing none");
    int done = 0;
    for (const auto& o : again->traffic().orders()) done += o.state == OrderState::DONE;
    CHECK(applied == int(lines.size()) && done == 12 && int(again->traffic().orders().size()) == 12 && full(after),
          "a restart rebuilds the same book and keeps refusing: applied " << applied << "/" << lines.size() << ", done " << done << ", " << after);
}

// Regression (finding 3): the stopping span counts the GO lease the plant still holds. A vehicle H under GO at >= 90 % of
// its speed misses two VOBS (silent from t0 + 20 ms to t0 + 280 ms, so its next report is at t0 + 300 ms, inside its GO
// lease). At t0 + 140 ms an idle vehicle is put, without a permit, beyond a node of H's lease that lies past H's old
// 150 ms span but within its real stopping distance. Before, the intrusion cut H's lease on the HOLD path there, and the
// plant had to stop H at the cut lease end faster than 1.0 m/s^2 allows (the review's `silent`: 193 of 582 placements,
// up to 0.162 m beyond the lease; this plant stops such a vehicle at the node, a real one would roll on). Each forced stop
// of a trusted vehicle is compared with the room its lease still held beyond that node.
struct LeaseOverrun { int n = 0; double worst = 0; std::string what; };
static void check_forced(const Core& core, std::size_t& seen, LeaseOverrun& o, std::array<std::vector<int>, V>& prev,
                         std::array<bool, V>& prev_trusted) {
    const Traffic& t = core.traffic();
    for (; seen < sim::g_forced.size(); ++seen) {
        const sim::ForcedStop& m = sim::g_forced[seen];
        if (m.v <= 0.05 || !prev_trusted[std::size_t(m.veh)]) continue;  // trusted leases only
        // The lease the plant moved under in that step is the one in force after the previous step.
        const auto& z = prev[std::size_t(m.veh)];
        auto it = std::find(z.begin(), z.end(), m.node);
        // HOLD decelerates at 1.0 m/s^2; STOP, an expired lease and the hardest GO braking at 2.0 m/s^2.
        const double a = (m.motion == int(Motion::STOP) || m.motion == int(Motion::GO) || !m.valid) ? 2.0 : 1.0;
        double room = 0;
        if (it != z.end())
            for (auto e = it + 1; e != z.end(); ++e)
                if (*e >= N) room += site::edges[*e - N].length;
        const double d = m.v * m.v / (2 * a) - room;
        if (d <= 0.05) continue;  // it would stop inside its lease (or within the 0.05 m node tolerance)
        ++o.n;
        if (d > o.worst) {
            o.worst = d;
            o.what = "t=" + std::to_string(m.at) + " " + site::fleet[m.veh].id + " at " + site::nodes[m.node].key + " v=" +
                     std::to_string(m.v) + ", " + std::to_string(d) + " m beyond its lease";
        }
    }
    for (int i = 0; i < V; ++i) {
        prev[std::size_t(i)] = t.vehicle(i).zones;
        prev_trusted[std::size_t(i)] = t.vehicle(i).synced && !t.vehicle(i).breach;
    }
}
static void test_lost_vobs_span() {
    int placed = 0, overrun_streams = 0, unsafe = 0, stop = 0;
    LeaseOverrun all;
    for (unsigned seed = 1; seed <= 150; ++seed) {
        Scenario s = random_stream(seed, false, false);
        s.name = "lost-vobs-" + std::to_string(seed);
        s.stall_ms = 300000;
        s.end_ms = 600000;
        s.quiet = true;
        struct St { int h = -1, b = -1, state = 0; Ms t0 = -1, next_try = 0; };
        auto st = std::make_shared<St>();
        s.may_breach = [st](int veh, const std::string& why) { return veh == st->b || why == "RESYNC_CONFLICT"; };
        std::mt19937 r0(seed);
        st->next_try = 5000 + Ms(r0() % 60) * 1000;
        auto o = std::make_shared<LeaseOverrun>();
        auto seen = std::make_shared<std::size_t>(0);
        auto prev = std::make_shared<std::array<std::vector<int>, V>>();
        auto trusted = std::make_shared<std::array<bool, V>>();
        trusted->fill(false);
        sim::g_forced.clear();
        s.probe = [st, o, seen, prev, trusted](Ms now, Core& core, sim::Plant& plant) {
            check_forced(core, *seen, *o, *prev, *trusted);
            const Traffic& t = core.traffic();
            const Geometry& g = geometry();
            if (st->state == 0 && now >= st->next_try && now % 100 == 0) {
                for (int h = 0; h < V && st->state == 0; ++h) {
                    const auto& tv = t.vehicle(h);
                    if (t.permit(h).motion != Motion::GO || plant.vehicle(h).v < 0.9 * site::fleet[h].speed || tv.zones.size() < 5 ||
                        tv.zones[0] < N)
                        continue;
                    st->h = h;
                    st->t0 = now;
                    st->state = 1;
                    plant.set_silent(h, true);
                }
                return;
            }
            if (st->state == 1 && now == st->t0 + 140) {
                const int h = st->h;
                const auto& tv = t.vehicle(h);
                const auto& z = tv.zones;
                const double sp = std::fabs(tv.speed), need150 = sp * 0.150 + sp * sp / 2.0, need350 = sp * 0.350 + sp * sp / 2.0;
                double ahead = z.empty() || z[0] < N ? 0 : (1.0 - tv.progress) * site::edges[z[0] - N].length;
                for (std::size_t k = 1; !z.empty() && z[0] >= N && k + 2 < z.size() && st->b < 0; k += 2) {
                    if (k > 1) ahead += site::edges[z[k - 1] - N].length;
                    if (ahead <= need150) continue;
                    if (ahead >= need350) break;
                    const int far = z[k + 2];
                    for (int b = 0; b < V && st->b < 0; ++b) {
                        if (b == h) continue;
                        const auto& bv = t.vehicle(b);
                        const auto& bp = plant.vehicle(b);
                        if (bp.v != 0 || bp.next >= 0 || bp.handling != TaskCmd::NONE || !bv.synced || bv.breach || bv.zones.size() != 1) continue;
                        adm::Answer a{};
                        std::array<bool, E> openall{};
                        const int home = site::destinations[site::fleet[b].home].node;
                        if (far != home && !adm::route_to(far, home, site::fleet[b].cls, true, openall, true, true, a)) continue;
                        bool early = false, others = false;
                        for (std::size_t q = 0; q <= k; ++q) early = early || g.conflict(site::fleet[h].cls, z[q], site::fleet[b].cls, far);
                        for (int u = 0; u < V; ++u) {
                            if (u == b) continue;
                            const auto& up = plant.vehicle(u);
                            if (std::hypot(up.x - site::nodes[far].x, up.y - site::nodes[far].y) <
                                site::disc_radius_m[up.cls] + site::disc_radius_m[bp.cls] + 0.3)
                                others = true;
                            if (u == h) continue;
                            for (int w : t.vehicle(u).zones) others = others || g.conflict(site::fleet[u].cls, w, site::fleet[b].cls, far);
                        }
                        if (early || others) continue;
                        teleport(plant, b, far);
                        st->b = b;
                    }
                }
                if (st->b >= 0) st->state = 2;
                else {  // no placement: give H its observations back and look again later
                    plant.set_silent(h, false);
                    st->state = 0;
                    st->h = -1;
                    st->next_try = now + 2000;
                }
                return;
            }
            if (st->state == 2 && now == st->t0 + 280) {
                plant.set_silent(st->h, false);  // H reports again at t0 + 300 ms, inside its 300 ms GO lease
                st->state = 3;
            }
        };
        Result r = run(s);
        if (st->b < 0) continue;
        ++placed;
        unsafe += r.violations - (r.stalled ? 1 : 0) > 0;
        for (const auto& l : r.journal)
            if (l.find(" D INTRUDED " + std::string(site::fleet[st->h].id) + " ") != std::string::npos && l.find(" STOP ") != std::string::npos) {
                ++stop;
                break;
            }
        if (o->n) ++overrun_streams;
        if (o->worst > all.worst) { all.worst = o->worst; all.what = s.name + ": " + o->what; }
    }
    std::cout << "lost VOBS and an intrusion past the old 150 ms span: " << placed << " placements, holder stopped " << stop
              << ", streams with a forced stop beyond the lease " << overrun_streams << (all.what.empty() ? "" : " (worst " + all.what + ")")
              << ", streams with a safety violation " << unsafe << std::endl;
    CHECK(placed >= 100 && overrun_streams == 0 && unsafe == 0,
          "no lease ends inside the holder's stopping distance: " << overrun_streams << " of " << placed << " streams; " << all.what);
}

// Liveness sample of the campaign in the suite: mixed fault streams (bits 1..1024 drawn per seed), and streams with an
// uncleared breach into a lease (bit 2048), each of which must complete or end documented in an occupancy conflict.
static void test_chaos_sample() {
    int complete = 0, documented = 0, total = 0, unsafe = 0;
    Ms worst_still = 0;
    for (unsigned seed = 900001; seed <= 900240; ++seed) {
        const bool left = seed > 900200;
        std::mt19937 v(seed ^ 0x5bd1e995u);
        const int variant = left ? kBreachLeftBit : int(v() & 2047u);
        auto log = std::make_shared<ChaosLog>();
        Scenario s = chaos_stream(seed, variant, log);
        s.stall_ms = 900000;
        s.end_ms = 4000000;
        s.quiet = true;
        Result r = run(s);
        ++total;
        const bool ok = r.all_done && r.violations == 0;
        const bool doc = !ok && r.violations == 1 && r.stalled && left && documented_occupancy(r, *log);
        complete += ok;
        documented += doc;
        unsafe += r.violations - (r.stalled ? 1 : 0) > 0;
        if (ok || !left) worst_still = std::max(worst_still, r.max_still);
        if (!ok && !doc) report(r, s.name + " |" + log->text);
    }
    std::cout << "chaos sample: " << complete << " complete, " << documented << " documented (occupancy conflict left uncleared), of "
              << total << "; streams with a safety violation " << unsafe << "; longest time without motion or order step "
              << worst_still << " ms" << std::endl;
    CHECK(unsafe == 0 && complete + documented == total, "every chaos stream completes or ends documented: " << complete << " + "
                                                                                                          << documented << " / " << total);
}

// Regression (review of release/rc1, finding 6): the travel lock of the door and lift laws needs each reply to reach the
// plant before the plant samples its next reading. Door and lift laws against a plant on 20 ms steps, readings every
// 100 ms at a random phase, random demand flips (two flips one tick apart included). The guest may stall: readings
// that arrive during a stall wait until it ends and are then processed 1 ms apart, and a reply produced just before a
// stall leaves only when it ends; a reply may be lost (the gateway's TimerTimeout expired). A bad step is a door locked
// OPEN while the plant door is not fully open, or a lift locked HOME while the plant lift is up.
struct CellFuzz { long long steps = 0, bad = 0, faults = 0, late = 0, untimely = 0; int bad_trials = 0; Ms max_response = 0; };
static CellFuzz cell_fuzz(unsigned seed0, int trials, int down_ms, int stall_max_ms, int drop_pct, bool tell_lost, CellTiming timing) {
    CellFuzz out;
    for (int j = 0; j < trials; ++j) {
        std::mt19937 rng(seed0 + unsigned(j));
        for (int cell : {int(kDoor), int(kLift)}) {
            CellLaw law(cell, timing);
            double pos = rng() % 2 ? 1.0 : 0.0;
            int dir = 0;
            CellCmd cmd = CellCmd::HOLD;
            Ms valid_until = -1;
            std::uint64_t seq = 0, applied = 0;
            struct Reading { Ms at; Sensor s; };
            struct Reply { Ms at; std::uint64_t seq; CellCmd cmd; };
            std::vector<Reading> in;
            std::vector<Reply> out_q;
            const Ms phase = Ms(rng() % 5) * 20;
            Want want = cell == kDoor ? (pos > 0 ? Want::OPEN : Want::CLOSE) : (pos > 0 ? Want::RAISE : Want::HOME);
            std::uint32_t epoch = 1;
            Ms stall_from = -1, stall_to = -1;
            bool bad_here = false;
            for (Ms t = 1; t <= 120000; ++t) {
                if (stall_max_ms > 0 && t > stall_to && rng() % 2000 == 0) {  // a stall on average every 2 s
                    stall_from = t;
                    stall_to = t + 60 + Ms(rng() % unsigned(std::max(1, stall_max_ms - 59)));
                }
                const bool stalled = t >= stall_from && t < stall_to;
                if (t % 20 == 0) {  // plant step: apply the replies that have arrived, move the actuator
                    for (auto it = out_q.begin(); it != out_q.end();) {
                        if (it->at <= t) {
                            if (it->seq > applied) { applied = it->seq; cmd = it->cmd; valid_until = it->at + 300; }
                            it = out_q.erase(it);
                        } else {
                            ++it;
                        }
                    }
                    CellCmd c = t <= valid_until ? cmd : CellCmd::HOLD;
                    double rate = 0.02 / (cell == kDoor ? 3.0 : 4.0);
                    bool up = c == CellCmd::OPEN || c == CellCmd::RAISE, down = c == CellCmd::CLOSE || c == CellCmd::LOWER;
                    if (up && pos < 1) { pos = std::min(1., pos + rate); dir = 1; }
                    if (down && pos > 0) { pos = std::max(0., pos - rate); dir = -1; }
                    ++out.steps;
                    bool bad = cell == kDoor ? law.state() == CellState::OPEN_LOCKED && pos < 1 : law.state() == CellState::HOME_LOCKED && pos > 0;
                    if (bad) { ++out.bad; if (!bad_here) { bad_here = true; ++out.bad_trials; } }
                }
                if ((t - phase) % 100 == 0) {  // the plant samples a reading
                    Sensor s;
                    if (cell == kDoor) s = pos >= 1 ? Sensor::OPEN : pos <= 0 ? Sensor::CLOSED : dir < 0 ? Sensor::CLOSING : Sensor::OPENING;
                    else s = pos >= 1 ? Sensor::RAISED : pos <= 0 ? Sensor::HOME : Sensor::MOVING;
                    in.push_back({t + 1, s});
                }
                if (stalled) continue;  // the guest does nothing during a stall
                // the guest: replies held by a stall leave now; readings are processed in order, 1 ms apart
                if (!in.empty() && in.front().at <= t) {
                    law.observe(t, in.front().s, false, false);
                    in.erase(in.begin());
                    if (drop_pct && int(rng() % 100) < drop_pct) {
                        if (tell_lost) compat::unanswered(law, t, 0);
                    } else {
                        Ms send = t + 1;
                        if (stall_max_ms > 0 && rng() % 20 == 0) {  // a stall right after the reply was produced
                            stall_from = send;
                            stall_to = send + 60 + Ms(rng() % unsigned(std::max(1, stall_max_ms - 59)));
                            send = stall_to;
                        }
                        out_q.push_back({send + down_ms, ++seq, law.command()});
                    }
                }
                if (t % 50 == 0) {
                    if (rng() % 40 == 0) {
                        want = cell == kDoor ? (want == Want::OPEN ? Want::CLOSE : Want::OPEN) : (want == Want::RAISE ? Want::HOME : Want::RAISE);
                        ++epoch;
                    }
                    law.set_demand(t, {want, epoch, 0});
                }
                if (t % 20 == 0) law.step(t);
                if (law.state() == CellState::FAULT) {
                    ++out.faults;
                    out.late += law.reason() == "REPLY_LATE";
                    break;
                }
            }
            out.untimely += compat::untimely(law, 0);
            out.max_response = std::max(out.max_response, compat::max_response(law, 0));
        }
    }
    return out;
}

static void test_cell_timing() {
    CellTiming rule, old_rule;
    // The rule of 68bddd6: the second reading in a travel locks, whenever it came, and nothing is measured.
    compat::old_rule(old_rule, 0);
    // 1. A constant reply delay (the review's doorfuzz). Below the bound nothing changes except that a lock after a
    //    reversal waits until the opposing command is out of the way; above it the timed response latches FAULT
    //    REPLY_LATE before a reversal can lock early. The rule of 68bddd6 locked early from about 210 ms.
    for (int down : {0, 40, 99, 180, 212, 240, 300, 400}) {
        CellFuzz f = cell_fuzz(1, 300, down, 0, 0, true, rule), o = cell_fuzz(1, 300, down, 0, 0, true, old_rule);
        std::cout << "cell timing, reply delay " << down << " ms: bad steps " << f.bad << " (68bddd6 rule: " << o.bad << " in "
                  << o.bad_trials << " trials), faults " << f.faults << " of which REPLY_LATE " << f.late << ", longest response "
                  << f.max_response << " ms" << std::endl;
        CHECK(f.bad == 0, "no early lock at a reply delay of " << down << " ms: " << f.bad << " bad steps");
        if (down <= 240) CHECK(f.faults == 0, "no fault below the bound (delay " << down << " ms): " << f.faults);
        else CHECK(f.late > 0 && f.late == f.faults, "a delay above the bound is detected as REPLY_LATE (delay " << down << " ms): " << f.late);
        if (down == 212 || down == 240) CHECK(o.bad > 0, "the 68bddd6 rule locks early at " << down << " ms (the review's finding reproduced)");
    }
    // 1b. Far above the bound, up to just below reply_window_initial_ms (2 s): no early lock, and the delay is detected
    //     (REPLY_LATE; some trials time a travel out first, and a trial whose demand flips faster than the 2 s clean start
    //     needs may end without a fault, but never with a lock). Above that window the rule is not covered: the count is
    //     printed so the limit stays visible (runtime/lwfc/README.md).
    for (int down : {1000, 1900}) {
        CellFuzz f = cell_fuzz(1, 300, down, 0, 0, true, rule);
        std::cout << "cell timing, reply delay " << down << " ms: bad steps " << f.bad << ", faults " << f.faults << " of 600 trials, REPLY_LATE "
                  << f.late << std::endl;
        CHECK(f.bad == 0 && f.late > 0, "no early lock, and REPLY_LATE detected, at a reply delay of " << down << " ms: " << f.bad
                                                                                                         << " bad steps, " << f.late << " REPLY_LATE");
    }
    {
        CellFuzz f = cell_fuzz(1, 300, 2500, 0, 0, true, rule);
        std::cout << "cell timing, reply delay 2500 ms (above reply_window_initial_ms; not covered): bad steps " << f.bad << " in "
                  << f.bad_trials << " of 600 trials, faults " << f.faults << std::endl;
    }
    // 2. Guest stalls of 60..400 ms (readings delivered in a burst, replies held), and lost replies reported by the
    //    transport.
    CellFuzz stall = cell_fuzz(1, 300, 2, 400, 0, true, rule), lost = cell_fuzz(1, 300, 2, 0, 20, true, rule);
    std::cout << "cell timing, guest stalls 60..400 ms: bad steps " << stall.bad << ", faults " << stall.faults << ", refused readings "
              << stall.untimely << "; 20% lost replies: bad steps " << lost.bad << ", faults " << lost.faults << std::endl;
    CHECK(stall.bad == 0 && lost.bad == 0, "no early lock under guest stalls or lost replies: " << stall.bad << " " << lost.bad);
    CHECK(stall.untimely > 0, "readings delivered in a burst were refused");
}

int main(int argc, char** argv) {
    if (argc == 5 && std::string(argv[1]) == "--dump") {  // one chaos stream: its ops, injections and journal
        auto log = std::make_shared<ChaosLog>();
        Scenario s = chaos_stream(unsigned(std::strtoul(argv[2], nullptr, 10)), std::atoi(argv[3]), log);
        s.record_inputs = true;
        s.stall_ms = 900000;
        s.end_ms = 4000000;
        Result r = run(s);
        report(r, s.name);
        std::ofstream f(argv[4]);
        for (const auto& op : s.ops) f << "# op " << op.first << " " << op.second << "\n";
        if (s.restart_at >= 0) f << "# restart_at " << s.restart_at << "\n";
        f << "# injected" << log->text << "\n";
        for (const auto& l : r.journal) f << l << "\n";
        return 0;
    }
    if (argc == 5 && std::string(argv[1]) == "--campaign") {
        std::cout << "LWFC liveness campaign (host build; simulated time; not QNX evidence)" << std::endl;
        return campaign(unsigned(std::strtoul(argv[2], nullptr, 10)), std::atoi(argv[3]), std::atoi(argv[4]));
    }
    std::cout << "LWFC portable core tests (host build; simulated time for the shift scenarios)" << std::endl;
    if (argc < 2) {
        std::cout << "FAIL usage: test_lwfc <square_dispatch_fixture.txt>" << std::endl;
        return 2;
    }
    test_admission(argv[1]);
    test_decimal_parse();
    test_protocol();
    test_journal_format();
    test_cells();
    test_ops_and_forgery();
    test_shift();
    test_recovery();
    test_detour_target_taken();
    test_livelock_streams();
    test_conveyor_drop();
    test_breach_protects_position();
    test_breach_into_lease();
    test_restart_cycle();
    test_door_reversal_stream();
    test_review_rc1_streams();
    test_close_rolling();
    test_intrusion_span();
    test_recovery_mode();
    test_watchdog_closure();
    test_breach_restart();
    test_recovery_cell_wait();
    test_order_book();
    test_lost_vobs_span();
    test_cell_timing();
    test_second_sender();
    test_random_streams();
    test_chaos_sample();
    test_replay();
    test_obstruction();
    test_door_fault();
    test_estop_and_stale();
    std::cout << (g_failures ? "FAILED " : "PASSED ") << g_checks - g_failures << "/" << g_checks << " checks" << std::endl;
    return g_failures ? 1 : 0;
}
