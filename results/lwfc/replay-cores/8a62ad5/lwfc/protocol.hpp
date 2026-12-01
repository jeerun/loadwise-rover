// LWFC1 wire protocol between the host plant and the factory controller: strict parse and canonical format.
// One ASCII frame per UDP datagram, at most 512 bytes, fields separated by single spaces. A single trailing LF is
// tolerated on input and never produced. Portable C++17, no OS calls. Field reference: runtime/lwfc/README.md.
#pragma once
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <string>
#include <string_view>
#include <vector>

#include "site.hpp"
#include "types.hpp"

namespace lwfc {
namespace proto {

constexpr std::size_t kMaxFrame = 512;
constexpr const char* kMagic = "LWFC1";

enum class Type { HELLO, READY, VOBS, COBS, OP, OPACK, VCMD, ROUTE, CCMD, STATUS };
enum class OpKind { ORDER, CLOSE, OPEN, ESTOP, RESUME };

// An operator line as accepted by /dev/lwfc/control and carried by OP frames.
struct Op {
    OpKind kind = OpKind::ESTOP;
    std::string order_id;  // ORDER
    int from = -1, to = -1;  // ORDER: station indices
    LoadKind load = LoadKind::NONE;
    int edge = -1;  // CLOSE / OPEN
};

struct Frame {
    Type type = Type::HELLO;
    std::string run;
    std::uint64_t seq = 0;      // VOBS COBS OP OPACK VCMD CCMD
    std::string site16;         // HELLO
    long long pid = 0;          // READY (guest pid), STATUS (traffic pid)
    int veh = -1;               // VOBS VCMD ROUTE
    int node = -1, edge = -1;   // VOBS: node at or last left, edge being traversed from that node
    double progress = 0, x = 0, y = 0, yaw = 0, speed = 0;  // VOBS (progress 0..1 along edge from node)
    Load load = Load::EMPTY;    // VOBS
    TaskState task = TaskState::IDLE;  // VOBS
    int cell = -1;              // COBS CCMD
    Sensor sensor = Sensor::CLOSED;    // COBS
    bool obstruction = false, fault = false;  // COBS
    Op op;                      // OP
    bool accepted = false;      // OPACK
    std::string reason;         // OPACK VCMD CCMD
    Motion motion = Motion::HOLD;      // VCMD
    int end_node = -1;          // VCMD corridor end node or -1
    double speed_limit = 0;     // VCMD m/s
    int valid_ms = 0;           // VCMD CCMD: duration on the receiver's clock
    std::uint32_t route_version = 0;   // VCMD ROUTE
    TaskCmd task_cmd = TaskCmd::NONE;  // VCMD
    std::vector<int> route;     // ROUTE node indices
    CellCmd command = CellCmd::HOLD;   // CCMD
    long long guest_ms = 0;     // STATUS (controller clock)
    std::uint64_t tick_count = 0;      // STATUS
    bool estop = false;         // STATUS
};

enum class Error { NONE, FRAMING, MAGIC, TYPE, FIELDS, RANGE, ENTITY };
inline const char* error_name(Error e) {
    static const char* n[] = {"NONE", "FRAMING", "MAGIC", "TYPE", "FIELDS", "RANGE", "ENTITY"};
    return n[int(e)];
}

namespace detail {
inline bool ident(std::string_view s, std::size_t max, bool colon = false) {
    if (s.empty() || s.size() > max) return false;
    for (char c : s)
        if (!((c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '_' || c == '-' ||
              (colon && c == ':')))
            return false;
    return true;
}
// Unsigned decimal integer without sign or leading zeros.
inline bool uinteger(std::string_view s, std::uint64_t max, std::uint64_t& out) {
    if (s.empty() || s.size() > 19 || (s.size() > 1 && s[0] == '0')) return false;
    std::uint64_t v = 0;
    for (char c : s) {
        if (c < '0' || c > '9') return false;
        v = v * 10 + std::uint64_t(c - '0');
    }
    if (v > max) return false;
    out = v;
    return true;
}
// Plain decimal: -?(0|[1-9][0-9]{0,5})(.[0-9]{1,9})? ; no exponent, inf, nan or '+'.
//
// The value is computed as the exact quotient N / 10^k of two exactly representable doubles (N has at most 15 digits,
// below 2^53; k <= 9), which IEEE 754 division rounds once, correctly. It is therefore the correctly rounded value of
// the decimal on every platform. strtod() is not used: the QNX 8.0 guest's strtod() returns a value one ULP away from
// the correctly rounded one for 8384 of the 60001 three-decimal inputs 0.000..60.000 (measured with a scratch probe on
// the guest; e.g. "39.611" -> 39.611000000000004 instead of 39.610999999999997), so the same frame parsed to different
// doubles on the guest and on the host, and the checker's wire-vs-journal alignment failed.
inline bool decimal(std::string_view s, double lo, double hi, double& out) {
    std::size_t i = 0;
    const bool negative = i < s.size() && s[i] == '-';
    if (negative) ++i;
    std::size_t int_start = i;
    std::int64_t n = 0;
    while (i < s.size() && s[i] >= '0' && s[i] <= '9') n = n * 10 + (s[i++] - '0');
    std::size_t int_len = i - int_start;
    if (int_len == 0 || int_len > 6 || (int_len > 1 && s[int_start] == '0')) return false;
    int k = 0;
    if (i < s.size()) {
        if (s[i] != '.') return false;
        std::size_t frac_start = ++i;
        while (i < s.size() && s[i] >= '0' && s[i] <= '9') n = n * 10 + (s[i++] - '0');
        if (i != s.size() || i - frac_start < 1 || i - frac_start > 9) return false;
        k = int(i - frac_start);
    }
    static constexpr double kPow10[10] = {1e0, 1e1, 1e2, 1e3, 1e4, 1e5, 1e6, 1e7, 1e8, 1e9};
    double v = double(n) / kPow10[k];  // n < 10^15 < 2^53: exact; one correctly rounded division
    if (negative) v = -v;
    if (!std::isfinite(v) || v < lo || v > hi) return false;
    out = v;
    return true;
}
inline bool flag01(std::string_view s, bool& out) {
    if (s == "0") { out = false; return true; }
    if (s == "1") { out = true; return true; }
    return false;
}
inline std::string num(double v, int decimals) {
    char buf[40];
    std::snprintf(buf, sizeof buf, "%.*f", decimals, v);
    std::string s = buf;
    if (s.find('.') != std::string::npos) {
        while (s.back() == '0') s.pop_back();
        if (s.back() == '.') s.pop_back();
    }
    if (s == "-0") s = "0";
    return s;
}
inline std::vector<std::string_view> split(std::string_view s) {
    std::vector<std::string_view> out;
    std::size_t i = 0;
    while (i <= s.size()) {
        std::size_t j = s.find(' ', i);
        if (j == std::string_view::npos) j = s.size();
        out.push_back(s.substr(i, j - i));
        i = j + 1;
    }
    return out;
}
} // namespace detail

// Parse an operator line: ORDER <id> <from_station> <to_station> <load_kind> | CLOSE <edge> | OPEN <edge> | ESTOP | RESUME
inline Error parse_op(const std::vector<std::string_view>& t, std::size_t at, Op& op) {
    std::size_t n = t.size() - at;
    if (n == 0) return Error::FIELDS;
    std::string_view k = t[at];
    if (k == "ORDER") {
        if (n != 5) return Error::FIELDS;
        if (!detail::ident(t[at + 1], 32)) return Error::RANGE;
        op.kind = OpKind::ORDER;
        op.order_id = std::string(t[at + 1]);
        op.from = station_index(t[at + 2]);
        op.to = station_index(t[at + 3]);
        if (op.from < 0 || op.to < 0) return Error::ENTITY;
        if (!parse_token(t[at + 4], op.load)) return Error::RANGE;
        return Error::NONE;
    }
    if (k == "CLOSE" || k == "OPEN") {
        if (n != 2) return Error::FIELDS;
        op.kind = k == "CLOSE" ? OpKind::CLOSE : OpKind::OPEN;
        op.edge = edge_index(t[at + 1]);
        return op.edge < 0 ? Error::ENTITY : Error::NONE;
    }
    if (k == "ESTOP" || k == "RESUME") {
        if (n != 1) return Error::FIELDS;
        op.kind = k == "ESTOP" ? OpKind::ESTOP : OpKind::RESUME;
        return Error::NONE;
    }
    return Error::TYPE;
}
inline Error parse_op_line(std::string_view line, Op& op) {
    if (!line.empty() && line.back() == '\n') line.remove_suffix(1);
    if (line.empty() || line.size() > kMaxFrame) return Error::FRAMING;
    for (char c : line)
        if (c != ' ' && (c < 0x21 || c > 0x7e)) return Error::FRAMING;
    auto t = detail::split(line);
    for (auto f : t)
        if (f.empty()) return Error::FRAMING;
    return parse_op(t, 0, op);
}
inline std::string format_op(const Op& op) {
    switch (op.kind) {
    case OpKind::ORDER:
        return "ORDER " + op.order_id + " " + site::destinations[op.from].key + " " + site::destinations[op.to].key + " " +
               name(op.load);
    case OpKind::CLOSE: return std::string("CLOSE ") + site::edges[op.edge].key;
    case OpKind::OPEN: return std::string("OPEN ") + site::edges[op.edge].key;
    case OpKind::ESTOP: return "ESTOP";
    default: return "RESUME";
    }
}

inline Error parse(std::string_view text, Frame& f) {
    using namespace detail;
    if (!text.empty() && text.back() == '\n') text.remove_suffix(1);
    if (text.empty() || text.size() > kMaxFrame) return Error::FRAMING;
    for (char c : text)
        if (c != ' ' && (c < 0x21 || c > 0x7e)) return Error::FRAMING;
    auto t = split(text);
    for (auto s : t)
        if (s.empty()) return Error::FRAMING;
    if (t[0] != kMagic) return Error::MAGIC;
    if (t.size() < 3) return Error::FIELDS;
    std::string_view k = t[1];
    if (!ident(t[2], 64)) return Error::RANGE;
    f = Frame{};
    f.run = std::string(t[2]);
    std::uint64_t u = 0;
    auto seq = [&](std::string_view s) {
        if (!uinteger(s, UINT64_MAX / 2, u) || u == 0) return false;
        f.seq = u;
        return true;
    };
    const double margin = 5.0;
    if (k == "HELLO") {
        f.type = Type::HELLO;
        if (t.size() != 4) return Error::FIELDS;
        if (t[3].size() != 16 || t[3].find_first_not_of("0123456789abcdef") != std::string_view::npos) return Error::RANGE;
        f.site16 = std::string(t[3]);
        return Error::NONE;
    }
    if (k == "READY") {
        f.type = Type::READY;
        if (t.size() != 4) return Error::FIELDS;
        if (!uinteger(t[3], 0x7fffffffffffULL, u)) return Error::RANGE;
        f.pid = (long long)u;
        return Error::NONE;
    }
    if (k == "VOBS") {
        f.type = Type::VOBS;
        if (t.size() != 14) return Error::FIELDS;
        if (!seq(t[3])) return Error::RANGE;
        f.veh = vehicle_index(t[4]);
        if (f.veh < 0) return Error::ENTITY;
        if (t[5] != "-" && (f.node = node_index(t[5])) < 0) return Error::ENTITY;
        if (t[6] != "-" && (f.edge = edge_index(t[6])) < 0) return Error::ENTITY;
        if (f.edge >= 0 && (f.node < 0 || other_end(f.edge, f.node) < 0)) return Error::RANGE;
        if (!decimal(t[7], 0, 1, f.progress) ||
            !decimal(t[8], site::bounds_xy_m[0] - margin, site::bounds_xy_m[1] + margin, f.x) ||
            !decimal(t[9], site::bounds_xy_m[2] - margin, site::bounds_xy_m[3] + margin, f.y) ||
            !decimal(t[10], -7, 7, f.yaw) || !decimal(t[11], -5, 5, f.speed))
            return Error::RANGE;
        if (!parse_token(t[12], f.load) || !parse_token(t[13], f.task)) return Error::RANGE;
        return Error::NONE;
    }
    if (k == "COBS") {
        f.type = Type::COBS;
        if (t.size() != 8) return Error::FIELDS;
        if (!seq(t[3])) return Error::RANGE;
        f.cell = cell_index(t[4]);
        if (f.cell < 0) return Error::ENTITY;
        if (!parse_token(t[5], f.sensor) || !sensor_valid(CellKind(site::cells[f.cell].kind), f.sensor)) return Error::RANGE;
        if (!flag01(t[6], f.obstruction) || !flag01(t[7], f.fault)) return Error::RANGE;
        return Error::NONE;
    }
    if (k == "OP") {
        f.type = Type::OP;
        if (t.size() < 5) return Error::FIELDS;
        if (!seq(t[3])) return Error::RANGE;
        return parse_op(t, 4, f.op);
    }
    if (k == "OPACK") {
        f.type = Type::OPACK;
        if (t.size() != 6) return Error::FIELDS;
        if (!seq(t[3])) return Error::RANGE;
        if (t[4] != "ACCEPTED" && t[4] != "REJECTED") return Error::RANGE;
        f.accepted = t[4] == "ACCEPTED";
        if (!ident(t[5], 48, true)) return Error::RANGE;
        f.reason = std::string(t[5]);
        return Error::NONE;
    }
    if (k == "VCMD") {
        f.type = Type::VCMD;
        if (t.size() != 12) return Error::FIELDS;
        if (!seq(t[3])) return Error::RANGE;
        f.veh = vehicle_index(t[4]);
        if (f.veh < 0) return Error::ENTITY;
        if (!parse_token(t[5], f.motion)) return Error::RANGE;
        if (t[6] != "-" && (f.end_node = node_index(t[6])) < 0) return Error::ENTITY;
        if ((f.motion == Motion::GO) != (f.end_node >= 0)) return Error::RANGE;
        if (!decimal(t[7], 0, 5, f.speed_limit)) return Error::RANGE;
        if (!uinteger(t[8], 60000, u) || u == 0) return Error::RANGE;
        f.valid_ms = int(u);
        if (!ident(t[9], 48, true)) return Error::RANGE;
        f.reason = std::string(t[9]);
        if (!uinteger(t[10], 0xffffffffULL, u)) return Error::RANGE;
        f.route_version = std::uint32_t(u);
        if (!parse_token(t[11], f.task_cmd)) return Error::RANGE;
        return Error::NONE;
    }
    if (k == "ROUTE") {
        f.type = Type::ROUTE;
        if (t.size() < 7) return Error::FIELDS;
        f.veh = vehicle_index(t[3]);
        if (f.veh < 0) return Error::ENTITY;
        if (!uinteger(t[4], 0xffffffffULL, u) || u == 0) return Error::RANGE;
        f.route_version = std::uint32_t(u);
        for (std::size_t i = 5; i < t.size(); ++i) {
            int n = node_index(t[i]);
            if (n < 0) return Error::ENTITY;
            if (!f.route.empty() && edge_between(f.route.back(), n) < 0) return Error::RANGE;
            f.route.push_back(n);
        }
        return Error::NONE;
    }
    if (k == "CCMD") {
        f.type = Type::CCMD;
        if (t.size() != 8) return Error::FIELDS;
        if (!seq(t[3])) return Error::RANGE;
        f.cell = cell_index(t[4]);
        if (f.cell < 0) return Error::ENTITY;
        if (!parse_token(t[5], f.command) || !command_valid(CellKind(site::cells[f.cell].kind), f.command)) return Error::RANGE;
        if (!uinteger(t[6], 60000, u) || u == 0) return Error::RANGE;
        f.valid_ms = int(u);
        if (!ident(t[7], 48, true)) return Error::RANGE;
        f.reason = std::string(t[7]);
        return Error::NONE;
    }
    if (k == "STATUS") {
        f.type = Type::STATUS;
        if (t.size() != 7) return Error::FIELDS;
        if (!uinteger(t[3], 0x7fffffffffffffffULL, u)) return Error::RANGE;
        f.guest_ms = (long long)u;
        if (!uinteger(t[4], 0x7fffffffffffULL, u)) return Error::RANGE;
        f.pid = (long long)u;
        if (!uinteger(t[5], UINT64_MAX / 2, u)) return Error::RANGE;
        f.tick_count = u;
        if (!flag01(t[6], f.estop)) return Error::RANGE;
        return Error::NONE;
    }
    return Error::TYPE;
}

inline std::string format(const Frame& f) {
    using detail::num;
    std::string h = std::string(kMagic) + " ";
    std::string s;
    auto seq = std::to_string(f.seq);
    switch (f.type) {
    case Type::HELLO: s = h + "HELLO " + f.run + " " + f.site16; break;
    case Type::READY: s = h + "READY " + f.run + " " + std::to_string(f.pid); break;
    case Type::VOBS:
        s = h + "VOBS " + f.run + " " + seq + " " + site::fleet[f.veh].id + " " + (f.node >= 0 ? site::nodes[f.node].key : "-") +
            " " + (f.edge >= 0 ? site::edges[f.edge].key : "-") + " " + num(f.progress, 4) + " " + num(f.x, 3) + " " +
            num(f.y, 3) + " " + num(f.yaw, 4) + " " + num(f.speed, 3) + " " + name(f.load) + " " + name(f.task);
        break;
    case Type::COBS:
        s = h + "COBS " + f.run + " " + seq + " " + site::cells[f.cell].name + " " + name(f.sensor) + " " +
            (f.obstruction ? "1" : "0") + " " + (f.fault ? "1" : "0");
        break;
    case Type::OP: s = h + "OP " + f.run + " " + seq + " " + format_op(f.op); break;
    case Type::OPACK: s = h + "OPACK " + f.run + " " + seq + " " + (f.accepted ? "ACCEPTED " : "REJECTED ") + f.reason; break;
    case Type::VCMD:
        s = h + "VCMD " + f.run + " " + seq + " " + site::fleet[f.veh].id + " " + name(f.motion) + " " +
            (f.end_node >= 0 ? site::nodes[f.end_node].key : "-") + " " + num(f.speed_limit, 3) + " " +
            std::to_string(f.valid_ms) + " " + f.reason + " " + std::to_string(f.route_version) + " " + name(f.task_cmd);
        break;
    case Type::ROUTE:
        s = h + "ROUTE " + f.run + " " + site::fleet[f.veh].id + " " + std::to_string(f.route_version);
        for (int n : f.route) s += std::string(" ") + site::nodes[n].key;
        break;
    case Type::CCMD:
        s = h + "CCMD " + f.run + " " + seq + " " + site::cells[f.cell].name + " " + name(f.command) + " " +
            std::to_string(f.valid_ms) + " " + f.reason;
        break;
    case Type::STATUS:
        s = h + "STATUS " + f.run + " " + std::to_string(f.guest_ms) + " " + std::to_string(f.pid) + " " +
            std::to_string(f.tick_count) + " " + (f.estop ? "1" : "0");
        break;
    }
    return s;
}

// Sequence numbers must strictly increase per sender; a repeated or older frame is dropped.
struct SeqGate {
    std::uint64_t last = 0;
    bool accept(std::uint64_t seq) {
        if (seq <= last) return false;
        last = seq;
        return true;
    }
};

// One plant per run. The first HELLO pairs its sender; a HELLO from another sender is refused (FOREIGN_SENDER) while
// the paired plant has been heard from within kTakeoverSilenceMs, so a second sender that learnt the run id can never
// report positions or move leases. A plant that restarts on a new socket pairs again once the old one has been silent
// that long; by then every lease the old one held has expired at the plant (valid_ms is 300). Times are ms on the
// controller's clock.
class Pairing {
public:
    static constexpr std::int64_t kTakeoverSilenceMs = 2000;
    // HELLO from sender at time now: true when the sender is (now) the paired plant.
    bool hello(std::int64_t now, const std::string& sender) {
        if (!paired_.empty() && sender != paired_ && now - heard_ < kTakeoverSilenceMs) return false;
        if (!paired_.empty() && sender != paired_) ++takeovers_;
        paired_ = sender;
        heard_ = now;
        return true;
    }
    bool is_paired(const std::string& sender) const { return !paired_.empty() && sender == paired_; }
    void heard(std::int64_t now) { heard_ = now; }
    const std::string& paired() const { return paired_; }
    std::uint64_t takeovers() const { return takeovers_; }

private:
    std::string paired_;
    std::int64_t heard_ = 0;
    std::uint64_t takeovers_ = 0;
};

} // namespace proto
} // namespace lwfc
