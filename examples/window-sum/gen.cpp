// gen <seed> [size]: one random instance on stdout.
// size is 1..100: it scales n quadratically (2 at size 1, 20 000 at size 100)
// and switches from tiny values to the full range, so small sizes produce
// inputs a person can check by hand.
#include <cstdio>
#include <cstdlib>
#include <random>

int main(int argc, char **argv) {
    unsigned long long seed = argc > 1 ? std::strtoull(argv[1], nullptr, 10) : 1;
    int size = argc > 2 ? std::atoi(argv[2]) : 100;
    if (size < 1) size = 1;
    if (size > 100) size = 100;
    std::mt19937_64 rng(seed * 0x9E3779B97F4A7C15ULL + size);
    auto pick = [&](long long lo, long long hi) {
        return lo + (long long)(rng() % (unsigned long long)(hi - lo + 1));
    };
    int n = (int)pick(1, 2LL * size * size);
    int k = (int)pick(1, n);
    long long limit = size <= 10 ? 9 : 1000000000LL;
    std::printf("%d %d\n", n, k);
    for (int i = 0; i < n; i++) std::printf("%lld%c", pick(-limit, limit), i + 1 == n ? '\n' : ' ');
    return 0;
}
