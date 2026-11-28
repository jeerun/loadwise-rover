// LWFC portable core tests: archived square-dispatch reproduction, LWFC1 protocol, journal, cell laws, and an
// in-process kinematic shift on simulated time (12 orders, 5 vehicles, 3 cells) with every spec invariant checked.
// Usage: test_lwfc <square_dispatch_fixture.txt>   (written by runtime/lwfc/build_lwfc.py)
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <fstream>
#include <functional>
#include <iostream>
#include <memory>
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
    bool record_inputs = false;                    // journal I records for the bit-for-bit replay test
    bool tolerate_door_fault = false;              // the scenario injects a door fault under a gate lease
    std::function<void(Ms, Core&, sim::Plant&)> probe;
};

struct Result {
    bool all_done = false;
    Ms done_ms = -1;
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
        if (now - last_progress > 180000) {
            violate(now, "no order completed for 180 s (deadlock?)");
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

// Regression: the fault-base orders of results/lwfc/shift-f.json with a traffic restart. Without DETOUR_CANCEL a restart
// between 15.5 s and 28 s left FL1 waiting for CV1, whose eviction detour target (infeed) CV2 had meanwhile taken by
// returning home (22 of 111 restart times from 5 s to 60 s deadlocked; found by the host stand-in run of traffic-kill).
static void test_detour_target_taken() {
    int cancelled = 0;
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
    test_protocol();
    test_journal_format();
    test_cells();
    test_ops_and_forgery();
    test_shift();
    test_recovery();
    test_detour_target_taken();
    test_second_sender();
    test_replay();
    test_obstruction();
    test_door_fault();
    test_estop_and_stale();
    std::cout << (g_failures ? "FAILED " : "PASSED ") << g_checks - g_failures << "/" << g_checks << " checks" << std::endl;
    return g_failures ? 1 : 0;
}
