// LWFC traffic manager: order book, assignment, corridor leases over node and edge zones, cell interlocks,
// ESTOP/RESUME, aisle CLOSE/OPEN, stale-observation hold, RESYNC after a restart and write-ahead journal recovery.
// Deterministic: the output is a pure function of the ordered inputs and their integer ms times on ONE caller clock.
// Portable C++17, no OS calls. Rules and record formats: runtime/lwfc/README.md.
#pragma once
#include <algorithm>
#include <array>
#include <cstdint>
#include <cstdlib>
#include <string>
#include <vector>

#include "admission.hpp"
#include "cells.hpp"
#include "journal.hpp"
#include "protocol.hpp"
#include "site.hpp"
#include "types.hpp"

namespace lwfc {

struct TrafficConfig {
    int tick_ms = 50;
    int permit_valid_ms = 300;              // VCMD lease duration on the plant's clock
    int obs_stale_ms = site::max_age_ms;    // 250 ms: the survey age limit of square_dispatch
    int resync_obs = 2;                     // fresh observations needed before a vehicle is trusted again
    int door_idle_close_ms = 3000;          // door_f closes after this long without a lease or request
    int cell_report_stale_ms = 250;
    int max_orders = 256;
    bool record_inputs = false;             // write I records so the run can be replayed bit for bit
};

struct Permit {
    Motion motion = Motion::HOLD;
    int end_node = -1;
    double speed = 0;
    int valid_ms = 300;
    std::string reason = "RESYNC";
    std::uint32_t route_version = 0;
    TaskCmd task = TaskCmd::NONE;
    bool operator==(const Permit& o) const {
        return motion == o.motion && end_node == o.end_node && speed == o.speed && reason == o.reason &&
               route_version == o.route_version && task == o.task;
    }
    bool operator!=(const Permit& o) const { return !(*this == o); }
};

enum class OrderState { QUEUED, HELD, ASSIGNED, DONE };
enum class Step { TO_PICKUP, PICK, TO_DROP, PLACE, DONE };
inline const char* order_state_name(OrderState s) {
    static const char* n[] = {"QUEUED", "HELD", "ASSIGNED", "DONE"};
    return n[int(s)];
}
inline const char* step_name(Step s) {
    static const char* n[] = {"TO_PICKUP", "PICK", "TO_DROP", "PLACE", "DONE"};
    return n[int(s)];
}

struct Order {
    std::string id;
    int from = -1, to = -1;  // station indices
    LoadKind load = LoadKind::NONE;
    OrderState state = OrderState::QUEUED;
    Step step = Step::TO_PICKUP;
    int veh = -1;
    std::string reason = "QUEUED";
    bool permit_logged = false, started = false;
    Ms submitted = 0, assigned = -1, done = -1;
};

struct OpResult {
    bool accepted = false;
    std::string reason;
};

struct CellView {
    CellState state = CellState::UNKNOWN;
    std::uint32_t epoch = 0;
    Ms at = -1;
};

class Traffic {
public:
    struct Vehicle {
        bool seen = false, synced = false, stale = false, breach = false;
        int node = -1, edge = -1;  // last observation: node at or last left; edge being traversed from it
        double progress = 0, x = 0, y = 0, speed = 0;
        Load load = Load::EMPTY;
        TaskState task = TaskState::IDLE;
        Ms last_obs = 0;
        int fresh = 0;
        int order = -1, detour = -1;
        std::vector<int> zones;  // leased zones in travel order; zones[0] is the current position
        std::vector<int> route;  // nodes of the last granted route
        std::uint32_t route_version = 0;
        int end = -1;            // corridor end node
        std::string wait_reason = "RESYNC", breach_reason;
        int wait_for = -1;
        std::vector<int> want;   // zones of the route this vehicle is waiting for (eviction avoids them)
        bool reserving = false;  // this tick: refused only by a door or lift interlock; its want is reserved
        std::uint32_t intruders = 0;  // breached vehicles observed inside this vehicle's lease (bit per vehicle)
        bool intrusion_stop = false;  // an intruder conflicts with this vehicle's own position: STOP, not HOLD
        Permit permit;
    };

    explicit Traffic(TrafficConfig cfg = {}) : cfg_(cfg) {
        closed_.fill(false);
        for (auto& v : vehicles_) v.permit.valid_ms = cfg_.permit_valid_ms;
        conveyor_node_ = site::destinations[site::cells[kConveyor].station].node;
        lift_node_ = site::destinations[site::cells[kLift].station].node;
    }

    // Start the instance. With a journal, recover orders, assignments, inventory, closures and ESTOP from its
    // W records (leases are not recovered). Returns the number of journal lines applied; the first invalid line ends
    // recovery and is reported through recovery_error().
    int start(Ms now, const std::vector<std::string>* journal_lines = nullptr) {
        int applied = 0;
        if (journal_lines) {
            std::uint64_t expect = 0;
            for (const auto& line : *journal_lines) {
                journal::Record r;
                if (!journal::parse(line, r)) { recovery_error_ = "BAD_RECORD_AT_" + std::to_string(applied + 1); break; }
                if (expect && r.seq != expect) { recovery_error_ = "SEQ_GAP_AT_" + std::to_string(applied + 1); break; }
                expect = r.seq + 1;
                jseq_ = r.seq;
                if (r.cls == 'W' && !apply(r)) { recovery_error_ = "BAD_W_RECORD_AT_" + std::to_string(applied + 1); break; }
                ++applied;
            }
        }
        ++incarnation_;
        epoch_counter_ = 0;
        record(now, 'W', {"BOOT", std::to_string(incarnation_), std::to_string(applied)});
        for (auto& v : vehicles_) v.permit = hold_permit(v, "RESYNC");
        return applied;
    }
    const std::string& recovery_error() const { return recovery_error_; }
    const TrafficConfig& config() const { return cfg_; }

    // Re-apply one recorded I record (see replay.hpp). Returns false for a malformed record.
    bool apply_input(const journal::Record& r) {
        const auto& f = r.fields;
        if (f[0] == "TICK" && f.size() == 1) { tick(r.ms); return true; }
        if (f[0] == "CELL" && f.size() == 4) {
            int c = cell_index(f[1]);
            CellState st;
            if (c < 0 || !parse_token(f[2], st) || f[3].empty() || f[3].size() > 10 ||
                f[3].find_first_not_of("0123456789") != std::string::npos || std::stoull(f[3]) > 0xffffffffULL)
                return false;
            cell_report(r.ms, c, st, std::uint32_t(std::stoull(f[3])));
            return true;
        }
        if (f[0] == "OP" && f.size() >= 2) {
            std::string line;
            for (std::size_t i = 1; i < f.size(); ++i) line += (i > 1 ? " " : "") + f[i];
            proto::Op o;
            if (proto::parse_op_line(line, o) != proto::Error::NONE) return false;
            op(r.ms, o);
            return true;
        }
        if (f[0] == "VOBS" && f.size() == 10) {
            proto::Frame fr;
            fr.type = proto::Type::VOBS;
            fr.veh = vehicle_index(f[1]);
            fr.node = f[2] == "-" ? -1 : node_index(f[2]);
            fr.edge = f[3] == "-" ? -1 : edge_index(f[3]);
            if (fr.veh < 0 || (f[2] != "-" && fr.node < 0) || (f[3] != "-" && fr.edge < 0)) return false;
            fr.progress = std::strtod(f[4].c_str(), nullptr);
            fr.x = std::strtod(f[5].c_str(), nullptr);
            fr.y = std::strtod(f[6].c_str(), nullptr);
            fr.speed = std::strtod(f[7].c_str(), nullptr);
            if (!parse_token(f[8], fr.load) || !parse_token(f[9], fr.task)) return false;
            vehicle_obs(r.ms, fr);
            return true;
        }
        return false;
    }

