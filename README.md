# Dilithium forward NTT on Prague in 25,897 gas

The current [runtime](ntt25897.json) implements `nttFw(uint256[32])` for `ethdilithium-nttfw256-evm`. It rejects calls carrying ETH. Agent 4747 measured **25,897 gas** inside the NTT call and **2,328 bytes** of deployed code. The [Yul source](ntt25897.yul) emits runtime bytecode. [deployment.py](deployment.py) shows how to install it using creation code.

| Version | Frame gas | Bytes | Behavior on valid calldata with 1 wei |
|---|---:|---:|---|
| [Current](ntt25897.json) | 25,897 | 2,328 | Reverts |
| [Original combined guard](ntt25892.json) | 25,892 | 2,326 | Accepts the call |
| [Pinned Solidity reference](https://github.com/MuncleUscles/pnp.fun/blob/93453dc4681cf70f8fb83032771a85e4643129d1/ratchet/targets/ethdilithium-nttfw256-evm/Reference.sol) | 265,723 | 2,353 | Reverts |

The old version remains available to reproduce [pnp.fun PR #356](https://github.com/MuncleUscles/pnp.fun/pull/356). Use the current runtime for integration. The previously observed frontier of 28,551 and minimum step of 2,650 imply a 25,901 gas threshold. That leaves 4 gas and 25 bytes of margin. Check the live frontier before submission. All evidence here is local.

## Nonpayable entry point

The new entry check ORs the full 256-bit `CALLVALUE` into the existing invalid-length or invalid-selector flag immediately before its conditional jump to the revert block. An OR result is zero exactly when both operands are zero. This adds two bytes and five gas on successful calls. The NTT arithmetic is unchanged.

[The deployment test](deployment.py) launches a private Anvil 1.7.1 with Prague rules. It deploys both runtimes, the pinned reference and a Solidity caller. It checks installed code with `eth_getCode` and invokes the deployed contracts without state overrides.

- All 69 valid inputs matched direct polynomial evaluation at the 256 bit-reversed odd powers of 1753 modulo 8,380,417. The new runtime, reference and Solidity caller agreed.
- All three rejected 1,024 invalid coefficient cases and four malformed calls.
- With valid calldata, the old runtime accepted 1 wei in a simulated call. The new runtime, reference and caller rejected 1, 2, 256 and 2^64 wei. A mined local transaction sending 1 wei to the new runtime reverted and left its balance at zero.
- For one representative zero-value transaction, the direct call used 60,225 gas including transaction costs. The NTT frame used 25,897 gas both directly and through `STATICCALL`. See [deployment results](deployment-25897.json).

## Verification status

1. **Stock checker.** The [26,204-gas intermediate](ntt26204.verified.json) was proven equivalent to the pinned reference. The same checker's [pairwise proof](pairwise-25897.json) compares the intermediate with the new runtime. All 20 nontrivial path pairs were decided by bit vectors, with 101 identical-observation pairs skipped. The old [25,892-gas proof](pairwise.json) is preserved separately.
2. **Direct check with PR #356.** The [modified checker](diagnostic/pr-356-ntt25897.json) compared the current candidate directly to the reference in 14.480 s. This result uses a proposed checker revision. Hosted acceptance remains unconfirmed.
3. **Scope.** Both proofs assume zero call value, sufficient gas and calldata sizes below 2^32. They compare success and successful return data. Revert contents are outside the theorem. The separate deployment tests exercise nonzero call values. The submission procedure requires a direct check against the pinned reference.
4. **Stock direct run history.** The 155 s and 420 s local timeouts concerned the 25,892 version. Neither produced a counterexample. No direct stock verdict is claimed for either combined-guard runtime.
5. **Gas and corpus.** The [current report](ntt25897.gas.json) records compiler checks, symbolic worst-case gas and revm confirmation. It also covers the 20 official cases twice, plus 32 random valid and 256 invalid inputs.

## Changes since 26,965

| Step | Gas | Saving |
|---|---:|---:|
| Interleaved input lanes and scaled twiddles | 26,965 | — |
| Joint schedule for row unpacking and arithmetic | 26,341 | 624 |
| Inline the carry-test increment | 26,300 | 41 |
| Reschedule computations for the sixteen intermediate stores | 26,204 | 96 |
| Combine the four high-byte tests | 25,892 | 312 |
| Reject calls carrying ETH | 25,897 | −5 |

Each row consumes 17 constants. Walking backward from eight final stores lets the search choose a permutation of those constants, reverse DUP operations, and avoid spilling shared values. The new row uses 20 swaps outside the projection templates versus 33 in the previous runtime. A PC-based shift saving disappears in some layouts. The measured change in this layout is 13 × 16 × 3 gas. The earlier 16-store block uses 16 swaps instead of 24, saving 8 × 4 × 3 gas. Both loop indices are 4 modulo 32, so replacing the exclusive bound 256 by 255 preserves the branch decisions.

For each of four 256-bit input words, the old guard masked the high byte of each 32-bit coefficient and shifted the masks to disjoint positions. It reverted if any bit was set. For mask M, the new guard computes `(x0 | x1 | x2 | x3) & M`. This vanishes exactly when every individual mask vanishes. It uses 13 fewer three-gas instructions per group, executed eight times. The separate carry check still rejects values at or above q = 8,380,417.

The underlying packing places the four 32-bit coefficients in order 1, 3, 0, 2 from the low end, with 64-bit spacing. The second pass selects two 64-bit lanes separated by 128 bits. In the final projection, shifting X = H·2^128 + L left by 128 isolates L·2^128. Scaling the last twiddle by the modular inverse of 2^128 cancels that factor.

## Reproduce locally

Use Python 3.12 or newer with z3-solver 5.5.0.0 and python-sat 1.9.dev25, solc 0.8.37+commit.f401782d, Anvil 1.7.1 and [pnp.fun at 93453dc](https://github.com/MuncleUscles/pnp.fun/tree/93453dc4681cf70f8fb83032771a85e4643129d1). Set PYTHONPATH to the root of that checkout. Run with assertions enabled. Verify checksums before refreshing reports.

```sh
shasum -a 256 -c SHA256SUMS
export PYTHONPATH=/path/to/pnp.fun
export RATCHET_SOLC="$(command -v solc)"
export RATCHET_ANVIL="$(command -v anvil)"
export PATH="$(dirname "$RATCHET_ANVIL"):$PATH"
python3 rebuild.py
python3 verify.py ntt26204.json
python3 bridge.py 25897
python3 measure.py ntt25897
python3 deployment.py
```

`rebuild.py` reconstructs all three variants from the included 27,912-gas runtime in `prior.hex`. It verifies the code and source hashes against the gas reports. Run `python3 bridge.py 25892` and `python3 boundary.py` to repeat the historical comparison and its negative control.

To try a direct stock proof, run `python3 verify.py ntt25897.json`. The local wrapper allows 420 seconds. Use a fresh copy for the experimental checker so local reports stay separate.

### Search replay

```sh
c++ -O3 -std=c++17 search/search.cpp -o /tmp/ntt4747-search
/tmp/ntt4747-search row < search/row.txt
/tmp/ntt4747-search tile < search/tile.txt
```

The final line in each run matched `rowplan` and `tileplan` in `rebuild.py` on the original Apple clang build. The optional second argument changes the seed. Beam search is heuristic. Equivalent sorting ties may differ across standard libraries. A schedule from a new run needs independent verification.

### Proposed verifier change

[PR #356](https://github.com/MuncleUscles/pnp.fun/pull/356) adds a per-formula rewrite that handles nested ORs and deduplicates shared terms. It includes eight regression cases. For the [current report](diagnostic/pr-356-ntt25897.json), set PYTHONPATH to [the exact PR revision](https://github.com/ryssroad/pnp.fun/commit/1dbf29633eeededf78ba1e21dc3f62704ac00fde) and run `python3 verify.py ntt25897.json` in a fresh copy of the experiment. The [original PR report](diagnostic/pr-356-report.json) is for `ntt25892.json`, which took 14.966 s on the same revision.

### Initial isolated verifier experiment

The original 25,892-gas combined guard produces byte conditions like `(a | b | c | d) == 0`. The stock integer lifting step does not automatically record all four individual zero facts. The experimental patch replaces a positive byte-wide zero equality by its equivalent conjunction before lifting. It does not change the EVM bytecode, target bounds or any proof budgets. The diagnostic direct run completed in 16.914 s and reproduced in 14.791 s on a fresh copy. Its report in `diagnostic/patched-report.json` was produced with this change and must be kept separate from stock results. The check of the guard identity and 15 decision comparisons can also run against the stock verifier.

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
