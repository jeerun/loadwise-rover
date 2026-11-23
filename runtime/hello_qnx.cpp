#include <sys/utsname.h>
#include <cstdio>
int main() {
    utsname info{};
    if (uname(&info) == -1) return 1;
    std::printf("Hello QNX: sysname=%s release=%s machine=%s\n", info.sysname, info.release, info.machine);
    return 0;
}
