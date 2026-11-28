// lwfc_statusd: the LWFC resource manager (spawned by lwfc_super with a low base priority; its channel has no fixed
// priority, so every request is served at the priority of the client that sent it).
//
//   lwfc_statusd --run-id <id> [-U uid[:gid]] [--no-lockdown]
//
//   cat /dev/lwfc/fleet      vehicles: node, edge, permit, reason, route version, order, load, leased zones
//   cat /dev/lwfc/cells      cell demands and reported states, cell processes, period and IPC statistics, journal
//   cat /dev/lwfc/orders     order book
//   echo 'ESTOP' > /dev/lwfc/control
//       write-only (mode 0200, owner root); one operator line per line of text:
//       ORDER <id> <from_station> <to_station> <case|pallet|none> | CLOSE <edge> | OPEN <edge> | ESTOP | RESUME
//
// Reads take a fresh text from lwfc_traffic at offset 0 of each open file (later reads of the same open continue that
// copy); writes are parsed here with the same parser as OP frames and forwarded to lwfc_traffic. Every MsgSend is
// bounded by TimerTimeout(50 ms). A rejected or malformed line fails the write with EINVAL; an unreachable
// lwfc_traffic fails it with EAGAIN. Reasons are in slog2 and in lwfc_traffic's OP lines.
//
// stdout: LWFC1 STATUSD <guest_ms> <READY|ERROR|STOP> lwfc_statusd <pid> <detail>
// slog2:  buffer set "lwfc", buffer "statusd".
struct Reader;
#define IOFUNC_OCB_T struct Reader
#include <sys/iofunc.h>
#include <sys/dispatch.h>

#include "lwfc/qnx/msg.hpp"
#include "lwfc/qnx/qnx.hpp"

#include <cstdlib>
#include <string>
#include <vector>

#include <sys/stat.h>

struct Reader {
    iofunc_ocb_t ocb;  // the iofunc layer works on this first member
    char* text;
    int length;
};

