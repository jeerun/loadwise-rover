// LWFC HOST STAND-IN. One portable host process that runs the LWFC traffic manager and the three cell laws in a
// single loop on the host monotonic clock and speaks the LWFC1 UDP protocol, so the plant and the checker can run end
// to end in CI on Linux and Windows. It is NOT the QNX service and its output is never QNX evidence.
//
//   lwfc_host --run-id <id> [--port 47210] [--journal <file>] [--record-inputs] [--duration-s <s>] [--quiet]
//   lwfc_host --replay <journal>
//
// The socket is bound to the loopback interface only. With --journal, records are appended (fflush, no fsync)
// before the replies they cover are sent, and an existing journal is recovered at start (a torn last record is cut
// off first). --record-inputs adds the traffic manager's I records so --replay can re-run the journal through this
// build and compare every record bit for bit.
#include <atomic>
#include <chrono>
#include <csignal>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <map>
#include <string>
#include <vector>

#ifdef _WIN32
#include <winsock2.h>
#include <ws2tcpip.h>
#include <process.h>
using socket_t = SOCKET;
static void close_socket(socket_t s) { closesocket(s); }
static long long process_id() { return _getpid(); }
#else
#include <arpa/inet.h>
#include <netinet/in.h>
#include <sys/select.h>
#include <sys/socket.h>
#include <unistd.h>
using socket_t = int;
static constexpr socket_t INVALID_SOCKET = -1;
static void close_socket(socket_t s) { close(s); }
static long long process_id() { return getpid(); }
#endif

#include "lwfc/core.hpp"
#include "lwfc/replay.hpp"

namespace {

std::atomic<bool> g_stop{false};
void on_signal(int) { g_stop = true; }

struct Args {
    std::string run = "lwfc-host";
    int port = 47210;
    std::string journal, replay;
    double duration_s = 0;
    bool quiet = false, record_inputs = false;
};

bool parse_args(int argc, char** argv, Args& a) {
    for (int i = 1; i < argc; ++i) {
        std::string k = argv[i];
        auto value = [&]() -> const char* { return i + 1 < argc ? argv[++i] : nullptr; };
        const char* v = nullptr;
        if (k == "--run-id" && (v = value())) a.run = v;
        else if (k == "--port" && (v = value())) a.port = std::atoi(v);
        else if (k == "--journal" && (v = value())) a.journal = v;
        else if (k == "--duration-s" && (v = value())) a.duration_s = std::atof(v);
        else if (k == "--quiet") a.quiet = true;
        else if (k == "--record-inputs") a.record_inputs = true;
        else if (k == "--replay" && (v = value())) a.replay = v;
        else return false;
    }
    return a.port > 0 && a.port < 65536 && lwfc::proto::detail::ident(a.run, 64) && a.duration_s >= 0;
}

std::vector<std::string> read_journal(const std::string& path) {
    std::vector<std::string> lines;
    std::ifstream in(path);
    for (std::string l; std::getline(in, l);)
        if (!l.empty()) lines.push_back(l);
    return lines;
}

}  // namespace

