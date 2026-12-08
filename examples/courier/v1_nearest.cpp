// v1: nearest-neighbour construction, nothing else. The baseline.
#include "tour.hpp"

int main() {
    Instance in = read_instance();
    print_tour(nearest_neighbour(in));
    return 0;
}