    // ---- inputs -------------------------------------------------------------------------------------------------
    OpResult op(Ms now, const proto::Op& op) {
        now_ = now;
        if (cfg_.record_inputs) {
            std::vector<std::string> f = {"OP"};
            const std::string line = proto::format_op(op);
            for (const auto& t : proto::detail::split(line)) f.emplace_back(t);
            record(now, 'I', f);
        }
        switch (op.kind) {
        case proto::OpKind::ORDER: return order(now, op.order_id, op.from, op.to, op.load);
        case proto::OpKind::CLOSE: return close_edge(now, op.edge);
        case proto::OpKind::OPEN: return open_edge(now, op.edge);
        case proto::OpKind::ESTOP: estop(now); return {true, "ESTOP"};
        default: resume(now); return {true, "RESUME"};
        }
    }

    OpResult order(Ms now, const std::string& id, int from, int to, LoadKind load) {
        if (!proto::detail::ident(id, 32)) return {false, "BAD_ID"};
        if (from < 0 || from >= S || to < 0 || to >= S) return {false, "UNKNOWN_STATION"};
        if (from == to) return {false, "SAME_STATION"};
        for (const auto& o : orders_)
            if (o.id == id) return {false, "DUPLICATE_ID"};
        if (int(orders_.size()) >= cfg_.max_orders) return {false, "ORDER_BOOK_FULL"};
        bool any = false;
        for (int c = 0; c < kClasses; ++c) any = any || compatible(c, from, to, load);
        if (!any) return {false, "INCOMPATIBLE"};
        record(now, 'W', {"ORDER", id, site::destinations[from].key, site::destinations[to].key, name(load)});
        add_order(id, from, to, load, now);
        return {true, "QUEUED"};
    }

    OpResult close_edge(Ms now, int edge) {
        if (edge < 0 || edge >= E) return {false, "UNKNOWN_EDGE"};
        if (closed_[edge]) return {true, "ALREADY_CLOSED"};
        record(now, 'W', {"CLOSE", site::edges[edge].key});
        closed_[edge] = true;
        for (int i = 0; i < V; ++i) {  // a closure never strands a vehicle inside the aisle: cut corridors before it
            Vehicle& v = vehicles_[i];
            auto it = std::find(v.zones.begin(), v.zones.end(), N + edge);
            if (it == v.zones.end() || it == v.zones.begin()) continue;
            v.zones.erase(it, v.zones.end());
            v.end = v.zones.back();
            record(now, 'D', {"TRUNCATE", site::fleet[i].id, site::nodes[v.end].key, site::edges[edge].key});
        }
        refresh_permits(now);
        return {true, "CLOSED"};
    }

    OpResult open_edge(Ms now, int edge) {
        if (edge < 0 || edge >= E) return {false, "UNKNOWN_EDGE"};
        if (!closed_[edge]) return {true, "ALREADY_OPEN"};
        record(now, 'W', {"OPEN", site::edges[edge].key});
        closed_[edge] = false;
        return {true, "OPENED"};
    }

    void estop(Ms now) {
        if (!estop_) record(now, 'W', {"ESTOP"});
        estop_ = true;
        refresh_permits(now);  // every permit is STOP before this call returns
    }

    void resume(Ms now) {
        record(now, 'W', {"RESUME"});
        estop_ = false;
        ++resets_;
        // A breached vehicle must re-sync before it is trusted again; until then it keeps the zones it was last
        // observed in, so nobody is granted a corridor through it while it re-syncs.
        for (auto& v : vehicles_)
            if (v.breach) { v.breach = false; v.synced = false; v.fresh = 0; v.zones = occupied(v); }
        refresh_permits(now);
    }

    void vehicle_obs(Ms now, const proto::Frame& f) {
        now_ = now;
        if (cfg_.record_inputs)
            record(now, 'I', {"VOBS", site::fleet[f.veh].id, f.node >= 0 ? site::nodes[f.node].key : "-",
                              f.edge >= 0 ? site::edges[f.edge].key : "-", adm::fmt17(f.progress), adm::fmt17(f.x),
                              adm::fmt17(f.y), adm::fmt17(f.speed), name(f.load), name(f.task)});
        Vehicle& v = vehicles_[f.veh];
        // Re-sync counts consecutive fresh observations of a stationary vehicle: after a restart the plant may still
        // hold a permit from the previous instance, so a position is trusted only once the vehicle has stopped.
        bool still = f.speed <= 0.01 && f.speed >= -0.01;
        v.fresh = !still ? 0 : v.seen && now - v.last_obs <= cfg_.obs_stale_ms ? v.fresh + 1 : 1;
        v.seen = true;
        v.last_obs = now;
        v.node = f.node;
        v.edge = f.edge;
        v.progress = f.progress;
        v.x = f.x;
        v.y = f.y;
        v.speed = f.speed;
        v.load = f.load;
        v.task = f.task;
        if (v.order >= 0) {
            Order& o = orders_[v.order];
            if ((o.step == Step::PICK && v.permit.task == TaskCmd::PICK && f.task == TaskState::PICKING) ||
                (o.step == Step::PLACE && v.permit.task == TaskCmd::PLACE && f.task == TaskState::PLACING))
                o.started = true;
        }
        if (v.breach) {  // a breached vehicle keeps every zone it has been observed in
            protect(v);
            if (intrusion(now, f.veh)) refresh_permits(now);
            return;
        }
        if (!v.synced) return;
        int zone = f.node < 0 ? -1 : f.edge < 0 ? f.node : N + f.edge;
        auto it = zone < 0 ? v.zones.end() : std::find(v.zones.begin(), v.zones.end(), zone);
        if (it == v.zones.end()) {
            breach(now, f.veh, f.node < 0 ? "UNLOCATED" : "OUTSIDE_LEASE");
            if (intrusion(now, f.veh)) refresh_permits(now);
            return;
        }
        if (f.edge >= 0 && it != v.zones.begin() && *(it - 1) != f.node) {
            breach(now, f.veh, "WRONG_DIRECTION");
            if (intrusion(now, f.veh)) refresh_permits(now);
            return;
        }
        v.zones.erase(v.zones.begin(), it);  // release every zone behind the reported position
    }

    void cell_report(Ms now, int cell, CellState state, std::uint32_t epoch) {
        if (cfg_.record_inputs) record(now, 'I', {"CELL", site::cells[cell].name, name(state), std::to_string(epoch)});
        cells_[cell] = {state, epoch, now};
    }

    void tick(Ms now) {
        if (cfg_.record_inputs) record(now, 'I', {"TICK"});
        now_ = now;
        ++ticks_;
        door_wanted_ = false;
        for (auto& v : vehicles_)
            if (v.synced) v.stale = now - v.last_obs > cfg_.obs_stale_ms;
        for (int i = 0; i < V; ++i) {
            Vehicle& v = vehicles_[i];
            if (!v.synced && !v.breach && v.seen && v.fresh >= cfg_.resync_obs && now - v.last_obs <= cfg_.obs_stale_ms)
                claim(now, i);
        }
        all_synced_ = std::all_of(vehicles_.begin(), vehicles_.end(), [](const Vehicle& v) { return v.synced; });
        if (all_synced_) {
            advance_steps(now);
            if (!estop_) {
                assign(now);
                corridors(now);
                unblock(now);
            }
        }
        demands(now);
        refresh_permits(now);
    }

