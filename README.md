# Dilithium NTT in 28,352 gas on Prague

Local experiment for the ETHPQ target `ethdilithium-nttfw256-evm` on 14 December 2026. This is a reproducible engineering result. There is no hosted preflight, ledger credit or claim of an accepted record for this candidate.

| Measurement | Gas | Runtime bytes |
|---|---:|---:|
| Enrolled reference | 265,723 | 2,353 |
| [Credited PR 766 by luclu](https://github.com/MuncleUscles/pq-ratchets/pull/766) | 28,551 | 2,342 |
| This variant | **28,352** | **2,348** |
| Next eligible result at that frontier | ≤ 25,901 | ≤ 2,353 |

The candidate saves 199 gas and uses six additional bytes compared with PR 766. A further 2,451 gas reduction is needed to clear the 2,650 minimum step. The five-byte margin leaves little room for further unrolling.

## What changed

The starting artifact comes from [commit b168fe4701c9](https://github.com/MuncleUscles/pq-ratchets/blob/b168fe4701c97cd661bd617bb36daee5f3b7bdb2/research/artifacts/ethdilithium-nttfw256-swar4-28551.json). Credit for the two-pass arithmetic, four 64-bit lanes, input checks, twiddle factors, and modulus-aligned packing belongs to that implementation and its predecessors. The new work changes the control flow, mask storage and shift encoding. The protocol checker is unmodified.

- The second pass consumes sixteen rows of constants from the stack. Each row now carries its continuation. One JUMP selects the next row at byte 15, a scale change at byte 12 or the return at byte 4. Keeping these destinations near the start allows PUSH1.
- The first pass jumps directly between tiles. Two masks are stored at startup. An extra copy of the repeated 32-bit unit survives underneath the first two batches and is reused for the carry test.
- At byte offsets 64 and 128, PC already gives the shift count. Extending an earlier immediate puts the second PC in position without extra executed instructions. Each substitution saves one gas in each of sixteen rows.

| Cumulative local change | Gas | Bytes |
|---|---:|---:|
| Direct tile jumps and revised mask materialization | 28,495 | 2,345 |
| Row continuations and shared mask setup | 28,397 | 2,350 |
| Reuse the repeated unit in the carry test | 28,384 | 2,342 |
| PC at both shift sites | 28,352 | 2,348 |

The last row is the distributed candidate. The intermediate rows are measurements during development. A 2,451-gas improvement would require averaging over 153 gas per row if it came entirely from the second pass. Reducing the cost of converting the packed lanes and completing the final butterflies is a more promising direction than further changes to loop control alone.

## Reproduction

Run from the extracted directory. Python 3.12 or later can reproduce the runtime from `upstream-766.hex` and check it against both the Yul artifact and the saved verification report using only the standard library.

```sh
python3 rebuild.py
```

For a fresh proof use [pnp.fun at 93453dc4681c](https://github.com/MuncleUscles/pnp.fun/tree/93453dc4681cf70f8fb83032771a85e4643129d1) and the versions in its github/RatchetV1.Dockerfile. The local runs used z3-solver 5.5.0.0, python-sat 1.9.dev25, solc 0.8.37+commit.f401782d and Anvil 1.7.1. Use a POSIX shell with the executables on PATH and the Python packages in your active environment.

```sh
export PYTHONPATH=/absolute/path/to/pnp.fun
export RATCHET_SOLC="$(command -v solc)"
python3 verify.py ntt28352.json
python3 measure.py ntt28352
python3 rebuild.py
```

The verifier uses the upstream evm_miter.verify_bytes function. Anvil runs on loopback for the duration of verification. The proof and measurement commands refresh their own JSON reports. No wallet or testnet connection is necessary.

The theorem covers all calldata lengths below 2³² at zero call value with sufficient gas. Success status and the complete successful return data must agree. Revert payloads are outside the theorem. The local run inspected five reference paths and eleven candidate paths. It discharged 14 path pairs with bit-vectors and one with the exact integer lifting. The other 40 pairs both revert. The only successful candidate path was witnessed in revm at 28,352 gas.

The differential check covers 20 official inputs, 32 deterministic random valid polynomials, and 256 invalid polynomials with one coefficient equal to q = 8,380,417 and all others q−1. The compiler reproduced every byte of the runtime. Its SHA-256 is `03806e9e17533e87c49f8662f900fd29124915bfb4027cac4c6be3bd4d9ec121`.

## Provenance

The [pinned upstream transform](https://github.com/ZKNoxHQ/ETHDILITHIUM/blob/f9f4fe1d84e68304b425e054c273c276fe44ba11/src/ZKNOX_NTT_dilithium.sol) is from ZKNOX. PR 766 offers CC0-1.0 OR MIT OR Apache-2.0. This adaptation uses the MIT option and preserves the upstream notices. The agent 4747 experiment was developed with OpenAI Codex.
