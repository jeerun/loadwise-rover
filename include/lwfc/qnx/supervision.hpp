// LWFC supervision: the static process table of lwfc_super and its respawn policy. Portable C++17, no OS calls;
// lwfc_super (QNX) owns posix_spawn, the death pulse and the clock, and asks this policy what to do.
//
// Policy, per table entry:
//   * every death is counted in a sliding 60 s window; the third death inside one window latches OUT_OF_SERVICE
//     (no further respawn until an operator clears the latch with SIGUSR1 to lwfc_super);
//   * otherwise the entry is respawned after a back-off of 0.5 s, 1 s, then 2 s for every further consecutive death;
//   * a process that ran for 60 s or more before it died starts a new consecutive series (back-off 0.5 s again).
#pragma once
#include <cstdint>
#include <deque>

#include "msg.hpp"

namespace lwfc {
namespace super {

struct Entry {
    int role;                // ipc::Role
    const char* binary;      // file name in the bin folder
    const char* cell;        // argv[1] of lwfc_cell, else nullptr
    int priority;            // SCHED_RR priority given to posix_spawn
};

// The static table, in spawn order. lwfc_statusd gets a low base priority; its channel has no fixed priority, so
// each request runs at the priority of the client that sent it.
constexpr Entry table[ipc::kRoles] = {
    {ipc::kRoleTraffic, "lwfc_traffic", nullptr, 22},
    {ipc::kRoleDoor, "lwfc_cell", "door_f", 20},
    {ipc::kRoleLift, "lwfc_cell", "lift_w", 20},
    {ipc::kRoleConveyor, "lwfc_cell", "conveyor_b", 18},
    {ipc::kRoleGw, "lwfc_gw", nullptr, 15},
    {ipc::kRoleStatusd, "lwfc_statusd", nullptr, 10},
};
constexpr int kSuperPriority = 30;

struct Decision {
    bool latch = false;     // OUT_OF_SERVICE: do not respawn
    int backoff_ms = 0;     // respawn after this delay (when not latched)
    int deaths_in_window = 0;
    int consecutive = 0;
};

class RestartPolicy {
public:
    static constexpr std::int64_t kWindowMs = 60000;
    static constexpr int kLatchDeaths = 3;
    static constexpr std::int64_t kStableMs = 60000;
    static constexpr int kBackoffMs[3] = {500, 1000, 2000};

    // A death at time now of a process that started at started_ms (same clock).
    Decision died(std::int64_t now, std::int64_t started_ms) {
        Decision d;
        deaths_.push_back(now);
        while (!deaths_.empty() && now - deaths_.front() >= kWindowMs) deaths_.pop_front();
        consecutive_ = now - started_ms >= kStableMs ? 1 : consecutive_ + 1;
        d.deaths_in_window = int(deaths_.size());
        d.consecutive = consecutive_;
        if (d.deaths_in_window >= kLatchDeaths) {
            latched_ = true;
            d.latch = true;
            return d;
        }
        d.backoff_ms = kBackoffMs[consecutive_ - 1 < 2 ? consecutive_ - 1 : 2];
        return d;
    }
    bool latched() const { return latched_; }
    // Operator reset: clear the latch and the history.
    void reset() {
        latched_ = false;
        deaths_.clear();
        consecutive_ = 0;
    }

private:
    std::deque<std::int64_t> deaths_;
    int consecutive_ = 0;
    bool latched_ = false;
};

} // namespace super
} // namespace lwfc
