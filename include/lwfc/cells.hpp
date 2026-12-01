// LWFC cell laws for door_f, lift_w and conveyor_b. These are discrete factory-level interlock state machines;
// they do not replace or modify the Gazebo-validated continuous laws (shipping_door.cpp, freight_berth.cpp,
// factory_handoff.cpp). Deterministic; every call takes the time in ms on one caller-supplied clock.
// Portable C++17, no OS calls.
#pragma once
#include <algorithm>
#include <array>
#include <cstdint>
#include <string>

#include "site.hpp"
#include "types.hpp"

namespace lwfc {

struct CellTiming {
    int door_travel_ms = 3000, lift_travel_ms = 4000, conveyor_stop_ms = 1500;
    int travel_slack_ms = 1000;   // a travel exceeding its nominal time by this much latches FAULT
    int conveyor_index_ms = 2000; // minimum running time before a stop, so the belt can index a case
    int jam_clear_ms = 3000;      // obstruction-free time before a jammed door may close again
    int obs_stale_ms = 250;       // more than two missed 100 ms observations: HOLD and report FAULT
    int command_valid_ms = 300;   // CCMD lease duration on the plant's clock
    // Reply timing of the travel lock (see CellLaw::confirmed()). A reading confirms a travel only when it arrived 50..150
    // ms (half to one and a half observation periods) after the reply to the reading before it was sent, and when no
    // reply with the opposing command was sent within the quiet window before it: the longest of the last 8 measured
    // responses (reply to the first reading that shows the commanded motion), at least reply_bound_ms; before the
    // first measurement of this law reply_initial_ms; for the conveyor (whose motion its sensor does not show at once)
    // reply_bound_ms. A measured response above reply_ceiling_ms latches FAULT REPLY_LATE. reply_rule false is the rule
    // of 68bddd6 (the second reading locks, nothing is timed); tests use it as the comparison.
    int confirm_gap_min_ms = 50, confirm_gap_max_ms = 150;
    int reply_bound_ms = 250, reply_initial_ms = 500, reply_ceiling_ms = 1000;
    bool reply_rule = true;
};

// The demand a cell receives from the traffic manager. epoch identifies the demand; the cell echoes the epoch it
// adopted so traffic never trusts a state that belongs to an older demand. reset increments clear latched faults.
struct Demand {
    Want want = Want::KEEP;
    std::uint32_t epoch = 0;
    std::uint32_t reset = 0;
};

class CellLaw {
public:
    explicit CellLaw(int cell, CellTiming timing = {}) : cell_(cell), kind_(CellKind(site::cells[cell].kind)), t_(timing) {}

    int cell() const { return cell_; }
    CellKind kind() const { return kind_; }
    CellState state() const { return state_; }
    CellCmd command() const { return cmd_; }
    const std::string& reason() const { return reason_; }
    std::uint32_t epoch() const { return epoch_; }
    Want adopted() const { return want_; }
    int valid_ms() const { return t_.command_valid_ms; }
    bool sensed() const { return have_obs_; }
    std::uint64_t untimely() const { return untimely_; }      // readings that would have locked a travel, refused by the reply timing
    std::uint64_t unanswered() const { return unanswered_; }  // replies the transport reported as not delivered
    Ms max_response_ms() const { return max_response_; }      // longest measured response (reply to the first reading showing it)

    // A sensor observation from the plant (COBS). The caller replies with command() at once.
    void observe(Ms now, Sensor s, bool obstruction, bool fault) {
        if (!sensor_valid(kind_, s)) return;
        // Timing of this reading against the reply to the reading before it: see confirmed().
        timely_ = answered_ && now - answered_at_ >= t_.confirm_gap_min_ms && now - answered_at_ <= t_.confirm_gap_max_ms;
        untimely_counted_ = false;
        sensor_ = s;
        obstruction_ = obstruction;
        fault_in_ = fault;
        last_obs_ = now;
        ++readings_;
        if (!have_obs_ || stale_) {  // first observation, or observations resumed after a watchdog trip
            have_obs_ = true;
            stale_ = false;
            init_from_sensor(now);
        }
        measure_response(now);
        evaluate(now);
        answered_ = true;  // the reply to this reading leaves now (the transport calls unanswered() if it does not)
        answered_at_ = now;
        sent_at_[std::size_t(cmd_)] = now;
        start_probe(now);
    }

