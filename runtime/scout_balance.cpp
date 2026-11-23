// LWSCOUT1 service: wheel torque, lever reference and recovery phase for the two-wheel scout.
//
// On QNX two processes share the work. The intake owns standard input and output. It passes each
// validated sample to the governor by synchronous Neutrino message passing and bounds the wait with
// TimerTimeout. If the governor does not reply in time, the intake reports a zero-torque fail-safe
// line and stops. On other hosts the same law runs in one process, so recorded exchanges can be
// replayed without a QNX target.
//
//   LWSCFG1 <lever|wheels> <22 values>        ->  LWSACK1 <rest ticks> <hold ticks> <transport> ...
//   LWSCOUT1 <tick> <13 values>               ->  LWSCMD1 <tick> <torque> <hinge> <anchor> <phase> <events>
//   end of input                              ->  LWSTAT1 replies=<n> transport=<name> ...
// Values are IEEE-754 doubles as 16 lowercase hexadecimal digits. Field order: loadwise/scout_balance.hpp.
#include "loadwise/scout_balance.hpp"

#include <cstdio>
#include <cstdlib>
#include <optional>
#include <type_traits>

#ifdef _WIN32
#include <fcntl.h>
#include <io.h>
#endif
#ifdef __QNXNTO__
#include <sys/neutrino.h>
#include <sys/syspage.h>
#include <sys/wait.h>
#include <cerrno>
#include <sched.h>
#include <time.h>
#include <unistd.h>
#endif

