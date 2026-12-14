// SPDX-License-Identifier: MIT
// Stochastic reverse stack scheduling. Choose "row" or "tile" to replay a search.
// The generated encoding is decoded by rebuild.py. An optimum is not guaranteed.
#include <algorithm>
#include <array>
#include <cstdint>
#include <cstdlib>
#include <iostream>
#include <random>
#include <string>
#include <unordered_set>
#include <vector>

using namespace std;
using Mask = __uint128_t;
using Byte = unsigned char;
constexpr Mask bit(int i) { return Mask(1) << i; }
constexpr Mask rowGoal = (bit(17) - 1) | bit(74);
constexpr Mask tileGoal = bit(16) - 1;
int leftArg[90], rightArg[90], opcode[90], lhs[16], rhs[16];
Mask dependencies[90], outstanding[17];

struct State {
    Byte stack[44]{}, path[176]{};
    Byte n = 0, remaining = 0, swaps = 0, steps = 0;
    float score = 0;
    void emit(int op) {
        if (steps >= sizeof(path)) abort();
        path[steps++] = op;
    }
};

void readGraph(bool row) {
    int count = 63;
    if (row) {
        // 0..16 are twiddles. 74 is the offset. 73 is the mask.
        // Introduce the loads (63..66) and their shifts (67..70).
        int ids[] = {71,72,23,24,17,18,19,20};
        for (int i = 0; i < 4; ++i) {
            dependencies[i+63] = bit(74);
            opcode[i+63] = 50+i;
            leftArg[i+63] = 74;
            rightArg[i+63] = -1;
            dependencies[i+67] = bit(i+63) | bit(74);
            opcode[i+67] = 54;
            leftArg[i+67] = 63+i;
            rightArg[i+67] = -1;
            for (int v = 0; v < 2; ++v) {
                int x = ids[2*i+v];
                leftArg[x] = 63+i+4*v;
                rightArg[x] = 73;
                opcode[x] = 22;
                dependencies[x] = dependencies[leftArg[x]] | bit(leftArg[x]) | bit(73);
            }
        }
        for (int i = 0; i < 2; ++i) {
            dependencies[21+i] = dependencies[71+i] | bit(71+i);
            leftArg[21+i] = 71+i;
            rightArg[21+i] = -1;
            opcode[21+i] = 55+i;
        }
        rightArg[73] = -2;
        opcode[73] = 57;
    } else if (!(cin >> count) || count != 77) exit(2);
    for (int i = row ? 25 : 16; i < count; ++i) {
        if (!(cin >> leftArg[i] >> rightArg[i] >> opcode[i])) exit(2);
        for (int v : {leftArg[i], rightArg[i]}) {
            if (v < -1 || v >= i) exit(2);
            if (v >= 0) dependencies[i] |= bit(v) | dependencies[v];
        }
    }
    for (int i = 0; i < (row ? 8 : 16); ++i) {
        if (!(cin >> lhs[i]) || lhs[i] < 0 || lhs[i] >= count) exit(2);
        outstanding[i+1] = outstanding[i] | bit(lhs[i]) | dependencies[lhs[i]];
        if (row) {
            if (!(cin >> rhs[i]) || rhs[i] < 0 || rhs[i] >= 17) exit(2);
            outstanding[i+1] |= bit(rhs[i]);
        }
    }
}