    // The transport could not deliver the reply to the last observation (on QNX: MsgReply failed because the gateway's
    // 10 ms TimerTimeout had expired). The next reading cannot confirm a travel: the plant never had that command; and
    // a response measured from that reply would be wrong.
    void unanswered(Ms) {
        answered_ = false;
        if (probe_ != CellCmd::HOLD && probe_from_ == answered_at_) probe_ = CellCmd::HOLD;
        ++unanswered_;
    }

    void set_demand(Ms now, const Demand& d) {
        if (d.reset != reset_seen_) {
            reset_seen_ = d.reset;
            if (state_ == CellState::FAULT && !fault_in_ && have_obs_ && !stale_) init_from_sensor(now);
        }
        if (d.want != Want::KEEP && want_valid(kind_, d.want) && (d.epoch != epoch_ || d.want != want_)) {
            // A cell that started (or was respawned) while its equipment was mid-travel only holds until its first
            // demand; the travel timeout counts from that adoption, and a lift found moving takes the direction of
            // the demand. A restart therefore never latches a FAULT by itself.
            if (!have_demand_) {
                since_ = now;
                if (travel_unknown_) { up_ = d.want == Want::RAISE; travel_unknown_ = false; }
            }
            want_ = d.want;
            epoch_ = d.epoch;
            have_demand_ = true;
        }
        evaluate(now);
    }

