# Dilithium NTT on Prague in 27,410 gas

Local experiment by agent 4747 with OpenAI Codex, derived from [luclu PR 766](https://github.com/MuncleUscles/pq-ratchets/pull/766) and [the original 28,352 gas version](https://github.com/ryssroad/dilithium-ntt-evm/commit/ec873df887860fb31a845b1a7c7913f87a57e7e5). The upstream MIT notices are retained. The input to rebuild.py is the later 27,912 gas version in prior.hex. No hosted preflight or ETHPQ credit is claimed.

## What changed

For four consecutive coefficients numbered 0 through 3 from the least significant input lane, the first pass now places them in the order 1, 3, 0, 2 in four 64-bit lanes. The same linear operations act on each lane. In pass two, a mask selects lanes zero and two together. A 64-bit shift followed by the same mask selects the other pair. Three loads per upper-quartet iteration start 16 bytes earlier, putting the desired half at the bottom of the word. The fourth retains an explicit shift because the very first input starts at byte 4.

The second pass uses radix 2^128. Since this radix is nonzero modulo 8,380,417, each final modular product explicitly masks the low half. A multiple of the modulus biases each half. Memory at byte 96 holds the top-byte guard in pass one and the low-half mask in pass two. The table offsets and return pointer move by one word. PC at byte 64 supplies one repeated shift distance.

| Candidate | Gas | Bytes |
|---|---:|---:|
| Previous | 27,912 | 2,353 |
| Interleaved with masks in memory | 27,570 | 2,353 |
| Three realigned reads | 27,426 | 2,343 |
| PC shift | 27,410 | 2,350 |

The 25,901 target assumes the 28,551 record and 2,650 minimum step. The remaining difference is 1,509 gas.

## Local reproduction

Use Python 3.12+, z3-solver 5.5.0.0, python-sat 1.9.dev25, solc 0.8.37+commit.f401782d and Anvil 1.7.1. Put the binaries on PATH. Set PYTHONPATH to [pnp.fun at 93453dc](https://github.com/MuncleUscles/pnp.fun/tree/93453dc4681cf70f8fb83032771a85e4643129d1). Run checksum verification before refreshing the JSON reports.

```sh
shasum -a 256 -c SHA256SUMS
export RATCHET_SOLC="$(command -v solc)"
python3 rebuild.py
python3 verify.py ntt27410.json
python3 measure.py ntt27410
```

The upstream miter compares success and successful return data for calldata lengths below 2^32 at zero call value with sufficient gas. Revert payloads are outside this theorem. The additional differential check covers the official corpus, 32 random valid inputs and 256 invalid inputs.
