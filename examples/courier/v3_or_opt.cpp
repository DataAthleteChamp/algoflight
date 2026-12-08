// v3: v2 plus Or-opt. Hypothesis: 2-opt cannot relocate a stop that sits in
// the wrong part of the tour; moving short runs of stops fixes what is left.
#include "tour.hpp"

int main() {
    Instance in = read_instance();
    std::vector<int> tour = nearest_neighbour(in);
    bool changed = true;
    while (changed) {
        changed = false;
        while (two_opt_sweep(in, tour)) changed = true;
        while (or_opt_sweep(in, tour)) changed = true;
    }
    print_tour(tour);
    return 0;
}
