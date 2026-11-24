// Read two owned TID 1s without suspending either or touching their IPC channel.
#include <cerrno>
#include <climits>
#include <cstdio>
#include <cstdlib>
#include <fcntl.h>
#include <sched.h>
#include <sys/neutrino.h>
#include <sys/procfs.h>
#include <sys/states.h>
#include <time.h>
#include <unistd.h>

namespace {
using Ns = unsigned long long;
constexpr Ns second = 1000000000ULL;
constexpr Ns period = 37000000ULL; // Avoid phase-locking to the governor's 20 ms timer.

Ns monotonic() {
    timespec t{};
    if (clock_gettime(CLOCK_MONOTONIC, &t) == -1) std::exit(3);
    return Ns(t.tv_sec) * second + t.tv_nsec;
}

int pid_number(const char *value) {
    char *end = nullptr;
    errno = 0;
    const long n = std::strtol(value, &end, 10);
    return errno || !value[0] || *end || n < 2 || n > INT_MAX ? -1 : int(n);
}

const char *state_name(unsigned value) {
    switch (value) {
        case STATE_RUNNING: return "RUNNING";
        case STATE_READY: return "READY";
        case STATE_SEND: return "SEND";
        case STATE_RECEIVE: return "RECEIVE";
        case STATE_REPLY: return "REPLY";
        case STATE_NANOSLEEP: return "NANOSLEEP";
        case STATE_STOPPED: return "STOPPED";
        case STATE_DEAD: return "DEAD";
        case STATE_MUTEX: return "MUTEX";
        case STATE_CONDVAR: return "CONDVAR";
        default: return "OTHER";
    }
}

bool sample(int index, const char *phase, const char *role, int pid) {
    const Ns start = monotonic();
    char path[64]{};
    std::snprintf(path, sizeof(path), "/proc/%d/ctl", pid);
    const int fd = open(path, O_RDONLY);
    int status_error = fd < 0 ? errno : 0;
    procfs_status st{};
    st.tid = 1;
    if (fd >= 0) {
        status_error = devctl(fd, DCMD_PROC_TIDSTATUS, &st, sizeof(st), nullptr);
        close(fd);
        if (!status_error && (st.pid != pid || st.tid != 1)) status_error = ESRCH;
    }
    _Uint64t cpu{};
    const auto clock_id = ClockId(pid, 1);
    int cpu_error = clock_id == -1 ? errno : 0;
    if (!cpu_error && ClockTime(clock_id, nullptr, &cpu) == -1) cpu_error = errno;
    const Ns end = monotonic();
    char cpu_text[32] = "";
    if (!cpu_error) std::snprintf(cpu_text, sizeof(cpu_text), "%llu", Ns(cpu));
    std::printf("%d,%s,%s,%d,1,%llu,%llu,%s,%d,%d,%s,%d,%d\n",
        index, phase, role, pid, start, end, cpu_text, cpu_error, status_error,
        status_error ? "UNAVAILABLE" : state_name(st.state), status_error ? -1 : int(st.state),
        status_error ? -1 : int(st.priority));
    return status_error == ENOENT || status_error == ESRCH;
}
}

int main(int argc, char **argv) {
    if (argc != 3) return 2;
    const int governor = pid_number(argv[1]), receiver = pid_number(argv[2]);
    if (governor < 0 || receiver < 0 || governor == receiver) return 2;
    sched_param scheduling{};
    scheduling.sched_priority = 5;
    if (sched_setscheduler(0, SCHED_RR, &scheduling) == -1) return 3;
    if (fcntl(STDIN_FILENO, F_SETFL, O_NONBLOCK) < 0) return 3;
    std::puts("index,phase,role,pid,tid,guest_start_ns,guest_end_ns,thread_cpu_ns,cpu_errno,status_errno,state,state_id,priority");
    const Ns origin = monotonic();
    Ns deadline = origin;
    const char *phase = "idle";
    int both_absent = 0;
    for (int index = 0; monotonic() - origin < 42 * second; ++index) {
        char marker = 0;
        if (read(STDIN_FILENO, &marker, 1) == 1) {
            if (marker == 'R') phase = "route";
            else if (marker == 'H') phase = "receiver_hold";
            else return 2;
        }
        const bool no_governor = sample(index, phase, "governor", governor);
        const bool no_receiver = sample(index, phase, "receiver", receiver);
        std::fflush(stdout);
        both_absent = no_governor && no_receiver ? both_absent + 1 : 0;
        if (both_absent >= 3) return 0;
        deadline += period;
        const Ns now = monotonic();
        if (deadline <= now) deadline += ((now - deadline) / period + 1) * period;
        const timespec next{time_t(deadline / second), long(deadline % second)};
        int result = 0;
        do { result = clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &next, nullptr); } while (result == EINTR);
        if (result) return 3;
    }
    return 4;
}
