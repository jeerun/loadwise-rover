// lwfc_gw: the only networked LWFC process (spawned by lwfc_super at SCHED_RR 15).
//
//   lwfc_gw --run-id <id> [--bind <ipv4>] [--port 47210] [-U uid[:gid]] [--no-lockdown]
//
// It binds one UDP socket, then locks its memory, gives up root (with -U) and locks its abilities. Every datagram is
// checked by include/lwfc/qnx/gateway.hpp (framing, run, site, pairing, per-sender sequence; a bad frame is dropped
// and counted by reason). An accepted VOBS or OP goes to lwfc_traffic and a COBS to lwfc_cell_<cell>, each by MsgSend
// under TimerTimeout(10 ms); the owner's reply comes back as ROUTE/VCMD, CCMD or OPACK with the request's seq.
// The gateway never makes a permit itself: when an owner times out, refuses or is gone, nothing is sent and the
// plant's lease runs out (the plant brakes). After a timeout the gateway skips that owner for 50 ms so one stalled
// process cannot hold up the frames of the others. Once a second it asks lwfc_traffic for STATUS and sends it to the
// paired plant. One plant is paired per run (proto::Pairing): a HELLO from another sender is dropped as FOREIGN_SENDER
// while the paired plant is heard from, and a plant that comes back on a new socket pairs again after 2 s of silence.
// Only the paired plant's address is kept.
//
// Each STATS and STOP line is followed by a LATENCY line: the guest-side handling time of answered requests, from
// recvfrom() to the last sendto() of the reply (VOBS -> VCMD and COBS -> CCMD), on ClockCycles().
//
// stdout: LWFC1 GW <guest_ms> <READY|OWNER_LOST|OWNER_BACK|STATS|LATENCY|ERROR|STOP> lwfc_gw <pid> <detail>
// slog2:  buffer set "lwfc", buffer "gw". Peer addresses are never printed or logged.
#include "lwfc/qnx/gateway.hpp"
#include "lwfc/qnx/qnx.hpp"

#include <string>

#include <arpa/inet.h>
#include <netinet/in.h>
#include <poll.h>
#include <sys/socket.h>

namespace {
using namespace lwfc;

constexpr Ms kStatusEveryMs = 1000;
constexpr Ms kStatsEveryMs = 10000;
constexpr Ms kBackoffMs = 50;
const char* const kName = "lwfc_gw";

struct Args {
    std::string run, bind = "0.0.0.0";
    int port = 47210;
    bool lockdown = true;
    qnx::User user;
};

bool parse_args(int argc, char** argv, Args& a) {
    for (int i = 1; i < argc; ++i) {
        std::string k = argv[i];
        const char* v = i + 1 < argc ? argv[i + 1] : nullptr;
        if (k == "--run-id" && v) { a.run = v; ++i; }
        else if (k == "--bind" && v) { a.bind = v; ++i; }
        else if (k == "--port" && v) {
            char* end = nullptr;
            long p = std::strtol(v, &end, 10);
            if (*end || p <= 0 || p > 65535) return false;
            a.port = int(p);
            ++i;
        } else if (k == "-U" && v) { if (!qnx::parse_user(v, a.user)) return false; ++i; }
        else if (k == "--no-lockdown") a.lockdown = false;
        else return false;
    }
    return proto::detail::ident(a.run, 64);
}

// One owner process behind a name, with its back-off window after a timeout.
struct Owner {
    qnx::Client client;
    ipc::IpcStats* stats;
    const char* label;
    Ms suspended_until = 0;
    bool lost = false;
    Owner(const std::string& name, ipc::IpcStats* s, const char* l, pid_t parent) : client(name), stats(s), label(l) {
        client.sibling_of(parent);  // only a server that lwfc_super spawned is an owner
    }
};

}  // namespace

