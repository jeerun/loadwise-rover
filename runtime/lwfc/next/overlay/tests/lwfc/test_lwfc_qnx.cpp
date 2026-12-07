// Host tests of the portable logic of the LWFC QNX processes (include/lwfc/qnx/*.hpp): IPC structures and their
// checks, sender authority, the gateway's frame handling, period statistics, the supervisor's respawn policy, journal
// recovery offsets, and the registered shift run through the split process logic (gateway + traffic service + three
// cell services exchanging the real IPC structures) on simulated time, including a door cell killed during a
// crossing and lwfc_traffic restarted from its journal. Host build only: none of this is QNX evidence; the OS parts
// (MsgSend, timers, posix_spawn, resource manager) are exercised only on the QNX guest.
#include <cmath>
#include <iostream>
#include <set>
#include <sstream>
#include <string>
#include <vector>

#include "lwfc/qnx/gateway.hpp"
#include "lwfc/qnx/journal_file.hpp"
#include "lwfc/qnx/msg.hpp"
#include "lwfc/qnx/period.hpp"
#include "lwfc/qnx/services.hpp"
#include "lwfc/qnx/supervision.hpp"
#include "lwfc/replay.hpp"
#include "plant_sim.hpp"
#include "split_core.hpp"

using namespace lwfc;

static int g_checks = 0, g_failures = 0;
#define CHECK(cond, msg)                                                         \
    do {                                                                         \
        ++g_checks;                                                              \
        if (!(cond)) {                                                           \
            ++g_failures;                                                        \
            std::ostringstream os_;                                              \
            os_ << msg;                                                          \
            std::cout << "FAIL " << __LINE__ << ": " << os_.str() << std::endl;  \
        }                                                                        \
    } while (0)

static std::string frame(const proto::Frame& f) { return proto::format(f); }

// ---------------------------------------------------------------------------------------------------------------
static void test_messages() {
    CHECK(ipc::kRoster > ipc::kSystemMax && ipc::kStatus > ipc::kSystemMax, "message types above _IO_MAX");
    CHECK(ipc::request_size(ipc::kVehObs) == sizeof(ipc::VehObsMsg) && ipc::request_size(ipc::kOp) == sizeof(ipc::OpMsg) &&
              ipc::request_size(0x0100) == 0 && ipc::request_size(0x4c7f) == 0,
          "request sizes by type");
    std::cout << "ipc sizes: roster " << sizeof(ipc::RosterMsg) << " vobs " << sizeof(ipc::VehObsMsg) << "/" << sizeof(ipc::VehObsReply)
              << " cobs " << sizeof(ipc::CellObsMsg) << "/" << sizeof(ipc::CellObsReply) << " report " << sizeof(ipc::CellReportMsg)
              << "/" << sizeof(ipc::CellReportReply) << " op " << sizeof(ipc::OpMsg) << " status " << sizeof(ipc::StatusMsg)
              << std::endl;

    proto::Frame f;
    std::string vobs = "LWFC1 VOBS r 1 CV1 west_n - 0 30 10 0 0 - IDLE";
    CHECK(proto::parse(vobs, f) == proto::Error::NONE, "a valid VOBS parses: " << vobs);
    ipc::VehObsMsg m = ipc::from_frame_vobs(f);
    proto::Frame back;
    CHECK(ipc::to_frame(m, back) && back.veh == f.veh && back.node == f.node && back.x == f.x, "VOBS request round trip");
    auto bad = [&](auto mutate, const char* what) {
        ipc::VehObsMsg x = m;
        mutate(x);
        proto::Frame g;
        CHECK(!ipc::to_frame(x, g), "out-of-range VOBS refused: " << what);
    };
    bad([](ipc::VehObsMsg& x) { x.veh = V; }, "vehicle");
    bad([](ipc::VehObsMsg& x) { x.node = N; }, "node");
    bad([](ipc::VehObsMsg& x) { x.edge = 0; x.node = -1; }, "edge without node");
    bad([](ipc::VehObsMsg& x) { x.progress = 1.5; }, "progress");
    bad([](ipc::VehObsMsg& x) { x.speed = std::nan(""); }, "NaN speed");
    bad([](ipc::VehObsMsg& x) { x.x = 1e9; }, "x far outside the site");
    bad([](ipc::VehObsMsg& x) { x.task = 99; }, "task state");
    bad([](ipc::VehObsMsg& x) { x.h.magic ^= 1; }, "magic");
    bad([](ipc::VehObsMsg& x) { x.h.version = 2; }, "version");

    ipc::CellObsMsg c = ipc::make<ipc::CellObsMsg>(ipc::kCellObs);
    c.cell = kDoor;
    c.sensor = int(Sensor::OPEN);
    CHECK(ipc::cell_obs_ok(c, kDoor), "a door observation is accepted by the door cell");
    CHECK(!ipc::cell_obs_ok(c, kLift), "the lift cell refuses a door observation");
    c.sensor = int(Sensor::RAISED);
    CHECK(!ipc::cell_obs_ok(c, kDoor), "a lift sensor state is refused by the door cell");
    c.sensor = int(Sensor::OPEN);
    c.fault = 2;
    CHECK(!ipc::cell_obs_ok(c, kDoor), "a fault flag other than 0/1 is refused");

    ipc::OpMsg op = ipc::op_msg("ORDER A1 dispatch shipping case", ipc::kFromControlFile);
    proto::Op o;
    CHECK(ipc::op_of(op, o) == proto::Error::NONE && o.kind == proto::OpKind::ORDER, "operator line request");
    std::memset(op.line, 'A', sizeof op.line);
    CHECK(ipc::op_of(op, o) == proto::Error::FRAMING, "an unterminated operator line is refused");
    op = ipc::op_msg("ESTOP now", ipc::kFromGateway);
    CHECK(ipc::op_of(op, o) == proto::Error::FIELDS, "a malformed operator line is refused");
    op = ipc::op_msg("ESTOP", ipc::OpSource(7));
    CHECK(ipc::op_of(op, o) == proto::Error::FRAMING, "an unknown operator source is refused");
}

