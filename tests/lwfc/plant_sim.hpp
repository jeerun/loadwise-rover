// In-process kinematic plant for the LWFC tests. It follows the host-plant rules of the LWFC spec (20 ms step,
// accel 0.5, decel 1.0, brake 2.0 m/s^2 on an expired lease or STOP, advance only up to the permitted corridor end,
// report a node within 0.05 m, cargoWork handling durations, door 3.0 s, lift 4.0 s, conveyor stop 1.5 s) but runs
// on simulated time and talks to lwfc::Core through LWFC1 text frames without sockets. Test-only; never evidence.
// The controller is a template parameter (any type with handle(), poll() and take_journal() like lwfc::Core), so the
// same plant also drives the split process logic of the QNX set (tests/lwfc/split_core.hpp); sim::Plant is the Core one.
#pragma once
#include <algorithm>
#include <cmath>
#include <map>
#include <string>
#include <vector>

#include "lwfc/core.hpp"

namespace lwfc {
namespace sim {

constexpr int kStepMs = 20;
constexpr int kObsMs = 100;
// A vehicle without a valid GO that reaches a node while still moving is stopped there at once by this plant (move(),
// "coasting without a permit stops before the node"; at the corridor end under GO likewise). A real vehicle would roll
// on. Each such forced stop is recorded with its speed, so a test can compare it with the room its lease still held
// (test_lost_vobs_span, after the review of lwfc/liveness, finding 3). Recording only; the plant's motion is unchanged.
struct ForcedStop { Ms at; int veh; int node; double v; double past; int motion; bool valid; };
inline std::vector<ForcedStop> g_forced;

struct VehiclePlant {
    int cls = 0;
    std::map<std::uint32_t, std::vector<int>> routes;
    std::vector<int> route;
    std::uint32_t version = 0;
    int at = -1;         // index in route of the node last passed (or at)
    int node = -1;       // node last passed or at
    int next = -1;       // node ahead when on an edge, else -1
    double dist = 0;     // metres from node along the edge to next
    double v = 0;        // m/s
    Motion motion = Motion::HOLD;
    int end = -1;
    double limit = 0;
    Ms valid_until = -1;
    std::uint32_t permit_version = 0;
    TaskCmd task = TaskCmd::NONE;
    TaskCmd handling = TaskCmd::NONE;
    int handled_ms = 0;
    TaskState state = TaskState::IDLE;
    Load load = Load::EMPTY;
    int hard_stops = 0;
    double x = 0, y = 0, yaw = 0;
};

struct CellPlant {
    double pos = 0;  // door 0 closed .. 1 open; lift 0 home .. 1 raised
    int dir = 0;
    CellCmd cmd = CellCmd::HOLD;
    Ms valid_until = -1;
    bool obstruction = false, fault = false;
    // conveyor
    bool running = false;
    Ms stopping_until = -1;
    int spot = 0;  // 0 empty, 1 outbound case from production (waits for a pick), 2 case placed by a vehicle
    Ms spot_timer = 0;
    std::vector<Ms> arrivals;  // scheduled production cases
    std::size_t next_arrival = 0;
    int platform = 0, raised_total = 0, consumed = 0;
};

template <class Controller>
class PlantT {
public:
    explicit PlantT(Controller* core, std::string run = "lwfc-sim") : core_(core), run_(std::move(run)) {
        for (int i = 0; i < V; ++i) {
            VehiclePlant& p = veh_[i];
            p.cls = site::fleet[i].cls;
            p.node = site::destinations[site::fleet[i].home].node;
            place(p);
        }
        cells_[kDoor].pos = 0;
        cells_[kLift].pos = 0;
        cells_[kConveyor].running = true;
    }

    void attach(Controller* core) { core_ = core; }
    VehiclePlant& vehicle(int i) { return veh_[i]; }
    CellPlant& cell(int c) { return cells_[c]; }
    std::vector<std::string>& journal() { return journal_; }
    const std::vector<std::string>& opacks() const { return opacks_; }
    std::uint64_t replies() const { return replies_; }
    void set_silent(int veh, bool silent) { silent_[veh] = silent; }

    void hello(Ms now) { exchange(now, proto::format(frame_hello())); }

