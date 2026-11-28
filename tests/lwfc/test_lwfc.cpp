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
    hold_sensor(lift5, 600, 700, Sensor::HOME);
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
    hold_sensor(conv, 3700, 3800, Sensor::STOPPED_EMPTY);
    CHECK(conv.state() == CellState::RUNNING && conv.reason() == "INDEX_FOR_PICK", "an empty stop re-indexes for a pick");
    hold_sensor(conv, 3800, 6000, Sensor::RUNNING);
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
    bool tolerate_door_fault = false;              // the scenario injects a door fault under a gate lease
    std::vector<std::pair<std::string, std::string>> start_at;  // vehicle id -> start node (default: its home)
    std::function<void(Ms, Core&, sim::Plant&)> probe;
};

struct Result {
    bool all_done = false;
    Ms done_ms = -1, max_gap = 0;  // max_gap: the longest time without an order completing (simulated ms)
    int violations = 0, done = 0, orders = 0, door_crossings = 0, conveyor_picks = 0, lift_places = 0, lift_up = 0, hard_stops = 0;
    std::set<int> vehicles_used;
    std::vector<std::string> journal;
    std::string first_violation;
    double min_separation = 1e9;
    std::uint64_t drops = 0;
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
    Ms last_progress = 0;
    int last_done = 0;
    auto violate = [&](Ms now, const std::string& what) {
        if (!res.violations) res.first_violation = "t=" + std::to_string(now) + " " + what;
        ++res.violations;
    };
    const Geometry& g = geometry();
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
            for (int j = i + 1; j < V; ++j)
                for (int zi : t.vehicle(i).zones)
                    for (int zj : t.vehicle(j).zones)
                        if (g.conflict(site::fleet[i].cls, zi, site::fleet[j].cls, zj))
                            violate(now, std::string("zone conflict ") + site::fleet[i].id + ":" + zone_name(zi) + " " +
                                             site::fleet[j].id + ":" + zone_name(zj));
        bool gate_leased = false, approach_leased = false;
        for (int i = 0; i < V; ++i)
            for (int z : t.vehicle(i).zones)
                if (z >= N) {
                    gate_leased = gate_leased || guarded(kDoor, z - N);
                    approach_leased = approach_leased || guarded(kLift, z - N);
                }
        bool door_faulted = sc.tolerate_door_fault && (plant.cell(kDoor).fault || core->cell(kDoor).state() == CellState::FAULT);
        if (gate_leased && !door_faulted && (core->cell(kDoor).state() != CellState::OPEN_LOCKED || plant.cell(kDoor).pos < 1))
            violate(now, std::string("gate leased while door ") + name(core->cell(kDoor).state()));
        if (gate_leased && t.demand(kDoor).want == Want::CLOSE) violate(now, "door close demanded under a gate lease");
        if (approach_leased && (core->cell(kLift).state() != CellState::HOME_LOCKED || plant.cell(kLift).pos > 0))
            violate(now, std::string("lift approach leased while lift ") + name(core->cell(kLift).state()));
        int conveyor_node = site::destinations[site::cells[kConveyor].station].node;
        for (int i = 0; i < V; ++i) {
            const sim::VehiclePlant& p = plant.vehicle(i);
            const Permit& pm = t.permit(i);
            if (t.ticks() != last_tick && pm.task != TaskCmd::NONE && t.vehicle(i).zones == std::vector<int>{conveyor_node}) {
                CellState need = pm.task == TaskCmd::PICK ? CellState::STOPPED_LOADED : CellState::STOPPED_EMPTY;
                if (t.cell_view(kConveyor).state != need || core->cell(kConveyor).state() != need)
                    violate(now, std::string("conveyor handle permit in ") + name(core->cell(kConveyor).state()));
            }
            int pz = plant.physical_zone(i);
            const auto& zones = t.vehicle(i).zones;
            if (t.vehicle(i).synced && !t.vehicle(i).breach && std::find(zones.begin(), zones.end(), pz) == zones.end())
                violate(now, std::string(site::fleet[i].id) + " outside its lease at " + zone_name(pz));
            if (t.vehicle(i).breach) violate(now, std::string(site::fleet[i].id) + " breach " + t.vehicle(i).breach_reason);
            if (pz == N + gate && last_zone[i] != pz) ++res.door_crossings;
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
        for (const auto& o : t.orders()) done += o.state == OrderState::DONE;
        if (done != last_done) { last_done = done; last_progress = now; }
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
            std::cout << t.fleet_text(now) << t.orders_text() << t.cells_text(now);
            break;
        }
    }
    for (int i = 0; i < V; ++i) res.hard_stops += plant.vehicle(i).hard_stops;
    for (const auto& o : core->traffic().orders())
        if (o.veh >= 0) res.vehicles_used.insert(o.veh);
    res.journal = plant.journal();
    res.conveyor_picks = count_records(res.journal, "PICKED", "conveyor");
    res.lift_places = count_records(res.journal, "PLACED", "storage");
    res.lift_up = plant.cell(kLift).raised_total;
    res.drops = core->dropped();
    if (!res.all_done) std::cout << core->traffic().fleet_text(sc.end_ms) << core->traffic().orders_text() << core->traffic().cells_text(sc.end_ms);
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
    s.tolerate_door_fault = true;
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

int main(int argc, char** argv) {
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
    test_second_sender();
    test_random_streams();
    test_replay();
    test_obstruction();
    test_door_fault();
    test_estop_and_stale();
    std::cout << (g_failures ? "FAILED " : "PASSED ") << g_checks - g_failures << "/" << g_checks << " checks" << std::endl;
    return g_failures ? 1 : 0;
}
