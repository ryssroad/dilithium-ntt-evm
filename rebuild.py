# SPDX-License-Identifier: MIT
"""Rebuild the 28,352 gas runtime from pq-ratchets PR 766. Standard library only."""

from hashlib import sha256
from pathlib import Path
import json

ROOT = Path(__file__).resolve().parent
ORIGINAL = "ac84cb5948e00b872794de69a0d753740a78f2580820aa1f4b6bc0a659f22295"
EXPECTED = "03806e9e17533e87c49f8662f900fd29124915bfb4027cac4c6be3bd4d9ec121"
B = bytes.fromhex


def push(value, width=0):
    width = max(width, (value.bit_length() + 7) // 8)
    return bytes([0x5F + width]) + value.to_bytes(width, "big")


def table(old):
    # The old LIFO table has a final zero followed by four batches.
    # Each batch holds a zero, four rows of 18 constants, and a scale.
    items = []
    pos = 0x2A9
    while pos < 0x724:
        size = old[pos] - 0x5F
        if not 0 <= size <= 32:
            raise ValueError("Expected an immediate in the table")
        items.append(old[pos : pos + 1 + size])
        pos += size + 1
    if pos != 0x724 or len(items) != 297 or items[0] != push(0):
        raise ValueError("Unexpected original table")
    stream = iter(items[1:])
    result = bytearray()
    for group in range(4):
        if next(stream) != push(0):
            raise ValueError("Missing group marker")
        for row in range(4):
            # At each row end one JUMP selects return, change scale, or next row.
            destination = 15 if row else (12 if group else 4)
            result += push(destination)
            for _ in range(18):
                result += next(stream)
        result += next(stream)
    result += push(12) + B("56")
    return bytes(result)


def build(old):
    if sha256(old).hexdigest() != ORIGINAL:
        raise ValueError("The input must be the exact 2,342-byte version from PR 766")
    # Put all three second-pass entry points below 256 for PUSH1.
    out = bytearray(B("610000565b") + old[0x91B:0x922] + old[0x724:0x910] + B("56"))
    if any(out[idx] != 0x5B for idx in [4, 12, 15]):
        raise ValueError("Bad continuation table")
    if [out[i : i + 2] for i in (64, 115, 121)] != [B("6040"), B("6080"), B("6080")]:
        raise ValueError("Unexpected shift sites")
    # PC costs 2 gas. The extra bytes in PUSH9 cost no execution gas.
    out[64:66] = B("58")
    out[114:116] = push(128, 9)
    out[128:130] = B("58")
    out[1:3] = len(out).to_bytes(2, "big")
    out += B("5b")
    remap = {}
    refs = []

    def link(old_pc):
        refs.append((len(out) + 1, old_pc))
        out.extend(push(0, 2))

    def keep(start, end):
        remap[start] = len(out)
        out.extend(old[start:end])

    keep(0, 0x11)
    link(0x922)
    keep(0x14, 0x15)
    link(0x2A8)
    out += push(32)
    link(0x241)
    out += push(0)
    # Keep REP32 below the current frame for the final carry check.
    # M[32] holds the top-byte mask, M[64] the increment.
    out += B("5f1963ffffffff90048063ff0000000260205280611fff025952")
    link(0x22A)
    out += push(36)
    link(0x41)
    out += push(4)
    keep(0x41, 0x5B)
    out += B("602051")
    keep(0x7C, 0x94)
    link(0x922)
    keep(0x97, 0x98)
    out += B("604051")
    keep(0xB7, 0xCB)
    mask = push(0xFFFFFF * sum(1 << (64 * i) for i in range(4)))
    out += mask
    keep(0xCE, 0x10C)
    link(0x41)
    keep(0x10F, 0x111)
    keep(0x111, 0x225)
    keep(0x22A, 0x22B)
    out += B("63ff800000025f51")
    keep(0x23C, 0x23D)
    link(0x922)
    keep(0x240, 0x241)
    keep(0x241, 0x247)
    out += mask
    keep(0x24A, 0x29A)
    link(0x241)
    keep(0x29D, 0x29F)
    link(0x111)
    keep(0x2A2, 0x2A3)
    keep(0x2A8, 0x2A9)
    out += table(old)
    keep(0x922, len(old))
    for addr, src in refs:
        if out[remap[src]] != 0x5B:
            raise ValueError("Jump target is not a JUMPDEST")
        out[addr : addr + 2] = remap[src].to_bytes(2, "big")
    return bytes(out)


if __name__ == "__main__":
    code = build(B((ROOT / "upstream-766.hex").read_text()))
    candidate = json.loads((ROOT / "ntt28352.json").read_text())
    verified = json.loads((ROOT / "ntt28352.verified.json").read_text())
    if not (
        sha256(code).hexdigest() == EXPECTED == verified["bytecode_sha256"]
        and "0x" + code.hex() == candidate["bytecode"]
        and candidate["source"] == (ROOT / "ntt28352.yul").read_text()
        and sha256(candidate["source"].encode()).hexdigest()
        == verified["report"]["source"]["source_sha256"]
    ):
        raise ValueError("Candidate or report mismatch")
    print(
        "Bytecode and source match the saved local report.",
        len(code),
        "bytes",
        EXPECTED,
    )
