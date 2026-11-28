// Scratch probe (not in the repository): compare strtod with the exact-quotient parse N / 10^k for short decimals.
// Prints, for each input, both results in %a and %.17g and whether they differ.
#include <cstdio>
#include <cstdlib>
#include <cstring>

static double quotient(const char* s) {
    bool neg = *s == '-';
    if (neg) ++s;
    long long n = 0;
    int k = 0;
    bool frac = false;
    for (; *s; ++s) {
        if (*s == '.') { frac = true; continue; }
        n = n * 10 + (*s - '0');
        if (frac) ++k;
    }
    static const double p10[] = {1, 1e1, 1e2, 1e3, 1e4, 1e5, 1e6, 1e7, 1e8, 1e9};
    double v = double(n) / p10[k];
    return neg ? -v : v;
}

int main(int argc, char** argv) {
    int differ = 0, total = 0;
    // A sweep of x values like the plant's VOBS (3 decimals between 0 and 60 m) plus the given arguments.
    for (int i = 0; i <= 60000; ++i) {
        char buf[32];
        std::snprintf(buf, sizeof buf, "%d.%03d", i / 1000, i % 1000);
        double a = std::strtod(buf, nullptr), b = quotient(buf);
        ++total;
        if (std::memcmp(&a, &b, sizeof a) != 0) {
            if (differ < 5) std::printf("%s strtod %.17g quotient %.17g\n", buf, a, b);
            ++differ;
        }
    }
    for (int i = 1; i < argc; ++i) {
        double a = std::strtod(argv[i], nullptr), b = quotient(argv[i]);
        std::printf("%s strtod %a %.17g quotient %a %.17g\n", argv[i], a, a, b, b);
    }
    std::printf("sweep 0.000..60.000: %d of %d differ\n", differ, total);
    return 0;
}