int main(int argc, char** argv) {
    Args args;
    if (!parse_args(argc, argv, args)) {
        std::fprintf(stderr, "usage: lwfc_gw --run-id <id> [--bind <ipv4>] [--port 47210] [-U uid[:gid]] [--no-lockdown]\n");
        return 2;
    }
    const pid_t self = getpid();
    const qnx::ParentWatch parent;
    qnx::stop_on_signals();
    qnx::open_log("gw");
    qnx::Cycles cycles;

    int fd = socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP);
    if (fd == -1) {
        qnx::say("GW", "ERROR", kName, self, "socket,errno=%d", errno);
        return 3;
    }
    if (fcntl(fd, F_SETFL, O_NONBLOCK) == -1) {
        qnx::say("GW", "ERROR", kName, self, "nonblocking,errno=%d", errno);
        return 3;
    }
    sockaddr_in addr{};
    addr.sin_family = AF_INET;
    addr.sin_port = htons(std::uint16_t(args.port));
    if (inet_pton(AF_INET, args.bind.c_str(), &addr.sin_addr) != 1) {
        qnx::say("GW", "ERROR", kName, self, "bad_bind_address");
        return 2;
    }
    const bool any = addr.sin_addr.s_addr == htonl(INADDR_ANY);
    if (bind(fd, reinterpret_cast<sockaddr*>(&addr), sizeof addr) != 0) {
        qnx::say("GW", "ERROR", kName, self, "bind,port=%d,errno=%d", args.port, errno);
        return 3;
    }
    const int mlock_rc = qnx::lock_memory();  // a documented no-op in QNX 8.0
    const qnx::Abilities abilities = qnx::lock_abilities(args.user, args.lockdown);
    if (abilities == qnx::Abilities::FAILED && args.user.uid != 0) {  // never continue as root after -U failed
        qnx::say("GW", "ERROR", kName, self, "drop_root,errno=%d", errno);
        return 3;
    }
    qnx::say("GW", "READY", kName, self,
             "sched=%s,udp_port=%d,bind=%s,run=%s,owner_timeout_ms=10,mlockall_rc=%d,abilities=%s,uid=%u",
             qnx::sched_text().c_str(), args.port, any ? "any" : "one_interface", args.run.c_str(), mlock_rc,
             qnx::abilities_name(abilities), unsigned(getuid()));
    LWFC_NOTE(SLOG2_INFO, "lwfc_gw %d ready (%s) on UDP port %d, uid %u", int(self), qnx::sched_text().c_str(), args.port,
              unsigned(getuid()));

    ipc::Gateway gw(args.run, self);
    ipc::IpcStats to_traffic, to_cells;
    Owner traffic(ipc::kTrafficName, &to_traffic, "lwfc_traffic", parent.parent());
    Owner door(ipc::cell_service_name(kDoor), &to_cells, "lwfc_cell.door_f", parent.parent());
    Owner lift(ipc::cell_service_name(kLift), &to_cells, "lwfc_cell.lift_w", parent.parent());
    Owner conveyor(ipc::cell_service_name(kConveyor), &to_cells, "lwfc_cell.conveyor_b", parent.parent());
    Owner* cells[C] = {&door, &lift, &conveyor};
    std::string plant_key;                     // the paired plant's address key and address (one plant per run)
    sockaddr_in plant_addr{};
    std::uint64_t rx = 0, tx = 0, tx_failed = 0, suppressed = 0;
    // Guest-side handling time of an answered request, from recvfrom() returning to the last sendto() of its reply,
    // on ClockCycles(). Only requests that got a reply are counted; a timed-out owner sends nothing (the lease runs out).
    ipc::LatencyStats vobs_to_vcmd, cobs_to_ccmd;

    auto send_to = [&](const std::string& frame, const sockaddr_in& to) -> bool {
        if (frame.empty()) return false;
        if (sendto(fd, frame.data(), frame.size(), 0, reinterpret_cast<const sockaddr*>(&to), sizeof to) == ssize_t(frame.size())) {
            ++tx;
            return true;
        }
        ++tx_failed;
        return false;
    };
    // MsgSend to an owner; on failure the frame is dropped and counted, and nothing is answered.
    auto ask = [&](Owner& o, const void* m, std::size_t n, void* r, std::size_t rn) -> bool {
        Ms now = qnx::mono_ms();
        if (now < o.suspended_until) {
            ++suppressed;
            gw.lost("OWNER_BACKOFF");
            return false;
        }
        int e = o.client.send(m, n, r, rn, ipc::kControlTimeoutNs, *o.stats, cycles);
        if (!e) {
            if (o.lost) {
                o.lost = false;
                qnx::say("GW", "OWNER_BACK", kName, self, "owner=%s,pid=%d", o.label, int(o.client.server_pid()));
            }
            return true;
        }
        if (e == ETIMEDOUT) {
            o.suspended_until = qnx::mono_ms() + kBackoffMs;
            gw.lost("OWNER_TIMEOUT");
        } else if (e == EPERM || e == EINVAL || e == EBADMSG || e == ENOSYS) {
            gw.lost("OWNER_REFUSED");
        } else {
            gw.lost("OWNER_UNAVAILABLE");
        }
        if (!o.lost) {
            o.lost = true;
            qnx::say("GW", "OWNER_LOST", kName, self, "owner=%s,errno=%d,untrusted=%llu", o.label, e,
                     (unsigned long long)o.client.untrusted());
            LWFC_NOTE(SLOG2_WARNING, "%s did not answer (errno %d): its frames get no reply until it does", o.label, e);
        }
        return false;
    };
    auto stats_line = [&](const char* event) {
        ipc::IpcSummary t = to_traffic.summary(), c = to_cells.summary();
        ipc::LatencySummary v = vobs_to_vcmd.summary(), k = cobs_to_ccmd.summary();
        std::string reasons;
        for (const auto& kv : gw.drops()) reasons += (reasons.empty() ? "" : ",") + ("drop_" + kv.first) + "=" + std::to_string(kv.second);
        qnx::say("GW", event, kName, self,
                 "rx=%llu,tx=%llu,tx_failed=%llu,paired=%zu,dropped=%llu,to_traffic_sent=%llu,to_traffic_timeouts=%llu,"
                 "to_traffic_p50_us=%u,to_traffic_p95_us=%u,to_traffic_max_us=%u,to_cells_sent=%llu,to_cells_timeouts=%llu,"
                 "to_cells_p50_us=%u,to_cells_p95_us=%u,to_cells_max_us=%u,takeovers=%llu,say_dropped=%llu%s%s",
                 (unsigned long long)rx, (unsigned long long)tx, (unsigned long long)tx_failed, gw.paired_senders().size(),
                 (unsigned long long)gw.dropped(), (unsigned long long)t.sent, (unsigned long long)t.timeouts, t.p50_us, t.p95_us,
                 t.max_us, (unsigned long long)c.sent, (unsigned long long)c.timeouts, c.p50_us, c.p95_us, c.max_us,
                 (unsigned long long)gw.pairing().takeovers(), (unsigned long long)qnx::g_say_dropped.load(),
                 reasons.empty() ? "" : ",", reasons.c_str());
        // A separate line: STATS is close to say()'s 512-byte detail limit. Cumulative since READY.
        qnx::say("GW", "LATENCY", kName, self,
                 "vobs_to_vcmd_n=%llu,vobs_to_vcmd_p50_us=%u,vobs_to_vcmd_p95_us=%u,vobs_to_vcmd_p99_us=%u,"
                 "vobs_to_vcmd_max_us=%u,cobs_to_ccmd_n=%llu,cobs_to_ccmd_p50_us=%u,cobs_to_ccmd_p95_us=%u,"
                 "cobs_to_ccmd_p99_us=%u,cobs_to_ccmd_max_us=%u",
                 (unsigned long long)v.count, v.p50_us, v.p95_us, v.p99_us, v.max_us,
                 (unsigned long long)k.count, k.p50_us, k.p95_us, k.p99_us, k.max_us);
    };

    Ms next_status = qnx::mono_ms() + kStatusEveryMs, next_stats = qnx::mono_ms() + kStatsEveryMs;
    char data[2048];
    while (!qnx::g_stop) {
        Ms now = qnx::mono_ms();
        if (now >= next_status) {
            next_status = now + kStatusEveryMs;
            ipc::StatusMsg m = ipc::make<ipc::StatusMsg>(ipc::kStatus);
            m.paired = int(gw.paired_senders().size());
            m.rx = rx;
            m.tx = tx;
            m.dropped = gw.dropped();
            m.sends_suppressed = suppressed;
            m.to_traffic = to_traffic.summary();
            m.to_cells = to_cells.summary();
            ipc::StatusReply r{};
            if (ask(traffic, &m, sizeof m, &r, sizeof r)) {
                if (!plant_key.empty() && plant_key == gw.pairing().paired()) send_to(gw.status_frame(r), plant_addr);
            }
        }
        if (now >= next_stats) {
            stats_line("STATS");
            next_stats = now + kStatsEveryMs;
        }
        if (parent.gone()) {
            qnx::say("GW", "ORPHANED", kName, self, "parent=%d", int(parent.parent()));
            break;
        }
        pollfd pfd{fd, POLLIN, 0};
        int wait = int(std::max<Ms>(0, std::min<Ms>(next_status - qnx::mono_ms(), kStatusEveryMs)));
        int ready = poll(&pfd, 1, wait);
        if (ready < 0) {
            if (errno == EINTR) continue;
            qnx::say("GW", "ERROR", kName, self, "poll,errno=%d", errno);
            break;
        }
        if (ready == 0 || !(pfd.revents & POLLIN)) continue;
        for (int burst = 0; burst < 64; ++burst) {
            sockaddr_in from{};
            socklen_t len = sizeof from;
            ssize_t n = recvfrom(fd, data, sizeof data, 0, reinterpret_cast<sockaddr*>(&from), &len);
            if (n <= 0) break;  // EAGAIN: drained
            const std::uint64_t received = qnx::Cycles::now();
            auto handled = [&](ipc::LatencyStats& s) { s.add(cycles.ns(qnx::Cycles::now() - received)); };
            ++rx;
            std::string key = std::to_string(ntohl(from.sin_addr.s_addr)) + ":" + std::to_string(ntohs(from.sin_port));
            ipc::Gateway::Work w = gw.accept(qnx::mono_ms(), std::string_view(data, std::size_t(n)), key);
            if (w.action == ipc::Gateway::Action::NONE) continue;
            if (key == gw.pairing().paired()) {
                plant_key = key;
                plant_addr = from;
            }
            switch (w.action) {
            case ipc::Gateway::Action::REPLY:
                send_to(w.reply, from);
                break;
            case ipc::Gateway::Action::VEHICLE: {
                ipc::VehObsReply r{};
                if (ask(traffic, &w.vobs, sizeof w.vobs, &r, sizeof r)) {
                    bool sent = false;
                    for (const auto& frame : gw.vehicle_reply(qnx::mono_ms(), w, r)) sent = send_to(frame, from) || sent;
                    if (sent) handled(vobs_to_vcmd);
                }
                break;
            }
            case ipc::Gateway::Action::CELL: {
                ipc::CellObsReply r{};
                if (ask(*cells[w.cell], &w.cobs, sizeof w.cobs, &r, sizeof r) && send_to(gw.cell_reply(w, r), from))
                    handled(cobs_to_ccmd);
                break;
            }
            case ipc::Gateway::Action::OP: {
                ipc::OpReply r{};
                if (ask(traffic, &w.op, sizeof w.op, &r, sizeof r)) send_to(gw.op_reply(w, r), from);
                break;
            }
            default:
                break;
            }
        }
    }
    stats_line("STOP");
    LWFC_NOTE(SLOG2_INFO, "lwfc_gw %d stopping after %llu datagrams", int(self), (unsigned long long)rx);
    close(fd);
    return 0;
}