namespace {
using namespace lwfc;

enum File { kFleet = 0, kCells, kOrders, kControl, kFiles };
constexpr const char* kPaths[kFiles] = {"/dev/lwfc/fleet", "/dev/lwfc/cells", "/dev/lwfc/orders", "/dev/lwfc/control"};
constexpr std::size_t kMaxWrite = 4096;
const char* const kName = "lwfc_statusd";

iofunc_attr_t attrs[kFiles];
qnx::Client* traffic = nullptr;
qnx::Cycles* cycles = nullptr;
ipc::IpcStats ipc_stats;
std::uint64_t reads = 0, writes = 0, lines_accepted = 0, lines_rejected = 0, unavailable = 0;

int file_of(const iofunc_attr_t* a) {
    for (int k = 0; k < kFiles; ++k)
        if (a == &attrs[k]) return k;
    return -1;
}

// A fresh copy of one text view from lwfc_traffic, or a line that says why there is none.
void fetch(Reader* reader, int which) {
    std::free(reader->text);
    reader->text = nullptr;
    reader->length = 0;
    ipc::TextMsg m = ipc::make<ipc::TextMsg>(ipc::kText);
    m.which = which;
    std::vector<char> reply(sizeof(ipc::TextReplyHeader) + ipc::kTextMax);
    int e = traffic->send(&m, sizeof m, reply.data(), reply.size(), ipc::kStatusdTimeoutNs, ipc_stats, *cycles);
    // A connection to an lwfc_traffic that has died (EBADF, ESRCH) is closed by the client; open the name once more so
    // a read right after a respawn shows the new process instead of an error.
    if (e == EBADF || e == ESRCH) e = traffic->send(&m, sizeof m, reply.data(), reply.size(), ipc::kStatusdTimeoutNs, ipc_stats, *cycles);
    std::string text;
    if (e) {
        ++unavailable;
        text = "# lwfc_traffic unavailable (errno " + std::to_string(e) + ")\n";
    } else {
        ipc::TextReplyHeader h;
        std::memcpy(&h, reply.data(), sizeof h);
        std::size_t n = h.length < 0 ? 0 : std::min<std::size_t>(std::size_t(h.length), ipc::kTextMax);
        text.assign(reply.data() + sizeof h, n);
        if (h.truncated) text += "# truncated at " + std::to_string(ipc::kTextMax) + " bytes\n";
    }
    reader->text = static_cast<char*>(std::malloc(text.size() + 1));
    if (reader->text == nullptr) return;
    std::memcpy(reader->text, text.data(), text.size());
    reader->length = int(text.size());
}

Reader* reader_calloc(resmgr_context_t*, IOFUNC_ATTR_T*) { return static_cast<Reader*>(std::calloc(1, sizeof(Reader))); }
void reader_free(Reader* reader) {
    if (reader == nullptr) return;
    std::free(reader->text);
    std::free(reader);
}

int io_read(resmgr_context_t* ctp, io_read_t* msg, Reader* reader) {
    int status = iofunc_read_verify(ctp, msg, &reader->ocb, nullptr);
    if (status != EOK) return status;
    if ((msg->i.xtype & _IO_XTYPE_MASK) != _IO_XTYPE_NONE) return ENOSYS;
    int which = file_of(reader->ocb.attr);
    if (which < 0 || which == kControl) return EBADF;  // the control file is write-only
    if (reader->ocb.offset == 0) {
        ++reads;
        fetch(reader, which == kFleet ? ipc::kTextFleet : which == kCells ? ipc::kTextCells : ipc::kTextOrders);
    }
    std::size_t offset = reader->ocb.offset < 0 ? 0 : std::size_t(reader->ocb.offset);
    std::size_t length = std::size_t(reader->length);
    std::size_t count = offset < length ? length - offset : 0;
    if (count > msg->i.nbytes) count = msg->i.nbytes;
    _IO_SET_READ_NBYTES(ctp, count);
    if (count == 0) return _RESMGR_NPARTS(0);
    reader->ocb.offset += off_t(count);
    SETIOV(ctp->iov, reader->text + offset, count);
    return _RESMGR_NPARTS(1);
}

int io_write(resmgr_context_t* ctp, io_write_t* msg, Reader* reader) {
    int status = iofunc_write_verify(ctp, msg, &reader->ocb, nullptr);
    if (status != EOK) return status;
    if ((msg->i.xtype & _IO_XTYPE_MASK) != _IO_XTYPE_NONE) return ENOSYS;
    if (file_of(reader->ocb.attr) != kControl) return EBADF;  // the views are read-only
    std::size_t nbytes = _IO_WRITE_GET_NBYTES(msg);
    // A write that claims more data than its message carries is refused, as is an oversized one.
    if (nbytes > std::size_t(ctp->info.srcmsglen) - std::size_t(ctp->offset) - sizeof(io_write_t)) return EBADMSG;
    if (nbytes > kMaxWrite) return E2BIG;
    ++writes;
    std::string data(nbytes, '\0');
    if (nbytes && resmgr_msgget(ctp, &data[0], nbytes, sizeof(msg->i)) != ssize_t(nbytes)) return EBADMSG;
    std::size_t at = 0;
    int applied = 0;
    while (at < data.size()) {
        std::size_t end = data.find('\n', at);
        if (end == std::string::npos) end = data.size();
        std::string line = data.substr(at, end - at);
        at = end + 1;
        if (line.empty()) continue;
        proto::Op op;
        proto::Error e = proto::parse_op_line(line, op);
        if (e != proto::Error::NONE) {
            ++lines_rejected;
            LWFC_NOTE(SLOG2_WARNING, "/dev/lwfc/control: malformed line (%s) after %d applied lines", proto::error_name(e), applied);
            return EINVAL;
        }
        ipc::OpMsg m = ipc::op_msg(line, ipc::kFromControlFile);
        ipc::OpReply r{};
        int s = traffic->send(&m, sizeof m, &r, sizeof r, ipc::kStatusdTimeoutNs, ipc_stats, *cycles);
        if (s == EBADF || s == ESRCH) s = traffic->send(&m, sizeof m, &r, sizeof r, ipc::kStatusdTimeoutNs, ipc_stats, *cycles);
        if (s) {
            ++unavailable;
            LWFC_NOTE(SLOG2_ERROR, "/dev/lwfc/control: lwfc_traffic unavailable (errno %d) after %d applied lines", s, applied);
            return EAGAIN;
        }
        if (!r.accepted) {
            ++lines_rejected;
            LWFC_NOTE(SLOG2_WARNING, "/dev/lwfc/control: '%s' rejected: %s", line.c_str(), ipc::get(r.reason).c_str());
            return EINVAL;
        }
        ++lines_accepted;
        ++applied;
        LWFC_NOTE(SLOG2_INFO, "/dev/lwfc/control: '%s' accepted: %s", line.c_str(), ipc::get(r.reason).c_str());
    }
    _IO_SET_WRITE_NBYTES(ctp, nbytes);
    if (nbytes) reader->ocb.attr->flags |= IOFUNC_ATTR_MTIME | IOFUNC_ATTR_CTIME;
    return _RESMGR_NPARTS(0);
}

// Once a second (a timer pulse handled by the dispatch layer): end when the supervisor that started us is gone.
const qnx::ParentWatch* parent_watch = nullptr;
int on_watch(message_context_t*, int, unsigned, void*) {
    if (parent_watch != nullptr && parent_watch->gone()) {
        qnx::say("STATUSD", "ORPHANED", kName, getpid(), "parent=%d", int(parent_watch->parent()));
        qnx::g_stop = 1;
    }
    return 0;
}

}  // namespace

