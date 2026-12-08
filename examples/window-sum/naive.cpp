// Reference solution: try every segment of every allowed length. O(n * k).
#include <cstdio>
#include <vector>

int main() {
    int n, k;
    if (std::scanf("%d %d", &n, &k) != 2) return 1;
    std::vector<long long> a(n);
    for (auto &x : a)
        if (std::scanf("%lld", &x) != 1) return 1;
    long long best = a[0];
    for (int start = 0; start < n; start++) {
        long long sum = 0;
        for (int len = 1; len <= k && start + len <= n; len++) {
            sum += a[start + len - 1];
            if (sum > best) best = sum;
        }
    }
    std::printf("%lld\n", best);
    return 0;
}
