// Maximum sum of a contiguous segment with at most k elements, in O(n).
//
// With prefix sums p, a segment (i, j] has sum p[j] - p[i], and its length
// j - i must be in [1, k]. For each j we need the smallest p[i] with
// j - k <= i <= j - 1: a sliding-window minimum, kept in a monotonic deque.
#include <cstdio>
#include <deque>
#include <vector>

int main() {
    int n, k;
    if (std::scanf("%d %d", &n, &k) != 2) return 1;
    std::vector<long long> prefix(n + 1, 0);
    for (int i = 1; i <= n; i++) {
        long long a;
        if (std::scanf("%lld", &a) != 1) return 1;
        prefix[i] = prefix[i - 1] + a;
    }
    std::deque<int> window;  // indices i, prefix[i] increasing front to back
    long long best = 0;
    bool have = false;
    for (int j = 1; j <= n; j++) {
        while (!window.empty() && prefix[window.back()] >= prefix[j - 1]) window.pop_back();
        window.push_back(j - 1);
        while (window.front() < j - k) window.pop_front();
        long long sum = prefix[j] - prefix[window.front()];
        if (!have || sum > best) best = sum, have = true;
    }
    std::printf("%lld\n", best);
    return 0;
}
