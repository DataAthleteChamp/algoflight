// Shared by every courier solver: read an instance, measure, print a tour.
#pragma once
#include <cmath>
#include <cstdio>
#include <vector>

struct Instance {
    int n = 0;
    std::vector<double> x, y;
    double dist(int a, int b) const { return std::hypot(x[a] - x[b], y[a] - y[b]); }
};

inline Instance read_instance() {
    Instance in;
    if (std::scanf("%d", &in.n) != 1) in.n = 0;
    in.x.resize(in.n);
    in.y.resize(in.n);
    for (int i = 0; i < in.n; i++)
        if (std::scanf("%lf %lf", &in.x[i], &in.y[i]) != 2) in.n = 0;
    return in;
}

inline void print_tour(const std::vector<int> &tour) {
    for (int stop : tour) std::printf("%d\n", stop);
}

// Nearest-neighbour construction starting from stop 0.
inline std::vector<int> nearest_neighbour(const Instance &in) {
    std::vector<int> tour;
    std::vector<char> used(in.n, 0);
    int current = 0;
    for (int step = 0; step < in.n; step++) {
        tour.push_back(current);
        used[current] = 1;
        int next = -1;
        double best = 0;
        for (int cand = 0; cand < in.n; cand++) {
            if (used[cand]) continue;
            double d = in.dist(current, cand);
            if (next < 0 || d < best) next = cand, best = d;
        }
        current = next;
    }
    return tour;
}

// 2-opt: reverse a stretch of the tour whenever that shortens it. One sweep;
// returns whether anything improved.
inline bool two_opt_sweep(const Instance &in, std::vector<int> &tour) {
    const int n = in.n;
    bool improved = false;
    for (int i = 0; i + 1 < n; i++) {
        for (int j = i + 2; j < n; j++) {
            if (i == 0 && j == n - 1) continue;  // the same edge, seen from both ends
            int a = tour[i], b = tour[i + 1], c = tour[j], d = tour[(j + 1) % n];
            double delta = in.dist(a, c) + in.dist(b, d) - in.dist(a, b) - in.dist(c, d);
            if (delta < -1e-9) {
                for (int lo = i + 1, hi = j; lo < hi; lo++, hi--) std::swap(tour[lo], tour[hi]);
                improved = true;
            }
        }
    }
    return improved;
}

// Or-opt: move a run of 1..3 consecutive stops to a better place in the tour.
inline bool or_opt_sweep(const Instance &in, std::vector<int> &tour) {
    const int n = in.n;
    bool improved = false;
    for (int len = 1; len <= 3 && len + 2 < n; len++) {
        for (int start = 0; start < n; start++) {
            int before = tour[(start + n - 1) % n];
            int first = tour[start], last = tour[(start + len - 1) % n];
            int after = tour[(start + len) % n];
            double removed = in.dist(before, first) + in.dist(last, after) - in.dist(before, after);
            int best_pos = -1;
            bool best_flip = false;
            double best_gain = 1e-9;
            for (int step = len; step < n - 1; step++) {
                int p = tour[(start + step) % n], q = tour[(start + step + 1) % n];
                double base = in.dist(p, q);
                double keep = removed - (in.dist(p, first) + in.dist(last, q) - base);
                double flip = removed - (in.dist(p, last) + in.dist(first, q) - base);
                if (keep > best_gain) best_gain = keep, best_pos = step, best_flip = false;
                if (flip > best_gain) best_gain = flip, best_pos = step, best_flip = true;
            }
            if (best_pos < 0) continue;
            // Rebuild the tour as seen from `start`: the rest, with the run re-inserted.
            std::vector<int> run, rest;
            for (int t = 0; t < len; t++) run.push_back(tour[(start + t) % n]);
            for (int t = len; t < n; t++) rest.push_back(tour[(start + t) % n]);
            if (best_flip) run = std::vector<int>(run.rbegin(), run.rend());
            std::vector<int> next;
            int cut = best_pos - len;  // insert after rest[cut]
            for (int t = 0; t <= cut; t++) next.push_back(rest[t]);
            for (int stop : run) next.push_back(stop);
            for (int t = cut + 1; t < (int)rest.size(); t++) next.push_back(rest[t]);
            tour.swap(next);
            improved = true;
        }
    }
    return improved;
}
