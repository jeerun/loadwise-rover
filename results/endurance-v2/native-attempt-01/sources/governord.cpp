#if defined(LOADWISE_ENDURANCE)
#include "../route_net/endurance_law.hpp"
using ServiceGovernor = loadwise::EnduranceGovernor;
using ServiceMode = loadwise::EnduranceLaw::Mode;
#elif defined(LOADWISE_ROUTE)
#include "../route_net/law.hpp"
using ServiceGovernor = loadwise::RouteGovernor;
using ServiceMode = loadwise::RouteLaw::Mode;
#else
#include "protocol.hpp"
using ServiceGovernor = loadwise::Governor;
using ServiceMode = guardianlab::Mode;
#endif
#include <chrono>
#include <cstdlib>
#include <cstring>
#include <iostream>
#include <thread>
#include <type_traits>
#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#include <winsock2.h>
#include <ws2tcpip.h>
using Socket = SOCKET;
using AddrLen = int;
constexpr Socket bad_socket = INVALID_SOCKET;
#else
#include <arpa/inet.h>
#include <fcntl.h>
#include <netinet/in.h>
#include <sys/socket.h>
#include <unistd.h>
using Socket = int;
using AddrLen = socklen_t;
constexpr Socket bad_socket = -1;
#endif
#ifdef __QNXNTO__
#include <cerrno>
#include <poll.h>
#include <sched.h>
#include <signal.h>
#include <sys/neutrino.h>
#include <sys/wait.h>
#include <time.h>
#endif