static void test_authority() {
    ipc::Authority a;
    ipc::RosterMsg r = ipc::make<ipc::RosterMsg>(ipc::kRoster);
    int pids[ipc::kRoles] = {10, 11, 12, 13, 14, 15};
    for (int k = 0; k < ipc::kRoles; ++k) r.pid[k] = pids[k];
    CHECK(!a.may_send(ipc::kVehObs, 14, -1, 1), "nothing is accepted before the roster");
    a.set(r);
    CHECK(a.may_send(ipc::kRoster, 1, -1, 1) && !a.may_send(ipc::kRoster, 14, -1, 1), "only the parent sends the roster");
    CHECK(a.may_send(ipc::kVehObs, 14, -1, 1) && !a.may_send(ipc::kVehObs, 15, -1, 1), "only the gateway sends VOBS");
    CHECK(a.may_send(ipc::kCellReport, 11, kDoor, 1) && !a.may_send(ipc::kCellReport, 11, kLift, 1) &&
              !a.may_send(ipc::kCellReport, 14, kDoor, 1),
          "a cell reports only for its own cell");
    CHECK(a.may_send(ipc::kOp, 14, -1, 1) && a.may_send(ipc::kOp, 15, -1, 1) && !a.may_send(ipc::kOp, 11, -1, 1),
          "operator lines come from the gateway or the control file");
    CHECK(a.may_send(ipc::kText, 15, -1, 1) && !a.may_send(ipc::kText, 14, -1, 1), "text views only for the resource manager");
    CHECK(!a.may_send(ipc::kVehObs, 0, -1, 1) && !a.may_send(ipc::kCellReport, 0, kDoor, 1), "pid 0 is never trusted");
    r.pid[ipc::kRoleGw] = 0;
    a.set(r);
    CHECK(!a.may_send(ipc::kVehObs, 14, -1, 1) && !a.may_send(ipc::kVehObs, 0, -1, 1), "a dead gateway's pid is no longer trusted");
}

