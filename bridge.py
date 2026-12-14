"""Independent transitive equivalence check. This is not a portal preflight."""
import argparse
import hashlib
import json
from pathlib import Path
from ratchet import evm_miter as M, evm_gas

root = Path(__file__).resolve().parent

def read(gas):
    path = root / f'ntt{gas}.json'
    return M.parse_artifact(json.loads(path.read_text()))

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('gas', nargs='?', type=int, choices=(25892, 25897), default=25897)
    gas = parser.parse_args().gas
    target, slow = read(26204)
    tag, fast = read(gas)
    assert tag == target == "ethdilithium-nttfw256-evm"
    verified = json.loads((root / "ntt26204.verified.json").read_text())
    assert verified['bytecode_sha256'] == hashlib.sha256(slow).hexdigest()
    assert verified['reference_hash'] == M.reference_hash(M.load_target(target))
    with evm_gas.Anvil() as av:
        result = M.prove_equivalent(slow, fast, av, target_id=target)
    assert result['candidate_worst_gas'] == result['candidate_worst_case']['revm_gas'] == gas
    report = dict(intermediate=hashlib.sha256(slow).hexdigest(),
                  candidate=hashlib.sha256(fast).hexdigest(),
                  proof=result, kind="local pairwise equivalence only")
    print(json.dumps(report, indent=2))
    output = 'pairwise.json' if gas == 25892 else 'pairwise-25897.json'
    (root / output).write_text(json.dumps(report, indent=2) + '\n')
