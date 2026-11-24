// scout_probe: reads the scout governor's status device and produces the loads of the interference study.
//
//   scout_probe status                                    one devctl(), printed as one line
//   scout_probe read <priority> <clients> <delay ms> <ms>   clients that read the status device as fast as they can
//   scout_probe hog <priority> <threads> <delay ms> <ms>    threads that spin in user code without a kernel call
//   scout_probe poke <process> <channel>                    try to connect to another process's channel and send four bytes
//
// Each load reports when it ran on CLOCK_MONOTONIC, the clock of the governor's period, so the audit can
// place it among the control ticks. A load above priority 10 is limited to one second: it outranks the shell.
#include "loadwise/scout_balance.hpp"
#include "loadwise/scout_status.hpp"

#include <atomic>
#include <cerrno>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fcntl.h>
#include <sched.h>
#include <thread>
#include <time.h>
#include <unistd.h>
#include <vector>

#include <sys/neutrino.h>
#include <sys/syspage.h>

namespace {
using namespace loadwise::scout;

std::uint64_t monotonic_ns() {
    timespec now{};
    clock_gettime(CLOCK_MONOTONIC, &now);
    return static_cast<std::uint64_t>(now.tv_sec) * 1000000000ULL + static_cast<std::uint64_t>(now.tv_nsec);
}

bool number(const char* text, long least, long most, long& value) {
    char* end = nullptr;
    errno = 0;
    value = std::strtol(text, &end, 10);
    return errno == 0 && end != text && *end == '\0' && value >= least && value <= most;
}

bool set_priority(int priority) {
    sched_param param{};
    param.sched_priority = priority;
    return sched_setscheduler(0, SCHED_RR, &param) != -1;
}

bool sealed(const Status& status) {
    return seal(status) == status.check;
}

int show() {
    const int fd = open(status_path, O_RDONLY);
    if (fd == -1) {
        std::printf("LWSSTATUS1 device=absent errno=%d\n", errno);
        return 1;
    }
    StatusReport report{};
    const int error = devctl(fd, DCMD_LOADWISE_SCOUT_STATUS, &report, sizeof(report), nullptr);
    close(fd);
    if (error != EOK) {
        std::printf("LWSSTATUS1 device=present devctl_errno=%d\n", error);
        return 1;
    }
    const Status& s = report.status;
    const char* phase = s.phase >= 0 && s.phase <= static_cast<int>(Phase::recovered) ? phase_name(static_cast<Phase>(s.phase)) : "unknown";
    std::printf("LWSSTATUS1 device=present state=%d governor_running=%d governor=%d intake=%d policy=%s decisions=%llu tick=%llu "
                "phase=%s sample_time_s=%.3f wheel_torque_nm=%.6f hinge_target_rad=%.6f age_ns=%llu served=%llu copy=%s\n",
                report.state, report.governor_running, s.governor_pid, s.intake_pid,
                s.lever_policy == 1 ? "lever" : s.lever_policy == 0 ? "wheels" : "none",
                static_cast<unsigned long long>(s.decisions), static_cast<unsigned long long>(s.tick), phase, s.sample_time_s,
                s.wheel_torque_nm, s.hinge_target_rad, static_cast<unsigned long long>(report.age_ns),
                static_cast<unsigned long long>(report.served), report.state != 1 || sealed(s) ? "consistent" : "torn");
    return 0;
}

struct ReadCount {
    std::uint64_t reads = 0, consistent = 0, torn = 0, no_governor = 0, mid_write = 0, open_failures = 0, read_failures = 0;
    std::uint64_t first_tick = 0, last_tick = 0, backwards = 0;
};

void read_client(std::uint64_t until_ns, ReadCount& count) {
    int fd = -1;
    std::uint64_t previous = 0;
    while (monotonic_ns() < until_ns) {
        if (fd == -1) {
            fd = open(status_path, O_RDONLY);
            if (fd == -1) {
                // The device is not there, for example while its server is being restarted.
                ++count.open_failures;
                timespec pause{0, 1000000};
                nanosleep(&pause, nullptr);
                continue;
            }
        }
        StatusReport report{};
        if (devctl(fd, DCMD_LOADWISE_SCOUT_STATUS, &report, sizeof(report), nullptr) != EOK) {
            ++count.read_failures;
            close(fd);
            fd = -1;
            continue;
        }
        ++count.reads;
        if (report.state == 0) { ++count.no_governor; continue; }
        if (report.state == 2) { ++count.mid_write; continue; }
        if (!sealed(report.status)) { ++count.torn; continue; }
        ++count.consistent;
        const std::uint64_t decisions = report.status.decisions;
        if (count.first_tick == 0) count.first_tick = report.status.tick;
        count.last_tick = report.status.tick;
        // One governor only counts upwards. A new governor starts again from zero, which is not an error.
        if (decisions < previous && decisions != 0 && report.status.tick > 1) ++count.backwards;
        previous = decisions;
    }
    if (fd != -1) close(fd);
}

int read_load(int priority, int clients, long delay_ms, long duration_ms) {
    if (priority > 10 && duration_ms > 1000) return 2;
    if (delay_ms > 0) {
        timespec pause{delay_ms / 1000, (delay_ms % 1000) * 1000000L};
        nanosleep(&pause, nullptr);
    }
    if (!set_priority(priority)) return 2;
    const std::uint64_t start = monotonic_ns(), until = start + static_cast<std::uint64_t>(duration_ms) * 1000000ULL;
    std::vector<ReadCount> counts(static_cast<std::size_t>(clients));
    std::vector<std::thread> threads;
    for (int i = 1; i < clients; ++i) threads.emplace_back(read_client, until, std::ref(counts[static_cast<std::size_t>(i)]));
    read_client(until, counts[0]);
    for (std::thread& thread : threads) thread.join();
    ReadCount sum;
    for (const ReadCount& c : counts) {
        sum.reads += c.reads; sum.consistent += c.consistent; sum.torn += c.torn; sum.no_governor += c.no_governor;
        sum.mid_write += c.mid_write; sum.open_failures += c.open_failures; sum.read_failures += c.read_failures;
        sum.backwards += c.backwards;
        if (c.first_tick != 0 && (sum.first_tick == 0 || c.first_tick < sum.first_tick)) sum.first_tick = c.first_tick;
        if (c.last_tick > sum.last_tick) sum.last_tick = c.last_tick;
    }
    std::printf("LWLOAD1 read priority=%d clients=%d start_ns=%llu end_ns=%llu reads=%llu consistent=%llu torn=%llu no_governor=%llu "
                "mid_write=%llu open_failures=%llu read_failures=%llu backwards=%llu first_tick=%llu last_tick=%llu\n",
                priority, clients, static_cast<unsigned long long>(start), static_cast<unsigned long long>(monotonic_ns()),
                static_cast<unsigned long long>(sum.reads), static_cast<unsigned long long>(sum.consistent),
                static_cast<unsigned long long>(sum.torn), static_cast<unsigned long long>(sum.no_governor),
                static_cast<unsigned long long>(sum.mid_write), static_cast<unsigned long long>(sum.open_failures),
                static_cast<unsigned long long>(sum.read_failures), static_cast<unsigned long long>(sum.backwards),
                static_cast<unsigned long long>(sum.first_tick), static_cast<unsigned long long>(sum.last_tick));
    return 0;
}

// No kernel call inside the loop: the thread stays runnable for its whole window.
void spin(std::uint64_t until_cycles, std::atomic<std::uint64_t>& spins) {
    std::uint64_t count = 0;
    while (ClockCycles() < until_cycles) ++count;
    spins.fetch_add(count);
}

int hog_load(int priority, int threads, long delay_ms, long duration_ms) {
    if (priority > 10 && duration_ms > 1000) return 2;
    if (delay_ms > 0) {
        timespec pause{delay_ms / 1000, (delay_ms % 1000) * 1000000L};
        nanosleep(&pause, nullptr);
    }
    if (!set_priority(priority)) return 2;
    const std::uint64_t cycles_per_s = SYSPAGE_ENTRY(qtime)->cycles_per_sec;
    const std::uint64_t start = monotonic_ns();
    const std::uint64_t until = ClockCycles() + static_cast<std::uint64_t>(duration_ms) * cycles_per_s / 1000ULL;
    std::atomic<std::uint64_t> spins{0};
    std::vector<std::thread> others;
    for (int i = 1; i < threads; ++i) others.emplace_back(spin, until, std::ref(spins));
    spin(until, spins);
    for (std::thread& thread : others) thread.join();
    const std::uint64_t end = monotonic_ns();
    std::printf("LWLOAD1 hog priority=%d threads=%d processors=%u start_ns=%llu end_ns=%llu spins=%llu\n", priority, threads,
                static_cast<unsigned>(_syspage_ptr->num_cpu), static_cast<unsigned long long>(start),
                static_cast<unsigned long long>(end), static_cast<unsigned long long>(spins.load()));
    return 0;
}

// A stranger tries to reach the governor's own channel. Without a security policy the kernel lets any
// process connect and the governor has to refuse the message itself. With one, the connection is refused.
int poke(long pid, long chid) {
    const int coid = ConnectAttach(0, static_cast<pid_t>(pid), static_cast<int>(chid), _NTO_SIDE_CHANNEL, 0);
    if (coid == -1) {
        std::printf("LWPOKE1 process=%ld channel=%ld connect=refused errno=%d (%s)\n", pid, chid, errno, std::strerror(errno));
        return 0;
    }
    std::uint32_t word = 0;
    const std::uint64_t patience_ns = 200000000;
    TimerTimeout(CLOCK_MONOTONIC, _NTO_TIMEOUT_SEND | _NTO_TIMEOUT_REPLY, nullptr, &patience_ns, nullptr);
    const long answer = MsgSend(coid, &word, sizeof(word), &word, sizeof(word));
    const int error = errno;
    ConnectDetach(coid);
    if (answer == -1) {
        std::printf("LWPOKE1 process=%ld channel=%ld connect=accepted message=refused errno=%d (%s)\n", pid, chid, error, std::strerror(error));
        return 0;
    }
    std::printf("LWPOKE1 process=%ld channel=%ld connect=accepted message=answered\n", pid, chid);
    return 3;   // The governor answered a process that is not its intake.
}

}  // namespace

int main(int argc, char** argv) {
    long priority = 0, count = 0, delay = 0, duration = 0;
    if (argc == 2 && std::strcmp(argv[1], "status") == 0) return show();
    if (argc == 4 && std::strcmp(argv[1], "poke") == 0 && number(argv[2], 1, 2000000000, priority) && number(argv[3], 1, 1000, count))
        return poke(priority, count);
    if (argc == 6 && std::strcmp(argv[1], "read") == 0 && number(argv[2], 1, 20, priority) && number(argv[3], 1, 16, count) &&
        number(argv[4], 0, 120000, delay) && number(argv[5], 1, 120000, duration))
        return read_load(static_cast<int>(priority), static_cast<int>(count), delay, duration);
    if (argc == 6 && std::strcmp(argv[1], "hog") == 0 && number(argv[2], 1, 20, priority) && number(argv[3], 1, 16, count) &&
        number(argv[4], 0, 120000, delay) && number(argv[5], 1, 120000, duration))
        return hog_load(static_cast<int>(priority), static_cast<int>(count), delay, duration);
    std::fputs("usage: scout_probe status | read <priority> <clients> <delay ms> <ms> | hog <priority> <threads> <delay ms> <ms> | poke <process> <channel>\n", stderr);
    return 2;
}