static void test_gateway() {
    ipc::Gateway gw("run-a", 4242);
    proto::Frame hello;
    hello.type = proto::Type::HELLO;
    hello.run = "run-a";
    hello.site16 = site::site_sha256_16;
    auto w = gw.accept(0, frame(hello), "p1");
    CHECK(w.action == ipc::Gateway::Action::REPLY && w.reply == "LWFC1 READY run-a 4242", "HELLO -> READY with the gateway pid: " << w.reply);
    proto::Frame vobs;
    vobs.type = proto::Type::VOBS;
    vobs.run = "run-a";
    vobs.seq = 5;
    vobs.veh = 0;
    vobs.node = 0;
    vobs.x = 30;
    vobs.y = 10;
    w = gw.accept(0, frame(vobs), "p1");
    CHECK(w.action == ipc::Gateway::Action::VEHICLE && w.seq == 5 && w.vobs.veh == 0, "a paired VOBS is forwarded");
    w = gw.accept(0, frame(vobs), "p1");
    CHECK(w.action == ipc::Gateway::Action::NONE && gw.drops().at("SEQUENCE") == 1, "a repeated seq is dropped");
    w = gw.accept(0, frame(vobs), "p2");
    CHECK(w.action == ipc::Gateway::Action::NONE && gw.drops().at("UNPAIRED") == 1, "an unpaired sender is dropped");
    vobs.run = "other";
    vobs.seq = 6;
    w = gw.accept(0, frame(vobs), "p1");
    CHECK(w.action == ipc::Gateway::Action::NONE && gw.drops().at("UNKNOWN_RUN") == 1, "another run is dropped");
    hello.site16 = "0000000000000000";
    w = gw.accept(0, frame(hello), "p3");
    CHECK(w.action == ipc::Gateway::Action::NONE && gw.drops().at("WRONG_SITE") == 1, "a HELLO for another site is dropped");
    w = gw.accept(0, "LWFC1 READY run-a 1", "p1");
    CHECK(w.action == ipc::Gateway::Action::NONE && gw.drops().at("WRONG_DIRECTION") == 1, "a controller frame from the plant is dropped");
    w = gw.accept(0, "LWFC1  VOBS", "p1");
    CHECK(w.action == ipc::Gateway::Action::NONE && gw.drops().at("FRAMING") == 1, "bad framing is dropped");
    hello.site16 = site::site_sha256_16;
    // One plant per run: while p1 is heard from, another sender's HELLO is refused and it never gets a VCMD.
    for (int k = 0; k < 10; ++k) gw.accept(100 * k, frame(hello), "q" + std::to_string(k));
    CHECK(gw.paired_senders() == std::vector<std::string>{"p1"} && gw.drops().count("FOREIGN_SENDER") && gw.drops().at("FOREIGN_SENDER") == 10,
          "a second sender cannot pair while the plant is heard from");
    vobs.run = "run-a";
    vobs.seq = 6;
    w = gw.accept(1000, frame(vobs), "q3");
    CHECK(w.action == ipc::Gateway::Action::NONE && gw.drops().at("UNPAIRED") == 2, "the refused sender's VOBS is dropped");
    w = gw.accept(1000, frame(vobs), "p1");
    CHECK(w.action == ipc::Gateway::Action::VEHICLE, "the paired plant continues");
    // The plant restarts on a new socket: after 2 s of silence from p1 the new socket pairs; p1 is then foreign.
    w = gw.accept(2900, frame(hello), "p9");
    CHECK(w.action == ipc::Gateway::Action::NONE, "takeover refused 1.9 s after the plant was last heard");
    w = gw.accept(3000, frame(hello), "p9");
    CHECK(w.action == ipc::Gateway::Action::REPLY && gw.paired_senders() == std::vector<std::string>{"p9"} &&
              gw.pairing().takeovers() == 1, "a silent plant is replaced after 2 s");
    w = gw.accept(3000, frame(vobs), "p1");
    CHECK(w.action == ipc::Gateway::Action::NONE, "the old socket is no longer paired");
    w = gw.accept(3500, frame(hello), "p1");
    CHECK(w.action == ipc::Gateway::Action::NONE, "p1 cannot take back the session while p9 is heard from");
    {  // a fresh gateway paired with p1 for the reply tests below
        ipc::Gateway g2("run-a", 4242);
        g2.accept(0, frame(hello), "p1");
        gw = g2;
    }

    // Owner replies become frames; ROUTE goes out for a new version and again after 1 s.
    vobs.run = "run-a";
    vobs.seq = 7;
    w = gw.accept(0, frame(vobs), "p1");
    ipc::VehObsReply r{};
    r.motion = int(Motion::GO);
    r.end_node = site::edges[0].b;
    r.speed = 0.5;
    r.valid_ms = 300;
    r.task_cmd = 0;
    r.route_version = r.vehicle_route_version = (1u << 20) | 1;
    r.route_len = 2;
    r.route[0] = std::int16_t(site::edges[0].a);
    r.route[1] = std::int16_t(site::edges[0].b);
    ipc::put(r.reason, "GRANTED");
    auto out = gw.vehicle_reply(100, w, r);
    CHECK(out.size() == 2 && out[0].rfind("LWFC1 ROUTE run-a CV1", 0) == 0 && out[1].rfind("LWFC1 VCMD run-a 7 CV1 GO", 0) == 0,
          "ROUTE then VCMD: " << (out.empty() ? "" : out[0]));
    out = gw.vehicle_reply(600, w, r);
    CHECK(out.size() == 1, "no ROUTE repeat within 1 s");
    out = gw.vehicle_reply(1100, w, r);
    CHECK(out.size() == 2, "ROUTE repeated after 1 s");
    r.end_node = -1;
    std::uint64_t before = gw.dropped();
    out = gw.vehicle_reply(1200, w, r);
    CHECK(out.empty() && gw.dropped() == before + 1, "a GO without an end node from the owner is never sent");
    r.end_node = N + 3;
    out = gw.vehicle_reply(1200, w, r);
    CHECK(out.empty(), "an out-of-range end node from the owner is never sent");
    ipc::StatusReply s{};
    s.guest_ms = 123456;
    s.traffic_pid = 77;
    s.ticks = 9;
    CHECK(gw.status_frame(s) == "LWFC1 STATUS run-a 123456 77 9 0", "STATUS frame: " << gw.status_frame(s));
}

