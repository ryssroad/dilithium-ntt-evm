# SPDX-License-Identifier: MIT
"""Deploy the actual runtimes to a private Anvil and test the nonpayable ABI."""
import hashlib
import json
import os
from pathlib import Path
import random
import socket
import subprocess
import tempfile
import time
from urllib.request import Request, urlopen

from ratchet import evm_miter

ROOT = Path(__file__).resolve().parent
Q = 8380417
ANVIL = os.environ.get("RATCHET_ANVIL", "anvil")
SOLC = os.environ.get("RATCHET_SOLC", "solc")


def artifact(gas):
    return evm_miter.parse_artifact(json.loads((ROOT / f"ntt{gas}.json").read_text()))


def pack(values):
    # Each ABI word contains eight coefficients, least significant lane first.
    return b"".join(
        sum(values[i+j] << (32*j) for j in range(8)).to_bytes(32, "big")
        for i in range(0, 256, 8)
    )


def evaluate(coefficients, roots):
    """Direct polynomial evaluation, independent of the butterfly implementation."""
    output = []
    for root in roots:
        acc = 0
        for coeff in reversed(coefficients):
            acc = (acc * root + coeff) % Q
        output.append(acc)
    return "0x" + pack(output).hex()


def wrapper(address):
    source = """// SPDX-License-Identifier: MIT
pragma solidity 0.8.37;
interface INTT {
    function nttFw(uint256[32] calldata x) external view returns (uint256[32] memory);
}
contract UseNTT {
    function nttFw(uint256[32] calldata x) external view returns (uint256[32] memory) {
        return INTT(address(bytes20(hex"TARGET"))).nttFw(x);
    }
}
""".replace("TARGET", address[2:])
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp) / "UseNTT.sol"
        path.write_text(source)
        compiled = subprocess.check_output([
            SOLC, "--evm-version", "prague", "--optimize", "--combined-json", "bin", str(path)
        ])
    return next(c["bin"] for name, c in json.loads(compiled)["contracts"].items()
                if name.endswith(":UseNTT"))


class Chain:
    def __init__(self, port):
        self.url = f"http://127.0.0.1:{port}"
        self.sender = None

    def rpc(self, method, *params, allow_revert=False):
        payload = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
        req = Request(self.url, data=json.dumps(payload).encode(),
                      headers={"Content-Type": "application/json"})
        with urlopen(req, timeout=15) as response:
            reply = json.load(response)
        if "error" in reply:
            if allow_revert and "revert" in reply["error"]["message"].lower():
                return None
            raise RuntimeError(reply["error"])
        return reply["result"]

    def mine(self, data, to=None, value=0, success=True):
        tx = {"from": self.sender, "data": "0x" + data.hex(),
              "value": hex(value), "gas": hex(8_000_000)}
        if to:
            tx["to"] = to
        txid = self.rpc("eth_sendTransaction", tx)
        self.rpc("evm_mine")
        receipt = self.rpc("eth_getTransactionReceipt", txid)
        assert int(receipt["status"], 16) == int(success), txid
        return receipt

    def deploy(self, code):
        # Ten bytes of creation code copy and return the exact runtime.
        init = b"\x61" + len(code).to_bytes(2, "big") + bytes.fromhex("80600a5f395ff3")
        address = self.mine(init + code)["contractAddress"]
        assert self.rpc("eth_getCode", address, "latest") == "0x" + code.hex()
        return address

    def call(self, address, data, value=0):
        tx = {"from": self.sender, "to": address, "data": "0x" + data.hex(),
              "value": hex(value), "gas": hex(3_000_000)}
        return self.rpc("eth_call", tx, "latest", allow_revert=True)


