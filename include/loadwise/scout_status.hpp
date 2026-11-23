// The scout governor's last decision, shared with observers on the same QNX target.
//
// The governor is the only writer and never waits for a reader. A sequence counter is odd while a
// write is in progress, and a reader copies again if the counter moved (a seqlock). Observers map
// the object read-only, so the MMU keeps them from altering what the governor published.
//
// A resource manager serves this block at /dev/loadwise/scout: read() returns text, and
// devctl(DCMD_LOADWISE_SCOUT_STATUS) returns one StatusReport.
#pragma once

#include <atomic>
#include <cstdint>
#include <cstring>

namespace loadwise::scout {

constexpr char status_object[] = "/loadwise-scout";     // shm_open() name
constexpr char status_path[] = "/dev/loadwise/scout";   // resource manager path
constexpr std::uint32_t status_magic = 0x3153574cu;     // "LWS1"

// Plain data. Times named *_cycles come from ClockCycles() on the target and compare only with each other.
struct Status {
    std::uint32_t magic = 0;
    std::uint32_t size = 0;
    std::int32_t governor_pid = 0;
    std::int32_t intake_pid = 0;
    std::int32_t lever_policy = -1;        // 1 levers, 0 wheels only, -1 not configured
    std::int32_t phase = 0;                // loadwise::scout::Phase
    std::uint64_t decisions = 0;           // commands issued since this governor started
    std::uint64_t tick = 0;                // control tick of the last command
    std::uint64_t published_cycles = 0;
    std::uint64_t cycles_per_s = 0;
    double sample_time_s = 0.0;            // time field of the sample: simulated or recorded, never a target clock
    double pitch_rad = 0.0;                // measured input of that sample
    double wheel_torque_nm = 0.0;
    double hinge_target_rad = 0.0;
    double anchor_m = 0.0;
    std::uint64_t check = 0;               // seal(): lets a reader prove its copy is not torn
};

inline std::uint64_t bits_of(double value) {
    std::uint64_t bits = 0;
    std::memcpy(&bits, &value, sizeof(bits));
    return bits;
}

inline std::uint64_t seal(const Status& s) {
    return s.tick ^ (s.decisions << 1) ^ bits_of(s.wheel_torque_nm) ^ bits_of(s.hinge_target_rad) ^ bits_of(s.pitch_rad);
}

struct StatusBlock {
    std::atomic<std::int32_t> owner;       // process number of the publishing governor, 0 when free
    std::atomic<std::uint32_t> sequence;   // odd while the owner writes
    Status status;
};
static_assert(std::atomic<std::uint32_t>::is_always_lock_free && std::atomic<std::int32_t>::is_always_lock_free,
              "the status block is shared between processes");

// Writer side. Two stores and one copy: no kernel call, no lock, no wait.
inline void publish(StatusBlock& block, Status next) {
    next.check = seal(next);
    const std::uint32_t sequence = block.sequence.load(std::memory_order_relaxed);
    block.sequence.store(sequence + 1, std::memory_order_seq_cst);
    std::memcpy(&block.status, &next, sizeof(next));
    block.sequence.store(sequence + 2, std::memory_order_seq_cst);
}

// Reader side. False if the writer was inside a write on every attempt: it was preempted there, or killed there.
// The reader then reports that it has no consistent copy. It never returns a torn one and never waits.
inline bool snapshot(const StatusBlock& block, Status& copy, int attempts = 64) {
    for (int i = 0; i < attempts; ++i) {
        const std::uint32_t before = block.sequence.load(std::memory_order_seq_cst);
        if (before & 1u) continue;
        std::memcpy(&copy, &block.status, sizeof(copy));
        if (block.sequence.load(std::memory_order_seq_cst) == before) return true;
    }
    return false;
}

// What devctl() returns: the governor's block plus what the observer itself knows.
struct StatusReport {
    std::int32_t state = 0;                // 0 no governor has published, 1 consistent copy, 2 the writer was inside a write
    std::int32_t governor_running = 0;     // the publishing process still exists
    std::uint64_t age_ns = 0;              // target time since that command was published
    std::uint64_t served = 0;              // status requests this observer has answered
    Status status{};
};

}  // namespace loadwise::scout

#ifdef __QNXNTO__
#include <devctl.h>
// One StatusReport from the device to the caller. _DCMD_MISC is the class QNX reserves for such commands.
#define DCMD_LOADWISE_SCOUT_STATUS __DIOF(_DCMD_MISC, 0x53, loadwise::scout::StatusReport)
#endif