static void test_period() {
    ipc::PeriodStats p(20000000);
    std::uint64_t t = 1000000000;
    for (int k = 0; k < 1000; ++k) {
        p.release(t);
        p.done(t + 150000 + std::uint64_t(k % 10) * 1000);
        t += k == 500 ? 41000000 : 20000000 + std::uint64_t(k % 7) * 30000;  // one late release of 41 ms
    }
    ipc::PeriodSummary s = p.summary();
    CHECK(s.ticks == 1000 && s.period_us == 20000, "period ticks " << s.ticks);
    CHECK(s.p50_us >= 20060 && s.p50_us <= 20110, "p50 interval " << s.p50_us);
    CHECK(s.p95_us >= 20150 && s.p95_us <= 20190, "p95 interval " << s.p95_us);
    CHECK(s.max_us == 41000 && s.overruns == 1, "max " << s.max_us << " overruns " << s.overruns);
    CHECK(s.work_max_us == 159 && s.work_p50_us >= 154 && s.work_p50_us <= 156, "work p50 " << s.work_p50_us << " max " << s.work_max_us);
    ipc::IpcStats ipc;
    for (int k = 1; k <= 100; ++k) ipc.replied(std::uint64_t(k) * 1000);
    ipc.timed_out();
    ipc::IpcSummary i = ipc.summary();
    // 2 us bins: the 50th sample (50 us) lies in [50, 52) us and is reported as the bin's upper edge.
    CHECK(i.sent == 101 && i.replied == 100 && i.timeouts == 1 && i.max_us == 100 && i.p50_us == 52 && i.p95_us == 96,
          "ipc p50 " << i.p50_us << " p95 " << i.p95_us << " max " << i.max_us);
    ipc::LatencyStats lat;
    CHECK(lat.summary().count == 0 && lat.summary().max_us == 0, "empty latency summary");
    for (int k = 1; k <= 1000; ++k) lat.add(std::uint64_t(k) * 1000);  // 1 us .. 1000 us
    lat.add(60000000);                                                 // 60 ms: overflow bin, exact maximum kept
    ipc::LatencySummary l = lat.summary();
    CHECK(l.count == 1001 && l.max_us == 60000, "latency count " << l.count << " max " << l.max_us);
    CHECK(l.p50_us == 502 && l.p95_us == 952 && l.p99_us == 992,
          "latency p50 " << l.p50_us << " p95 " << l.p95_us << " p99 " << l.p99_us);
}

static void test_restart_policy() {
    super::RestartPolicy p;
    super::Decision d = p.died(10000, 0);
    CHECK(!d.latch && d.backoff_ms == 500 && d.deaths_in_window == 1, "first death: 0.5 s");
    d = p.died(20000, 10500);
    CHECK(!d.latch && d.backoff_ms == 1000 && d.deaths_in_window == 2, "second death: 1 s");
    d = p.died(75000, 21000);
    CHECK(!d.latch && d.backoff_ms == 2000 && d.deaths_in_window == 2 && d.consecutive == 3, "third consecutive death outside the window: 2 s");
    d = p.died(79000, 77000);  // 20 s, 75 s and 79 s lie inside one 60 s window
    CHECK(d.latch && p.latched() && d.deaths_in_window == 3, "three deaths in 60 s latch OUT_OF_SERVICE");
    p.reset();
    d = p.died(200000, 190000);
    CHECK(!d.latch && d.backoff_ms == 500, "a reset clears the latch and the series");
    d = p.died(300000, 200500);
    CHECK(!d.latch && d.backoff_ms == 500 && d.consecutive == 1, "a process that ran 60 s starts a new series");
    super::RestartPolicy q;
    q.died(0, 0);
    q.died(1000, 500);
    d = q.died(2000, 2000);
    CHECK(d.latch, "three quick deaths latch");
    CHECK(super::table[ipc::kRoleTraffic].priority == 22 && super::table[ipc::kRoleDoor].priority == 20 &&
              super::table[ipc::kRoleLift].priority == 20 && super::table[ipc::kRoleConveyor].priority == 18 &&
              super::table[ipc::kRoleGw].priority == 15 && super::kSuperPriority == 30,
          "spawn table priorities follow the spec");
}