    std::string op(Ms now, const std::string& line) {
        proto::Frame f;
        f.type = proto::Type::OP;
        f.run = run_;
        f.seq = ++seq_;
        if (proto::parse_op_line(line, f.op) != proto::Error::NONE) return "BAD_OP";
        exchange(now, proto::format(f));
        return opacks_.empty() ? "" : opacks_.back();
    }

    // Advance the plant by one 20 ms step ending at `now`, then report and poll the controller.
    void step(Ms now) {
        double dt = kStepMs / 1000.0;
        for (int i = 0; i < V; ++i) move(now, veh_[i], dt);
        cell_plants(now, dt);
        if (now % kObsMs == 0) {
            for (int i = 0; i < V; ++i)
                if (!silent_[i]) exchange(now, proto::format(vobs(i)));
            for (int c = 0; c < C; ++c) exchange(now, proto::format(cobs(c)));
        }
        if (core_) {
            for (Ms t = now - kStepMs + 10; t <= now; t += 10) collect(core_->poll(t));
        }
    }

    // Plant-side view: the zone the vehicle physically occupies (node within 0.05 m, else its edge).
    int physical_zone(int i) const {
        const VehiclePlant& p = veh_[i];
        if (p.next < 0 || p.dist <= 0.05) return p.node;
        double len = site::edges[edge_between(p.node, p.next)].length;
        if (len - p.dist <= 0.05) return p.next;
        return N + edge_between(p.node, p.next);
    }
    static int handle_ms(int cls, TaskCmd t) { return t == TaskCmd::PICK ? site::pick_ms[cls] : site::place_ms[cls]; }

private:
    proto::Frame frame_hello() const {
        proto::Frame f;
        f.type = proto::Type::HELLO;
        f.run = run_;
        f.site16 = site::site_sha256_16;
        return f;
    }
    proto::Frame vobs(int i) {
        const VehiclePlant& p = veh_[i];
        proto::Frame f;
        f.type = proto::Type::VOBS;
        f.run = run_;
        f.seq = ++seq_;
        f.veh = i;
        int z = physical_zone(i);
        if (z < N) {
            f.node = z;
            f.edge = -1;
            f.progress = 0;
        } else {
            f.node = p.node;
            f.edge = z - N;
            f.progress = p.dist / site::edges[z - N].length;
        }
        f.x = p.x;
        f.y = p.y;
        f.yaw = p.yaw;
        f.speed = p.v;
        f.load = p.load;
        f.task = p.state;
        return f;
    }
    proto::Frame cobs(int c) {
        const CellPlant& k = cells_[c];
        proto::Frame f;
        f.type = proto::Type::COBS;
        f.run = run_;
        f.seq = ++seq_;
        f.cell = c;
        f.obstruction = k.obstruction;
        f.fault = k.fault;
        if (c == kDoor) f.sensor = k.pos >= 1 ? Sensor::OPEN : k.pos <= 0 ? Sensor::CLOSED : k.dir < 0 ? Sensor::CLOSING : Sensor::OPENING;
        else if (c == kLift) f.sensor = k.pos >= 1 ? Sensor::RAISED : k.pos <= 0 ? Sensor::HOME : Sensor::MOVING;
        else f.sensor = k.running ? Sensor::RUNNING : k.spot ? Sensor::STOPPED_LOADED : Sensor::STOPPED_EMPTY;
        return f;
    }

    void exchange(Ms now, const std::string& frame) {
        if (!core_) return;
        collect(core_->handle(now, frame, "plant"), now);
    }
    void collect(const std::vector<std::string>& replies, Ms now = -1) {
        auto j = core_->take_journal();
        journal_.insert(journal_.end(), j.begin(), j.end());
        for (const auto& text : replies) {
            ++replies_;
            proto::Frame f;
            if (proto::parse(text, f) != proto::Error::NONE) { ++bad_replies_; continue; }
            if (f.type == proto::Type::ROUTE) veh_[f.veh].routes[f.route_version] = f.route;
            else if (f.type == proto::Type::VCMD) {
                VehiclePlant& p = veh_[f.veh];
                p.motion = f.motion;
                p.end = f.end_node;
                p.limit = f.speed_limit;
                p.valid_until = now + f.valid_ms;
                p.permit_version = f.route_version;
                p.task = f.task_cmd;
            } else if (f.type == proto::Type::CCMD) {
                cells_[f.cell].cmd = f.command;
                cells_[f.cell].valid_until = now + f.valid_ms;
            } else if (f.type == proto::Type::OPACK) {
                opacks_.push_back((f.accepted ? "ACCEPTED " : "REJECTED ") + f.reason);
            }
        }
    }