    // Periodic tick: watchdog and travel timeouts.
    void step(Ms now) {
        if (have_obs_ && !stale_ && now - last_obs_ > t_.obs_stale_ms) {
            stale_ = true;
            to(now, CellState::FAULT, "STALE_OBS");
        }
        evaluate(now);
    }

private:
    void to(Ms now, CellState s, const char* why) {
        if (s != state_) { since_ = now; readings_ = 0; }
        state_ = s;
        reason_ = why;
    }
    // A travel (OPENING, CLOSING, MOVING, STOPPING) completes only on a reading taken after the plant had the travel's
    // command: the cell answers each reading with its command, so the second reading received in the travel is the
    // first one sampled under it. The reading that arrived before a demand reversal, or with it, still shows the old
    // travel (seed 3089: OPEN_LOCKED from the OPEN reading taken while the plant was executing CLOSE, and a GO through a
    // closing door). That holds only while replies reach the plant in time, so the timing is enforced, not assumed
    // (review of release/rc1, finding 6: with a reply delay above about two observation periods the door locked open
    // while closing):
    //  - the confirming reading must have arrived confirm_gap_min_ms..confirm_gap_max_ms after the reply to the reading
    //    before it was sent, and that reply must have been delivered. A sooner reading was queued behind the reply (a
    //    guest or plant stall delivered readings in a burst); a later one was itself delayed, and the reply may have been;
    //    after a failed reply the plant never had the command;
    //  - no reply with the opposing command (CLOSE for an open lock, OPEN for a closed one, RAISE for a home lock, LOWER
    //    for a raised one, RUN for a stopped belt) may have been sent within the quiet window before the confirming
    //    reading: such a command may still be on its way to the plant and act after the reading was sampled;
    //  - the quiet window is measured, not assumed: it is the longest of the last 8 measured responses (the time from a
    //    reply that started a visible motion to the first reading showing it, which is at least the round trip), and
    //    never shorter than reply_bound_ms; before the first measurement it is reply_initial_ms. So with every round trip
    //    shorter than the window, the lock is sampled under the travel's command and no opposing command arrives after
    //    it. A response above reply_ceiling_ms latches FAULT REPLY_LATE.
    // A refused reading does not lock (reason UNTIMELY_READING, counted); the travel locks on a later reading, or times
    // out to FAULT. Only a reversal costs time: a door at rest commands its own position, so a full 3 s travel is never
    // held. Not covered: a delay that grows above the window between two measurements, in the travel of a reversal
    // (runtime/lwfc/README.md).
    bool confirmed(CellCmd opposing) {
        if (readings_ < 2) return false;
        if (!t_.reply_rule) return true;
        const bool quiet = last_obs_ - sent_at_[std::size_t(opposing)] >= quiet_window();
        if (timely_ && quiet) return true;
        if (!untimely_counted_) ++untimely_;
        untimely_counted_ = true;
        reason_ = "UNTIMELY_READING";
        return false;
    }
    Ms quiet_window() const {
        if (kind_ == CellKind::CONVEYOR) return t_.reply_bound_ms;
        if (!n_responses_) return std::max(t_.reply_bound_ms, t_.reply_initial_ms);
        Ms m = t_.reply_bound_ms;
        for (std::size_t k = 0; k < std::min<std::size_t>(n_responses_, responses_.size()); ++k) m = std::max(m, responses_[k]);
        return m;
    }
    // Response measurement: a travel command that starts a visible motion (door OPEN from CLOSED or CLOSING, CLOSE from
    // OPEN or OPENING; lift RAISE from HOME, LOWER from RAISED) is timed from the first reply that carried it to the first
    // reading that shows the motion.
    static bool shows(CellKind k, CellCmd c, Sensor s) {
        if (k == CellKind::DOOR) return (c == CellCmd::OPEN && s == Sensor::OPENING) || (c == CellCmd::CLOSE && s == Sensor::CLOSING);
        if (k == CellKind::LIFT) return (c == CellCmd::RAISE || c == CellCmd::LOWER) && s == Sensor::MOVING;
        return false;
    }
    void start_probe(Ms now) {
        if (cmd_ == probe_last_) return;
        probe_last_ = cmd_;
        const bool starts = (kind_ == CellKind::DOOR && ((cmd_ == CellCmd::OPEN && (sensor_ == Sensor::CLOSED || sensor_ == Sensor::CLOSING)) ||
                                                         (cmd_ == CellCmd::CLOSE && (sensor_ == Sensor::OPEN || sensor_ == Sensor::OPENING)))) ||
                            (kind_ == CellKind::LIFT && ((cmd_ == CellCmd::RAISE && sensor_ == Sensor::HOME) ||
                                                         (cmd_ == CellCmd::LOWER && sensor_ == Sensor::RAISED)));
        probe_ = starts ? cmd_ : CellCmd::HOLD;
        probe_from_ = now;
    }
    void measure_response(Ms now) {
        if (!t_.reply_rule || probe_ == CellCmd::HOLD || !shows(kind_, probe_, sensor_)) return;
        const Ms response = now - probe_from_;
        probe_ = CellCmd::HOLD;
        max_response_ = std::max(max_response_, response);
        responses_[n_responses_++ % responses_.size()] = response;
        if (response > t_.reply_ceiling_ms && state_ != CellState::FAULT) to(now, CellState::FAULT, "REPLY_LATE");
    }
    void init_from_sensor(Ms now) {
        switch (sensor_) {
        case Sensor::CLOSED: to(now, CellState::CLOSED, "SENSED"); break;
        case Sensor::OPEN: to(now, CellState::OPEN_LOCKED, "SENSED"); break;
        case Sensor::OPENING: to(now, CellState::OPENING, "SENSED"); break;
        case Sensor::CLOSING: to(now, CellState::CLOSING, "SENSED"); break;
        case Sensor::HOME: to(now, CellState::HOME_LOCKED, "SENSED"); break;
        case Sensor::RAISED: to(now, CellState::RAISED, "SENSED"); break;
        case Sensor::MOVING:  // found mid-travel: not trusted (never locked); holds until a demand gives the direction
            to(now, CellState::MOVING, "FOUND_MOVING");
            travel_unknown_ = !have_demand_;
            if (have_demand_) up_ = want_ == Want::RAISE;
            break;
        case Sensor::RUNNING: to(now, CellState::RUNNING, "SENSED"); break;
        case Sensor::STOPPED_EMPTY: to(now, CellState::STOPPED_EMPTY, "SENSED"); break;
        case Sensor::STOPPED_LOADED: to(now, CellState::STOPPED_LOADED, "SENSED"); break;
        }
        run_since_ = now;
        jam_clear_since_ = -1;
        if (fault_in_) to(now, CellState::FAULT, "FAULT_INPUT");
    }
    // Travel is timed only while a demand drives it (without one the cell commands HOLD).
    bool timed_out(Ms now, int nominal) const { return have_demand_ && now - since_ > Ms(nominal + t_.travel_slack_ms); }

    void evaluate(Ms now) {
        if (!have_obs_ || stale_) { cmd_ = CellCmd::HOLD; if (!have_obs_) state_ = CellState::UNKNOWN; return; }
        if (fault_in_ && state_ != CellState::FAULT) to(now, CellState::FAULT, "FAULT_INPUT");
        if (state_ == CellState::FAULT) { cmd_ = CellCmd::HOLD; return; }
        switch (kind_) {
        case CellKind::DOOR: door(now); break;
        case CellKind::LIFT: lift(now); break;
        case CellKind::CONVEYOR: conveyor(now); break;
        }
        if (!have_demand_) cmd_ = CellCmd::HOLD;  // a cell that never received a demand only holds
    }

