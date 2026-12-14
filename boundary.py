"""Exercise the combined range check, including wraparound after adding 8191."""
import hashlib
import json
from pathlib import Path
from ratchet import evm_gas, evm_miter as M

root = Path(__file__).resolve().parent
q = 8380417

def run():
    tag, candidate = M.parse_artifact(json.loads((root / 'ntt25892.json').read_text()))
    loaded = M.load_target(tag)
    ref = loaded["reference"]
    selector = bytes.fromhex(loaded["target"]["selector"])
    guard = bytes.fromhex('8184178517861716')
    assert candidate.count(guard) == 1
    # Negative control. Duplicating the second input word twice skips the first.
    mutant = candidate.replace(guard, bytes.fromhex('8184178517851716'))
    cases = [q, 0x01000000, 0xffffe001, 0xffffffff]
    checked = 0
    with evm_gas.Anvil() as av:
        for value in cases:
            for j in range(256):
                data = selector + bytes(j*4) + value.to_bytes(4,'big') + bytes((255-j)*4)
                assert not av.measure(ref,data)[0], (value,j)
                assert not av.measure(candidate,data)[0], (value,j)
                checked += 1
        data = selector + bytes.fromhex('ffffffff') + bytes(255*4)
        assert av.measure(mutant,data)[0]
    return dict(sha256=hashlib.sha256(candidate).hexdigest(), positions=256,
                invalid_values=[hex(v) for v in cases], checked=checked,
                negative_control="Omitting the first input word from the mask accepted 0xffffffff at index 0.")

if __name__ == '__main__':
    report = run()
    print(report)
    (root / 'boundary.json').write_text(json.dumps(report,indent=2) + '\n')
