"""Measure reconstructed artifacts via the project's own gas and source checks."""

from pathlib import Path
import sys
import json
import hashlib
import random
from ratchet import evm_miter as M, symbolic_evm as S, evm_gas

root = Path(__file__).resolve().parent


def check(path, extra=True):
    art = json.loads(path.read_text())
    t, c = M.parse_artifact(art)
    d = M.load_target(t)
    M.check_codesize(d["target"], c, "candidate")
    r = dict(
        sha256=hashlib.sha256(c).hexdigest(),
        size=len(c),
        source=M.check_source(d["target"], art, c),
        target=t,
    )
    with evm_gas.Anvil() as anvil:
        r["anvil"] = str(anvil.version)
        r["corpus_gas"] = M.measure_gas(d, c, anvil)
        shared = S.Shared(S.Calldata())
        outs = S.execute(c, shared, "candidate")
        r["maximum"] = M.worst_case_gas(
            c, outs, shared.axioms(), shared, "candidate", anvil
        )
        print(path.name, len(c), r["corpus_gas"], r["maximum"]["gas"], flush=True)
        if extra:
            rng = random.Random(4747)
            q = 8380417

            def enc(seq):
                return bytes.fromhex(d["target"]["selector"]) + b"".join(
                    x.to_bytes(4, "big") for x in seq
                )

            samples = [enc([rng.randrange(q) for _ in range(256)]) for _ in range(32)]
            samples += [
                enc([q - 1] * j + [q] + [q - 1] * (255 - j)) for j in range(256)
            ]
            for j, x in enumerate(samples):
                a = anvil.measure(d["reference"], x)
                b = anvil.measure(c, x)
                if (
                    a[0] != b[0]
                    or a[0] != (j < 32)
                    or a[0]
                    and (a[1] != b[1] or b[2] != r["maximum"]["gas"])
                ):
                    raise RuntimeError(j)
            r["differential"] = dict(corpus=20, repeats=2, random=32, invalid=256)
    path.with_suffix(".gas.json").write_text(json.dumps(r, indent=2))


if __name__ == "__main__":
    for p in sys.argv[1:]:
        check(root / (p + ".json"), p.startswith("ntt"))
