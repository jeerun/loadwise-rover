// Bind this executable to its authored robot before any LWSCOUT1 command is accepted.
#include "industrial_scout_identity.inc"
#include <cstdio>
#include <cstring>

#define main scout_service_main
#include "scout_balance.cpp"
#undef main

int main(int argc, char **argv) {
    if (argc < 4 || std::strcmp(argv[1], "--plant") != 0 ||
        std::strcmp(argv[2], industrial_model_id) != 0 ||
        std::strcmp(argv[3], industrial_model_digest) != 0) {
        std::fputs("Industrial Scout model identity mismatch\n", stderr);
        return 6;
    }
    if (argc == 5 && std::strcmp(argv[4], "--identify") == 0) {
        std::printf("LWPLANT1 %s %s\n", industrial_model_id, industrial_model_digest);
        return 0;
    }
    argv[3] = argv[0];
    return scout_service_main(argc - 3, argv + 3);
}
