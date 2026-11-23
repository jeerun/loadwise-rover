// Native integration fixture. Use the same channel flags and blocking states as governord.
#include <sys/neutrino.h>
#include <sys/wait.h>
#include <signal.h>
#include <time.h>
#include <unistd.h>
#include <cerrno>
#include <chrono>
#include <cstdint>
#include <cstdio>

int main() {
    int ready[2];
    if (pipe(ready) == -1) return 2;
    const auto server = fork();
    if (server == -1) return 2;
    if (server == 0) {
        close(ready[0]);
        const int chid = ChannelCreate(_NTO_CHF_FIXED_PRIORITY);
        if (write(ready[1], &chid, sizeof(chid)) != sizeof(chid) || chid == -1) _exit(3);
        // A real server stalls AFTER receive, without processing unblock pulses
        // or replying. Its eventual exit bounds the fixture even on failure.
        alarm(3);
        char bytes[64]{};
        if (MsgReceive(chid, bytes, sizeof(bytes), nullptr) <= 0) _exit(4);
        if (write(ready[1], "R", 1) != 1) _exit(5);
        for (;;) pause();
    }
    close(ready[1]);
    int chid = -1;
    if (read(ready[0], &chid, sizeof(chid)) != sizeof(chid) || chid == -1) return 2;
    const int coid = ConnectAttach(0, server, chid, _NTO_SIDE_CHANNEL, 0);
    if (coid == -1) return 2;
    constexpr uint64_t timeout_ns = 100000000;
    const auto start = std::chrono::steady_clock::now();
    if (TimerTimeout(CLOCK_MONOTONIC, _NTO_TIMEOUT_SEND | _NTO_TIMEOUT_REPLY,
                     nullptr, &timeout_ns, nullptr) == -1) return 2;
    const int rc = MsgSend(coid, "R", 1, nullptr, 0);
    const int error = errno;
    const auto ms = std::chrono::duration_cast<std::chrono::milliseconds>(
        std::chrono::steady_clock::now() - start).count();
    char received = 0;
    const bool witnessed = read(ready[0], &received, 1) == 1 && received == 'R';
    kill(server, SIGKILL);
    waitpid(server, nullptr, 0);
    std::printf("received_before_stall=%d send_rc=%d errno=%d ETIMEDOUT=%d elapsed_ms=%lld\n",
                witnessed, rc, error, ETIMEDOUT, static_cast<long long>(ms));
    return witnessed && rc == -1 && error == ETIMEDOUT && ms >= 80 && ms <= 500 ? 0 : 1;
}