int main(int argc, char** argv) {
    Args args;
    if (!parse_args(argc, argv, args)) {
        std::fprintf(stderr, "usage: lwfc_host --run-id <id> [--port 47210] [--journal <file>] [--record-inputs] "
                             "[--duration-s <s>] [--quiet] | lwfc_host --replay <journal>\n");
        return 2;
    }
    if (!args.replay.empty()) {
        auto lines = read_journal(args.replay);
        lwfc::ReplayResult r = lwfc::replay(lines);
        std::printf("LWFC REPLAY (host build of the traffic manager) lines=%zu incarnations=%d inputs=%llu compared=%llu "
                    "mismatches=%llu unrecorded=%llu torn_tail=%d result=%s\n",
                    lines.size(), r.incarnations, static_cast<unsigned long long>(r.inputs),
                    static_cast<unsigned long long>(r.compared), static_cast<unsigned long long>(r.mismatches),
                    static_cast<unsigned long long>(r.unrecorded), r.torn_tail ? 1 : 0, r.ok() ? "MATCH" : "MISMATCH");
        if (!r.first_mismatch.empty()) std::printf("first_mismatch %s\n", r.first_mismatch.c_str());
        return r.ok() ? 0 : 1;
    }
#ifdef _WIN32
    WSADATA wsa;
    if (WSAStartup(MAKEWORD(2, 2), &wsa) != 0) return 3;
#endif
    socket_t sock = socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP);
    if (sock == INVALID_SOCKET) return 3;
    sockaddr_in addr{};
    addr.sin_family = AF_INET;
    addr.sin_port = htons(static_cast<unsigned short>(args.port));
    addr.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
    if (bind(sock, reinterpret_cast<sockaddr*>(&addr), sizeof addr) != 0) {
        std::fprintf(stderr, "lwfc_host: cannot bind the loopback UDP port %d\n", args.port);
        close_socket(sock);
        return 3;
    }
    std::signal(SIGINT, on_signal);
    std::signal(SIGTERM, on_signal);

    // One host clock for every incarnation that shares a journal: steady_clock milliseconds since its own epoch
    // (not process-relative), so a restarted stand-in continues the same time base, as CLOCK_MONOTONIC does on QNX.
    using clock = std::chrono::steady_clock;
    auto now_ms = [] {
        return lwfc::Ms(std::chrono::duration_cast<std::chrono::milliseconds>(clock::now().time_since_epoch()).count());
    };
    const lwfc::Ms t0 = now_ms();

    lwfc::TrafficConfig cfg;
    cfg.record_inputs = args.record_inputs;
    lwfc::Core core(args.run, process_id(), cfg);
    std::vector<std::string> previous;
    if (!args.journal.empty()) previous = read_journal(args.journal);
    int applied = core.start(now_ms(), previous.empty() ? nullptr : &previous);
    if (applied < static_cast<int>(previous.size())) {  // cut a torn tail so later recoveries read past this restart
        std::FILE* rewrite = std::fopen(args.journal.c_str(), "wb");
        if (!rewrite) return 3;
        for (int i = 0; i < applied; ++i) std::fprintf(rewrite, "%s\n", previous[static_cast<std::size_t>(i)].c_str());
        std::fclose(rewrite);
    }
    std::FILE* journal = args.journal.empty() ? nullptr : std::fopen(args.journal.c_str(), "ab");
    if (!args.journal.empty() && !journal) {
        std::fprintf(stderr, "lwfc_host: cannot append to the journal\n");
        return 3;
    }
    auto persist = [&] {
        for (const auto& line : core.take_journal()) {
            if (journal) std::fprintf(journal, "%s\n", line.c_str());
            if (!args.quiet && line.find(" W ") != std::string::npos) std::printf("journal %s\n", line.c_str());
        }
        if (journal) std::fflush(journal);
    };
    std::printf("LWFC HOST STAND-IN (host process on the host monotonic clock; NOT QNX) run=%s udp_port=%d loopback_only=1 "
                "site=%s pid=%lld clock=host_steady_ms start_ms=%lld journal_lines_recovered=%d%s\n",
                args.run.c_str(), args.port, lwfc::site::site_sha256_16, process_id(), static_cast<long long>(t0), applied,
                core.traffic().recovery_error().empty() ? "" : (" recovery_stopped=" + core.traffic().recovery_error()).c_str());
    std::fflush(stdout);
    persist();

    std::map<std::string, sockaddr_in> peers;
    auto key = [](const sockaddr_in& a) { return std::to_string(ntohl(a.sin_addr.s_addr)) + ":" + std::to_string(ntohs(a.sin_port)); };
    auto send_to = [&](const std::string& frame, const sockaddr_in& to) {
        sendto(sock, frame.data(), static_cast<int>(frame.size()), 0, reinterpret_cast<const sockaddr*>(&to), sizeof to);
    };
    std::uint64_t received = 0, sent = 0;
    lwfc::Ms next_summary = t0 + 10000;
    char buf[2048];
    while (!g_stop) {
        lwfc::Ms now = now_ms();
        if (args.duration_s > 0 && now - t0 >= lwfc::Ms(args.duration_s * 1000)) break;
        fd_set rd;
        FD_ZERO(&rd);
        FD_SET(sock, &rd);
        timeval tv{0, 5000};
        int ready = select(static_cast<int>(sock) + 1, &rd, nullptr, nullptr, &tv);
        if (ready > 0 && FD_ISSET(sock, &rd)) {
            sockaddr_in from{};
#ifdef _WIN32
            int len = sizeof from;
#else
            socklen_t len = sizeof from;
#endif
            int n = static_cast<int>(recvfrom(sock, buf, sizeof buf, 0, reinterpret_cast<sockaddr*>(&from), &len));
            if (n > 0) {
                ++received;
                std::string k = key(from);
                peers[k] = from;
                auto replies = core.handle(now_ms(), std::string_view(buf, static_cast<std::size_t>(n)), k);
                persist();  // write-ahead: records first, then the replies they cover
                for (const auto& r : replies) { send_to(r, from); ++sent; }
            }
        }
        now = now_ms();
        auto status = core.poll(now);
        persist();
        for (const auto& s : status)
            for (const auto& k : core.paired_senders()) { send_to(s, peers[k]); ++sent; }
        if (!args.quiet && now >= next_summary) {
            int done = 0;
            for (const auto& o : core.traffic().orders()) done += o.state == lwfc::OrderState::DONE;
            std::printf("host-stand-in elapsed_ms=%lld rx=%llu tx=%llu dropped=%llu orders_done=%d/%zu estop=%d\n",
                        static_cast<long long>(now - t0),
                        static_cast<unsigned long long>(received), static_cast<unsigned long long>(sent),
                        static_cast<unsigned long long>(core.dropped()), done, core.traffic().orders().size(),
                        core.traffic().estopped() ? 1 : 0);
            std::fflush(stdout);
            next_summary = now + 10000;
        }
    }
    int done = 0;
    for (const auto& o : core.traffic().orders()) done += o.state == lwfc::OrderState::DONE;
    std::printf("LWFC HOST STAND-IN END run=%s elapsed_ms=%lld rx=%llu tx=%llu dropped=%llu ticks=%llu orders_done=%d/%zu\n",
                args.run.c_str(), static_cast<long long>(now_ms() - t0), static_cast<unsigned long long>(received),
                static_cast<unsigned long long>(sent), static_cast<unsigned long long>(core.dropped()),
                static_cast<unsigned long long>(core.traffic().ticks()), done, core.traffic().orders().size());
    for (const auto& kv : core.drops()) std::printf("dropped %s %llu\n", kv.first.c_str(), static_cast<unsigned long long>(kv.second));
    std::printf("%s%s", core.traffic().fleet_text(now_ms()).c_str(), core.traffic().cells_text(now_ms()).c_str());
    if (journal) std::fclose(journal);
    close_socket(sock);
#ifdef _WIN32
    WSACleanup();
#endif
    return 0;
}