static void test_journal_scan() {
    auto s = ipc::scan_journal("a\nb\n\nc");
    CHECK(s.lines.size() == 3 && s.lines[2] == "c" && !s.newline[2], "scan skips empty lines and sees the torn tail");
    auto k = ipc::keep_prefix(s, 2);
    CHECK(k.first == 4 && !k.second, "keep two lines: 4 bytes");
    k = ipc::keep_prefix(s, 3);
    CHECK(k.first == 6 && k.second, "keep a last line without newline: add one");
    k = ipc::keep_prefix(s, 0);
    CHECK(k.first == 0, "nothing applied: empty file");
    // A real journal with a torn record: recovery applies the valid prefix only.
    Traffic t;
    t.start(5);
    t.order(10, "J1", 1, 2, LoadKind::CASE);
    auto lines = t.take_journal();
    std::string bytes;
    for (auto& l : lines) bytes += l + "\n";
    bytes += lines.back().substr(0, 20);  // torn
    auto scan = ipc::scan_journal(bytes);
    Traffic u;
    int applied = u.start(50, &scan.lines);
    auto keep = ipc::keep_prefix(scan, applied);
    CHECK(applied == int(lines.size()) && !u.recovery_error().empty() && keep.first == bytes.size() - 20 && !keep.second,
          "torn record cut at its start: applied " << applied << " keep " << keep.first);
}

static void test_services() {
    ipc::TrafficService svc(500);
    svc.start(0, nullptr);
    ipc::RosterMsg r = ipc::make<ipc::RosterMsg>(ipc::kRoster);
    for (int k = 0; k < ipc::kRoles; ++k) r.pid[k] = 600 + k;
    ipc::RosterReply rr;
    CHECK(svc.roster(0, r, rr) == 0 && rr.traffic_pid == 500, "first roster loses nothing");
    ipc::CellService door(kDoor);
    ipc::CellReportReply cr;
    ipc::CellReportMsg rep = door.report(ipc::PeriodSummary{}, ipc::IpcSummary{});
    CHECK(svc.cell(10, rep, cr) && cr.gw_pid == 600 + ipc::kRoleGw, "a cell report is answered with the gateway pid");
    CHECK(door.accept(cr) && door.gw_pid() == 600 + ipc::kRoleGw, "the cell adopts the reply");
    ipc::CellReportReply wrong = cr;
    wrong.want = int(Want::RAISE);
    CHECK(!door.accept(wrong), "a lift demand is refused by the door cell");
    ipc::CellObsMsg obs = ipc::make<ipc::CellObsMsg>(ipc::kCellObs);
    obs.cell = kDoor;
    obs.sensor = int(Sensor::OPEN);
    ipc::CellObsReply orr;
    CHECK(door.observe(20, obs, orr) && orr.changed && CellState(orr.state) == CellState::OPEN_LOCKED, "observation answered with the state");
    rep = door.report(ipc::PeriodSummary{}, ipc::IpcSummary{});
    svc.cell(30, rep, cr);
    CHECK(svc.traffic().cell_view(kDoor).state == CellState::OPEN_LOCKED, "traffic sees the reported state");
    r.pid[ipc::kRoleDoor] = 0;  // the door process died
    CHECK(svc.roster(40, r, rr) == 1 && rr.lost_cells == 1, "the roster reports the lost door cell");
    CHECK(svc.traffic().cell_view(kDoor).state == CellState::UNKNOWN && svc.traffic().cell_view(kDoor).at == 40,
          "a lost cell's state is UNKNOWN at once");
    std::string cells = svc.text(50, ipc::kTextCells);
    CHECK(cells.find("period lwfc_traffic 500") != std::string::npos && cells.find("journal ") != std::string::npos,
          "the cells view carries period and journal lines");
    ipc::OpMsg op = ipc::op_msg("CLOSE nope", ipc::kFromControlFile);
    ipc::OpReply opr;
    svc.op(60, op, opr);
    CHECK(!opr.accepted && ipc::get(opr.reason) == "BAD_LINE:ENTITY", "an unknown edge is rejected: " << ipc::get(opr.reason));
}

