// rt_latency: measure what QNX itself delivers, separately from the simulator.
//
// Two measurements, each reported as p50 / p99 / p99.9 / max in microseconds:
//   timer  A periodic thread at a fixed real-time priority sleeps to absolute deadlines with
//          clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME). Wake latency = actual wake - deadline.
//   ipc    (QNX only) MsgSend round trip of a small message to a server thread on its own channel,
//          the same mechanism lwfc_gw uses to reach lwfc_traffic and the cells.
// Optional --load N starts N busy threads at normal priority, to show whether lower-priority work
// disturbs the real-time thread. Results go to stdout as one JSON object.
//
// Build on QNX SDP 8.0:   q++ -Vgcc_ntox86_64 -std=gnu++17 -O2 -Wall -Wextra -o rt_latency rt_latency.cpp
// Build on a host:        g++ -std=c++17 -O2 -Wall -Wextra -pthread -o rt_latency rt_latency.cpp   (timer only)

#include <algorithm>
#include <atomic>
#include <cerrno>
#include <cinttypes>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <string>
#include <thread>
#include <vector>

#include <pthread.h>
#include <sched.h>
#include <unistd.h>

#if defined(__QNX__)
#include <sys/neutrino.h>
#include <sys/syspage.h>
#endif

namespace {

struct Options {
    long period_us = 1000;
    long seconds = 30;
    int priority = 40;
    int load_threads = 0;
    long ipc_iterations = 100000;
    std::string label = "unlabelled";
};

std::int64_t now_ns() {
    timespec ts{};
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return std::int64_t(ts.tv_sec) * 1000000000LL + ts.tv_nsec;
}

timespec to_timespec(std::int64_t ns) {
    timespec ts{};
    ts.tv_sec = time_t(ns / 1000000000LL);
    ts.tv_nsec = long(ns % 1000000000LL);
    return ts;
}

struct Summary {
    std::size_t samples = 0;
    double p50_us = 0, p99_us = 0, p999_us = 0, max_us = 0, mean_us = 0;
};

double percentile(const std::vector<std::int64_t>& sorted, double q) {
    if (sorted.empty()) return 0.0;
    std::size_t index = std::size_t(q * double(sorted.size() - 1) + 0.5);
    return double(sorted[std::min(index, sorted.size() - 1)]) / 1000.0;
}

Summary summarize(std::vector<std::int64_t> ns) {
    Summary s;
    s.samples = ns.size();
    if (ns.empty()) return s;
    std::sort(ns.begin(), ns.end());
    long double total = 0;
    for (auto v : ns) total += v;
    s.mean_us = double(total / ns.size()) / 1000.0;
    s.p50_us = percentile(ns, 0.50);
    s.p99_us = percentile(ns, 0.99);
    s.p999_us = percentile(ns, 0.999);
    s.max_us = double(ns.back()) / 1000.0;
    return s;
}

// Returns true if the calling thread now runs SCHED_FIFO at the requested priority.
bool make_realtime(int priority) {
    sched_param sp{};
    sp.sched_priority = priority;
    return pthread_setschedparam(pthread_self(), SCHED_FIFO, &sp) == 0;
}

std::atomic<bool> g_stop_load{false};

void busy_load() {
    // Normal-priority CPU burner. volatile keeps the loop from being optimized away.
    volatile std::uint64_t x = 0;
    while (!g_stop_load.load(std::memory_order_relaxed)) {
        for (int i = 0; i < 100000; ++i) x = x * 6364136223846793005ULL + 1442695040888963407ULL;
    }
}

struct TimerResult {
    Summary latency;
    long overruns = 0;  // wakes later than one full period
    bool realtime = false;
};

TimerResult run_timer(const Options& o) {
    TimerResult r;
    std::thread worker([&] {
        r.realtime = make_realtime(o.priority);
        const std::int64_t period = std::int64_t(o.period_us) * 1000;
        const std::int64_t count = (std::int64_t(o.seconds) * 1000000) / o.period_us;
        std::vector<std::int64_t> lat;
        lat.reserve(std::size_t(count));
        std::int64_t deadline = now_ns() + period;
        for (std::int64_t i = 0; i < count; ++i) {
            timespec ts = to_timespec(deadline);
            while (clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &ts, nullptr) == EINTR) {}
            std::int64_t late = now_ns() - deadline;
            if (late < 0) late = 0;
            if (late > period) ++r.overruns;
            lat.push_back(late);
            deadline += period;
            // After a large overrun, skip missed deadlines instead of firing a burst.
            std::int64_t t = now_ns();
            while (deadline <= t) deadline += period;
        }
        r.latency = summarize(std::move(lat));
    });
    worker.join();
    return r;
}

#if defined(__QNX__)
struct IpcResult {
    Summary round_trip;
    bool realtime = false;
    bool ok = false;
    std::string error;
};

struct Msg {
    std::uint32_t seq;
    std::uint8_t pad[60];
};