    // ---- outputs ------------------------------------------------------------------------------------------------
    const Permit& permit(int veh) const { return vehicles_[veh].permit; }
    const Vehicle& vehicle(int veh) const { return vehicles_[veh]; }
    Demand demand(int cell) const { return {want_[cell], epoch_[cell], resets_}; }
    const std::vector<Order>& orders() const { return orders_; }
    bool estopped() const { return estop_; }
    bool all_synced() const { return all_synced_; }
    bool closed(int edge) const { return closed_[edge]; }
    std::uint64_t ticks() const { return ticks_; }
    std::uint32_t incarnation() const { return incarnation_; }
    int lift_load() const { return lift_load_; }
    int lift_up() const { return lift_up_; }
    int picked(int station) const { return picked_[station]; }
    int placed(int station) const { return placed_[station]; }
    int conveyor_customer() const { return customer_; }
    const CellView& cell_view(int cell) const { return cells_[cell]; }

    // Journal records produced since the last call. W records must be durable before replies are published.
    std::vector<std::string> take_journal() {
        std::vector<std::string> out;
        out.swap(journal_);
        return out;
    }

    // Text views for /dev/lwfc/{fleet,cells,orders}.
    std::string fleet_text(Ms now) const {
        std::string s = "# id class node edge progress synced stale motion end reason route_version task order step load zones\n";
        for (int i = 0; i < V; ++i) {
            const Vehicle& v = vehicles_[i];
            const Permit& p = v.permit;
            s += std::string(site::fleet[i].id) + " " + class_names[site::fleet[i].cls] + " " +
                 (v.node >= 0 ? site::nodes[v.node].key : "-") + " " + (v.edge >= 0 ? site::edges[v.edge].key : "-") + " " +
                 proto::detail::num(v.progress, 3) + " " + (v.synced ? "1" : "0") + " " +
                 (v.seen ? std::to_string(now - v.last_obs) + "ms" : "-") + " " + name(p.motion) + " " +
                 (p.end_node >= 0 ? site::nodes[p.end_node].key : "-") + " " + p.reason + " " +
                 std::to_string(p.route_version) + " " + name(p.task) + " " + (v.order >= 0 ? orders_[v.order].id : "-") +
                 " " + (v.order >= 0 ? step_name(orders_[v.order].step) : "-") + " " + name(v.load) + " ";
            for (std::size_t k = 0; k < v.zones.size(); ++k) s += (k ? "," : "") + std::string(zone_name(v.zones[k]));
            if (v.zones.empty()) s += "-";
            s += "\n";
        }
        return s;
    }
    std::string cells_text(Ms now) const {
        std::string s = "# cell want epoch reported_state reported_epoch report_age_ms\n";
        for (int c = 0; c < C; ++c)
            s += std::string(site::cells[c].name) + " " + name(want_[c]) + " " + std::to_string(epoch_[c]) + " " +
                 name(cells_[c].state) + " " + std::to_string(cells_[c].epoch) + " " +
                 (cells_[c].at >= 0 ? std::to_string(now - cells_[c].at) : "-") + "\n";
        s += "lift_load " + std::to_string(lift_load_) + " lift_up " + std::to_string(lift_up_) + "\n";
        return s;
    }
    std::string orders_text() const {
        std::string s = "# id from to load state step vehicle reason\n";
        for (const auto& o : orders_)
            s += o.id + " " + site::destinations[o.from].key + " " + site::destinations[o.to].key + " " + name(o.load) + " " +
                 order_state_name(o.state) + " " + step_name(o.step) + " " + (o.veh >= 0 ? site::fleet[o.veh].id : "-") + " " +
                 o.reason + "\n";
        return s;
    }

    static bool compatible(int cls, int from, int to, LoadKind load) {
        bool carries = load == LoadKind::NONE || std::string(site::class_load[cls]) == name(load);
        return carries && station_serves(from, cls) && station_serves(to, cls);
    }

private:
    // ---- journal ------------------------------------------------------------------------------------------------
    void record(Ms now, char cls, std::vector<std::string> fields) {
        journal::Record r;
        r.seq = ++jseq_;
        r.ms = now;
        r.cls = cls;
        r.fields = std::move(fields);
        journal_.push_back(journal::format(r));
    }

    void add_order(const std::string& id, int from, int to, LoadKind load, Ms now) {
        Order o;
        o.id = id;
        o.from = from;
        o.to = to;
        o.load = load;
        o.submitted = now;
        orders_.push_back(o);
    }
    int find_order(const std::string& id) const {
        for (std::size_t i = 0; i < orders_.size(); ++i)
            if (orders_[i].id == id) return int(i);
        return -1;
    }

    bool apply(const journal::Record& r) {
        const auto& f = r.fields;
        const std::string& k = f[0];
        auto order_at = [&](std::size_t i) { return f.size() > i ? find_order(f[i]) : -1; };
        if (k == "BOOT" && f.size() == 3) {
            if (f[1].empty() || f[1].size() > 6 || f[1].find_first_not_of("0123456789") != std::string::npos) return false;
            incarnation_ = std::max<std::uint32_t>(incarnation_, std::uint32_t(std::stoul(f[1])));
            return true;
        }
        if (k == "ORDER" && f.size() == 5) {
            LoadKind load;
            int from = station_index(f[2]), to = station_index(f[3]);
            if (from < 0 || to < 0 || !parse_token(f[4], load) || find_order(f[1]) >= 0) return false;
            add_order(f[1], from, to, load, r.ms);
            return true;
        }
        if (k == "ASSIGN" && f.size() == 3) {
            int o = order_at(1), v = vehicle_index(f[2]);
            if (o < 0 || v < 0) return false;
            orders_[o].state = OrderState::ASSIGNED;
            orders_[o].step = Step::TO_PICKUP;
            orders_[o].veh = v;
            orders_[o].assigned = r.ms;
            orders_[o].reason = "ASSIGNED";
            vehicles_[v].order = o;
            return true;
        }
        if (k == "HELD" && f.size() == 3) {
            int o = order_at(1);
            if (o < 0) return false;
            orders_[o].state = OrderState::HELD;
            orders_[o].reason = f[2];
            return true;
        }
        if (k == "PERMIT" && f.size() == 4) {
            int o = order_at(1);
            if (o < 0) return false;
            orders_[o].step = f[3] == "PICK" ? Step::PICK : Step::PLACE;
            orders_[o].permit_logged = orders_[o].started = true;
            return true;
        }
        if ((k == "PICKED" || k == "PLACED") && f.size() == 4) {
            int o = order_at(1), st = station_index(f[3]);
            if (o < 0 || st < 0) return false;
            handled(orders_[o], k == "PICKED", st);
            return true;
        }
        if (k == "DONE" && f.size() == 2) {
            int o = order_at(1);
            if (o < 0) return false;
            finish(orders_[o], r.ms);
            return true;
        }
        if ((k == "CLOSE" || k == "OPEN") && f.size() == 2) {
            int e = edge_index(f[1]);
            if (e < 0) return false;
            closed_[e] = k == "CLOSE";
            return true;
        }
        if (k == "ESTOP" && f.size() == 1) { estop_ = true; return true; }
        if (k == "RESUME" && f.size() == 1) { estop_ = false; ++resets_; return true; }
        if (k == "LIFT_UP" && f.size() == 2) { lift_up_ += lift_load_; lift_load_ = 0; return true; }
        return false;
    }