// ---------------------------------------------------------------------------------------------------------------
struct SplitScenario {
    std::string name;
    std::vector<std::pair<Ms, std::string>> ops;
    std::vector<Ms> conveyor_cases;
    Ms restart_at = -1;         // lwfc_traffic killed and respawned from its journal
    bool kill_door = false;     // lwfc_cell door_f killed while a vehicle holds the gate lease
    int kill_moving = -1;       // this cell's process killed while its plant actuator is mid-travel (door: opening)
    Ms kill_after = 20000, respawn_delay = 500;
    Ms end_ms = 900000;
};
struct SplitResult {
    bool all_done = false;
    int violations = 0, orders = 0, done = 0, door_crossings = 0;
    Ms done_ms = -1, killed_at = -1, held_within_ms = -1;
    int faults_after_respawn = 0;  // steps with the respawned cell in FAULT
    std::string first_violation;
    std::vector<std::string> journal;
    std::uint64_t drops = 0, refused = 0;
    std::set<int> vehicles;
};

static SplitScenario registered_shift() {
    SplitScenario s;
    s.name = "split-shift";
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

static SplitResult run_split(const SplitScenario& sc) {
    SplitResult res;
    TrafficConfig cfg;
    cfg.record_inputs = true;
    sim::SplitCore core("lwfc-split", cfg);
    core.start(0);
    sim::PlantT<sim::SplitCore> plant(&core, "lwfc-split");
    plant.cell(kConveyor).arrivals = sc.conveyor_cases;
    plant.hello(0);
    int gate = -1, approach = -1;
    for (int e = 0; e < E; ++e) {
        if (guarded(kDoor, e)) gate = e;
        if (guarded(kLift, e)) approach = e;
    }
    std::size_t next_op = 0;
    std::vector<int> last_zone(V, -1);
    Ms respawn_at = -1, last_progress = 0;
    int last_done = 0;
    auto violate = [&](Ms now, const std::string& what) {
        if (!res.violations) res.first_violation = "t=" + std::to_string(now) + " " + what;
        ++res.violations;
    };
    const Geometry& g = geometry();
    for (Ms now = sim::kStepMs; now <= sc.end_ms; now += sim::kStepMs) {
        Traffic& t = core.traffic();
        if (sc.restart_at >= 0 && now == sc.restart_at) {
            auto lines = plant.journal();
            int applied = core.restart_traffic(now, lines);
            CHECK(applied == int(lines.size()), sc.name << ": journal fully applied after the restart " << applied << "/" << lines.size());
        }
        if (sc.kill_door && res.killed_at < 0 && now >= sc.kill_after) {
            bool gate_leased = false;
            for (int i = 0; i < V; ++i)
                for (int z : t.vehicle(i).zones) gate_leased = gate_leased || z == N + gate;
            if (gate_leased) {
                core.kill_cell(now, kDoor);
                res.killed_at = now;
                respawn_at = now + sc.respawn_delay;
            }
        }
        const int victim = sc.kill_moving >= 0 ? sc.kill_moving : kDoor;
        if (sc.kill_moving >= 0 && res.killed_at < 0 && now >= sc.kill_after) {
            const auto& k = plant.cell(sc.kill_moving);
            if ((sc.kill_moving == kDoor ? k.dir > 0 : k.dir != 0) && k.pos > 0 && k.pos < 1) {
                core.kill_cell(now, sc.kill_moving);
                res.killed_at = now;
                respawn_at = now + sc.respawn_delay;
            }
        }
        if (respawn_at >= 0 && now >= respawn_at) {
            core.respawn_cell(now, victim);
            respawn_at = -1;
        }
        if (res.killed_at >= 0 && respawn_at < 0 && core.cell(victim).state() == CellState::FAULT) ++res.faults_after_respawn;
        while (next_op < sc.ops.size() && sc.ops[next_op].first <= now) {
            const std::string& line = sc.ops[next_op].second;
            std::string ack = plant.op(now, line);
            CHECK(ack.rfind("ACCEPTED", 0) == 0, sc.name << ": op accepted: " << line << " -> " << ack);
            if (line == "ESTOP")
                for (int i = 0; i < V; ++i)
                    if (core.traffic().permit(i).motion != Motion::STOP) violate(now, "ESTOP did not stop every permit");
            ++next_op;
        }
        plant.step(now);
        Traffic& tt = core.traffic();
        // ---- invariants ------------------------------------------------------------------------------------------
        for (int i = 0; i < V; ++i)
            for (int j = i + 1; j < V; ++j)
                for (int zi : tt.vehicle(i).zones)
                    for (int zj : tt.vehicle(j).zones)
                        if (g.conflict(site::fleet[i].cls, zi, site::fleet[j].cls, zj))
                            violate(now, std::string("zone conflict ") + site::fleet[i].id + " " + site::fleet[j].id);
        bool door_alive = respawn_at < 0;
        for (int i = 0; i < V; ++i) {
            int pz = plant.physical_zone(i);
            const auto& v = tt.vehicle(i);
            if (pz == N + gate && plant.cell(kDoor).pos < 1) violate(now, std::string(site::fleet[i].id) + " in the door opening while it is not open");
            if (pz == N + approach && plant.cell(kLift).pos > 0) violate(now, std::string(site::fleet[i].id) + " on the lift approach while the lift is up");
            if (v.breach) violate(now, std::string(site::fleet[i].id) + " lease breach " + v.breach_reason);
            if (v.synced && !v.breach && std::find(v.zones.begin(), v.zones.end(), pz) == v.zones.end())
                violate(now, std::string(site::fleet[i].id) + " outside its lease");
            for (int z : v.zones)
                if (z == N + gate && door_alive && tt.cell_view(kDoor).state == CellState::OPEN_LOCKED &&
                    core.cell(kDoor).state() != CellState::OPEN_LOCKED)
                    violate(now, "traffic trusts an open door that the cell does not hold");
            if (pz == N + gate && last_zone[std::size_t(i)] != pz) ++res.door_crossings;
            last_zone[std::size_t(i)] = pz;
            for (int j = i + 1; j < V; ++j) {
                const auto &p = plant.vehicle(i), &q = plant.vehicle(j);
                double d = std::hypot(p.x - q.x, p.y - q.y), need = site::disc_radius_m[p.cls] + site::disc_radius_m[q.cls];
                if (d < need - 0.1) violate(now, std::string("disc overlap ") + site::fleet[i].id + " " + site::fleet[j].id);
            }
        }
        // After the door process dies, every vehicle that leases the gate holds (or stops) at the next tick.
        if (res.killed_at >= 0 && res.held_within_ms < 0) {
            bool all_held = true;
            for (int i = 0; i < V; ++i)
                for (int z : tt.vehicle(i).zones)
                    if (z == N + gate && tt.permit(i).motion == Motion::GO) all_held = false;
            if (all_held) res.held_within_ms = now - res.killed_at;
        }
        int done = 0;
        for (const auto& o : tt.orders()) done += o.state == OrderState::DONE;
        if (done != last_done) { last_done = done; last_progress = now; }
        res.done = done;
        res.orders = int(tt.orders().size());
        if (res.orders && done == res.orders && next_op == sc.ops.size() && tt.lift_load() == 0 &&
            tt.demand(kLift).want == Want::HOME && core.cell(kLift).state() == CellState::HOME_LOCKED) {
            res.all_done = true;
            res.done_ms = now;
            break;
        }
        if (now - last_progress > 180000) {
            violate(now, "no order completed for 180 s");
            std::cout << tt.fleet_text(now) << tt.orders_text() << tt.cells_text(now);
            break;
        }
    }
    for (const auto& o : core.traffic().orders())
        if (o.veh >= 0) res.vehicles.insert(o.veh);
    res.journal = plant.journal();
    res.drops = core.dropped();
    res.refused = core.refused();
    return res;
}

static void report(const SplitResult& r, const std::string& name) {
    std::cout << name << ": orders " << r.done << "/" << r.orders << " done_ms " << r.done_ms << " violations " << r.violations
              << " door_crossings " << r.door_crossings << " vehicles " << r.vehicles.size() << " drops " << r.drops << " refused "
              << r.refused << " journal " << r.journal.size();
    if (r.killed_at >= 0) std::cout << " door_killed_at " << r.killed_at << " gate_held_within_ms " << r.held_within_ms;
    if (!r.first_violation.empty()) std::cout << " first: " << r.first_violation;
    std::cout << std::endl;
}

static int count(const std::vector<std::string>& journal, const std::string& needle) {
    int n = 0;
    for (const auto& l : journal) n += l.find(needle) != std::string::npos;
    return n;
}

static void test_split_shift() {
    SplitResult a = run_split(registered_shift());
    report(a, "split-shift");
    CHECK(a.all_done && a.orders == 12, "the registered shift completes through the split process logic");
    CHECK(a.violations == 0, "no invariant violation: " << a.first_violation);
    CHECK(a.vehicles.size() == 5 && a.door_crossings >= 3, "five vehicles and three door crossings");
    CHECK(a.drops == 0 && a.refused == 0, "no frame dropped and no request refused: drops " << a.drops << " refused " << a.refused);
    ReplayResult rr = replay(a.journal);
    std::cout << "split-shift replay: incarnations " << rr.incarnations << " inputs " << rr.inputs << " compared " << rr.compared
              << " mismatches " << rr.mismatches << std::endl;
    CHECK(rr.ok() && rr.compared == a.journal.size() && rr.unrecorded == 0, "the split journal replays bit for bit: " << rr.first_mismatch);
    SplitResult b = run_split(registered_shift());
    CHECK(a.journal == b.journal, "the split shift is deterministic");
}

static void test_split_faults() {
    SplitScenario k = registered_shift();
    k.name = "split-door-killed";
    k.kill_door = true;
    SplitResult r = run_split(k);
    report(r, k.name);
    CHECK(r.killed_at >= 0, "the door cell was killed under a gate lease");
    CHECK(r.held_within_ms >= 0 && r.held_within_ms <= 60, "every gate lessee held within one traffic tick: " << r.held_within_ms << " ms");
    CHECK(r.all_done && r.violations == 0, "the shift completes after the door cell respawns: " << r.first_violation);
    CHECK(count(r.journal, " " + std::to_string(r.killed_at) + " I CELL door_f UNKNOWN 0 ") == 1,
          "the loss is a recorded input at the time of the roster");
    ReplayResult rr = replay(r.journal);
    CHECK(rr.ok() && rr.compared == r.journal.size(), "the journal with a lost cell replays bit for bit: " << rr.first_mismatch);

    // Regression (lwfc/host report, door-cell-kill risk): a cell process killed while its actuator is mid-travel. The
    // respawned cell finds the door opening or the lift moving; it must adopt the current demand from its first report
    // reply and never latch a FAULT (UNKNOWN_TRAVEL, or a travel timeout counted from before the demand) that only RESUME
    // would clear: the registered door-cell-kill case has no RESUME.
    for (int c : {kDoor, kLift}) {
        SplitScenario o = registered_shift();
        o.name = std::string("split-") + site::cells[c].name + "-killed-mid-travel";
        o.kill_moving = c;
        o.kill_after = 1000;
        SplitResult q = run_split(o);
        report(q, o.name);
        CHECK(q.killed_at >= 0, o.name << ": the cell process was killed while its actuator moved");
        CHECK(q.faults_after_respawn == 0, o.name << ": the respawned cell never enters FAULT: " << q.faults_after_respawn << " steps");
        CHECK(q.all_done && q.violations == 0, o.name << ": the shift completes after the respawn: " << q.first_violation);
        ReplayResult qr = replay(q.journal);
        CHECK(qr.ok() && qr.compared == q.journal.size(), o.name << ": the journal replays bit for bit: " << qr.first_mismatch);
    }

    SplitScenario t = registered_shift();
    t.name = "split-traffic-restart";
    t.restart_at = 52000;
    SplitResult s = run_split(t);
    report(s, t.name);
    CHECK(s.all_done && s.violations == 0, "the shift completes after lwfc_traffic restarts from its journal: " << s.first_violation);
    CHECK(count(s.journal, " W BOOT ") == 2 && count(s.journal, " W DONE ") == 12, "two incarnations, each order done once");
    ReplayResult sr = replay(s.journal);
    CHECK(sr.ok() && sr.incarnations == 2 && sr.compared == s.journal.size(), "two incarnations replay bit for bit: " << sr.first_mismatch);
}

static void test_split_authority() {
    TrafficConfig cfg;
    sim::SplitCore core("lwfc-auth", cfg);
    core.start(0);
    std::uint64_t before = core.refused();
    CHECK(!core.roster(10, 999), "a roster from a process other than the supervisor is refused");
    ipc::OpReply r = core.control(20, "ESTOP", 999);
    CHECK(!r.accepted && core.refused() == before + 2, "an operator line from an unregistered pid is refused");
    r = core.control(30, "ESTOP");
    CHECK(r.accepted && core.traffic().estopped(), "ESTOP through /dev/lwfc/control");
    r = core.control(40, "RESUME");
    CHECK(r.accepted && !core.traffic().estopped(), "RESUME through /dev/lwfc/control");
    std::string fleet = core.service().text(50, ipc::kTextFleet), orders = core.service().text(50, ipc::kTextOrders);
    CHECK(fleet.rfind("# id class", 0) == 0 && orders.rfind("# id from to", 0) == 0, "fleet and orders views");
}

int main() {
    std::cout << "LWFC QNX-process logic tests (host build; simulated time; not QNX evidence)" << std::endl;
    test_messages();
    test_authority();
    test_gateway();
    test_period();
    test_restart_policy();
    test_journal_scan();
    test_services();
    test_split_authority();
    test_split_shift();
    test_split_faults();
    std::cout << (g_failures ? "FAILED " : "PASSED ") << (g_checks - g_failures) << "/" << g_checks << " checks" << std::endl;
    return g_failures ? 1 : 0;
}