    void place(VehiclePlant& p) {
        if (p.next < 0) {
            p.x = site::nodes[p.node].x;
            p.y = site::nodes[p.node].y;
            return;
        }
        const site::Node &a = site::nodes[p.node], &b = site::nodes[p.next];
        double len = std::hypot(b.x - a.x, b.y - a.y), t = p.dist / len;
        p.x = a.x + t * (b.x - a.x);
        p.y = a.y + t * (b.y - a.y);
        p.yaw = std::atan2(b.y - a.y, b.x - a.x);
    }

    // Adopt the permitted route when the vehicle stands on it.
    bool follow(VehiclePlant& p) {
        if (p.version == p.permit_version && !p.route.empty()) return true;
        auto it = p.routes.find(p.permit_version);
        if (it == p.routes.end()) return false;
        const auto& r = it->second;
        for (std::size_t k = 0; k + 1 < r.size(); ++k)
            if (r[k] == p.node && (p.next < 0 || r[k + 1] == p.next)) {
                p.route = r;
                p.version = p.permit_version;
                p.at = int(k);
                return true;
            }
        return false;
    }

    double remaining(const VehiclePlant& p) const {
        if (p.end < 0) return 0;
        double rem = 0;
        int k = p.at;
        if (p.next >= 0) {
            rem = site::edges[edge_between(p.node, p.next)].length - p.dist;
            ++k;
            if (p.route[k] == p.end) return rem;
        } else if (p.node == p.end) {
            return 0;
        }
        for (; k + 1 < int(p.route.size()); ++k) {
            rem += site::edges[edge_between(p.route[k], p.route[k + 1])].length;
            if (p.route[k + 1] == p.end) return rem;
        }
        return -1;  // end node not ahead on the route
    }

    void move(Ms now, VehiclePlant& p, double dt) {
        bool valid = now <= p.valid_until;
        double rem = -1;
        bool go = valid && p.motion == Motion::GO && follow(p) && (rem = remaining(p)) > 0;
        if (!valid || p.motion == Motion::STOP) p.v = std::max(0., p.v - 2.0 * dt);
        else if (!go) p.v = std::max(0., p.v - 1.0 * dt);
        else {
            double cap = std::min(p.limit, site::fleet[&p - veh_].speed), stop_v = std::sqrt(2 * 1.0 * rem);
            double target = std::min(cap, stop_v);
            if (p.v < target) p.v = std::min(target, p.v + 0.5 * dt);
            else if (p.v - target > 2.0 * dt) { ++p.hard_stops; p.v = std::max(target, p.v - 2.0 * dt); }
            else p.v = target;
        }
        double move = p.v * dt;
        // Never pass the permitted corridor end; without a valid GO the vehicle only coasts to a stop on its edge.
        while (move > 1e-12) {
            if (p.next < 0) {
                if (!go || p.route.empty() || p.node == p.end || p.at + 1 >= int(p.route.size())) { p.v = 0; break; }
                p.next = p.route[p.at + 1];
                p.dist = 0;
            }
            double len = site::edges[edge_between(p.node, p.next)].length, left = len - p.dist;
            if (go && p.next == p.end && move >= left) {
                if (p.v > 0.1) g_forced.push_back({now, int(&p - veh_), p.next, p.v, move - left, int(Motion::GO), valid});
                p.node = p.next; p.next = -1; p.dist = 0; ++p.at; p.v = 0; break;
            }
            if (move < left) { p.dist += move; break; }
            if (!go) {  // coasting without a permit stops before the node
                if (p.v > 0) g_forced.push_back({now, int(&p - veh_), p.next, p.v, move - left, int(p.motion), valid});
                p.dist = len - 1e-6; p.v = 0; break;
            }
            move -= left;
            p.node = p.next;
            p.next = -1;
            p.dist = 0;
            ++p.at;
        }
        // A stationary vehicle within 0.05 m of a node stands at that node (the reporting rule of the spec).
        if (p.v == 0 && p.next >= 0) {
            double len = site::edges[edge_between(p.node, p.next)].length;
            if (len - p.dist <= 0.05) { p.node = p.next; ++p.at; p.next = -1; p.dist = 0; }
            else if (p.dist <= 0.05) { p.next = -1; p.dist = 0; }
        }
        place(p);
        handle(now, p, dt);
    }

