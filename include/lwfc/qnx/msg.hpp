// LWFC private IPC between the QNX processes lwfc_super, lwfc_traffic, lwfc_cell, lwfc_gw and lwfc_statusd.
//
// Every request is a fixed-size, trivially copyable structure that starts with a Header. A server accepts a request
// only when the header matches, the received and the sent lengths both equal the structure size, and the sender's pid
// is the one the supervisor registered for the role that may send that request (see Authority in services.hpp).
// Message types lie above the QNX system range 0.._IO_MAX (511), as name_attach() requires.
//
// Portable C++17 without OS calls, so the host tests exercise the same structures and checks. The LWFC1 UDP protocol
// (protocol.hpp) stays the only public interface; these structures are private to one build of the process set.
#pragma once
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <string>
#include <type_traits>

#include "../protocol.hpp"
#include "../site.hpp"
#include "../types.hpp"

namespace lwfc {
namespace ipc {

constexpr std::uint32_t kMagic = 0x3151574cu;  // the bytes "LWQ1" on a little-endian target
constexpr std::uint16_t kSystemMax = 511;       // _IO_MAX: types up to here belong to the QNX system messages
constexpr std::uint16_t kVersion = 1;

enum Type : std::uint16_t {
    kRoster = 0x4c01,  // lwfc_super   -> lwfc_traffic  pid of every role
    kVehObs,           // lwfc_gw      -> lwfc_traffic  one VOBS, answered with the vehicle's permit and route
    kCellObs,          // lwfc_gw      -> lwfc_cell     one COBS, answered with the cell command
    kCellReport,       // lwfc_cell    -> lwfc_traffic  cell state and period statistics, answered with the demand
    kOp,               // lwfc_gw | lwfc_statusd -> lwfc_traffic  one operator line, answered with the result
    kText,             // lwfc_statusd -> lwfc_traffic  /dev/lwfc/{fleet,cells,orders} text
    kStatus,           // lwfc_gw      -> lwfc_traffic  gateway counters, answered with the STATUS fields
};

// Roles of the process set, in spawn order. A cell role is kRoleDoor + the cell index of site::cells.
enum Role : int { kRoleTraffic = 0, kRoleDoor, kRoleLift, kRoleConveyor, kRoleGw, kRoleStatusd, kRoles };
static_assert(kRoleDoor + kDoor == kRoleDoor && kRoleDoor + kLift == kRoleLift && kRoleDoor + kConveyor == kRoleConveyor,
              "cell roles follow the cell order of the site model");
inline int cell_role(int cell) { return kRoleDoor + cell; }
constexpr const char* role_names[kRoles] = {"lwfc_traffic", "lwfc_cell.door_f", "lwfc_cell.lift_w", "lwfc_cell.conveyor_b",
                                            "lwfc_gw", "lwfc_statusd"};

// Names registered with name_attach() under /dev/name/local/.
constexpr const char* kTrafficName = "lwfc_traffic";
inline std::string cell_service_name(int cell) { return std::string("lwfc_cell_") + site::cells[cell].name; }

// Client timeouts (TimerTimeout on the SEND and REPLY states of every MsgSend).
constexpr std::uint64_t kControlTimeoutNs = 10000000;  // gateway and cells: 10 ms
constexpr std::uint64_t kRosterTimeoutNs = 50000000;   // supervisor: 50 ms (it retries every 100 ms)
constexpr std::uint64_t kStatusdTimeoutNs = 50000000;  // resource manager reads and writes: 50 ms

constexpr int kTrafficPeriodMs = 50;  // TrafficConfig::tick_ms, the period the spec gives
constexpr int kCellPeriodMs = 20;
constexpr std::size_t kReason = 64;
constexpr std::size_t kMaxRoute = 64;
constexpr std::size_t kTextMax = 32768;
static_assert(N <= int(kMaxRoute), "a route fits the fixed reply");

// The type comes first, as in every QNX message, so a server tells LWFC requests from system messages (_IO_CONNECT
// from name_open(), anything <= _IO_MAX) by the first 16 bits.
struct Header {
    std::uint16_t type;
    std::uint16_t version;
    std::uint32_t magic;
};

// Period statistics of a periodic process, from ClockCycles(): the interval between successive timer releases and
// the work time of each release. An overrun is an interval longer than 1.5 periods (a release was late or missed).
struct PeriodSummary {
    std::uint64_t ticks;
    std::uint64_t overruns;
    std::uint32_t period_us, p50_us, p95_us, max_us, min_us;
    std::uint32_t work_p50_us, work_p95_us, work_max_us;
};

// Round trips of a client's MsgSend calls (ClockCycles from just before MsgSend to its return).
struct IpcSummary {
    std::uint64_t sent, replied, timeouts, refused, failed;
    std::uint32_t p50_us, p95_us, max_us, reserved;
};

struct RosterMsg {
    Header h;
    std::int32_t pid[kRoles];
    std::uint32_t generation;
    std::uint32_t reserved;
};
struct RosterReply {
    std::int32_t traffic_pid;
    std::uint32_t generation;
    std::uint32_t incarnation;
    std::int32_t lost_cells;  // bit mask of the cells whose process this roster removed
};

struct VehObsMsg {
    Header h;
    std::int32_t veh, node, edge, load, task, reserved;
    double progress, x, y, yaw, speed;
};
struct VehObsReply {
    std::int32_t motion, end_node, valid_ms, task_cmd;
    double speed;
    std::uint32_t route_version;          // the permit's route version
    std::uint32_t vehicle_route_version;  // the version of the route below
    std::int32_t route_len, reserved;
    std::int16_t route[kMaxRoute];
    char reason[kReason];
};

struct CellObsMsg {
    Header h;
    std::int32_t cell, sensor, obstruction, fault;
};
struct CellObsReply {
    std::int32_t command, valid_ms, state, changed;
    std::uint32_t epoch, reserved;
    char reason[kReason];
};

struct CellReportMsg {
    Header h;
    std::int32_t cell, state, command, adopted;
    std::uint32_t epoch, reserved;
    PeriodSummary period;
    IpcSummary ipc;
    char reason[kReason];
};
struct CellReportReply {
    std::int32_t want, gw_pid;
    std::uint32_t epoch, reset;
};

enum OpSource : std::int32_t { kFromGateway = 1, kFromControlFile = 2 };
struct OpMsg {
    Header h;
    std::int32_t source, reserved;
    char line[proto::kMaxFrame + 8];  // NUL-terminated operator line
};
struct OpReply {
    std::int32_t accepted, reserved;
    char reason[kReason];
};

enum TextKind : std::int32_t { kTextFleet = 0, kTextCells = 1, kTextOrders = 2, kTextKinds };
constexpr const char* text_names[kTextKinds] = {"fleet", "cells", "orders"};
struct TextMsg {
    Header h;
    std::int32_t which, reserved;
};
struct TextReplyHeader {
    std::int32_t length, truncated;
};

struct StatusMsg {
    Header h;
    std::int32_t paired, reserved;
    std::uint64_t rx, tx, dropped, sends_suppressed;
    IpcSummary to_traffic, to_cells;
};
struct StatusReply {
    std::int64_t guest_ms;  // lwfc_traffic's CLOCK_MONOTONIC in ms
    std::uint64_t ticks;
    std::int32_t traffic_pid, estop, all_synced, reserved;
    std::uint32_t incarnation, reserved2;
};

#define LWFC_IPC_POD(T) static_assert(std::is_trivially_copyable<T>::value && std::is_standard_layout<T>::value, #T " is a POD")
LWFC_IPC_POD(Header);
LWFC_IPC_POD(PeriodSummary);
LWFC_IPC_POD(IpcSummary);
LWFC_IPC_POD(RosterMsg);
LWFC_IPC_POD(RosterReply);
LWFC_IPC_POD(VehObsMsg);
LWFC_IPC_POD(VehObsReply);
LWFC_IPC_POD(CellObsMsg);
LWFC_IPC_POD(CellObsReply);
LWFC_IPC_POD(CellReportMsg);
LWFC_IPC_POD(CellReportReply);
LWFC_IPC_POD(OpMsg);
LWFC_IPC_POD(OpReply);
LWFC_IPC_POD(TextMsg);
LWFC_IPC_POD(TextReplyHeader);
LWFC_IPC_POD(StatusMsg);
LWFC_IPC_POD(StatusReply);
#undef LWFC_IPC_POD

// The exact size a request of this type must have, or 0 for an unknown type.
inline std::size_t request_size(std::uint16_t type) {
    switch (type) {
    case kRoster: return sizeof(RosterMsg);
    case kVehObs: return sizeof(VehObsMsg);
    case kCellObs: return sizeof(CellObsMsg);
    case kCellReport: return sizeof(CellReportMsg);
    case kOp: return sizeof(OpMsg);
    case kText: return sizeof(TextMsg);
    case kStatus: return sizeof(StatusMsg);
    default: return 0;
    }
}
constexpr std::size_t kMaxRequest = sizeof(OpMsg) > sizeof(CellReportMsg) ? sizeof(OpMsg) : sizeof(CellReportMsg);

template <class M> M make(Type t) {
    M m;
    std::memset(&m, 0, sizeof m);
    m.h.type = t;
    m.h.version = kVersion;
    m.h.magic = kMagic;
    return m;
}
static_assert(kRoster > kSystemMax, "LWFC message types stay above the QNX system range");
inline bool header_ok(const Header& h, Type t) { return h.magic == kMagic && h.type == t && h.version == kVersion; }

template <std::size_t K> void put(char (&dst)[K], const std::string& s) {
    std::size_t n = s.size() < K - 1 ? s.size() : K - 1;
    std::memcpy(dst, s.data(), n);
    std::memset(dst + n, 0, K - n);
}
// A field is accepted only when it is NUL-terminated inside its buffer.
template <std::size_t K> bool terminated(const char (&src)[K]) { return std::memchr(src, 0, K) != nullptr; }
template <std::size_t K> std::string get(const char (&src)[K]) {
    const void* end = std::memchr(src, 0, K);
    return std::string(src, end ? static_cast<const char*>(end) - src : K);
}

// ---- content checks (the same ranges proto::parse applies to the frames these requests come from) --------------
inline bool finite_in(double v, double lo, double hi) { return std::isfinite(v) && v >= lo && v <= hi; }

inline bool to_frame(const VehObsMsg& m, proto::Frame& f) {
    if (!header_ok(m.h, kVehObs) || m.veh < 0 || m.veh >= V || m.node < -1 || m.node >= N || m.edge < -1 || m.edge >= E)
        return false;
    if (m.edge >= 0 && (m.node < 0 || other_end(m.edge, m.node) < 0)) return false;
    if (m.load < 0 || m.load >= Names<Load>::count || m.task < 0 || m.task >= Names<TaskState>::count) return false;
    const double margin = 5.0;
    if (!finite_in(m.progress, 0, 1) || !finite_in(m.x, site::bounds_xy_m[0] - margin, site::bounds_xy_m[1] + margin) ||
        !finite_in(m.y, site::bounds_xy_m[2] - margin, site::bounds_xy_m[3] + margin) || !finite_in(m.yaw, -7, 7) ||
        !finite_in(m.speed, -5, 5))
        return false;
    f = proto::Frame{};
    f.type = proto::Type::VOBS;
    f.veh = m.veh;
    f.node = m.node;
    f.edge = m.edge;
    f.progress = m.progress;
    f.x = m.x;
    f.y = m.y;
    f.yaw = m.yaw;
    f.speed = m.speed;
    f.load = Load(m.load);
    f.task = TaskState(m.task);
    return true;
}
inline VehObsMsg from_frame_vobs(const proto::Frame& f) {
    VehObsMsg m = make<VehObsMsg>(kVehObs);
    m.veh = f.veh;
    m.node = f.node;
    m.edge = f.edge;
    m.load = int(f.load);
    m.task = int(f.task);
    m.progress = f.progress;
    m.x = f.x;
    m.y = f.y;
    m.yaw = f.yaw;
    m.speed = f.speed;
    return m;
}

inline bool cell_obs_ok(const CellObsMsg& m, int expect_cell) {
    return header_ok(m.h, kCellObs) && m.cell == expect_cell && m.cell >= 0 && m.cell < C && m.sensor >= 0 &&
           m.sensor < Names<Sensor>::count && sensor_valid(CellKind(site::cells[m.cell].kind), Sensor(m.sensor)) &&
           (m.obstruction == 0 || m.obstruction == 1) && (m.fault == 0 || m.fault == 1);
}
inline CellObsMsg from_frame_cobs(const proto::Frame& f) {
    CellObsMsg m = make<CellObsMsg>(kCellObs);
    m.cell = f.cell;
    m.sensor = int(f.sensor);
    m.obstruction = f.obstruction ? 1 : 0;
    m.fault = f.fault ? 1 : 0;
    return m;
}

inline bool cell_report_ok(const CellReportMsg& m) {
    return header_ok(m.h, kCellReport) && m.cell >= 0 && m.cell < C && m.state >= 0 && m.state < Names<CellState>::count &&
           m.command >= 0 && m.command < Names<CellCmd>::count && m.adopted >= 0 && m.adopted < Names<Want>::count &&
           terminated(m.reason);
}

// An operator line: NUL-terminated, then parsed exactly as /dev/lwfc/control and OP frames are.
inline proto::Error op_of(const OpMsg& m, proto::Op& op) {
    if (!header_ok(m.h, kOp) || !terminated(m.line) || (m.source != kFromGateway && m.source != kFromControlFile))
        return proto::Error::FRAMING;
    return proto::parse_op_line(get(m.line), op);
}
inline OpMsg op_msg(const std::string& line, OpSource source) {
    OpMsg m = make<OpMsg>(kOp);
    m.source = source;
    put(m.line, line);
    return m;
}

inline bool roster_ok(const RosterMsg& m) {
    if (!header_ok(m.h, kRoster)) return false;
    for (int r = 0; r < kRoles; ++r)
        if (m.pid[r] < 0) return false;
    return true;
}

} // namespace ipc
} // namespace lwfc
