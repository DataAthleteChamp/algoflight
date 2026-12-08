// Exit 0 exactly when stdin is a well-formed instance:
//   n k, then n integers, nothing after; 1 <= k <= n <= 200000, |a_i| <= 1e9.
#include <cstdio>

int main() {
    long long n, k;
    if (std::scanf("%lld %lld", &n, &k) != 2) return 1;
    if (n < 1 || n > 200000 || k < 1 || k > n) return 1;
    for (long long i = 0; i < n; i++) {
        long long a;
        if (std::scanf("%lld", &a) != 1) return 1;
        if (a < -1000000000LL || a > 1000000000LL) return 1;
    }
    char extra;
    if (std::scanf(" %c", &extra) == 1) return 1;
    return 0;
}