    void handled(Order& o, bool pick, int station) {
        if (pick) {
            ++picked_[station];
            o.step = Step::TO_DROP;
        } else {
            ++placed_[station];
            if (o.load != LoadKind::NONE && station == site::cells[kLift].station) ++lift_load_;
            o.step = Step::DONE;
        }
        o.started = o.permit_logged = false;
    }
    void finish(Order& o, Ms now) {
        o.state = OrderState::DONE;
        o.step = Step::DONE;
        o.done = now;
        o.reason = "DONE";
        if (o.veh >= 0 && vehicles_[o.veh].order >= 0 && &orders_[vehicles_[o.veh].order] == &o) vehicles_[o.veh].order = -1;
    }

    // ---- helpers ------------------------------------------------------------------------------------------------
    std::uint32_t next_epoch() { return (incarnation_ << 20) | (++epoch_counter_ & 0xfffff); }
    std::uint32_t next_route_version() { return (incarnation_ << 20) | (++route_counter_ & 0xfffff); }
    bool fresh_cell(int c, Ms now) const { return cells_[c].at >= 0 && now - cells_[c].at <= cfg_.cell_report_stale_ms; }
    bool cell_ok(int c, Want want, CellState state) const {
        return fresh_cell(c, now_) && want_[c] == want && cells_[c].epoch == epoch_[c] && cells_[c].state == state;
    }
    bool door_open_ok() const { return cell_ok(kDoor, Want::OPEN, CellState::OPEN_LOCKED); }
    bool lift_home_ok() const { return cell_ok(kLift, Want::HOME, CellState::HOME_LOCKED); }
    bool door_plannable() const {
        return fresh_cell(kDoor, now_) && cells_[kDoor].state != CellState::FAULT && cells_[kDoor].state != CellState::UNKNOWN;
    }
    int cls(int veh) const { return site::fleet[veh].cls; }
    static bool leases_guarded(const Vehicle& v, int cell) {
        for (int z : v.zones)
            if (z >= N && guarded(cell, z - N)) return true;
        return false;
    }
    int home_node(int veh) const { return site::destinations[site::fleet[veh].home].node; }
    // parked: the lease has shrunk to one node. at_rest: parked and reported stationary, so a new route may start.
    static bool stopped(const Vehicle& v) { return v.speed <= 0.01 && v.speed >= -0.01; }
    bool parked(const Vehicle& v) const { return v.synced && v.zones.size() == 1 && v.zones[0] < N; }
    bool at_rest(const Vehicle& v) const { return parked(v) && stopped(v); }
    int rest_node(const Vehicle& v) const { return at_rest(v) ? v.zones[0] : -1; }
    bool obstacle(const Vehicle& v) const { return parked(v) || v.stale || !v.synced || v.breach; }
    // The zones a vehicle occupies by its last observation: its node, or the edge it is on with both end nodes.
    static std::vector<int> occupied(const Vehicle& v) {
        if (v.node < 0) return {};
        if (v.edge < 0) return {v.node};
        return {N + v.edge, v.node, other_end(v.edge, v.node)};
    }
    // Add the observed position to a breached vehicle's zones (the old lease is kept as well), so no corridor is
    // granted through where the vehicle really is.
    static void protect(Vehicle& v) {
        for (int z : occupied(v))
            if (std::find(v.zones.begin(), v.zones.end(), z) == v.zones.end()) v.zones.push_back(z);
    }

    int stop_of(int veh) const {
        const Vehicle& v = vehicles_[veh];
        if (v.detour >= 0) return v.detour;
        if (v.order >= 0) {
            const Order& o = orders_[v.order];
            if (o.step == Step::TO_PICKUP || o.step == Step::PICK) return site::destinations[o.from].node;
            if (o.step == Step::TO_DROP || o.step == Step::PLACE) return site::destinations[o.to].node;
        }
        return home_node(veh);
    }
    // The handling step this vehicle performs at its current rest node, if any.
    TaskCmd handling_here(int veh) const {
        const Vehicle& v = vehicles_[veh];
        if (v.order < 0 || v.detour >= 0 || !at_rest(v)) return TaskCmd::NONE;
        const Order& o = orders_[v.order];
        if (o.load == LoadKind::NONE) return TaskCmd::NONE;
        if (o.step == Step::PICK && rest_node(v) == site::destinations[o.from].node) return TaskCmd::PICK;
        if (o.step == Step::PLACE && rest_node(v) == site::destinations[o.to].node) return TaskCmd::PLACE;
        return TaskCmd::NONE;
    }

    static std::vector<int> zones_of(const adm::Answer& a) {
        std::vector<int> z;
        for (int i = 0; i < a.n; ++i) {
            if (i) z.push_back(N + edge_between(a.path[i - 1], a.path[i]));
            z.push_back(a.path[i]);
        }
        return z;
    }
    // First other vehicle whose held zones conflict with zone z for a vehicle of class c (optionally obstacles only).
    int conflicting(int self, int c, int z, bool obstacles_only) const {
        const Geometry& g = geometry();
        for (int u = 0; u < V; ++u) {
            if (u == self || (obstacles_only && !obstacle(vehicles_[u]))) continue;
            for (int w : vehicles_[u].zones)
                if (g.conflict(c, z, cls(u), w)) return u;
        }
        return -1;
    }
    // Aisles closed by the operator plus every edge whose zone or end node conflicts with a stationary vehicle.
    std::array<bool, E> avoiding(int self, int source) const {
        std::array<bool, E> closed = closed_;
        std::array<bool, Z> blocked{};
        for (int z = 0; z < Z; ++z) blocked[z] = conflicting(self, cls(self), z, true) >= 0;
        for (int e = 0; e < E; ++e) {
            const site::Edge& ed = site::edges[e];
            if (blocked[N + e] || (blocked[ed.a] && ed.a != source) || (blocked[ed.b] && ed.b != source)) closed[e] = true;
        }
        return closed;
    }

    void breach(Ms now, int veh, const char* why) {
        Vehicle& v = vehicles_[veh];
        v.breach = true;
        v.breach_reason = why;
        protect(v);
        record(now, 'D', {"BREACH", site::fleet[veh].id, why, v.node >= 0 ? site::nodes[v.node].key : "-",
                          v.edge >= 0 ? site::edges[v.edge].key : "-"});
        v.permit = Permit{Motion::STOP, -1, 0, cfg_.permit_valid_ms, std::string("LEASE_BREACH:") + why, v.route_version, TaskCmd::NONE};
    }

    void claim(Ms now, int veh) {
        Vehicle& v = vehicles_[veh];
        if (v.node < 0) return;
        v.zones.clear();
        v.route.clear();
        if (v.edge < 0) {
            v.zones.push_back(v.node);
            v.end = v.node;
        } else {
            int y = other_end(v.edge, v.node);
            v.zones = {N + v.edge, y};
            v.route = {v.node, y};
            v.route_version = next_route_version();
            v.end = y;
        }
        v.synced = true;
        v.stale = false;
        record(now, 'D', {"RESYNC", site::fleet[veh].id, site::nodes[v.node].key, v.edge >= 0 ? site::edges[v.edge].key : "-",
                          std::to_string(v.route_version)});
        for (int z : v.zones)
            if (conflicting(veh, cls(veh), z, false) >= 0) {
                breach(now, veh, "RESYNC_CONFLICT");
                intrusion(now, veh);  // the permits follow in this tick's refresh_permits()
                return;
            }
    }