int main(int argc, char** argv) {
    std::string run;
    qnx::User user;
    bool lockdown = true;
    for (int i = 1; i < argc; ++i) {
        std::string k = argv[i];
        const char* v = i + 1 < argc ? argv[i + 1] : nullptr;
        if (k == "--run-id" && v) { run = v; ++i; }
        else if (k == "-U" && v && qnx::parse_user(v, user)) ++i;
        else if (k == "--no-lockdown") lockdown = false;
        else {
            std::fprintf(stderr, "usage: lwfc_statusd --run-id <id> [-U uid[:gid]] [--no-lockdown]\n");
            return 2;
        }
    }
    if (!proto::detail::ident(run, 64)) {
        std::fprintf(stderr, "usage: lwfc_statusd --run-id <id> [-U uid[:gid]] [--no-lockdown]\n");
        return 2;
    }
    const pid_t self = getpid();
    const qnx::ParentWatch parent;
    parent_watch = &parent;
    qnx::stop_on_signals();
    qnx::open_log("statusd");
    qnx::Cycles cyc;
    cycles = &cyc;
    qnx::Client client(ipc::kTrafficName);
    client.sibling_of(parent.parent());  // only an lwfc_traffic that lwfc_super spawned serves /dev/lwfc
    traffic = &client;

    dispatch_t* dpp = dispatch_create();
    if (dpp == nullptr) {
        qnx::say("STATUSD", "ERROR", kName, self, "dispatch_create,errno=%d", errno);
        return 3;
    }
    static resmgr_connect_funcs_t connect_funcs;
    static resmgr_io_funcs_t io_funcs;
    iofunc_func_init(_RESMGR_CONNECT_NFUNCS, &connect_funcs, _RESMGR_IO_NFUNCS, &io_funcs);
    io_funcs.read = io_read;
    io_funcs.write = io_write;
    static iofunc_funcs_t reader_funcs = {_IOFUNC_NFUNCS, reader_calloc, reader_free, nullptr, nullptr, nullptr};
    static iofunc_mount_t mount{};
    mount.funcs = &reader_funcs;
    resmgr_attr_t rattr{};
    rattr.nparts_max = 1;
    rattr.msg_max_size = 2048;
    int ids[kFiles];
    for (int k = 0; k < kFiles; ++k) {
        iofunc_attr_init(&attrs[k], S_IFNAM | (k == kControl ? 0200 : 0444), nullptr, nullptr);
        attrs[k].mount = &mount;
        ids[k] = resmgr_attach(dpp, &rattr, kPaths[k], _FTYPE_ANY, 0, &connect_funcs, &io_funcs, &attrs[k]);
        if (ids[k] == -1) {
            qnx::say("STATUSD", "ERROR", kName, self, "resmgr_attach,path=%s,errno=%d", kPaths[k], errno);
            LWFC_NOTE(SLOG2_ERROR, "cannot attach %s: errno %d", kPaths[k], errno);
            return 3;
        }
    }
    // A 1 s timer pulse on the dispatch channel for the parent watch (attached before the context is allocated).
    int watch_code = pulse_attach(dpp, MSG_FLAG_ALLOC_PULSE, 0, on_watch, nullptr);
    int watch_coid = watch_code == -1 ? -1 : message_connect(dpp, MSG_FLAG_SIDE_CHANNEL);
    timer_t watch_timer{};
    bool watching = false;
    if (watch_coid != -1) {
        sigevent ev{};
        SIGEV_PULSE_INIT(&ev, watch_coid, qnx::own_priority(), watch_code, 0);
        itimerspec it{};
        it.it_value.tv_sec = 1;
        it.it_interval.tv_sec = 1;
        watching = timer_create(CLOCK_MONOTONIC, &ev, &watch_timer) == 0 && timer_settime(watch_timer, 0, &it, nullptr) == 0;
    }
    dispatch_context_t* ctx = dispatch_context_alloc(dpp);
    if (ctx == nullptr) {
        qnx::say("STATUSD", "ERROR", kName, self, "dispatch_context_alloc,errno=%d", errno);
        return 3;
    }
    const int mlock_rc = qnx::lock_memory();  // a documented no-op in QNX 8.0
    const qnx::Abilities abilities = qnx::lock_abilities(user, lockdown);
    if (abilities == qnx::Abilities::FAILED && user.uid != 0) {  // never continue as root after -U failed
        qnx::say("STATUSD", "ERROR", kName, self, "drop_root,errno=%d", errno);
        return 3;
    }
    qnx::say("STATUSD", "READY", kName, self,
             "sched=%s,paths=/dev/lwfc/{fleet,cells,orders,control},timeout_ms=50,parent_watch=%d,mlockall_rc=%d,abilities=%s,uid=%u",
             qnx::sched_text().c_str(), watching ? 1 : 0, mlock_rc, qnx::abilities_name(abilities), unsigned(getuid()));
    LWFC_NOTE(SLOG2_INFO, "lwfc_statusd %d serves /dev/lwfc as user %u", int(self), unsigned(getuid()));

    while (!qnx::g_stop) {
        dispatch_context_t* next = dispatch_block(ctx);
        if (next == nullptr) {
            if (errno == EINTR) continue;
            qnx::say("STATUSD", "ERROR", kName, self, "dispatch_block,errno=%d", errno);
            break;
        }
        ctx = next;
        dispatch_handler(ctx);
    }
    for (int k = 0; k < kFiles; ++k) resmgr_detach(dpp, ids[k], 0);
    ipc::IpcSummary s = ipc_stats.summary();
    qnx::say("STATUSD", "STOP", kName, self, "reads=%llu,writes=%llu,lines_accepted=%llu,lines_rejected=%llu,unavailable=%llu,"
             "to_traffic_p95_us=%u,to_traffic_max_us=%u,untrusted=%llu,say_dropped=%llu",
             (unsigned long long)reads, (unsigned long long)writes, (unsigned long long)lines_accepted,
             (unsigned long long)lines_rejected, (unsigned long long)unavailable, s.p95_us, s.max_us,
             (unsigned long long)client.untrusted(), (unsigned long long)qnx::g_say_dropped.load());
    return 0;
}