IpcResult run_ipc(const Options& o) {
    IpcResult r;
    int chid = ChannelCreate(_NTO_CHF_FIXED_PRIORITY);
    if (chid == -1) {
        r.error = std::string("ChannelCreate: ") + std::strerror(errno);
        return r;
    }
    std::atomic<bool> server_ready{false};
    std::thread server([&] {
        make_realtime(o.priority);
        server_ready = true;
        Msg in{};
        for (;;) {
            int rcvid = MsgReceive(chid, &in, sizeof in, nullptr);
            if (rcvid == -1) break;           // channel destroyed
            if (rcvid == 0) continue;         // pulse
            if (in.seq == UINT32_MAX) {       // stop request
                MsgReply(rcvid, EOK, nullptr, 0);
                break;
            }
            MsgReply(rcvid, EOK, &in, sizeof in);
        }
    });
    while (!server_ready) std::this_thread::yield();

    std::thread client([&] {
        r.realtime = make_realtime(o.priority);
        int coid = ConnectAttach(0, 0, chid, _NTO_SIDE_CHANNEL, 0);
        if (coid == -1) {
            r.error = std::string("ConnectAttach: ") + std::strerror(errno);
            return;
        }
        std::vector<std::int64_t> rtt;
        rtt.reserve(std::size_t(o.ipc_iterations));
        Msg out{}, back{};
        for (long i = 0; i < o.ipc_iterations; ++i) {
            out.seq = std::uint32_t(i);
            std::int64_t t0 = now_ns();
            if (MsgSend(coid, &out, sizeof out, &back, sizeof back) == -1) {
                r.error = std::string("MsgSend: ") + std::strerror(errno);
                break;
            }
            rtt.push_back(now_ns() - t0);
        }
        out.seq = UINT32_MAX;
        MsgSend(coid, &out, sizeof out, nullptr, 0);
        ConnectDetach(coid);
        r.ok = r.error.empty();
        r.round_trip = summarize(std::move(rtt));
    });
    client.join();
    server.join();
    ChannelDestroy(chid);
    return r;
}
#endif

void print_summary(const char* name, const Summary& s) {
    std::printf("\"%s\":{\"samples\":%zu,\"mean_us\":%.3f,\"p50_us\":%.3f,\"p99_us\":%.3f,"
                "\"p999_us\":%.3f,\"max_us\":%.3f}",
                name, s.samples, s.mean_us, s.p50_us, s.p99_us, s.p999_us, s.max_us);
}

void usage(const char* argv0) {
    std::fprintf(stderr,
                 "usage: %s [--label NAME] [--period-us N] [--seconds N] [--priority N]\n"
                 "          [--load N] [--ipc-iterations N]\n",
                 argv0);
}

bool parse(int argc, char** argv, Options& o) {
    for (int i = 1; i < argc; ++i) {
        std::string a = argv[i];
        if (i + 1 >= argc) { usage(argv[0]); return false; }
        const char* v = argv[++i];
        char* end = nullptr;
        long n = std::strtol(v, &end, 10);
        bool numeric = end && *end == '\0';
        if (a == "--label") o.label = v;
        else if (a == "--period-us" && numeric && n > 0) o.period_us = n;
        else if (a == "--seconds" && numeric && n > 0) o.seconds = n;
        else if (a == "--priority" && numeric && n > 0) o.priority = int(n);
        else if (a == "--load" && numeric && n >= 0) o.load_threads = int(n);
        else if (a == "--ipc-iterations" && numeric && n >= 0) o.ipc_iterations = n;
        else { usage(argv[0]); return false; }
    }
    return true;
}

}  // namespace

int main(int argc, char** argv) {
    Options o;
    if (!parse(argc, argv, o)) return 2;

    std::vector<std::thread> load;
    for (int i = 0; i < o.load_threads; ++i) load.emplace_back(busy_load);

    TimerResult timer = run_timer(o);
#if defined(__QNX__)
    IpcResult ipc;
    if (o.ipc_iterations > 0) ipc = run_ipc(o);
#endif

    g_stop_load = true;
    for (auto& t : load) t.join();

    std::printf("{\"label\":\"%s\",\"os\":\"%s\",\"cpus\":%u,", o.label.c_str(),
#if defined(__QNX__)
                "QNX",
#else
                "host",
#endif
                std::thread::hardware_concurrency());
#if defined(__QNX__)
    _clockperiod cp{};
    long clock_period_ns = ClockPeriod(CLOCK_REALTIME, nullptr, &cp, 0) == 0 ? long(cp.nsec) : -1;
    std::printf("\"clock_period_ns\":%ld,", clock_period_ns);
#endif
    std::printf("\"period_us\":%ld,\"seconds\":%ld,\"priority\":%d,\"load_threads\":%d,", o.period_us,
                o.seconds, o.priority, o.load_threads);
    std::printf("\"timer\":{\"realtime\":%s,\"overruns\":%ld,", timer.realtime ? "true" : "false",
                timer.overruns);
    print_summary("wake_latency", timer.latency);
    std::printf("}");
#if defined(__QNX__)
    if (o.ipc_iterations > 0) {
        std::printf(",\"ipc\":{\"ok\":%s,\"realtime\":%s,\"error\":\"%s\",", ipc.ok ? "true" : "false",
                    ipc.realtime ? "true" : "false", ipc.error.c_str());
        print_summary("msgsend_round_trip", ipc.round_trip);
        std::printf("}");
    }
#endif
    std::printf("}\n");
    return timer.realtime ? 0 : 1;
}
