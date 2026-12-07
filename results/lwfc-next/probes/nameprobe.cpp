// Probe (kept with the records of results/lwfc-next): can a process of this security type connect to the channel
// behind each of the given names? It only opens and closes the connection: name_open(), then name_close(). It sends
// no request.
//   on -T <type> ./nameprobe <name>...
#include <cerrno>
#include <cstdio>
#include <cstring>
#include <sys/dispatch.h>

int main(int argc, char** argv) {
    for (int i = 1; i < argc; ++i) {
        int coid = name_open(argv[i], 0);
        if (coid == -1) {
            std::printf("%s: refused, errno=%d (%s)\n", argv[i], errno, std::strerror(errno));
        } else {
            std::printf("%s: connected\n", argv[i]);
            name_close(coid);
        }
    }
    return 0;
}