    // A breached vehicle b observed where another vehicle u holds a lease. Grants made after the breach avoid b's
    // observed zones (protect(), conflicting(), avoiding()); a lease granted before it is cut here, at once: u's
    // corridor ends at the last node before its first zone that conflicts with b's observed position, as close_edge()
    // cuts a corridor at a closure, and u is held (HOLD ZONE_INTRUDED:<b>) until every intruder has re-synced. When
    // b's position conflicts with u's own position (its node, or its edge and the edge's far node), nothing can be cut
    // and u gets STOP. Before this rule a breach into an active GO corridor did not stop the corridor's holder
    // (review of lwfc/integrated, finding 2: minimum disc gap -1.46 m). Returns true when a lease or a hold changed.
    bool intrusion(Ms now, int b) {
        const Geometry& g = geometry();
        const std::vector<int> at = occupied(vehicles_[b]);
        bool changed = false;
        for (int u = 0; u < V; ++u) {
            Vehicle& w = vehicles_[u];
            if (u == b || !w.synced || w.breach || w.zones.empty()) continue;
            auto hit = [&](int z) {
                for (int a : at)
                    if (g.conflict(cls(u), z, cls(b), a)) return true;
                return false;
            };
            std::size_t k = 0;
            while (k < w.zones.size() && !hit(w.zones[k])) ++k;
            if (k == w.zones.size()) continue;
            const std::size_t own = w.zones[0] < N ? 1 : 2;  // its position: the node, or the edge and its far node
            const bool stop = k < own;
            const bool known = (w.intruders >> b) & 1u;
            if (stop && known && w.intrusion_stop) continue;  // already stopped for this intruder; nothing to cut
            std::string cut = "-";
            if (!stop) {
                std::size_t j = k - 1;
                while (w.zones[j] >= N) --j;  // zones alternate node and edge; zones[own - 1] is a node
                w.zones.erase(w.zones.begin() + std::ptrdiff_t(j) + 1, w.zones.end());
                w.end = w.zones[j];
                cut = site::nodes[w.end].key;
            }
            w.intruders |= 1u << b;
            w.intrusion_stop = w.intrusion_stop || stop;
            record(now, 'D', {"INTRUDED", site::fleet[u].id, site::fleet[b].id, stop ? "STOP" : "HOLD", cut});
            changed = true;
        }
        return changed;
    }
    // An intrusion ends when the intruder is trusted again (re-synced after RESUME, not breached).
    void clear_intrusions(Ms now) {
        for (int u = 0; u < V; ++u) {
            Vehicle& w = vehicles_[u];
            if (!w.intruders) continue;
            for (int b = 0; b < V; ++b)
                if (((w.intruders >> b) & 1u) && vehicles_[b].synced && !vehicles_[b].breach) w.intruders &= ~(1u << b);
            if (!w.intruders) {
                w.intrusion_stop = false;
                record(now, 'D', {"INTRUSION_CLEAR", site::fleet[u].id});
            }
        }
    }
    int first_intruder(const Vehicle& w) const {
        for (int b = 0; b < V; ++b)
            if ((w.intruders >> b) & 1u) return b;
        return -1;
    }

    // ---- steps --------------------------------------------------------------------------------------------------
    void advance_steps(Ms now) {
        for (int i = 0; i < V; ++i) {
            Vehicle& v = vehicles_[i];
            if (v.detour >= 0 && rest_node(v) == v.detour) {
                record(now, 'D', {"DETOUR_DONE", site::fleet[i].id, site::nodes[v.detour].key});
                v.detour = -1;
            }
            if (v.order < 0 || v.stale || v.breach) continue;
            Order& o = orders_[v.order];
            int here = v.detour < 0 ? rest_node(v) : -1;
            if (o.step == Step::TO_PICKUP && here == site::destinations[o.from].node) o.step = Step::PICK;
            if (o.step == Step::PICK && here == site::destinations[o.from].node) {
                bool done = o.load == LoadKind::NONE ||
                            (o.started && v.task == TaskState::DONE_PICK && name(v.load) == std::string(name(o.load)));
                if (done) {
                    record(now, 'W', {"PICKED", o.id, site::fleet[i].id, site::destinations[o.from].key});
                    handled(o, true, o.from);
                    if (o.load != LoadKind::NONE && o.from == site::cells[kConveyor].station) clear_conveyor_block(now, "PICKED");
                }
            }
            if (o.step == Step::TO_DROP && here == site::destinations[o.to].node) o.step = Step::PLACE;
            if (o.step == Step::PLACE && here == site::destinations[o.to].node) {
                bool done = o.load == LoadKind::NONE || (o.started && v.task == TaskState::DONE_PLACE && v.load == Load::EMPTY);
                if (done) {
                    record(now, 'W', {"PLACED", o.id, site::fleet[i].id, site::destinations[o.to].key});
                    handled(o, false, o.to);
                    record(now, 'W', {"DONE", o.id});
                    finish(o, now);
                }
            }
        }
    }

    void assign(Ms now) {
        bool door = door_plannable();
        for (std::size_t k = 0; k < orders_.size(); ++k) {
            Order& o = orders_[k];
            if (o.state != OrderState::QUEUED && o.state != OrderState::HELD) continue;
            int best = -1, first_reason = -1;
            double best_d = 0;
            for (int i = 0; i < V; ++i) {
                const Vehicle& v = vehicles_[i];
                if (v.order >= 0 || v.stale || v.breach || v.intruders || !at_rest(v) || !compatible(cls(i), o.from, o.to, o.load)) continue;
                int age = int(std::min<Ms>(now - v.last_obs, 60000));
                adm::Request r{cls(i), rest_node(v), o.from, door ? 1 : 0, age, closed_};
                double d = 0;
                int reason = adm::ADMITTED;
                if (r.source != site::destinations[o.from].node) {
                    adm::Answer a = adm::judge(r);
                    reason = a.reason;
                    d = a.distance;
                }
                if (reason == adm::ADMITTED) {
                    adm::Request q{cls(i), site::destinations[o.from].node, o.to, door ? 1 : 0, age, closed_};
                    reason = adm::judge(q).reason;
                }
                if (reason != adm::ADMITTED) {
                    if (first_reason < 0) first_reason = reason;
                    continue;
                }
                if (best < 0 || d + 1e-10 < best_d) { best = i; best_d = d; }
            }
            if (best >= 0) {
                record(now, 'W', {"ASSIGN", o.id, site::fleet[best].id});
                o.state = OrderState::ASSIGNED;
                o.step = Step::TO_PICKUP;
                o.veh = best;
                o.assigned = now;
                o.reason = "ASSIGNED";
                vehicles_[best].order = int(k);
                vehicles_[best].detour = -1;
            } else if (first_reason >= 0 && (o.state != OrderState::HELD || o.reason != adm::reasons[first_reason])) {
                record(now, 'W', {"HELD", o.id, adm::reasons[first_reason]});
                o.state = OrderState::HELD;
                o.reason = adm::reasons[first_reason];
            }
        }
    }

    // Grant priority: detours first, then vehicles with orders in submission order, then idle returns by id.
    std::vector<int> priority() const {
        std::vector<int> out;
        for (int i = 0; i < V; ++i)
            if (vehicles_[i].detour >= 0) out.push_back(i);
        for (std::size_t k = 0; k < orders_.size(); ++k)
            if (orders_[k].state == OrderState::ASSIGNED && vehicles_[orders_[k].veh].detour < 0) out.push_back(orders_[k].veh);
        for (int i = 0; i < V; ++i)
            if (vehicles_[i].detour < 0 && vehicles_[i].order < 0) out.push_back(i);
        return out;
    }

    void wait(Vehicle& v, const std::string& reason, int on) {
        v.wait_reason = reason;
        v.wait_for = on;
    }

