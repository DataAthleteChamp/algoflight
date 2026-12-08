// v4: the v3 local search, started from a strip tour instead of nearest
// neighbour. Hypothesis: sweeping the grid in vertical strips, alternating
// direction, gives a start with no long "return" edges, so the local search
// ends in a better optimum. (Whether it does is what the experiment is for.)
#include <algorithm>
#include <numeric>

#include "tour.hpp"

int main() {
    Instance in = read_instance();
    const int strips = std::max(1, (int)std::lround(std::sqrt(in.n / 2.0)));
    const double width = 1000.0 / strips;
    auto strip_of = [&](int stop) { return std::min(strips - 1, (int)(in.x[stop] / width)); };
    std::vector<int> tour(in.n);
    std::iota(tour.begin(), tour.end(), 0);
    std::sort(tour.begin(), tour.end(), [&](int a, int b) {
        int sa = strip_of(a), sb = strip_of(b);
        if (sa != sb) return sa < sb;
        if (in.y[a] != in.y[b]) return (sa % 2 == 0) ? in.y[a] < in.y[b] : in.y[a] > in.y[b];
        return a < b;
    });
    bool changed = true;
    while (changed) {
        changed = false;
        while (two_opt_sweep(in, tour)) changed = true;
        while (or_opt_sweep(in, tour)) changed = true;
    }
    print_tour(tour);
    return 0;
}
