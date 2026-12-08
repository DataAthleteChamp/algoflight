// v2: nearest neighbour, then 2-opt until no reversal shortens the tour.
// Hypothesis: nearest neighbour leaves long crossing edges; 2-opt removes them.
#include "tour.hpp"

int main() {
    Instance in = read_instance();
    std::vector<int> tour = nearest_neighbour(in);
    while (two_opt_sweep(in, tour)) {
    }
    print_tour(tour);
    return 0;
}