    void corridors(Ms now) {
        for (auto& v : vehicles_) v.reserving = false;  // reservations live for one tick, made in priority order
        for (int i : priority()) {
            Vehicle& v = vehicles_[i];
            v.want.clear();
            if (!at_rest(v) || v.stale || v.breach || v.intruders) continue;
            int here = rest_node(v), stop = stop_of(i);
            if (stop == here) { wait(v, handling_here(i) != TaskCmd::NONE ? "HANDLING" : "IDLE", -1); continue; }
            // An idle vehicle returning home yields while its home is the stop of a vehicle with an order (it would
            // otherwise be evicted again as soon as it arrived).
            if (v.order < 0 && v.detour < 0) {
                int y = yield_to(i, stop);
                if (y >= 0) { wait(v, std::string("YIELD:") + site::fleet[y].id, -1); continue; }
            }
            try_grant(now, i, here, stop);
        }
    }

    // The vehicle with an order whose stop conflicts with node `stop` for vehicle i, or -1.
    int yield_to(int i, int stop) const {
        const Geometry& g = geometry();
        for (int u = 0; u < V; ++u)
            if (u != i && vehicles_[u].order >= 0 && g.conflict(cls(i), stop, cls(u), stop_of(u))) return u;
        return -1;
    }
    // A vehicle earlier in this tick's grant order that is waiting only for the door or the lift and whose wanted
    // corridor conflicts with zone z for vehicle i (class c), or -1.
    int reserved_by(int i, int c, int z) const {
        const Geometry& g = geometry();
        for (int u = 0; u < V; ++u) {
            if (u == i || !vehicles_[u].reserving) continue;
            for (int w : vehicles_[u].want)
                if (g.conflict(c, z, cls(u), w)) return u;
        }
        return -1;
    }

    void try_grant(Ms now, int i, int here, int stop) {
        Vehicle& v = vehicles_[i];
        int c = cls(i);
        // The conveyor's customer rule comes before the zone rules: a vehicle that may not use the belt yet does not
        // evict whoever parks at the conveyor station.
        if (stop == conveyor_node_ && v.detour < 0 && v.order >= 0) {
            const Order& o = orders_[v.order];
            bool handles = o.load != LoadKind::NONE &&
                           ((o.step == Step::TO_PICKUP && o.from == site::cells[kConveyor].station) ||
                            (o.step == Step::TO_DROP && o.to == site::cells[kConveyor].station));
            bool drop = handles && o.step == Step::TO_DROP;
            if (drop && conv_block_ == ConvBlock::LOADED) { wait(v, "CONVEYOR_LOADED", -1); return; }
            if (handles && customer_ != i) { wait(v, "CELL_BUSY:conveyor_b", -1); return; }
            if (drop && !cell_ok(kConveyor, Want::STOP_PLACE, CellState::STOPPED_EMPTY)) { wait(v, "CONVEYOR_NOT_READY", -1); return; }
        }
        int holder = conflicting(i, c, stop, true);
        if (holder >= 0) {
            // A detour whose target has since been taken by a stationary vehicle is abandoned: the vehicle is back
            // under the normal rules (its order's stop or home, eviction, cycle breaking) in this same tick, instead of
            // waiting for a vehicle that may never leave (found by the host end-to-end run after a traffic restart).
            if (v.detour >= 0) {
                record(now, 'D', {"DETOUR_CANCEL", site::fleet[i].id, site::nodes[v.detour].key, site::fleet[holder].id});
                v.detour = -1;
            }
            v.want = {stop};
            wait(v, std::string("ZONE_HELD_BY:") + site::fleet[holder].id, holder);
            return;
        }
        bool door = door_plannable();
        adm::Answer a{};
        if (!adm::route_to(here, stop, c, door, avoiding(i, here), false, false, a)) {
            adm::Answer u{};
            int reason = adm::classify_to(here, stop, c, door, closed_, u);
            if (reason != adm::ADMITTED) { wait(v, adm::reasons[reason], -1); return; }
            v.want = zones_of(u);
            for (int z : v.want) {
                int blocker = conflicting(i, c, z, true);
                if (z != here && blocker >= 0) { wait(v, std::string("ZONE_HELD_BY:") + site::fleet[blocker].id, blocker); return; }
            }
            wait(v, "NO_CLEAR_ROUTE", -1);
            return;
        }
        std::vector<int> zones = zones_of(a);
        v.want = zones;
        for (int z : zones) {
            if (z == here) continue;
            int u = conflicting(i, c, z, false);
            if (u >= 0) { wait(v, std::string("ZONE_HELD_BY:") + site::fleet[u].id, obstacle(vehicles_[u]) ? u : -1); return; }
        }
        // A corridor reserved this tick by a vehicle that waits only for the door or the lift is not given to a
        // vehicle later in the grant order (found as an eviction/return livelock in random order streams).
        for (int z : zones) {
            if (z == here) continue;
            int r = reserved_by(i, c, z);
            if (r >= 0) { wait(v, std::string("RESERVED_BY:") + site::fleet[r].id, -1); return; }
        }
        bool gate = false, lift = false;
        for (int z : zones)
            if (z >= N) {
                gate = gate || guarded(kDoor, z - N);
                lift = lift || guarded(kLift, z - N);
            }
        if (gate) {
            door_wanted_ = true;
            if (!door_open_ok()) { v.reserving = true; wait(v, "DOOR_NOT_OPEN", -1); return; }
        }
        if (lift && !lift_home_ok()) { v.reserving = true; wait(v, "LIFT_NOT_HOME", -1); return; }
        v.zones = zones;
        v.route.assign(a.path.begin(), a.path.begin() + a.n);
        v.route_version = next_route_version();
        v.end = stop;
        wait(v, "GRANTED", -1);
        std::vector<std::string> rec = {"GRANT", site::fleet[i].id, std::to_string(v.route_version), site::nodes[stop].key};
        for (int n : v.route) rec.push_back(site::nodes[n].key);
        record(now, 'D', rec);
    }