namespace {
using namespace loadwise::scout;

constexpr std::size_t max_line = 1024;
constexpr int max_tokens = 26;

enum class Kind : int { configure = 1, sample = 2, finish = 3 };

// Private to two processes forked from this binary. The wire protocol above is the public interface.
struct Request {
    Kind kind = Kind::finish;
    Config config{};
    Input input{};
};
struct Reply {
    long rest_ticks = 0, hold_ticks = 0;
    Output output{};
};
static_assert(std::is_trivially_copyable<Request>::value && std::is_trivially_copyable<Reply>::value,
              "QNX local IPC needs copyable frames");

// One line, at most max_line bytes, ending in a newline. Returns 1 for a line, 0 at a clean end, -1 if malformed.
int read_line(char* line) {
    std::size_t length = 0;
    bool bad = false;
    for (;;) {
        const int ch = std::getchar();
        if (ch == EOF) return length == 0 && !bad ? 0 : -1;
        if (ch == '\n') break;
        if (ch == '\0' || ch == '\r' || ch == '\t' || length + 1 >= max_line) bad = true;
        else line[length++] = static_cast<char>(ch);
    }
    line[length] = '\0';
    return bad ? -1 : 1;
}

// Tokens are separated by exactly one space.
int split(char* line, char* tokens[max_tokens]) {
    int count = 0;
    char* start = line;
    for (char* cursor = line;; ++cursor) {
        if (*cursor != ' ' && *cursor != '\0') continue;
        if (cursor == start || count == max_tokens) return -1;
        tokens[count++] = start;
        if (*cursor == '\0') return count;
        *cursor = '\0';
        start = cursor + 1;
    }
}

bool parse_request(char* line, bool configured, std::uint64_t expected_tick, Request& request) {
    char* tokens[max_tokens];
    const int count = split(line, tokens);
    if (count < 2) return false;
    if (!configured) {
        if (std::strcmp(tokens[0], "LWSCFG1") != 0 || count != 2 + config_values) return false;
        const bool lever = std::strcmp(tokens[1], "lever") == 0;
        if (!lever && std::strcmp(tokens[1], "wheels") != 0) return false;
        double values[config_values];
        for (int i = 0; i < config_values; ++i) if (!parse_bits(tokens[2 + i], values[i])) return false;
        request.kind = Kind::configure;
        request.config.lever = lever;
        return request.config.load(values);
    }
    std::uint64_t tick = 0;
    if (std::strcmp(tokens[0], "LWSCOUT1") != 0 || count != 2 + input_values || !parse_tick(tokens[1], tick) ||
        tick != expected_tick) return false;
    double values[input_values];
    for (int i = 0; i < input_values; ++i) if (!parse_bits(tokens[2 + i], values[i])) return false;
    request.kind = Kind::sample;
    return request.input.load(tick, values);
}

void say(const char* line) {
    std::fputs(line, stdout);
    std::fputc('\n', stdout);
    std::fflush(stdout);
}

struct Timing {
    std::uint64_t replies = 0, least = ~0ULL, most = 0, total = 0;
    void add(std::uint64_t cycles) {
        ++replies; total += cycles;
        if (cycles < least) least = cycles;
        if (cycles > most) most = cycles;
    }
};

// 0 = reply received, 1 = governor timed out, 2 = any other failure.
template <typename Exchange>
int serve(const char* transport, const char* detail, Exchange exchange, const Timing* timing, double cycles_per_s) {
    char line[max_line];
    bool configured = false;
    std::uint64_t expected = 1, replies = 0;
    for (;;) {
        const int got = read_line(line);
        if (got == 0) break;
        Request request{};
        Reply reply{};
        if (got < 0 || !parse_request(line, configured, expected, request)) {
            say("LWSERR1");
            return 2;
        }
        std::uint64_t elapsed_ms = 0;
        const int outcome = exchange(request, reply, elapsed_ms);
        if (outcome == 1) {
            // The governor is silent. Zero wheel torque is the only command this process may issue.
            char zero[17];
            print_bits(zero, 0.0);
            std::snprintf(line, sizeof(line), "LWSFAIL1 %llu ETIMEDOUT %llu %s",
                          static_cast<unsigned long long>(configured ? expected : 0),
                          static_cast<unsigned long long>(elapsed_ms), zero);
            say(line);
            return 3;
        }
        if (outcome != 0) {
            say("LWSERR1");
            return 4;
        }
        if (!configured) {
            configured = true;
            std::snprintf(line, sizeof(line), "LWSACK1 %ld %ld %s%s", reply.rest_ticks, reply.hold_ticks, transport, detail);
        } else {
            format_command(line, sizeof(line), reply.output);
            ++expected; ++replies;
        }
        say(line);
    }
    if (timing != nullptr && timing->replies > 0 && cycles_per_s > 0) {
        const double to_ns = 1e9 / cycles_per_s;
        std::snprintf(line, sizeof(line), "LWSTAT1 replies=%llu transport=%s ipc_samples=%llu ipc_min_ns=%.0f ipc_mean_ns=%.0f ipc_max_ns=%.0f",
                      static_cast<unsigned long long>(replies), transport, static_cast<unsigned long long>(timing->replies),
                      timing->least * to_ns, timing->total * to_ns / static_cast<double>(timing->replies), timing->most * to_ns);
    } else {
        std::snprintf(line, sizeof(line), "LWSTAT1 replies=%llu transport=%s", static_cast<unsigned long long>(replies), transport);
    }
    say(line);
    return 0;
}

#ifdef __QNXNTO__
constexpr std::uint64_t reply_timeout_ns = 100000000;   // Ten 10 ms control periods.
constexpr std::uint64_t idle_check_ns = 1000000000;     // The governor checks its intake once a second.
constexpr std::uint64_t stall_ns = 400000000;           // Fault fixture only: longer than the reply timeout.

bool set_priority(int priority) {
    sched_param param{};
    param.sched_priority = priority;
    return sched_setscheduler(0, SCHED_RR, &param) != -1;
}

int intake(int chid, pid_t governor) {
    if (!set_priority(9)) return 4;
    const int coid = ConnectAttach(0, governor, chid, _NTO_SIDE_CHANNEL, 0);
    if (coid == -1) return 4;
    Timing timing;
    const double cycles_per_s = static_cast<double>(SYSPAGE_ENTRY(qtime)->cycles_per_sec);
    auto exchange = [&](const Request& request, Reply& reply, std::uint64_t& elapsed_ms) -> int {
        // TimerTimeout arms the very next kernel call, so nothing but the cycle counter sits between it and MsgSend.
        if (TimerTimeout(CLOCK_MONOTONIC, _NTO_TIMEOUT_SEND | _NTO_TIMEOUT_REPLY, nullptr, &reply_timeout_ns, nullptr) == -1) return 2;
        const std::uint64_t before = ClockCycles();
        const auto rc = MsgSend(coid, &request, sizeof(request), &reply, sizeof(reply));
        const int error = errno;
        const std::uint64_t cycles = ClockCycles() - before;
        if (rc == -1) {
            elapsed_ms = static_cast<std::uint64_t>(cycles * 1000.0 / cycles_per_s);
            return error == ETIMEDOUT ? 1 : 2;
        }
        if (request.kind == Kind::sample) timing.add(cycles);
        return 0;
    };
    char detail[96];
    std::snprintf(detail, sizeof(detail), " intake=%d governor=%d reply_timeout_ms=%llu", static_cast<int>(getpid()),
                  static_cast<int>(governor), static_cast<unsigned long long>(reply_timeout_ns / 1000000));
    const int status = serve("neutrino-msg", detail, exchange, &timing, cycles_per_s);
    Request done{};
    Reply ignored{};
    std::uint64_t unused = 0;
    if (status != 3) exchange(done, ignored, unused);   // Release a responsive governor. A stalled one notices our exit.
    return status;
}

int govern(int chid, pid_t child, std::uint64_t stall_tick) {
    std::optional<Controller> controller;
    for (;;) {
        Request request{};
        struct _msg_info info{};
        if (TimerTimeout(CLOCK_MONOTONIC, _NTO_TIMEOUT_RECEIVE, nullptr, &idle_check_ns, nullptr) == -1) return 4;
        const auto rcvid = MsgReceive(chid, &request, sizeof(request), &info);
        if (rcvid == -1) {
            if (errno != ETIMEDOUT && errno != EINTR) return 4;
            int status = 0;
            if (waitpid(child, &status, WNOHANG) == child) return WIFEXITED(status) ? WEXITSTATUS(status) : 5;
            continue;
        }
        if (rcvid == 0) continue;
        const auto length = static_cast<ssize_t>(sizeof(Request));
        if (info.pid != child || info.srcmsglen != length || info.msglen != length) {
            MsgError(rcvid, EINVAL);
            continue;
        }
        Reply reply{};
        if (request.kind == Kind::configure && !controller) {
            controller.emplace(request.config);
            reply.rest_ticks = request.config.rest_ticks_needed();
            reply.hold_ticks = request.config.hold_ticks_needed();
        } else if (request.kind == Kind::sample && controller) {
            if (stall_tick != 0 && request.input.tick == stall_tick) {
                timespec pause{0, static_cast<long>(stall_ns)};
                nanosleep(&pause, nullptr);
            }
            reply.output = controller->step(request.input);
        } else if (request.kind == Kind::finish) {
            MsgReply(rcvid, 0, &reply, sizeof(reply));
            break;
        } else {
            MsgError(rcvid, EINVAL);
            continue;
        }
        MsgReply(rcvid, 0, &reply, sizeof(reply));   // ESRCH after an intake timeout is harmless.
    }
    int status = 0;
    while (waitpid(child, &status, 0) == -1 && errno == EINTR) {}
    return WIFEXITED(status) ? WEXITSTATUS(status) : 5;
}
#endif

}  // namespace