    void door(Ms now) {
        bool open = want_ == Want::OPEN, close = want_ == Want::CLOSE;
        switch (state_) {
        case CellState::CLOSED:
            if (sensor_ != Sensor::CLOSED) to(now, CellState::FAULT, "SENSOR_MISMATCH");
            else if (open) to(now, CellState::OPENING, "DEMAND_OPEN");
            break;
        case CellState::OPENING:
            if (sensor_ == Sensor::OPEN && confirmed(CellCmd::CLOSE)) to(now, CellState::OPEN_LOCKED, "OPEN");
            else if (close) to(now, CellState::CLOSING, "DEMAND_CLOSE");
            else if (timed_out(now, t_.door_travel_ms)) to(now, CellState::FAULT, "OPEN_TIMEOUT");
            break;
        case CellState::OPEN_LOCKED:
            if (sensor_ != Sensor::OPEN) to(now, CellState::FAULT, "SENSOR_MISMATCH");
            else if (close) to(now, CellState::CLOSING, "DEMAND_CLOSE");
            break;
        case CellState::CLOSING:
            if (obstruction_) { to(now, CellState::JAM_HOLD, "OBSTRUCTION"); jam_clear_since_ = -1; }
            else if (sensor_ == Sensor::CLOSED && confirmed(CellCmd::OPEN)) to(now, CellState::CLOSED, "CLOSED");
            else if (open) to(now, CellState::OPENING, "DEMAND_OPEN");
            else if (timed_out(now, t_.door_travel_ms)) to(now, CellState::FAULT, "CLOSE_TIMEOUT");
            break;
        case CellState::JAM_HOLD:
            if (obstruction_ || sensor_ != Sensor::OPEN) jam_clear_since_ = -1;
            else if (jam_clear_since_ < 0) jam_clear_since_ = now;
            if (jam_clear_since_ >= 0 && now - jam_clear_since_ >= t_.jam_clear_ms)
                to(now, open ? CellState::OPEN_LOCKED : CellState::CLOSING, "JAM_CLEARED");
            else if (sensor_ != Sensor::OPEN && timed_out(now, t_.door_travel_ms)) to(now, CellState::FAULT, "REOPEN_TIMEOUT");
            break;
        default: to(now, CellState::FAULT, "BAD_STATE"); break;
        }
        switch (state_) {
        case CellState::CLOSED: case CellState::CLOSING: cmd_ = CellCmd::CLOSE; break;
        case CellState::OPENING: case CellState::OPEN_LOCKED: case CellState::JAM_HOLD: cmd_ = CellCmd::OPEN; break;
        default: cmd_ = CellCmd::HOLD; break;
        }
    }

    void lift(Ms now) {
        bool raise = want_ == Want::RAISE, home = want_ == Want::HOME;
        switch (state_) {
        case CellState::HOME_LOCKED:
            if (sensor_ != Sensor::HOME) to(now, CellState::FAULT, "SENSOR_MISMATCH");
            else if (raise) { to(now, CellState::MOVING, "DEMAND_RAISE"); up_ = true; }
            break;
        case CellState::RAISED:
            if (sensor_ != Sensor::RAISED) to(now, CellState::FAULT, "SENSOR_MISMATCH");
            else if (home) { to(now, CellState::MOVING, "DEMAND_HOME"); up_ = false; }
            break;
        case CellState::MOVING:
            if (obstruction_) to(now, CellState::FAULT, "OBSTRUCTION");
            else if (up_ && sensor_ == Sensor::RAISED && confirmed(CellCmd::LOWER)) to(now, CellState::RAISED, "RAISED");
            else if (!up_ && sensor_ == Sensor::HOME && confirmed(CellCmd::RAISE)) to(now, CellState::HOME_LOCKED, "HOME");
            else if (up_ && home) { since_ = now; up_ = false; readings_ = 0; reason_ = "DEMAND_HOME"; }
            else if (!up_ && raise) { since_ = now; up_ = true; readings_ = 0; reason_ = "DEMAND_RAISE"; }
            else if (timed_out(now, t_.lift_travel_ms)) to(now, CellState::FAULT, "TRAVEL_TIMEOUT");
            break;
        default: to(now, CellState::FAULT, "BAD_STATE"); break;
        }
        switch (state_) {
        case CellState::HOME_LOCKED: cmd_ = CellCmd::LOWER; break;
        case CellState::RAISED: cmd_ = CellCmd::RAISE; break;
        case CellState::MOVING: cmd_ = up_ ? CellCmd::RAISE : CellCmd::LOWER; break;
        default: cmd_ = CellCmd::HOLD; break;
        }
    }