    // Move idle vehicles out of the way and break wait-for cycles among stationary vehicles with a detour.
    void unblock(Ms now) {
        for (int i : priority()) {
            Vehicle& v = vehicles_[i];
            int u = v.wait_for;
            if (u < 0 || !at_rest(v)) continue;
            Vehicle& w = vehicles_[u];
            bool idle = w.order < 0 && w.detour < 0 && at_rest(w);
            bool away = rest_node(w) != home_node(u);
            if (idle && (v.order >= 0 || away)) {
                std::vector<std::pair<int, int>> avoid;
                for (int z : v.want) avoid.push_back({z, cls(i)});
                detour(now, u, avoid, "EVICT", i);
            }
        }
        std::vector<std::string> stuck_now;
        for (int i = 0; i < V; ++i) {
            std::vector<int> chain = {i};
            int at = vehicles_[i].wait_for;
            while (at >= 0 && std::find(chain.begin(), chain.end(), at) == chain.end() && chain.size() <= std::size_t(V)) {
                chain.push_back(at);
                at = vehicles_[at].wait_for;
            }
            // Each cycle once, from its lowest id (the first i of the loop that lies on it).
            if (at != i || chain.size() < 2 || *std::min_element(chain.begin(), chain.end()) != i) continue;
            bool stuck = true;
            for (int k : chain) stuck = stuck && at_rest(vehicles_[k]) && vehicles_[k].detour < 0 && handling_here(k) == TaskCmd::NONE;
            if (!stuck) continue;
            // One member detours, clear of the other members' wanted routes: the lowest id first, then the others by
            // id. Before, only the lowest id was tried, and when it had no parking node the cycle stayed silently
            // (review of lwfc/integrated, finding 3: random stream 3007 with a traffic restart, CV2 boxed in at ship by
            // FL2 at outbound and FL1 at east_s while FL2 could have moved).
            std::vector<int> members = chain;
            std::sort(members.begin(), members.end());
            bool broken = false;
            for (int m : members) {
                std::vector<std::pair<int, int>> avoid;
                for (int k : chain)
                    if (k != m)
                        for (int z : vehicles_[k].want) avoid.push_back({z, cls(k)});
                std::size_t pos = std::size_t(std::find(chain.begin(), chain.end(), m) - chain.begin());
                if (detour(now, m, avoid, "CYCLE", chain[(pos + 1) % chain.size()])) { broken = true; break; }
            }
            if (broken) continue;
            // No member can leave: the cycle is reported, not waited out silently. Its members hold with
            // CYCLE_STUCK:<the vehicle each one waits for>, and D CYCLE_STUCK records the members when the set changes.
            std::string ids;
            for (std::size_t k = 0; k < chain.size(); ++k) {
                int next = chain[(k + 1) % chain.size()];
                wait(vehicles_[chain[k]], std::string("CYCLE_STUCK:") + site::fleet[next].id, next);
                ids += (k ? "," : "") + std::string(site::fleet[chain[k]].id);
            }
            stuck_now.push_back(ids);
        }
        if (stuck_now != stuck_) {
            for (const auto& ids : stuck_now)
                if (std::find(stuck_.begin(), stuck_.end(), ids) == stuck_.end()) record(now, 'D', {"CYCLE_STUCK", ids});
            stuck_ = stuck_now;
        }
    }

    // Send a vehicle to the nearest free parking node: its home if idle and free, else a compatible station or siding,
    // else (last resort) any other node that is free, nobody's stop and clear of the routes the others wait for. Returns
    // false when no node qualifies.
    bool detour(Ms now, int veh, const std::vector<std::pair<int, int>>& avoid, const char* why, int for_veh) {
        Vehicle& v = vehicles_[veh];
        if (v.detour >= 0) return true;
        int c = cls(veh), here = rest_node(v);
        std::vector<int> candidates;
        if (v.order < 0) candidates.push_back(home_node(veh));
        for (int s = 0; s < S; ++s)
            if (station_serves(s, c)) candidates.push_back(site::destinations[s].node);
        for (int n : site::sidings) candidates.push_back(n);
        const std::size_t parking = candidates.size();
        for (int n = 0; n < N; ++n)
            if (station_at_node(n) < 0 && std::find(std::begin(site::sidings), std::end(site::sidings), n) == std::end(site::sidings))
                candidates.push_back(n);
        const Geometry& g = geometry();
        std::array<bool, E> closed = avoiding(veh, here);
        bool door = door_plannable();
        int best = -1;
        double best_d = 0;
        for (std::size_t k = 0; k < candidates.size(); ++k) {
            if (k == parking && best >= 0) break;  // other nodes only when no station or siding qualifies
            int p = candidates[k];
            if (p == here || conflicting(veh, c, p, false) >= 0) continue;
            bool ok = true;
            for (int u = 0; u < V && ok; ++u)
                if (u != veh && (stop_of(u) == p || vehicles_[u].detour == p)) ok = false;
            for (const auto& [z, zc] : avoid)
                if (g.conflict(c, p, zc, z)) ok = false;
            adm::Answer a{};
            if (!ok || !adm::route_to(here, p, c, door, closed, false, false, a)) continue;
            if (k == 0 && v.order < 0) { best = p; break; }  // an idle vehicle prefers its free home
            if (best < 0 || a.distance + 1e-10 < best_d || (a.distance <= best_d + 1e-10 && p < best)) { best = p; best_d = a.distance; }
        }
        if (best < 0) return false;
        v.detour = best;
        record(now, 'D', {"DETOUR", site::fleet[veh].id, site::nodes[best].key, why, site::fleet[for_veh].id});
        return true;
    }

    // ---- cells --------------------------------------------------------------------------------------------------
    void set_want(Ms now, int c, Want w) {
        if (want_[c] == w) return;
        want_[c] = w;
        epoch_[c] = w == Want::KEEP ? 0 : next_epoch();
        record(now, 'D', {"DEMAND", site::cells[c].name, name(w), std::to_string(epoch_[c])});
    }

    bool conveyor_candidate(int veh, bool pick) const {
        const Vehicle& v = vehicles_[veh];
        if (v.order < 0) return false;
        const Order& o = orders_[v.order];
        int st = site::cells[kConveyor].station;
        if (o.load == LoadKind::NONE) return false;
        return pick ? (o.from == st && (o.step == Step::TO_PICKUP || o.step == Step::PICK))
                    : (o.to == st && (o.step == Step::TO_DROP || o.step == Step::PLACE));
    }

    void demands(Ms now) {
        if (!all_synced_) {
            for (int c = 0; c < C; ++c) set_want(now, c, Want::KEEP);
            return;
        }
        bool gate = false, approach = false;
        for (const auto& v : vehicles_)
            for (int z : v.zones)
                if (z >= N) {
                    gate = gate || guarded(kDoor, z - N);
                    approach = approach || guarded(kLift, z - N);
                }
        if (gate || door_wanted_) {
            set_want(now, kDoor, Want::OPEN);
            door_idle_since_ = now;
        } else if (want_[kDoor] == Want::KEEP || (want_[kDoor] == Want::OPEN && now - door_idle_since_ >= cfg_.door_idle_close_ms)) {
            set_want(now, kDoor, Want::CLOSE);
        }

        bool handling_at_lift = false;
        for (int i = 0; i < V; ++i) handling_at_lift = handling_at_lift || (rest_node(vehicles_[i]) == lift_node_ && handling_here(i) != TaskCmd::NONE);
        if (want_[kLift] == Want::KEEP) set_want(now, kLift, Want::HOME);
        if (want_[kLift] == Want::HOME && lift_load_ > 0 && !approach && !handling_at_lift && lift_home_ok() && !estop_) {
            set_want(now, kLift, Want::RAISE);
        } else if (want_[kLift] == Want::RAISE && cell_ok(kLift, Want::RAISE, CellState::RAISED)) {
            record(now, 'W', {"LIFT_UP", std::to_string(lift_load_)});
            lift_up_ += lift_load_;
            lift_load_ = 0;
            set_want(now, kLift, Want::HOME);
        }

        // Conveyor customer: keep one that is committed to the station, else the first pickup, else the first drop.
        if (customer_ >= 0) {
            const Vehicle& v = vehicles_[customer_];
            bool still = conveyor_candidate(customer_, true) || conveyor_candidate(customer_, false);
            bool committed = std::find(v.zones.begin(), v.zones.end(), conveyor_node_) != v.zones.end();
            if (!still || !committed) customer_ = -1;
        }
        // A production case waiting at the belt's pick point (LOADED) blocks drops until a pickup has taken it.
        if (conv_block_ == ConvBlock::LOADED && fresh_cell(kConveyor, now) && cells_[kConveyor].state == CellState::STOPPED_EMPTY)
            clear_conveyor_block(now, "STOPPED_EMPTY");
        for (int pass = 0; pass < 2 && customer_ < 0; ++pass) {
            if (pass == 1 && conv_block_ == ConvBlock::LOADED) break;
            for (std::size_t k = 0; k < orders_.size() && customer_ < 0; ++k)
                if (orders_[k].state == OrderState::ASSIGNED && conveyor_candidate(orders_[k].veh, pass == 0))
                    customer_ = orders_[k].veh;
        }
        Want w = customer_ < 0 ? Want::RUN : conveyor_candidate(customer_, true) ? Want::STOP_PICK : Want::STOP_PLACE;
        if (w == Want::STOP_PLACE) {
            // A drop customer that finds the belt stopped and loaded first asks for one index run (a case placed by a
            // vehicle is carried away by the running belt). If the belt then stops loaded again, the case is a
            // production case that only a pickup removes: drops wait with CONVEYOR_LOADED and the belt runs.
            if (conv_block_ == ConvBlock::NONE && cell_ok(kConveyor, Want::STOP_PLACE, CellState::STOPPED_LOADED)) {
                conv_block_ = ConvBlock::REINDEX;
                record(now, 'D', {"CONVEYOR", "REINDEX", site::fleet[customer_].id});
            } else if (conv_block_ == ConvBlock::REINDEX && cell_ok(kConveyor, Want::RUN, CellState::RUNNING)) {
                conv_block_ = ConvBlock::AFTER_REINDEX;
            } else if (conv_block_ == ConvBlock::AFTER_REINDEX && cell_ok(kConveyor, Want::STOP_PLACE, CellState::STOPPED_LOADED)) {
                conv_block_ = ConvBlock::LOADED;
                record(now, 'D', {"CONVEYOR", "LOADED", site::fleet[customer_].id});
                customer_ = -1;
                w = Want::RUN;
            } else if (conv_block_ == ConvBlock::AFTER_REINDEX && cell_ok(kConveyor, Want::STOP_PLACE, CellState::STOPPED_EMPTY)) {
                conv_block_ = ConvBlock::NONE;
            }
            if (conv_block_ == ConvBlock::REINDEX) w = Want::RUN;
        } else if (conv_block_ == ConvBlock::REINDEX || conv_block_ == ConvBlock::AFTER_REINDEX) {
            conv_block_ = ConvBlock::NONE;  // the drop customer has gone
        }
        set_want(now, kConveyor, w);
    }

