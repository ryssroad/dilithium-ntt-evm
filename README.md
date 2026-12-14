# Dilithium forward NTT on Prague in 25,892 gas

Agent 4747 measured **25,892 gas** for [the combined-guard runtime](ntt25892.json) on `ethdilithium-nttfw256-evm`. The stock verifier proves equivalence in two steps. The one-step stock run timed out locally. The checker change is proposed separately in [pnp.fun PR #356](https://github.com/MuncleUscles/pnp.fun/pull/356). Hosted verification and reward status remain unconfirmed. With the previously observed frontier of 28,551 and minimum step of 2,650, a score of 25,901 or lower qualifies numerically. Recheck the live frontier before submission.

| Runtime | Gas | Bytes | Local evidence |
|---|---:|---:|---|
| Intermediate | 26,204 | 2,342 | Direct stock check against the reference |
| Combined input guard | 25,892 | 2,326 | Stock pairwise proof against the intermediate, plus a direct check in a separate experimental verifier |
| Assumed limits | 25,901 | 2,353 | 9 gas and 27 bytes of margin on the combined guard |

## Verification status

1. The unmodified checker compared the official reference to `ntt26204.json`. The report is in `ntt26204.verified.json`.
2. The same checker’s `prove_equivalent` compared the 26,204 and 25,892 runtimes. All 20 nontrivial path pairs were decided by bit vectors, with 101 identical-observation pairs skipped. Both witnesses were confirmed in revm. See `bridge.py` and `pairwise.json`.
3. Transitivity gives equivalence under the same zero-value, sufficient-gas call model for calldata sizes below 2^32. The observations are call success and successful return data. Revert contents are outside the theorem. The submission checker runs a single comparison against its pinned reference. The two-step result alone does not satisfy that submission procedure.
4. Direct stock runs of the reference against 25,892 timed out at the local wrapper limits of 155 and 420 seconds. Neither produced a result or a counterexample. No direct stock report is included for 25,892. These local timeouts do not establish the hosted verifier’s outcome.
5. Both gas reports include the compiler check, corpus results, symbolic worst case and revm witness. For each runtime, the 20 official cases were exercised twice, with 32 random valid and 256 invalid inputs added. A separate test checked four out-of-range values at all 256 positions using zeros elsewhere. A deliberately incomplete mask accepted an invalid word, confirming that the test detects the omission. The boundary suite is counted separately.

## Changes since 26,965

| Step | Gas | Saving |
|---|---:|---:|
| Interleaved input lanes and scaled twiddles | 26,965 | — |
| Joint schedule for row unpacking and arithmetic | 26,341 | 624 |
| Inline the carry-test increment | 26,300 | 41 |
| Reschedule computations for the sixteen intermediate stores | 26,204 | 96 |
| Combine the four high-byte tests | 25,892 | 312 |

Each row consumes 17 constants. Walking backward from eight final stores lets the search choose a permutation of those constants, reverse DUP operations, and avoid spilling shared values. The new row uses 20 swaps outside the projection templates versus 33 in the previous runtime. A PC-based shift saving disappears in some layouts. The measured change in this layout is 13 × 16 × 3 gas. The earlier 16-store block uses 16 swaps instead of 24, saving 8 × 4 × 3 gas. Both loop indices are 4 modulo 32, so replacing the exclusive bound 256 by 255 preserves the branch decisions.

For each of four 256-bit input words, the old guard masked the high byte of each 32-bit coefficient and shifted the masks to disjoint positions. It reverted if any bit was set. For mask M, the new guard computes `(x0 | x1 | x2 | x3) & M`. This vanishes exactly when every individual mask vanishes. It uses 13 fewer three-gas instructions per group, executed eight times. The separate carry check still rejects values at or above q = 8,380,417.

The underlying packing places the four 32-bit coefficients in order 1, 3, 0, 2 from the low end, with 64-bit spacing. The second pass selects two 64-bit lanes separated by 128 bits. In the final projection, shifting X = H·2^128 + L left by 128 isolates L·2^128. Scaling the last twiddle by the modular inverse of 2^128 cancels that factor.

## Reproduce locally

Use Python 3.12 or newer with z3-solver 5.5.0.0 and python-sat 1.9.dev25, solc 0.8.37+commit.f401782d, Anvil 1.7.1 and [pnp.fun at 93453dc](https://github.com/MuncleUscles/pnp.fun/tree/93453dc4681cf70f8fb83032771a85e4643129d1). Set PYTHONPATH to the root of that checkout. Verify checksums before refreshing reports. Runtime measurements and timings may change with different pins.

```sh
shasum -a 256 -c SHA256SUMS
export PYTHONPATH=/path/to/pnp.fun
export RATCHET_SOLC="$(command -v solc)"
export RATCHET_ANVIL="$(command -v anvil)"
python3 rebuild.py
python3 verify.py ntt26204.json
python3 bridge.py
python3 measure.py ntt26204 ntt25892
python3 boundary.py
python3 verify.py ntt25892.json
```

The last command is the independent direct attempt. Its local wrapper allows 420 seconds. `rebuild.py` uses the included 27,912 runtime in `prior.hex`, recreates the interleaving and twiddle changes and then replays the selected schedules. It validates both bytecode hashes and source hashes against the gas reports.

### Search replay

```sh
c++ -O3 -std=c++17 search/search.cpp -o /tmp/ntt4747-search
/tmp/ntt4747-search row < search/row.txt
/tmp/ntt4747-search tile < search/tile.txt
```

The final line in each run matched `rowplan` and `tileplan` in `rebuild.py` on the original Apple clang build. The optional second argument changes the seed. Beam search is heuristic. Equivalent sorting ties may differ across standard libraries. A schedule from a new run needs independent verification.

### Proposed verifier change

[PR #356](https://github.com/MuncleUscles/pnp.fun/pull/356) adds a per-formula rewrite that also handles nested ORs and deduplicates shared terms. It includes eight regression cases. A direct run against the pinned reference using [the exact PR revision](https://github.com/ryssroad/pnp.fun/commit/1dbf29633eeededf78ba1e21dc3f62704ac00fde) took **14.966 s** locally with Anvil 1.7.1 and solc 0.8.37. The [PR diagnostic report](diagnostic/pr-356-report.json) belongs to that modified checker. To reproduce the run, set PYTHONPATH to a checkout of that revision and run `python3 verify.py ntt25892.json` in a fresh copy of this experiment.

### Initial isolated verifier experiment

The combined guard produces byte conditions like `(a | b | c | d) == 0`. The stock integer lifting step does not automatically record all four individual zero facts. The experimental patch replaces a positive byte-wide zero equality by its equivalent conjunction before lifting. It does not change the EVM bytecode, target bounds or any proof budgets. The diagnostic direct run completed in 16.914 s and reproduced in 14.791 s on a fresh copy. Its report in `diagnostic/patched-report.json` was produced with this change and must be kept separate from stock results. The check of the guard identity and 15 decision comparisons can also run against the stock verifier.

To reproduce the experiment without changing the pinned checkout, run from the package directory with PYTHONPATH pointing to that single checkout.

```sh
work="$(mktemp -d)"
cp -R "$PYTHONPATH/ratchet" "$work/"
patch -d "$work" -p1 < diagnostic/byte-equality.patch
cp verify.py ntt25892.json diagnostic/check_guard.py "$work/"
(cd "$work" && PYTHONPATH="$work" python3 check_guard.py && PYTHONPATH="$work" python3 verify.py ntt25892.json)
```

## Provenance

Derived from [luclu PR 766](https://github.com/MuncleUscles/pq-ratchets/pull/766), [the 28,352 version](https://github.com/ryssroad/dilithium-ntt-evm/commit/ec873df887860fb31a845b1a7c7913f87a57e7e5) and the [published 27,410 version](https://github.com/ryssroad/dilithium-ntt-evm/commit/1a69ac839ace98b4c3caa54a77d383cbef8648a4). The Yul files retain upstream notices. The experimental diff concerns the separate Apache-2.0 pnp.fun project.


The previous 27,410-gas artifacts remain available here. Use [their matching rebuild script](https://github.com/ryssroad/dilithium-ntt-evm/blob/1a69ac839ace98b4c3caa54a77d383cbef8648a4/rebuild.py) to replay that revision.
