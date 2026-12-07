// Scratch probe (not part of the repository): why does LWFC's parent_of() give -1 once the services have dropped root?
//   procprobe sleep <uid>        drop to <uid> as LWFC's drop_root() does, print the pid, sleep 40 s
//   procprobe read <uid> <pid>   read /proc/<pid>/ctl with DCMD_PROC_INFO as root, then again after dropping to <uid>
#include <cerrno>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <devctl.h>
#include <fcntl.h>
#include <grp.h>
#include <sys/procfs.h>
#include <unistd.h>

static void read_parent(const char* when, int pid) {
    char path[48];
    std::snprintf(path, sizeof path, "/proc/%d/ctl", pid);
    int fd = ::open(path, O_RDONLY);
    if (fd == -1) {
        std::printf("%s: open(%s, O_RDONLY) failed, errno=%d (%s)\n", when, path, errno, std::strerror(errno));
        return;
    }
    procfs_info info{};
    int r = devctl(fd, DCMD_PROC_INFO, &info, sizeof info, nullptr);
    std::printf("%s: open ok; devctl DCMD_PROC_INFO returned %d (%s); pid=%d parent=%d\n", when, r, std::strerror(r), int(info.pid),
                int(info.parent));
    ::close(fd);
}

static bool drop(int uid) {
    gid_t groups[1] = {gid_t(uid)};
    return setgroups(1, groups) != -1 && setgid(gid_t(uid)) != -1 && setuid(uid_t(uid)) != -1;
}

int main(int argc, char** argv) {
    if (argc >= 3 && std::strcmp(argv[1], "sleep") == 0) {
        if (!drop(std::atoi(argv[2]))) std::perror("drop");
        std::printf("%d\n", int(getpid()));
        std::fflush(stdout);
        sleep(40);
        return 0;
    }
    if (argc >= 4 && std::strcmp(argv[1], "read") == 0) {
        int pid = std::atoi(argv[3]);
        read_parent("as root", pid);
        if (!drop(std::atoi(argv[2]))) std::perror("drop");
        std::printf("now uid=%d euid=%d gid=%d\n", int(getuid()), int(geteuid()), int(getgid()));
        read_parent("after dropping to the same user", pid);
        return 0;
    }
    return 2;
}
