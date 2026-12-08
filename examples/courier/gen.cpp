// gen <seed> [n]: one courier instance on stdout. Even seeds are uniform, odd
// seeds are clustered, so the case set covers two families. The optional
// second argument fixes n (the judged cases never pass it; it exists to make
// a large instance for profiling).
#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <random>
#include <vector>

int main(int argc, char **argv) {
    unsigned long long seed = argc > 1 ? std::strtoull(argv[1], nullptr, 10) : 1;
    std::mt19937_64 rng(seed * 0x9E3779B97F4A7C15ULL + 12345);
    auto pick = [&](int lo, int hi) { return lo + (int)(rng() % (unsigned long long)(hi - lo + 1)); };
    int n = pick(150, 400);
    if (argc > 2 && std::atoi(argv[2]) > 0) n = std::atoi(argv[2]);
    std::printf("%d\n", n);
    if (seed % 2 == 0) {
        for (int i = 0; i < n; i++) std::printf("%d %d\n", pick(0, 1000), pick(0, 1000));
        return 0;
    }
    int clusters = pick(4, 9);
    std::vector<int> cx(clusters), cy(clusters), spread(clusters);
    for (int c = 0; c < clusters; c++) cx[c] = pick(100, 900), cy[c] = pick(100, 900), spread[c] = pick(30, 120);
    for (int i = 0; i < n; i++) {
        int c = pick(0, clusters - 1);
        int x = std::clamp(cx[c] + pick(-spread[c], spread[c]), 0, 1000);
        int y = std::clamp(cy[c] + pick(-spread[c], spread[c]), 0, 1000);
        std::printf("%d %d\n", x, y);
    }
    return 0;
}