int main(int argc, char **argv) {
    if (argc < 2 || (string(argv[1]) != "row" && string(argv[1]) != "tile")) return 2;
    bool row = string(argv[1]) == "row";
    size_t width = row ? 3000 : 3100;
    int limit = row ? 23 : 25;
    unsigned seed = argc > 2 ? stoul(argv[2]) : (row ? 35 : 2);
    mt19937 rnd(seed);
    float noise = row ? 1.8f : 1.2f, weight = row ? 1.f : 1.2f;
    readGraph(row);
    vector<State> beam(1), next;
    beam[0].remaining = row ? 8 : 16;
    unordered_set<Mask> seen;
    auto derived = [&](int k) { return row ? k >= 17 && k != 74 : k >= 16; };
    for (int h = 0; h < (row ? 114 : 111) + limit && !beam.empty(); ++h) {
        seen.clear();
        next.clear();
        auto add = [&](State &y) {
            if (y.swaps >= limit || y.n > 32) return;
            Mask hash = 1+y.remaining, all = 0, repeated = 0, needed = outstanding[y.remaining];
            int cost = 0, deep = 0, missing = 0, blocked = 0, buried = 0;
            for (int i = 0; i < y.n; ++i) {
                int z = y.stack[i];
                hash = hash * 131 + z;
                repeated |= all & bit(z);
                all |= bit(z);
                needed |= dependencies[z];
                if (row ? (i < 17 && z >= 17) : (i < 16 && z != i)) {
                    ++cost;
                    if (i+14 < y.n) deep += y.n-i-14;
                    if (row && i+22 < y.n) return;
                }
                if (row ? (i >= 17 && z < 17) : (i >= 16 && z < 16)) ++missing;
            }
            if (!seen.insert(hash).second) return;
            if (!y.remaining && (row ? y.n == 18 && all == rowGoal && !cost
                                     : y.n == 16 && all == tileGoal)) {
                // The row constants may be permuted. Tile inputs have fixed positions.
                while (!row) {
                    int i = 15;
                    if (y.stack[15] != 15) i = y.stack[15];
                    else for (int j = 0; j < 15; ++j) {
                        if (y.stack[j] != j) { i = j; break; }
                    }
                    if (i == 15) break;
                    swap(y.stack[i],y.stack[15]);
                    ++y.swaps;
                    y.emit(158-i);
                }
                if (y.swaps >= limit) return;
                limit = y.swaps;
                cout << limit << " ";
                if (row) {
                    for (int i = 0; i < 17; ++i) cout << char('a'+y.stack[i]);
                    cout << " ";
                }
                const char *hex = "0123456789abcdef";
                for (int i = y.steps-1; i >= 0; --i)
                    cout << hex[y.path[i] >> 4] << hex[y.path[i] & 15];
                cout << endl;
                return;
            }
            int k = y.n ? y.stack[y.n-1] : 0;
            bool ready = (repeated & bit(k)) || (derived(k) && !(needed & bit(k)));
            for (int i = 0; i < y.n; ++i) {
                int x = y.stack[i];
                if (!((needed | repeated) & bit(x))) continue;
                if (i < 17 && x >= 17) ++buried;
                if (i+15 < y.n) ++blocked;
            }
            double penalty = row
                ? 0.48*cost + 0.22*missing + 0.19*deep + 0.72*blocked + 0.18*buried
                : 0.63*cost + 0.23*missing + 0.09*deep + 0.21*blocked + 0.18*buried;
            y.score = y.swaps + weight*penalty - 0.64*ready + noise*(rnd()%1000)/1000.f;
            next.push_back(y);
        };
        for (auto &x : beam) {
            int n = x.n, r = x.remaining;
            Mask all = 0, repeated = 0, needed = outstanding[r];
            for (int i = 0; i < n; ++i) {
                int u = x.stack[i];
                repeated |= all & bit(u);
                all |= bit(u);
                needed |= dependencies[u];
            }
            int k = n ? x.stack[n-1] : 0;
            // Reverse a DUP, or expand the last live occurrence of an expression.
            if (n && (repeated & bit(k))) {
                int i = n-2;
                while (x.stack[i] != k) --i;
                if (n-1-i <= 16) {
                    State y = x;
                    --y.n;
                    y.emit(127+n-1-i);
                    add(y);
                    continue;
                }
            }
            if (n && derived(k) && !((needed | repeated) & bit(k))) {
                State y = x;
                y.emit(row ? opcode[k] : k);
                if (rightArg[k] < 0) {
                    if (k == (row ? 73 : 16)) --y.n;
                    else y.stack[n-1] = leftArg[k];
                } else {
                    y.stack[n-1] = leftArg[k];
                    y.stack[n] = rightArg[k];
                    ++y.n;
                }
                add(y);
                if (rightArg[k] >= 0 && opcode[k] != 3) {
                    swap(y.stack[n],y.stack[n-1]);
                    add(y);
                }
                continue;
            }
            // Reverse an output store, then explore reachable SWAPs.
            if (r) {
                State y = x;
                --y.remaining;
                y.stack[y.n++] = lhs[r-1];
                if (row) y.stack[y.n++] = rhs[r-1];
                y.emit(row ? 32+(r-1)*2 : 89);
                add(y);
                if (row) {
                    swap(y.stack[n],y.stack[n+1]);
                    ++y.path[y.steps-1];
                    add(y);
                }
            }
            for (int i = max(0,n-17); i < n-1; ++i) {
                int t = x.stack[i];
                if (t == k) continue;
                if (!(repeated & bit(t)) && (!derived(t) || (needed & bit(t)))) {
                    if (row ? !(k < 17 && t >= 17 && i < 17)
                            : !((k == i || t == n-1) && i < 16)) continue;
                }
                State y = x;
                swap(y.stack[n-1],y.stack[i]);
                ++y.swaps;
                y.emit(142+n-i);
                add(y);
            }
        }
        if (next.size() > width) {
            nth_element(next.begin(), next.begin()+width, next.end(),
                        [](const State &a, const State &b) { return a.score < b.score; });
            next.resize(width);
        }
        beam.swap(next);
    }
}