    void handle(Ms now, VehiclePlant& p, double dt) {
        bool rest = p.next < 0 && p.v == 0;
        bool permitted = now <= p.valid_until && p.motion != Motion::STOP && p.task != TaskCmd::NONE;
        if (rest && permitted && p.handling == TaskCmd::NONE &&
            !((p.task == TaskCmd::PICK && p.load != Load::EMPTY) || (p.task == TaskCmd::PLACE && p.load == Load::EMPTY))) {
            p.handling = p.task;
            p.handled_ms = 0;
        }
        if (p.handling != TaskCmd::NONE) {
            if (permitted && p.task == p.handling) p.handled_ms += int(dt * 1000 + .5);
            p.state = p.handling == TaskCmd::PICK ? TaskState::PICKING : TaskState::PLACING;
            if (p.handled_ms >= handle_ms(p.cls, p.handling)) {
                if (p.handling == TaskCmd::PICK) {
                    p.load = p.cls == 1 ? Load::PALLET : Load::CASE;
                    if (p.node == site::destinations[site::cells[kConveyor].station].node) cells_[kConveyor].spot = 0;
                    p.state = TaskState::DONE_PICK;
                } else {
                    p.load = Load::EMPTY;
                    if (p.node == site::destinations[site::cells[kConveyor].station].node) cells_[kConveyor].spot = 2;
                    if (p.node == site::destinations[site::cells[kLift].station].node) ++cells_[kLift].platform;
                    p.state = TaskState::DONE_PLACE;
                }
                p.handling = TaskCmd::NONE;
            }
            return;
        }
        if (p.v > 0) p.state = now <= p.valid_until && p.motion == Motion::GO ? TaskState::MOVING : TaskState::BRAKED;
        else if (p.state == TaskState::DONE_PICK || p.state == TaskState::DONE_PLACE) return;
        else if (p.next < 0 && p.node == p.end && p.motion == Motion::GO) p.state = TaskState::ARRIVED;
        else if (p.state != TaskState::ARRIVED || p.next >= 0) p.state = TaskState::IDLE;
    }

    void cell_plants(Ms now, double dt) {
        for (int c = 0; c < C; ++c) {
            CellPlant& k = cells_[c];
            CellCmd cmd = now <= k.valid_until ? k.cmd : CellCmd::HOLD;  // an expired lease holds the actuator
            if (c == kDoor || c == kLift) {
                double rate = dt / (c == kDoor ? 3.0 : 4.0);
                bool up = cmd == CellCmd::OPEN || cmd == CellCmd::RAISE, down = cmd == CellCmd::CLOSE || cmd == CellCmd::LOWER;
                if (up && k.pos < 1) { k.pos = std::min(1., k.pos + rate); k.dir = 1; }
                if (down && k.pos > 0) { k.pos = std::max(0., k.pos - rate); k.dir = -1; }
                if (c == kLift && k.pos >= 1 && k.platform) { k.raised_total += k.platform; k.platform = 0; }
            } else {
                if (cmd == CellCmd::RUN) { k.running = true; k.stopping_until = -1; }
                else if (k.running && k.stopping_until < 0) k.stopping_until = now + 1500;
                if (k.stopping_until >= 0 && now >= k.stopping_until) { k.running = false; k.stopping_until = -1; }
                if (k.running && k.stopping_until < 0) {
                    k.spot_timer += kStepMs;
                    if (k.spot == 2 && k.spot_timer >= 1000) { k.spot = 0; k.spot_timer = 0; ++k.consumed; }
                    if (k.spot == 0 && k.next_arrival < k.arrivals.size() && k.arrivals[k.next_arrival] <= now && k.spot_timer >= 1000) {
                        k.spot = 1;
                        k.spot_timer = 0;
                        ++k.next_arrival;
                    }
                } else {
                    k.spot_timer = 0;
                }
            }
        }
    }

    Controller* core_;
    std::string run_;
    std::uint64_t seq_ = 0, replies_ = 0, bad_replies_ = 0;
    VehiclePlant veh_[V];
    CellPlant cells_[C];
    bool silent_[V] = {};
    std::vector<std::string> journal_, opacks_;
};
using Plant = PlantT<Core>;

} // namespace sim
} // namespace lwfc