def check(chain):
    tag, code = artifact(25897)
    old_tag, old_code = artifact(25892)
    assert tag == old_tag == "ethdilithium-nttfw256-evm"
    loaded = evm_miter.load_target(tag)
    selector = bytes.fromhex(loaded["target"]["selector"])
    expected_hash = json.loads((ROOT / "ntt25897.gas.json").read_text())["sha256"]
    assert hashlib.sha256(code).hexdigest() == expected_hash
    candidate = chain.deploy(code)
    previous = chain.deploy(old_code)
    reference = chain.deploy(loaded["reference"])
    caller = chain.mine(bytes.fromhex(wrapper(candidate)))["contractAddress"]
    destinations = {"candidate": candidate, "reference": reference, "wrapper": caller}

    roots = [pow(1753, 2 * int(f"{i:08b}"[::-1], 2) + 1, Q) for i in range(256)]
    assert len(set(roots)) == 256 and all(pow(r, 256, Q) == Q-1 for r in roots)
    rng = random.Random(4747)
    valid = [[0]*256, [1]*256, [Q-1]*256, list(range(256)), [0, Q-1]*128]
    valid += [[rng.randrange(Q) for _ in range(256)] for _ in range(64)]
    for i, coeffs in enumerate(valid):
        data = selector + pack(coeffs)
        expected = evaluate(coeffs, roots)
        for label, address in destinations.items():
            assert chain.call(address, data) == expected, (label, i)

    # Use the same last valid input for all value tests. This distinguishes
    # rejection of ETH from a revert caused by invalid coefficients.
    amounts = [1, 2, 256, 2**64]
    assert chain.call(previous, data, 1) == expected
    for amount in amounts:
        for label, address in destinations.items():
            assert chain.call(address, data, amount) is None, (label, amount)
    chain.mine(data, candidate, value=1, success=False)
    assert int(chain.rpc("eth_getBalance", candidate, "latest"), 16) == 0

    receipts = {}
    for label, address in destinations.items():
        receipt = chain.mine(data, address)
        trace = chain.rpc("debug_traceTransaction", receipt["transactionHash"],
                          {"disableMemory": True, "disableStorage": True, "disableStack": True})
        ops = trace["structLogs"]
        if address == caller:
            assert any(step["op"] == "STATICCALL" for step in ops)
        depth = max(step["depth"] for step in ops)
        frame = [step for step in ops if step["depth"] == depth]
        gas = frame[0]["gas"] - frame[-1]["gas"] + frame[-1]["gasCost"]
        assert gas == (265723 if address == reference else 25897)
        receipts[label] = {"tx_gas": int(receipt["gasUsed"], 16), "ntt_frame_gas": gas}

    invalid = [b"", selector, data[:-1], bytes(4) + data[4:]]
    for value in (Q, 1 << 24, 0xffffe001, 0xffffffff):
        for i in range(256):
            invalid.append(selector + pack([0]*i + [value] + [0]*(255-i)))
    for i, calldata in enumerate(invalid):
        for label, address in destinations.items():
            assert chain.call(address, calldata) is None, (label, i)

    return {"sha256": expected_hash, "chain_id": 31337, "hardfork": "prague",
            "anvil": chain.rpc("web3_clientVersion"), "seed": 4747,
            "valid_inputs": len(valid), "invalid_inputs": len(invalid),
            "rejected_wei": amounts, "mined_1_wei_status": 0, "candidate_balance_wei": 0,
            "previous_runtime_accepted_1_wei_in_eth_call": True,
            "sample_zero_value_transactions": receipts}


def run():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    chain = Chain(port)
    proc = subprocess.Popen([
        ANVIL, "--host", "127.0.0.1", "--port", str(port), "--chain-id", "31337",
        "--hardfork", "prague", "--accounts", "1", "--no-mining", "--steps-tracing",
        "--silent"
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(200):
            if proc.poll() is not None:
                raise RuntimeError("Local Anvil failed to start")
            try:
                chain_id = chain.rpc("eth_chainId")
                break
            except OSError:
                time.sleep(0.05)
        else:
            raise TimeoutError("Local Anvil did not start")
        assert int(chain_id, 16) == 31337
        chain.sender = chain.rpc("eth_accounts")[0]
        return check(chain)
    finally:
        proc.terminate()
        proc.wait(timeout=10)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run with Python assertions enabled")
    result = json.dumps(run(), indent=2)
    print(result)
    (ROOT / "deployment-25897.json").write_text(result + "\n")