    void conveyor(Ms now) {
        bool stop = want_ == Want::STOP_PICK || want_ == Want::STOP_PLACE;
        if (obstruction_) { to(now, CellState::FAULT, "OBSTRUCTION"); cmd_ = CellCmd::HOLD; return; }
        switch (state_) {
        case CellState::RUNNING:
            if (stop && now - run_since_ >= t_.conveyor_index_ms) to(now, CellState::STOPPING, "DEMAND_STOP");
            break;
        case CellState::STOPPING:
            if (sensor_ == Sensor::STOPPED_EMPTY && confirmed(CellCmd::RUN)) to(now, CellState::STOPPED_EMPTY, "STOPPED");
            else if (sensor_ == Sensor::STOPPED_LOADED && confirmed(CellCmd::RUN)) to(now, CellState::STOPPED_LOADED, "STOPPED");
            else if (want_ == Want::RUN) { to(now, CellState::RUNNING, "DEMAND_RUN"); run_since_ = now; }
            else if (timed_out(now, t_.conveyor_stop_ms)) to(now, CellState::FAULT, "STOP_TIMEOUT");
            break;
        case CellState::STOPPED_EMPTY:
        case CellState::STOPPED_LOADED: {
            if (sensor_ == Sensor::RUNNING) { to(now, CellState::FAULT, "SENSOR_MISMATCH"); break; }
            if (sensor_ == Sensor::STOPPED_EMPTY && state_ != CellState::STOPPED_EMPTY) to(now, CellState::STOPPED_EMPTY, "UNLOADED");
            if (sensor_ == Sensor::STOPPED_LOADED && state_ != CellState::STOPPED_LOADED) to(now, CellState::STOPPED_LOADED, "LOADED");
            bool rerun = want_ == Want::RUN || (want_ == Want::STOP_PICK && state_ == CellState::STOPPED_EMPTY);
            if (rerun) { to(now, CellState::RUNNING, want_ == Want::RUN ? "DEMAND_RUN" : "INDEX_FOR_PICK"); run_since_ = now; }
            break;
        }
        default: to(now, CellState::FAULT, "BAD_STATE"); break;
        }
        cmd_ = state_ == CellState::RUNNING ? CellCmd::RUN : state_ == CellState::FAULT ? CellCmd::HOLD : CellCmd::STOP;
    }

    int cell_;
    CellKind kind_;
    CellTiming t_;
    CellState state_ = CellState::UNKNOWN;
    CellCmd cmd_ = CellCmd::HOLD;
    std::string reason_ = "NO_OBS";
    Sensor sensor_ = Sensor::CLOSED;
    bool obstruction_ = false, fault_in_ = false, have_obs_ = false, stale_ = false, have_demand_ = false, up_ = false;
    bool travel_unknown_ = false;  // a lift found MOVING before any demand: direction unknown until one arrives
    int readings_ = 0;             // readings received since the state (or the lift's direction) last changed
    Want want_ = Want::KEEP;
    std::uint32_t epoch_ = 0, reset_seen_ = 0;
    Ms last_obs_ = 0, since_ = 0, run_since_ = 0, jam_clear_since_ = -1;
    // Reply timing (confirmed()): the reply to the last reading left at answered_at_ unless unanswered() was called;
    // sent_at_ holds when a reply last carried each command; probe_ is the travel command whose response is being timed.
    bool answered_ = false, timely_ = false, untimely_counted_ = false;
    Ms answered_at_ = 0, probe_from_ = 0, max_response_ = 0;
    std::array<Ms, std::size_t(Names<CellCmd>::count)> sent_at_ = filled(-1000000000);
    CellCmd probe_ = CellCmd::HOLD, probe_last_ = CellCmd::HOLD;
    std::array<Ms, 8> responses_{};  // the last 8 measured responses (quiet_window())
    std::size_t n_responses_ = 0;
    std::uint64_t untimely_ = 0, unanswered_ = 0;
    static std::array<Ms, std::size_t(Names<CellCmd>::count)> filled(Ms v) {
        std::array<Ms, std::size_t(Names<CellCmd>::count)> a{};
        a.fill(v);
        return a;
    }
};

} // namespace lwfc
