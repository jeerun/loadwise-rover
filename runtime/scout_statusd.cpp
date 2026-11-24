// scout_statusd: a QNX resource manager that serves the scout governor's last decision.
//
//   cat /dev/loadwise/scout                                               text for a person
//   devctl(fd, DCMD_LOADWISE_SCOUT_STATUS, &report, sizeof(report), 0)    one StatusReport for a program
//
// It maps the governor's status block read-only and never sends a message to the governor. The
// governor therefore cannot be blocked, delayed or altered through this process, and ending this
// process leaves control untouched. Its thread serves each request at the priority of the client
// that sent it, so a low-priority reader cannot make it compete with the control path.
//
//   scout_statusd [-U uid[:gid]] [-p path]
//       -U   after the path is attached, continue as this user
//       -p   attach this path instead; used to test that a security policy refuses any other path
#include "loadwise/scout_balance.hpp"
#include "loadwise/scout_status.hpp"

#include <cerrno>
#include <csignal>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fcntl.h>
#include <unistd.h>

#include <sys/mman.h>
#include <sys/neutrino.h>
#include <sys/slog2.h>
#include <sys/stat.h>
#include <sys/syspage.h>

// Each open file keeps the text it began to read, so one reader never sees two decisions spliced together.
// iofunc.h has to come first: it hands this type to the resource manager layer.
struct Reader;
#define IOFUNC_OCB_T struct Reader
#include <sys/iofunc.h>
#include <sys/dispatch.h>

struct Reader {
    iofunc_ocb_t ocb;   // The iofunc layer works on this first member.
    int length;
    char text[1024];
};

namespace {
using namespace loadwise::scout;

const StatusBlock* block = nullptr;
std::uint64_t served = 0;
slog2_buffer_t event_log = nullptr;
volatile std::sig_atomic_t stopping = 0;

#define NOTE(severity, ...) do { if (event_log != nullptr) slog2f(event_log, 0, severity, __VA_ARGS__); } while (0)

// The governor creates the block when it starts. Until then there is nothing to map.
void map_block() {
    if (block != nullptr) return;
    const int fd = shm_open(status_object, O_RDONLY, 0);
    if (fd == -1) return;
    void* memory = mmap(nullptr, sizeof(StatusBlock), PROT_READ, MAP_SHARED, fd, 0);
    close(fd);
    if (memory != MAP_FAILED) block = static_cast<const StatusBlock*>(memory);
}

StatusReport observe() {
    StatusReport report{};
    report.served = ++served;
    map_block();
    if (block == nullptr) return report;
    if (!snapshot(*block, report.status)) {
        report.state = 2;
        return report;
    }
    if (report.status.magic != status_magic || report.status.size != sizeof(Status)) {
        report.status = Status{};
        return report;
    }
    report.state = 1;
    const pid_t governor = report.status.governor_pid;
    // The governor clears its claim when it ends. A signal probe covers a governor that was killed.
    report.governor_running = block->owner.load() == governor && (kill(governor, 0) == 0 || errno == EPERM) ? 1 : 0;
    if (report.status.cycles_per_s != 0) {
        const std::uint64_t cycles = ClockCycles() - report.status.published_cycles;
        report.age_ns = static_cast<std::uint64_t>(static_cast<double>(cycles) * 1e9 / static_cast<double>(report.status.cycles_per_s));
    }
    return report;
}

int describe(char* text, std::size_t size) {
    const StatusReport report = observe();
    const Status& s = report.status;
    int length = 0;
    if (report.state == 0) {
        length = std::snprintf(text, size, "loadwise scout governor\nstate          no governor has published on this target\n");
    } else if (report.state == 2) {
        length = std::snprintf(text, size, "loadwise scout governor\nstate          the governor was inside a write: no consistent copy this time\n");
    } else {
        const char* policy = s.lever_policy == 1 ? "levers" : s.lever_policy == 0 ? "wheels only" : "not configured";
        const char* phase = s.phase >= 0 && s.phase <= static_cast<int>(Phase::recovered) ? phase_name(static_cast<Phase>(s.phase)) : "unknown";
        length = std::snprintf(text, size,
            "loadwise scout governor\n"
            "state          %s\n"
            "governor       process %d, intake %d\n"
            "policy         %s\n"
            "decisions      %llu\n"
            "tick           %llu\n"
            "phase          %s\n"
            "sample time    %.3f s\n"
            "pitch          %+.4f rad\n"
            "wheel torque   %+.6f N m\n"
            "lever hinge    %+.6f rad\n"
            "anchor         %+.6f m\n"
            "published      %.6f s ago\n",
            report.governor_running ? "governing" : "stopped, last decision kept", s.governor_pid, s.intake_pid, policy,
            static_cast<unsigned long long>(s.decisions), static_cast<unsigned long long>(s.tick), phase, s.sample_time_s,
            s.pitch_rad, s.wheel_torque_nm, s.hinge_target_rad, s.anchor_m, static_cast<double>(report.age_ns) / 1e9);
    }
    if (length < 0) return 0;
    return length < static_cast<int>(size) ? length : static_cast<int>(size) - 1;
}

Reader* reader_calloc(resmgr_context_t*, IOFUNC_ATTR_T*) {
    return static_cast<Reader*>(std::calloc(1, sizeof(Reader)));
}

void reader_free(Reader* reader) {
    std::free(reader);
}

int io_read(resmgr_context_t* ctp, io_read_t* msg, Reader* reader) {
    const int status = iofunc_read_verify(ctp, msg, &reader->ocb, nullptr);
    if (status != EOK) return status;
    if ((msg->i.xtype & _IO_XTYPE_MASK) != _IO_XTYPE_NONE) return ENOSYS;
    // A read from the start takes a fresh copy. Later reads of the same open file continue that copy.
    if (reader->ocb.offset == 0) reader->length = describe(reader->text, sizeof(reader->text));
    const std::size_t offset = reader->ocb.offset < 0 ? 0 : static_cast<std::size_t>(reader->ocb.offset);
    const std::size_t length = static_cast<std::size_t>(reader->length);
    std::size_t count = offset < length ? length - offset : 0;
    if (count > msg->i.nbytes) count = msg->i.nbytes;
    _IO_SET_READ_NBYTES(ctp, count);
    if (count == 0) return _RESMGR_NPARTS(0);
    reader->ocb.offset += static_cast<off_t>(count);
    SETIOV(ctp->iov, reader->text + offset, count);
    return _RESMGR_NPARTS(1);
}

int io_devctl(resmgr_context_t* ctp, io_devctl_t* msg, Reader* reader) {
    const int status = iofunc_devctl_default(ctp, msg, &reader->ocb);
    if (status != _RESMGR_DEFAULT) return status;
    if (msg->i.dcmd != DCMD_LOADWISE_SCOUT_STATUS) return ENOTTY;
    if (msg->i.nbytes < sizeof(StatusReport)) return EINVAL;
    const StatusReport report = observe();
    std::memset(&msg->o, 0, sizeof(msg->o));
    msg->o.nbytes = sizeof(report);
    std::memcpy(_DEVCTL_DATA(msg->o), &report, sizeof(report));
    return _RESMGR_PTR(ctp, &msg->o, sizeof(msg->o) + sizeof(report));
}

void stop(int) {
    stopping = 1;
}

bool parse_user(const char* text, uid_t& uid, gid_t& gid) {
    char* end = nullptr;
    const unsigned long user = std::strtoul(text, &end, 10);
    if (end == text || user == 0 || user > 60000) return false;
    unsigned long group = user;
    if (*end == ':') {
        const char* start = end + 1;
        group = std::strtoul(start, &end, 10);
        if (end == start || group == 0 || group > 60000) return false;
    }
    if (*end != '\0') return false;
    uid = static_cast<uid_t>(user);
    gid = static_cast<gid_t>(group);
    return true;
}

}  // namespace