int main(int argc, char** argv) {
    std::uint64_t stall_tick = 0;
    if (argc == 3 && std::strcmp(argv[1], "--stall-tick") == 0) {
        if (!parse_tick(argv[2], stall_tick)) return 4;
    } else if (argc != 1) {
        return 4;
    }
#ifdef __QNXNTO__
    const int chid = ChannelCreate(_NTO_CHF_FIXED_PRIORITY);
    if (chid == -1) return 4;
    const pid_t governor = getpid();
    const pid_t child = fork();
    if (child == -1) return 4;
    if (child == 0) _exit(intake(chid, governor));
    close(STDIN_FILENO);
    if (!set_priority(10)) return 4;
    return govern(chid, child, stall_tick);
#else
    if (stall_tick != 0) return 4;   // The stall fixture needs the QNX governor process.
#ifdef _WIN32
    // Bytes in, bytes out: a carriage return is rejected here exactly as it is on the target.
    _setmode(_fileno(stdin), _O_BINARY);
    _setmode(_fileno(stdout), _O_BINARY);
#endif
    std::optional<Controller> controller;
    auto exchange = [&](const Request& request, Reply& reply, std::uint64_t&) -> int {
        if (request.kind == Kind::configure) {
            controller.emplace(request.config);
            reply.rest_ticks = request.config.rest_ticks_needed();
            reply.hold_ticks = request.config.hold_ticks_needed();
        } else {
            reply.output = controller->step(request.input);
        }
        return 0;
    };
    return serve("inline", "", exchange, nullptr, 0.0);
#endif
}
