"""Independent transitive equivalence check. This is not a portal preflight."""
import hashlib
import json
from pathlib import Path
from ratchet import evm_miter as M, evm_gas

root = Path(__file__).resolve().parent

def read(gas):
    path = root / f'ntt{gas}.json'
    return M.parse_artifact(json.loads(path.read_text()))

if __name__ == '__main__':
    target, slow = read(26204)
    tag, fast = read(25892)
    assert tag == target == "ethdilithium-nttfw256-evm"
    verified = json.loads((root / "ntt26204.verified.json").read_text())
    assert verified['bytecode_sha256'] == hashlib.sha256(slow).hexdigest()
    assert verified['reference_hash'] == M.reference_hash(M.load_target(target))
    with evm_gas.Anvil() as av:
        result = M.prove_equivalent(slow, fast, av, target_id=target)
    report = dict(intermediate=hashlib.sha256(slow).hexdigest(),
                  candidate=hashlib.sha256(fast).hexdigest(),
                  proof=result, kind="local pairwise equivalence only")
    print(json.dumps(report, indent=2))
    (root / 'pairwise.json').write_text(json.dumps(report, indent=2) + '\n')