int main(int argc, char** argv) {
    uid_t uid = 0;
    gid_t gid = 0;
    const char* path = status_path;
    for (int i = 1; i < argc; i += 2) {
        if (i + 1 >= argc) return 2;
        if (std::strcmp(argv[i], "-U") == 0 && uid == 0) {
            if (!parse_user(argv[i + 1], uid, gid)) return 2;
        } else if (std::strcmp(argv[i], "-p") == 0 && path == status_path && argv[i + 1][0] == '/') {
            path = argv[i + 1];   // For policy tests: a security policy names the one path this server may attach.
        } else {
            return 2;
        }
    }
    slog2_buffer_set_config_t log{};
    log.buffer_set_name = "loadwise_status";
    log.num_buffers = 1;
    log.verbosity_level = SLOG2_INFO;
    log.buffer_config[0].buffer_name = "events";
    log.buffer_config[0].num_pages = 2;
    if (slog2_register(&log, &event_log, 0) == -1) event_log = nullptr;

    dispatch_t* dispatch = dispatch_create();
    if (dispatch == nullptr) return 1;
    static resmgr_connect_funcs_t connect_funcs;
    static resmgr_io_funcs_t io_funcs;
    iofunc_func_init(_RESMGR_CONNECT_NFUNCS, &connect_funcs, _RESMGR_IO_NFUNCS, &io_funcs);
    io_funcs.read = io_read;
    io_funcs.devctl = io_devctl;
    static iofunc_funcs_t reader_funcs = {_IOFUNC_NFUNCS, reader_calloc, reader_free, nullptr, nullptr, nullptr};
    static iofunc_mount_t mount{};
    mount.funcs = &reader_funcs;
    static iofunc_attr_t attr;
    iofunc_attr_init(&attr, S_IFNAM | 0444, nullptr, nullptr);
    attr.mount = &mount;
    resmgr_attr_t resmgr{};
    resmgr.nparts_max = 1;
    resmgr.msg_max_size = 2048;
    const int id = resmgr_attach(dispatch, &resmgr, path, _FTYPE_ANY, 0, &connect_funcs, &io_funcs, &attr);
    if (id == -1) {
        NOTE(SLOG2_ERROR, "cannot attach %s: errno %d", path, errno);
        std::fprintf(stderr, "scout_statusd: cannot attach %s: %s\n", path, std::strerror(errno));
        return 1;
    }
    map_block();
    if (uid != 0) {
        // The path is attached and needs no privilege from here on. The status block is world-readable.
        if (setgid(gid) == -1 || setuid(uid) == -1) {
            NOTE(SLOG2_ERROR, "cannot continue as user %u: errno %d", static_cast<unsigned>(uid), errno);
            return 1;
        }
    }
    NOTE(SLOG2_INFO, "process %d serves %s as user %u", static_cast<int>(getpid()), path, static_cast<unsigned>(getuid()));

    struct sigaction action{};
    action.sa_handler = stop;
    sigaction(SIGTERM, &action, nullptr);
    sigaction(SIGINT, &action, nullptr);
    dispatch_context_t* context = dispatch_context_alloc(dispatch);
    if (context == nullptr) return 1;
    while (!stopping) {
        dispatch_context_t* next = dispatch_block(context);
        if (next == nullptr) {
            if (errno == EINTR) continue;
            break;
        }
        context = next;
        dispatch_handler(context);
    }
    resmgr_detach(dispatch, id, 0);
    NOTE(SLOG2_INFO, "process %d detached after %llu status requests", static_cast<int>(getpid()), static_cast<unsigned long long>(served));
    return 0;
}