namespace {
using Clock = std::chrono::steady_clock;
using loadwise::Millis;
const auto origin = Clock::now();
Millis elapsed() { return std::chrono::duration_cast<std::chrono::milliseconds>(Clock::now() - origin).count(); }

// This frame is private to two processes forked from the same QNX binary.
// UDP payloads themselves use the platform-independent protocol in PROTOCOL.md.
struct Frame {
    sockaddr_in peer{};
    int size = 0;
    char data[loadwise::packet_size + 1]{};
};
static_assert(std::is_trivially_copyable<Frame>::value, "QNX local IPC needs a copyable frame");

bool read_frame(Socket fd, Frame& frame) {
    AddrLen len = sizeof(frame.peer);
    frame.size = static_cast<int>(recvfrom(fd, frame.data, sizeof(frame.data), 0,
        reinterpret_cast<sockaddr*>(&frame.peer), &len));
    return frame.size > 0 && frame.size <= loadwise::packet_size;
}

class Service {
    Socket fd_;
    ServiceGovernor governor_;
    sockaddr_in peer_{};
    bool paired_ = false;
    void send(const std::string& data) {
        // Nonblocking. A dropped response can never extend an actuator lease.
        sendto(fd_, data.data(), static_cast<int>(data.size()), 0,
               reinterpret_cast<const sockaddr*>(&peer_), sizeof(peer_));
    }
public:
    Service(Socket fd, std::string run, ServiceMode mode) : fd_(fd), governor_(std::move(run), mode) {}
    void ingest(const Frame& f) {
        if (f.size <= 0 || f.size > loadwise::packet_size) return;
        for (int i = 0; i < f.size; ++i) if (f.data[i] < 32 || f.data[i] > 126) return;
        const std::string data(f.data, static_cast<size_t>(f.size));
        if (!paired_) {
            if (!governor_.hello(data)) return;
            peer_ = f.peer;
            paired_ = true;
        } else if (peer_.sin_addr.s_addr == f.peer.sin_addr.s_addr && peer_.sin_port == f.peer.sin_port)
            governor_.receive(data, elapsed());
    }
    void decide() {
        if (!paired_) return;
        const auto now = elapsed();
        send(governor_.command(now));
        send(governor_.probe(now));
    }
};

#ifdef __QNXNTO__
constexpr unsigned char receiver_ready = 'R';
constexpr auto receiver_startup_timeout = std::chrono::seconds(2);

// On shutdown the parent is exiting; kill a still-owned child even if a startup
// error occurred before the child entered its normal getppid()/poll loop.
class ReceiverChild {
    pid_t pid_;
public:
    explicit ReceiverChild(pid_t pid) : pid_(pid) {}
    ~ReceiverChild() {
        if (pid_ <= 0) return;
        int status;
        pid_t result;
        do { result = waitpid(pid_, &status, WNOHANG); } while (result == -1 && errno == EINTR);
        if (result == 0) kill(pid_, SIGKILL);
    }
    void check_alive() {
        int status;
        const auto result = waitpid(pid_, &status, WNOHANG);
        if (result == 0 || (result == -1 && errno == EINTR)) return;
        if (result == -1) {
            if (errno == ECHILD) pid_ = -1;
            throw std::runtime_error("receiver waitpid failed");
        }
        pid_ = -1;  // Already reaped; never signal a recycled PID.
        if (WIFEXITED(status)) throw std::runtime_error("receiver exited " + std::to_string(WEXITSTATUS(status)));
        throw std::runtime_error("receiver terminated by signal " + std::to_string(WTERMSIG(status)));
    }
};

void set_priority(int priority) {
    sched_param param{};
    param.sched_priority = priority;
    if (sched_setscheduler(0, SCHED_RR, &param) == -1) throw std::runtime_error("sched_setscheduler failed");
}
int receive_child(Socket fd, pid_t parent, int chid) {
#ifdef LOADWISE_TEST_RECEIVER_STARTUP_EXIT
    return 23;  // Only compiled into the separate regression executable.
#endif
    set_priority(9);
    const int coid = ConnectAttach(0, parent, chid, _NTO_SIDE_CHANNEL, 0);
    if (coid == -1) return 2;
    // The first successful message/reply also confirms the connection actually works.
    // Check the clock before TimerTimeout: the next kernel call must be MsgSend.
    const auto deadline = Clock::now() + receiver_startup_timeout;
    const uint64_t ns = 10000000;
    for (;;) {
        if (Clock::now() >= deadline || getppid() != parent) return 5;
        if (TimerTimeout(CLOCK_MONOTONIC, _NTO_TIMEOUT_SEND | _NTO_TIMEOUT_REPLY,
                         nullptr, &ns, nullptr) == -1) return 3;
        if (MsgSend(coid, &receiver_ready, sizeof(receiver_ready), nullptr, 0) == 0) break;
        if (errno != ETIMEDOUT && errno != EINTR) return 4;
    }
    pollfd pfd{fd, POLLIN, 0};
    while (getppid() == parent) {
        if (poll(&pfd, 1, 100) <= 0) continue;
        Frame frame;
        if (!read_frame(fd, frame)) continue;
        if (TimerTimeout(CLOCK_MONOTONIC, _NTO_TIMEOUT_SEND | _NTO_TIMEOUT_REPLY,
                         nullptr, &ns, nullptr) == -1) return 3;
        if (MsgSend(coid, &frame, sizeof(frame), nullptr, 0) == -1 &&
            errno != ETIMEDOUT && errno != EINTR) return 4;
    }
    return 0;
}
void serve(Service& service, Socket fd, int port, const std::string& run) {
    // No _NTO_CHF_UNBLOCK. A timed-out sender can leave a reply wait even
    // when the receiving process is stuck after MsgReceive (see reply_probe).
    const int chid = ChannelCreate(_NTO_CHF_FIXED_PRIORITY);
    if (chid == -1) throw std::runtime_error("ChannelCreate failed; check PUBLIC_CHANNEL ability");
    const pid_t parent = getpid();
    const auto child = fork();
    if (child == -1) throw std::runtime_error("fork failed; check FORK ability and process limits");
    if (!child) _exit(receive_child(fd, parent, chid));
    ReceiverChild receiver(child);
    set_priority(10);
    const int coid = ConnectAttach(0, 0, chid, _NTO_SIDE_CHANNEL, 0);
    if (coid == -1) throw std::runtime_error("timer ConnectAttach failed");
    sigevent ev{};
    SIGEV_PULSE_INIT(&ev, coid, 10, _PULSE_CODE_MINAVAIL, 0);
    timer_t timer{};
    if (timer_create(CLOCK_MONOTONIC, &ev, &timer) == -1) throw std::runtime_error("timer_create failed");
    itimerspec interval{};
    interval.it_interval.tv_nsec = loadwise::period_ms * 1000000;
    interval.it_value = interval.it_interval;
    if (timer_settime(timer, 0, &interval, nullptr) == -1) throw std::runtime_error("timer_settime failed");
    const auto deadline = Clock::now() + receiver_startup_timeout;
    bool ready = false;
    for (;;) {
        unsigned char bytes[std::max(sizeof(Frame), sizeof(struct _pulse))]{};
        struct _msg_info info{};
        const auto rc = MsgReceive(chid, bytes, sizeof(bytes), &info);
        if (rc == -1) {
            if (errno == EINTR) continue;
            throw std::runtime_error("MsgReceive failed");
        }
        if (rc == 0) {
            struct _pulse pulse{};
            std::memcpy(&pulse, bytes, sizeof(pulse));
            if (pulse.code != _PULSE_CODE_MINAVAIL) continue;
            receiver.check_alive();
            if (ready) service.decide();
            else if (Clock::now() >= deadline) throw std::runtime_error("receiver startup timeout");
        } else {
            if (info.pid == child && info.srcmsglen == 1 && info.msglen == 1 && bytes[0] == receiver_ready) {
                if (MsgReply(rc, 0, nullptr, 0) == 0 && !ready) {
                    ready = true;
                    std::cout << "READY " << port << " " << run << " qnx-pulse governor=" << parent
                              << " receiver=" << child << std::endl;
                }
                continue;
            }
            const auto length = static_cast<ssize_t>(sizeof(Frame));
            const bool ours = ready && info.pid == child && info.srcmsglen == length && info.msglen == length;
            if (ours) {
                Frame frame;
                std::memcpy(&frame, bytes, sizeof(frame));
                service.ingest(frame);
            }
            // ESRCH after a timeout is harmless. Late states also have a bounded probe age.
            if (ours) MsgReply(rc, 0, nullptr, 0);
            else MsgError(rc, EINVAL);
        }
    }
}
#else
void serve(Service& service, Socket fd, int port, const std::string& run) {
    std::cout << "READY " << port << " " << run << " host-poll" << std::endl;
    auto next = Clock::now();
    for (;;) {
        for (int i = 0; i < 8; ++i) {
            Frame frame;
            if (!read_frame(fd, frame)) break;
            service.ingest(frame);
        }
        service.decide();
        next += std::chrono::milliseconds(loadwise::period_ms);
        if (next <= Clock::now()) next = Clock::now() + std::chrono::milliseconds(loadwise::period_ms);
        std::this_thread::sleep_until(next);
    }
}
#endif
} // namespace