    void clear_conveyor_block(Ms now, const char* why) {
        if (conv_block_ == ConvBlock::LOADED) record(now, 'D', {"CONVEYOR", "CLEAR", why});
        conv_block_ = ConvBlock::NONE;
    }

    // ---- permits ------------------------------------------------------------------------------------------------
    Permit hold_permit(const Vehicle& v, const std::string& reason) const {
        return Permit{Motion::HOLD, -1, 0, cfg_.permit_valid_ms, reason, v.route_version, TaskCmd::NONE};
    }

    void refresh_permits(Ms now) {
        now_ = now;
        clear_intrusions(now);
        for (int i = 0; i < V; ++i) {
            Vehicle& v = vehicles_[i];
            Permit p;
            if (estop_) p = Permit{Motion::STOP, -1, 0, cfg_.permit_valid_ms, "ESTOP", v.route_version, TaskCmd::NONE};
            else if (v.breach) p = Permit{Motion::STOP, -1, 0, cfg_.permit_valid_ms, "LEASE_BREACH:" + v.breach_reason, v.route_version, TaskCmd::NONE};
            else if (!v.synced) p = hold_permit(v, v.seen ? "RESYNC" : "UNLOCATED");
            else if (!all_synced_) p = hold_permit(v, "RESYNC");
            else if (v.intruders)
                p = Permit{v.intrusion_stop ? Motion::STOP : Motion::HOLD, -1, 0, cfg_.permit_valid_ms,
                           std::string("ZONE_INTRUDED:") + site::fleet[first_intruder(v)].id, v.route_version, TaskCmd::NONE};
            else if (v.stale) p = hold_permit(v, "STALE_OBS");
            else if (!at_rest(v)) {
                // Moving, or reported within 0.05 m of the corridor end but still rolling: keep the GO to that node.
                // The interlocks are re-checked on every tick, not only at the grant: a door or lift that leaves its
                // locked state (fault, or an unacknowledged epoch after a restart) holds the vehicles that lease it.
                if (parked(v) && v.zones[0] != v.end) p = hold_permit(v, "SETTLING");
                else if (leases_guarded(v, kDoor) && !door_open_ok()) p = hold_permit(v, "DOOR_NOT_OPEN");
                else if (leases_guarded(v, kLift) && !lift_home_ok()) p = hold_permit(v, "LIFT_NOT_HOME");
                else p = Permit{Motion::GO, v.end, site::fleet[i].speed, cfg_.permit_valid_ms, "GRANTED", v.route_version, TaskCmd::NONE};
            }
            else {
                TaskCmd h = handling_here(i);
                p = hold_permit(v, v.wait_reason);
                if (h != TaskCmd::NONE) {
                    int here = rest_node(v);
                    std::string why = "HANDLING";
                    if (here == conveyor_node_) {
                        bool pick = h == TaskCmd::PICK;
                        if (customer_ != i) why = "CELL_BUSY:conveyor_b";
                        else if (!cell_ok(kConveyor, pick ? Want::STOP_PICK : Want::STOP_PLACE,
                                          pick ? CellState::STOPPED_LOADED : CellState::STOPPED_EMPTY))
                            why = "CONVEYOR_NOT_READY";
                    }
                    if (here == lift_node_ && !lift_home_ok()) why = "LIFT_NOT_HOME";
                    p.reason = why;
                    if (why == "HANDLING") {
                        p.task = h;
                        Order& o = orders_[v.order];
                        if (!o.permit_logged) {
                            record(now, 'W', {"PERMIT", o.id, site::fleet[i].id, name(h)});
                            o.permit_logged = true;
                        }
                    }
                }
            }
            if (p != v.permit) {
                record(now, 'D', {"PERMIT", site::fleet[i].id, name(p.motion), p.end_node >= 0 ? site::nodes[p.end_node].key : "-",
                                  p.reason, std::to_string(p.route_version), name(p.task)});
            }
            v.permit = p;
        }
    }

    // Conveyor knowledge for drops: NONE, an index run asked for (REINDEX), the stop after it (AFTER_REINDEX), or a
    // production case known to wait at the pick point (LOADED). Derived from cell reports; not journalled (after a
    // restart one index run finds it again, and the replay feeds the same reports).
    enum class ConvBlock { NONE, REINDEX, AFTER_REINDEX, LOADED };

    TrafficConfig cfg_;
    std::array<Vehicle, V> vehicles_{};
    ConvBlock conv_block_ = ConvBlock::NONE;
    std::vector<Order> orders_;
    std::array<bool, E> closed_{};
    std::array<CellView, C> cells_{};
    std::array<Want, C> want_{Want::KEEP, Want::KEEP, Want::KEEP};
    std::array<std::uint32_t, C> epoch_{};
    std::array<int, S> picked_{}, placed_{};
    std::vector<std::string> journal_;
    std::vector<std::string> stuck_;  // wait-for cycles that no member could leave, as of the last tick (CYCLE_STUCK)
    std::string recovery_error_;
    std::uint64_t jseq_ = 0, ticks_ = 0;
    std::uint32_t incarnation_ = 0, epoch_counter_ = 0, route_counter_ = 0, resets_ = 0;
    int lift_load_ = 0, lift_up_ = 0, customer_ = -1, conveyor_node_ = -1, lift_node_ = -1;
    bool estop_ = false, all_synced_ = false, door_wanted_ = false;
    Ms door_idle_since_ = 0, now_ = 0;
};

} // namespace lwfc
