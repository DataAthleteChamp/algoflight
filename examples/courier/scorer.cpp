// scorer <input> <output>
// Exit 0 and print "Score = L" (L = closed tour length, rounded) for a valid
// tour; exit 1 with a reason on stderr otherwise.
#include <cmath>
#include <cstdio>
#include <vector>

int main(int argc, char **argv) {
    if (argc < 3) {
        std::fprintf(stderr, "usage: scorer <input> <output>\n");
        return 2;
    }
    std::FILE *in = std::fopen(argv[1], "r");
    std::FILE *out = std::fopen(argv[2], "r");
    if (!in || !out) {
        std::fprintf(stderr, "cannot open input or output\n");
        return 2;
    }
    int n;
    if (std::fscanf(in, "%d", &n) != 1 || n < 1) {
        std::fprintf(stderr, "bad input file\n");
        return 2;
    }
    std::vector<double> x(n), y(n);
    for (int i = 0; i < n; i++)
        if (std::fscanf(in, "%lf %lf", &x[i], &y[i]) != 2) {
            std::fprintf(stderr, "bad input file\n");
            return 2;
        }
    std::vector<int> tour(n);
    std::vector<char> seen(n, 0);
    for (int i = 0; i < n; i++) {
        if (std::fscanf(out, "%d", &tour[i]) != 1) {
            std::fprintf(stderr, "expected %d stops, found %d\n", n, i);
            return 1;
        }
        if (tour[i] < 0 || tour[i] >= n) {
            std::fprintf(stderr, "stop %d is out of range\n", tour[i]);
            return 1;
        }
        if (seen[tour[i]]) {
            std::fprintf(stderr, "stop %d is visited twice\n", tour[i]);
            return 1;
        }
        seen[tour[i]] = 1;
    }
    int extra;
    if (std::fscanf(out, "%d", &extra) == 1) {
        std::fprintf(stderr, "more than %d stops in the output\n", n);
        return 1;
    }
    double length = 0;
    for (int i = 0; i < n; i++) {
        int a = tour[i], b = tour[(i + 1) % n];
        length += std::hypot(x[a] - x[b], y[a] - y[b]);
    }
    std::printf("Score = %lld\n", std::llround(length));
    return 0;
}
