// LWSCOUT1 service: wheel torque, lever reference and recovery phase for the two-wheel scout.
//
// On QNX two processes share the work. The intake owns standard input and output. It passes each
// validated sample to the governor by synchronous Neutrino message passing and bounds the wait with
// TimerTimeout. If the governor does not reply in time, the intake reports a zero-torque fail-safe
// line and stops. On other hosts the same law runs in one process, so recorded exchanges can be
// replayed without a QNX target.
//
// The QNX governor also publishes its last decision in a shared status block (loadwise/scout_status.hpp)
// after it has replied, and both processes write their events to slog2. Neither can delay a reply.
//
//   scout_balance                              one sample per input line, answered as it arrives
//   scout_balance --period-us N [--high-resolution]
//                                              QNX only: read all input first, then release one sample per
//                                              timer period and report when each command was ready. An
//                                              ordinary timer expires on the 1 ms tick; the option asks the
//                                              kernel for a high-resolution timer instead
//   scout_balance --stall-tick N               QNX only, fault fixture: the governor sleeps on tick N
//   scout_balance -U uid[:gid] ...             QNX only: once set up, both processes give up root and lock
//                                              their process-manager abilities
//
//   LWSCFG1 <lever|wheels> <22 values>        ->  LWSACK1 <rest ticks> <hold ticks> <transport> ...
//   LWSCOUT1 <tick> <13 values>               ->  LWSCMD1 <tick> <torque> <hinge> <anchor> <phase> <events>
//   end of input                              ->  LWSTAT1 replies=<n> transport=<name> ...
//   end of a paced run                        ->  LWSRT1 period_ns=<n> ...  then one LWSTICK1 line per sample:
//                                                 <tick> <release-to-wake ns> <MsgSend-to-reply ns> <release-to-command ns>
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
#include "loadwise/scout_status.hpp"

#include <sys/mman.h>
#include <sys/neutrino.h>
#include <sys/procmgr.h>
#include <sys/siginfo.h>
#include <sys/slog2.h>
#include <sys/syspage.h>
#include <sys/wait.h>
#include <cerrno>
#include <csignal>
#include <fcntl.h>
#include <sched.h>
#include <time.h>
#include <unistd.h>
#include <vector>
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

// Standard input, or a block of it that was read before a paced run began.
struct Source {
    const char* cursor = nullptr;
    const char* end = nullptr;
    int get() {
        if (cursor == nullptr) return std::getchar();
        return cursor == end ? EOF : static_cast<unsigned char>(*cursor++);
    }
};

