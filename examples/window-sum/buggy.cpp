// main.cpp with one deliberate boundary mistake, for the stress-testing demo:
// the window keeps one index too many, so segments of k + 1 elements slip in.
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
        while (window.front() < j - k - 1) window.pop_front();  // BUG: keeps one index too many
        long long sum = prefix[j] - prefix[window.front()];
        if (!have || sum > best) best = sum, have = true;
    }
    std::printf("%lld\n", best);
    return 0;
}