int main(int argc, char** argv) try {
    if (argc != 5) throw std::runtime_error("usage: governor-service BIND_IPV4 PORT RUN_ID POLICY");
    std::string run = argv[3], mode = argv[4], port_arg = argv[2];
    if (run.empty() || run.size() > 30 || run.find_first_not_of(
        "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-") != std::string::npos)
        throw std::runtime_error("invalid run ID");
#ifdef LOADWISE_ROUTE
    if (mode != "adaptive" && mode != "conservative" && mode != "nominal") throw std::runtime_error("invalid policy");
    const ServiceMode selected = mode;
#else
    if (mode != "adaptive" && mode != "conservative") throw std::runtime_error("invalid policy");
    const ServiceMode selected = mode == "adaptive" ? guardianlab::Mode::Adaptive : guardianlab::Mode::Conservative;
#endif
    size_t end = 0;
    const int port = std::stoi(port_arg, &end);
    if (end != port_arg.size() || port < 0 || port > 65535) throw std::runtime_error("invalid port");
#ifdef _WIN32
    WSADATA wsa{};
    if (WSAStartup(MAKEWORD(2, 2), &wsa)) throw std::runtime_error("WSAStartup failed");
#endif
    const Socket fd = socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP);
    if (fd == bad_socket) throw std::runtime_error("UDP socket failed");
#ifdef _WIN32
    u_long nonblock = 1;
    if (ioctlsocket(fd, FIONBIO, &nonblock)) throw std::runtime_error("FIONBIO failed");
#else
    if (fcntl(fd, F_SETFL, O_NONBLOCK) == -1) throw std::runtime_error("nonblocking mode failed");
#endif
    sockaddr_in addr{};
    addr.sin_family = AF_INET;
    addr.sin_port = htons(static_cast<unsigned short>(port));
    if (inet_pton(AF_INET, argv[1], &addr.sin_addr) != 1) throw std::runtime_error("invalid IPv4 bind address");
    if (bind(fd, reinterpret_cast<sockaddr*>(&addr), sizeof(addr)) != 0) throw std::runtime_error("bind failed");
    AddrLen len = sizeof(addr);
    if (getsockname(fd, reinterpret_cast<sockaddr*>(&addr), &len)) throw std::runtime_error("getsockname failed");
    Service service(fd, run, selected);
    serve(service, fd, ntohs(addr.sin_port), run);
    return 0;
} catch (const std::exception& ex) {
    std::cerr << "governord: " << ex.what() << '\n';
    return 1;
}