// One line, at most max_line bytes, ending in a newline. Returns 1 for a line, 0 at a clean end, -1 if malformed.
int read_line(char* line, Source& source) {
    std::size_t length = 0;
    bool bad = false;
    for (;;) {
        const int ch = source.get();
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

// A paced run keeps its output in memory until the last sample, so no write sits inside a period.
void say(const char* line, bool flush = true) {
    std::fputs(line, stdout);
    std::fputc('\n', stdout);
    if (flush) std::fflush(stdout);
}

struct Timing {
    std::uint64_t replies = 0, least = ~0ULL, most = 0, total = 0, last = 0;
    void add(std::uint64_t cycles) {
        ++replies; total += cycles; last = cycles;
        if (cycles < least) least = cycles;
        if (cycles > most) most = cycles;
    }
};

#ifdef __QNXNTO__
slog2_buffer_t event_log = nullptr;

// Events go to the system logger: `slog2info -b loadwise_scout`. Without a logger the service still runs.
void open_log() {
    slog2_buffer_set_config_t config{};
    config.buffer_set_name = "loadwise_scout";
    config.num_buffers = 1;
    config.verbosity_level = SLOG2_INFO;
    config.buffer_config[0].buffer_name = "events";
    config.buffer_config[0].num_pages = 4;
    if (slog2_register(&config, &event_log, 0) == -1) event_log = nullptr;
}
#define NOTE(severity, ...) do { if (event_log != nullptr) slog2f(event_log, 0, severity, __VA_ARGS__); } while (0)

std::uint64_t monotonic_ns() {
    timespec now{};
    clock_gettime(CLOCK_MONOTONIC, &now);
    return static_cast<std::uint64_t>(now.tv_sec) * 1000000000ULL + static_cast<std::uint64_t>(now.tv_nsec);
}

// Releases one sample per period from a QNX timer pulse and records, on CLOCK_MONOTONIC, how late the
// intake woke and when the command for that sample was ready. Every release has its own absolute time,
// first + k * period, so a late wake-up is not carried into the following periods.
class Pacer {
public:
    bool start(std::uint64_t period_us, bool high_resolution, std::size_t expected) {
        period_ns_ = period_us * 1000ULL;
        high_resolution_ = high_resolution;
        ticks_.reserve(expected + 1);
        // A fixed-priority channel: receiving the pulse must not change this thread's priority.
        chid_ = ChannelCreate(_NTO_CHF_FIXED_PRIORITY);
        if (chid_ == -1) return false;
        const int coid = ConnectAttach(0, 0, chid_, _NTO_SIDE_CHANNEL, 0);
        if (coid == -1) return false;
        sigevent event{};
        SIGEV_PULSE_INIT(&event, coid, 9, _PULSE_CODE_MINAVAIL, 0);
        if (timer_create(CLOCK_MONOTONIC, &event, &timer_) == -1) return false;
        if (high_resolution) {
            // A tolerance below the tick, set before the timer is first armed, makes the kernel program the
            // exact expiry instead of rounding it up to the next tick. It needs the HIGH_RESOLUTION_TIMER ability.
            itimerspec tolerance{};
            tolerance.it_value.tv_nsec = 1000;
            if (timer_settime(timer_, TIMER_TOLERANCE, &tolerance, nullptr) == -1) return false;
        }
        timespec resolution{};
        clock_getres(CLOCK_MONOTONIC, &resolution);
        resolution_ns_ = static_cast<std::uint64_t>(resolution.tv_sec) * 1000000000ULL + static_cast<std::uint64_t>(resolution.tv_nsec);
        // The first release is a whole number of periods on the clock, at least five periods ahead.
        first_ns_ = (monotonic_ns() / period_ns_ + 6) * period_ns_;
        return arm(first_ns_);
    }

    // Blocks until the next period begins, then arms the release after it before any other work.
    bool release() {
        _pulse pulse{};
        if (MsgReceivePulse(chid_, &pulse, sizeof(pulse), nullptr) == -1) return false;
        const std::uint64_t now = monotonic_ns();
        release_ns_ = first_ns_ + released_ * period_ns_;
        ++released_;
        late_ns_ = static_cast<std::int64_t>(now) - static_cast<std::int64_t>(release_ns_);
        return arm(first_ns_ + released_ * period_ns_);
    }

    void answered(std::uint64_t tick, std::uint64_t ipc_cycles, double cycles_per_s) {
        const std::int64_t response = static_cast<std::int64_t>(monotonic_ns()) - static_cast<std::int64_t>(release_ns_);
        ticks_.push_back({tick, late_ns_, static_cast<std::uint64_t>(ipc_cycles * 1e9 / cycles_per_s), response});
    }

    void report() const {
        char line[160];
        std::snprintf(line, sizeof(line), "LWSRT1 period_ns=%llu ticks=%llu timer=%s clock_resolution_ns=%llu first_release_ns=%llu",
                      static_cast<unsigned long long>(period_ns_), static_cast<unsigned long long>(ticks_.size()),
                      high_resolution_ ? "high-resolution" : "tick", static_cast<unsigned long long>(resolution_ns_),
                      static_cast<unsigned long long>(first_ns_));
        say(line, false);
        for (const Tick& tick : ticks_) {
            std::snprintf(line, sizeof(line), "LWSTICK1 %llu %lld %llu %lld", static_cast<unsigned long long>(tick.tick),
                          static_cast<long long>(tick.late_ns), static_cast<unsigned long long>(tick.ipc_ns),
                          static_cast<long long>(tick.response_ns));
            say(line, false);
        }
    }

private:
    // One shot at an absolute time. A time already in the past fires at once, so no release is skipped.
    bool arm(std::uint64_t at_ns) {
        itimerspec schedule{};
        schedule.it_value.tv_sec = static_cast<time_t>(at_ns / 1000000000ULL);
        schedule.it_value.tv_nsec = static_cast<long>(at_ns % 1000000000ULL);
        return timer_settime(timer_, TIMER_ABSTIME, &schedule, nullptr) != -1;
    }

    struct Tick {
        std::uint64_t tick;
        std::int64_t late_ns;
        std::uint64_t ipc_ns;
        std::int64_t response_ns;
    };
    int chid_ = -1;
    timer_t timer_{};
    bool high_resolution_ = false;
    std::uint64_t period_ns_ = 0, resolution_ns_ = 0, first_ns_ = 0, released_ = 0, release_ns_ = 0;
    std::int64_t late_ns_ = 0;
    std::vector<Tick> ticks_;
};
#else
// Pacing needs the target's timer. Other hosts answer each sample as it arrives.
struct Pacer {
    bool release() { return false; }
    void answered(std::uint64_t, std::uint64_t, double) {}
    void report() const {}
};
#endif

// 0 = reply received, 1 = governor timed out, 2 = any other failure.
template <typename Exchange>
int serve(const char* transport, const char* detail, Exchange exchange, const Timing* timing, double cycles_per_s,
          Source source = {}, Pacer* pacer = nullptr) {
    char line[max_line];
    const bool flush = pacer == nullptr;
    bool configured = false;
    std::uint64_t expected = 1, replies = 0;
    for (;;) {
        if (pacer != nullptr && configured && !pacer->release()) {
            say("LWSERR1");
            return 4;
        }
        const int got = read_line(line, source);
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
            if (pacer != nullptr) {
                // Keep the timing of the samples that were answered before the governor fell silent.
                pacer->report();
                std::fflush(stdout);
            }
            return 3;
        }
        if (outcome != 0) {
            say("LWSERR1");
            return 4;
        }
        if (!configured) {
            configured = true;
            std::snprintf(line, sizeof(line), "LWSACK1 %ld %ld %s%s", reply.rest_ticks, reply.hold_ticks, transport, detail);
            say(line, flush);
        } else {
            format_command(line, sizeof(line), reply.output);
            say(line, flush);
            if (pacer != nullptr) pacer->answered(expected, timing != nullptr ? timing->last : 0, cycles_per_s);
            ++expected; ++replies;
        }
    }
    if (timing != nullptr && timing->replies > 0 && cycles_per_s > 0) {
        const double to_ns = 1e9 / cycles_per_s;
        std::snprintf(line, sizeof(line), "LWSTAT1 replies=%llu transport=%s ipc_samples=%llu ipc_min_ns=%.0f ipc_mean_ns=%.0f ipc_max_ns=%.0f",
                      static_cast<unsigned long long>(replies), transport, static_cast<unsigned long long>(timing->replies),
                      timing->least * to_ns, timing->total * to_ns / static_cast<double>(timing->replies), timing->most * to_ns);
    } else {
        std::snprintf(line, sizeof(line), "LWSTAT1 replies=%llu transport=%s", static_cast<unsigned long long>(replies), transport);
    }
    say(line, flush);
    if (pacer != nullptr) {
        pacer->report();
        std::fflush(stdout);
    }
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

// The governor's side of the status block. Publishing is optional: a governor that cannot map or claim
// the block decides exactly as before and says so in the log.
class Publisher {
public:
    explicit Publisher(pid_t intake) {
        const int fd = shm_open(status_object, O_RDWR | O_CREAT, 0644);
        if (fd == -1) {
            NOTE(SLOG2_WARNING, "status block unavailable: shm_open errno %d", errno);
            return;
        }
        void* memory = MAP_FAILED;
        if (ftruncate(fd, sizeof(StatusBlock)) != -1)
            memory = mmap(nullptr, sizeof(StatusBlock), PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
        close(fd);
        if (memory == MAP_FAILED) {
            NOTE(SLOG2_WARNING, "status block unavailable: mmap errno %d", errno);
            return;
        }
        auto* block = static_cast<StatusBlock*>(memory);
        const std::int32_t self = static_cast<std::int32_t>(getpid());
        std::int32_t holder = block->owner.load();
        for (;;) {
            // One writer at a time. A holder that no longer exists gives the block up.
            if (holder != 0 && (kill(holder, 0) == 0 || errno == EPERM)) break;
            if (block->owner.compare_exchange_weak(holder, self)) {
                holder = self;
                break;
            }
        }
        if (holder != self) {
            NOTE(SLOG2_WARNING, "status block is held by process %d: this governor does not publish", holder);
            munmap(memory, sizeof(StatusBlock));
            return;
        }
        block_ = block;
        const std::uint32_t sequence = block_->sequence.load();
        if (sequence & 1u) block_->sequence.store(sequence + 1);   // The previous writer died inside a write.
        status_.magic = status_magic;
        status_.size = sizeof(Status);
        status_.governor_pid = self;
        status_.intake_pid = static_cast<std::int32_t>(intake);
        status_.cycles_per_s = SYSPAGE_ENTRY(qtime)->cycles_per_sec;
        status_.published_cycles = ClockCycles();
        publish(*block_, status_);
    }
    Publisher(const Publisher&) = delete;
    Publisher& operator=(const Publisher&) = delete;
    ~Publisher() {
        if (block_ == nullptr) return;
        std::int32_t self = status_.governor_pid;
        block_->owner.compare_exchange_strong(self, 0);
        munmap(block_, sizeof(StatusBlock));
    }

    void configured(bool lever) {
        status_.lever_policy = lever ? 1 : 0;
        if (block_ == nullptr) return;
        status_.published_cycles = ClockCycles();
        publish(*block_, status_);
    }

    void decided(const Input& input, const Output& output) {
        if (block_ == nullptr) return;
        ++status_.decisions;
        status_.tick = output.tick;
        status_.phase = static_cast<std::int32_t>(output.phase);
        status_.sample_time_s = input.t;
        status_.pitch_rad = input.pitch;
        status_.wheel_torque_nm = output.wheel_torque_nm;
        status_.hinge_target_rad = output.hinge_target_rad;
        status_.anchor_m = output.anchor_m;
        status_.published_cycles = ClockCycles();
        publish(*block_, status_);
    }

private:
    StatusBlock* block_ = nullptr;
    Status status_{};
};

struct User {
    uid_t uid = 0;
    gid_t gid = 0;
};

bool parse_user(const char* text, User& user) {
    char* end = nullptr;
    const unsigned long uid = std::strtoul(text, &end, 10);
    if (end == text || uid == 0 || uid > 60000) return false;
    unsigned long gid = uid;
    if (*end == ':') {
        const char* start = end + 1;
        gid = std::strtoul(start, &end, 10);
        if (end == start || gid == 0 || gid > 60000) return false;
    }
    if (*end != '\0') return false;
    user.uid = static_cast<uid_t>(uid);
    user.gid = static_cast<gid_t>(gid);
    return true;
}

// Once its set-up is done, a process of this service needs nothing that root has. It gives up root and
// locks every process-manager ability for the rest of its life. The intake keeps one, and only when it
// paces with a high-resolution timer.
bool drop_root(const User& user, bool keep_high_resolution_timer) {
    if (user.uid == 0) return true;
    const int result = keep_high_resolution_timer
        ? procmgr_ability(0, PROCMGR_ADN_NONROOT | PROCMGR_AOP_ALLOW | PROCMGR_AID_HIGH_RESOLUTION_TIMER,
                          PROCMGR_ADN_NONROOT | PROCMGR_AOP_DENY | PROCMGR_AOP_LOCK | PROCMGR_AID_EOL)
        : procmgr_ability(0, PROCMGR_ADN_NONROOT | PROCMGR_AOP_DENY | PROCMGR_AOP_LOCK | PROCMGR_AID_EOL);
    if (result != EOK || setgid(user.gid) == -1 || setuid(user.uid) == -1) return false;
    NOTE(SLOG2_INFO, "process %d continues as user %u with %s", static_cast<int>(getpid()), static_cast<unsigned>(user.uid),
         keep_high_resolution_timer ? "one ability, the high-resolution timer" : "every ability locked");
    return true;
}

int intake(int chid, pid_t governor, std::uint64_t period_us, bool high_resolution, const User& user) {
    if (!set_priority(9)) return 4;
    open_log();
    mlockall(MCL_CURRENT | MCL_FUTURE);
    const int coid = ConnectAttach(0, governor, chid, _NTO_SIDE_CHANNEL, 0);
    if (coid == -1) return 4;
    Timing timing;
    const double cycles_per_s = static_cast<double>(SYSPAGE_ENTRY(qtime)->cycles_per_sec);
    std::uint64_t sending = 0;
    auto exchange = [&](const Request& request, Reply& reply, std::uint64_t& elapsed_ms) -> int {
        if (request.kind == Kind::sample) sending = request.input.tick;
        // TimerTimeout arms the very next kernel call, so nothing but the cycle counter sits between it and MsgSend.
        if (TimerTimeout(CLOCK_MONOTONIC, _NTO_TIMEOUT_SEND | _NTO_TIMEOUT_REPLY, nullptr, &reply_timeout_ns, nullptr) == -1) return 2;
        const std::uint64_t before = ClockCycles();
        const auto rc = MsgSend(coid, &request, sizeof(request), &reply, sizeof(reply));
        const int error = errno;
        const std::uint64_t cycles = ClockCycles() - before;
        if (rc == -1) {
            elapsed_ms = static_cast<std::uint64_t>(cycles * 1000.0 / cycles_per_s);
            if (error == ETIMEDOUT)
                NOTE(SLOG2_ERROR, "governor %d silent for %llu ms at tick %llu: zero wheel torque issued", static_cast<int>(governor),
                     static_cast<unsigned long long>(elapsed_ms), static_cast<unsigned long long>(sending));
            return error == ETIMEDOUT ? 1 : 2;
        }
        if (request.kind == Kind::sample) timing.add(cycles);
        return 0;
    };
    char detail[96];
    std::snprintf(detail, sizeof(detail), " intake=%d governor=%d reply_timeout_ms=%llu", static_cast<int>(getpid()),
                  static_cast<int>(governor), static_cast<unsigned long long>(reply_timeout_ns / 1000000));
    int status = 4;
    if (period_us == 0) {
        if (!drop_root(user, false)) return 4;
        status = serve("neutrino-msg", detail, exchange, &timing, cycles_per_s);
    } else {
        // Read every request before the first period, so no file or pipe sits between a release and its command.
        std::vector<char> input;
        char chunk[65536];
        for (;;) {
            const ssize_t got = read(STDIN_FILENO, chunk, sizeof(chunk));
            if (got == -1 && errno == EINTR) continue;
            if (got <= 0) break;
            if (input.size() + static_cast<std::size_t>(got) > (64u << 20)) return 4;
            input.insert(input.end(), chunk, chunk + got);
        }
        std::size_t lines = 0;
        for (const char ch : input) lines += ch == '\n';
        static char output[4u << 20];
        std::setvbuf(stdout, output, _IOFBF, sizeof(output));
        Pacer pacer;
        if (!pacer.start(period_us, high_resolution, lines)) return 4;
        if (!drop_root(user, high_resolution)) return 4;
        NOTE(SLOG2_INFO, "intake %d paces %llu requests at %llu us with a %s timer", static_cast<int>(getpid()),
             static_cast<unsigned long long>(lines), static_cast<unsigned long long>(period_us), high_resolution ? "high-resolution" : "tick");
        Source source{input.data(), input.data() + input.size()};
        status = serve("neutrino-msg", detail, exchange, &timing, cycles_per_s, source, &pacer);
    }
    Request done{};
    Reply ignored{};
    std::uint64_t unused = 0;
    if (status != 3) exchange(done, ignored, unused);   // Release a responsive governor. A stalled one notices our exit.
    return status;
}

int govern(int chid, pid_t child, std::uint64_t stall_tick, const User& user) {
    open_log();
    mlockall(MCL_CURRENT | MCL_FUTURE);
    Publisher publisher(child);
    if (!drop_root(user, false)) return 4;
    NOTE(SLOG2_INFO, "governor %d ready: intake %d, reply timeout %llu ms", static_cast<int>(getpid()), static_cast<int>(child),
         static_cast<unsigned long long>(reply_timeout_ns / 1000000));
    std::optional<Controller> controller;
    Phase phase = Phase::handling;
    std::uint64_t decisions = 0;
    for (;;) {
        Request request{};
        struct _msg_info info{};
        if (TimerTimeout(CLOCK_MONOTONIC, _NTO_TIMEOUT_RECEIVE, nullptr, &idle_check_ns, nullptr) == -1) return 4;
        const auto rcvid = MsgReceive(chid, &request, sizeof(request), &info);
        if (rcvid == -1) {
            if (errno != ETIMEDOUT && errno != EINTR) return 4;
            int status = 0;
            if (waitpid(child, &status, WNOHANG) == child) {
                NOTE(SLOG2_WARNING, "intake %d ended without a finish request after %llu decisions", static_cast<int>(child),
                     static_cast<unsigned long long>(decisions));
                return WIFEXITED(status) ? WEXITSTATUS(status) : 5;
            }
            continue;
        }
        if (rcvid == 0) continue;
        const auto length = static_cast<ssize_t>(sizeof(Request));
        if (info.pid != child || info.srcmsglen != length || info.msglen != length) {
            MsgError(rcvid, EINVAL);
            NOTE(SLOG2_WARNING, "refused a %lld byte message from process %d", static_cast<long long>(info.srcmsglen), static_cast<int>(info.pid));
            continue;
        }
        Reply reply{};
        if (request.kind == Kind::configure && !controller) {
            controller.emplace(request.config);
            reply.rest_ticks = request.config.rest_ticks_needed();
            reply.hold_ticks = request.config.hold_ticks_needed();
            MsgReply(rcvid, 0, &reply, sizeof(reply));
            publisher.configured(request.config.lever);
            NOTE(SLOG2_INFO, "configured: %s, control period %.1f ms", request.config.lever ? "levers" : "wheels only",
                 request.config.control_s * 1000.0);
            continue;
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
        // The command has left. Everything below is bookkeeping for observers.
        ++decisions;
        publisher.decided(request.input, reply.output);
        if (reply.output.phase != phase) {
            NOTE(SLOG2_INFO, "tick %llu: %s -> %s", static_cast<unsigned long long>(reply.output.tick), phase_name(phase),
                 phase_name(reply.output.phase));
            phase = reply.output.phase;
        }
    }
    NOTE(SLOG2_INFO, "governor %d finished after %llu decisions", static_cast<int>(getpid()), static_cast<unsigned long long>(decisions));
    int status = 0;
    while (waitpid(child, &status, 0) == -1 && errno == EINTR) {}
    return WIFEXITED(status) ? WEXITSTATUS(status) : 5;
}
#endif

}  // namespace

int main(int argc, char** argv) {
    std::uint64_t stall_tick = 0, period_us = 0;
    bool high_resolution = false;
    const char* run_as = nullptr;
    for (int i = 1; i < argc; ++i) {
        if (std::strcmp(argv[i], "--stall-tick") == 0 && i + 1 < argc && stall_tick == 0) {
            if (!parse_tick(argv[++i], stall_tick)) return 4;
        } else if (std::strcmp(argv[i], "--period-us") == 0 && i + 1 < argc && period_us == 0) {
            if (!parse_tick(argv[++i], period_us) || period_us < 500 || period_us > 1000000) return 4;
        } else if (std::strcmp(argv[i], "--high-resolution") == 0 && !high_resolution) {
            high_resolution = true;
        } else if (std::strcmp(argv[i], "-U") == 0 && i + 1 < argc && run_as == nullptr) {
            run_as = argv[++i];
        } else {
            return 4;
        }
    }
    if (high_resolution && period_us == 0) return 4;
#ifdef __QNXNTO__
    User user;
    if (run_as != nullptr && !parse_user(run_as, user)) return 4;
    const int chid = ChannelCreate(_NTO_CHF_FIXED_PRIORITY);
    if (chid == -1) return 4;
    const pid_t governor = getpid();
    const pid_t child = fork();
    if (child == -1) return 4;
    if (child == 0) _exit(intake(chid, governor, period_us, high_resolution, user));
    close(STDIN_FILENO);
    if (!set_priority(10)) return 4;
    return govern(chid, child, stall_tick, user);
#else
    if (stall_tick != 0 || period_us != 0 || run_as != nullptr) return 4;   // These need the QNX processes, timer and abilities.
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
