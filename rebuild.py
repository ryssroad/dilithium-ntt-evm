# SPDX-License-Identifier: MIT
"""Rebuild the interleaved NTT from the prior 27,912 gas runtime."""
import hashlib
import json
from pathlib import Path
from ratchet import evm_disasm as D

root = Path(__file__).resolve().parent
b = bytes.fromhex((root/'prior.hex').read_text())
assert hashlib.sha256(b).hexdigest() == 'ea44c92da00ab9d0f095872e33bf3812814a483195185cd3bb295a6b0fdcbb21'
steps = [(p, o, v) for p, o, v in D.disassemble(b)[0] if 202 <= p < 498]
q = 8380417
bias = (1 << 127) // q * q

def push(n, l=0):
    width = max(l, (n.bit_length() + 7) // 8)
    return bytes([95 + width]) + n.to_bytes(width, 'big')

def hx(s):
    return bytes.fromhex(s)

def rewrite(program, sections, jumptable, replace=None):
    out = bytearray()
    ins, _ = D.disassemble(program)
    links = []
    start = {}
    for pc, op, v in ins:
        start[pc] = len(out)
        alt = False
        for x, y, s in sections:
            if x <= pc < y:
                if pc == x:
                    if type(s) == bytes:
                        out.extend(s)
                    else:
                        for el in s:
                            if type(el) == bytes:
                                out.extend(el)
                            else:
                                k, width = el
                                links.append((len(out) + 1, width, k))
                                out.extend(push(0, width))
                alt = True
                break
        if alt:
            continue
        if pc in jumptable:
            dst = jumptable[pc] if jumptable[pc] is not None else v
            width = op - 95
            links.append((len(out) + 1, width, dst))
            out.extend(push(0, width))
            continue
        out += bytes([op]) if v is None else push(v, op - 95)
    for loc, w, dst in links:
        out[loc:loc + w] = start[dst].to_bytes(w, 'big')
        assert out[start[dst]] == 91, (dst, start[dst])
    return bytes(out)

class DAG:

    def __init__(self):
        self.nodes = {}
        self.leaves = {}
        self.desc = {}
        self.level = {}

    def literal(self, n, value=None):
        if value != None:
            self.leaves[n] = push(value)
        self.desc[n] = set()
        self.level[n] = 0

    def node(self, n, args, op, comm):
        self.nodes[n] = [(args, op)]
        if comm:
            self.nodes[n].append((args[::-1], op))
        self.desc[n] = set(args).union(*(self.desc[u] for u in args))
        self.level[n] = 1 + sum((self.level[u] for u in args))

    def solve(self, goal, fn, limit=8, beam=1500, show=False, alllevel=0):
        prev = {goal: b''}
        first = limit
        result = {}
        for r in range(limit + 1):
            todo = list(prev.items())
            seen = set(prev)
            later = {}
            while todo:
                s, cod = todo.pop()
                k = s[-1]
                if k in s[:-1]:
                    ix = 126 + len(s) - s[:-1].rindex(k)
                    if ix <= 143:
                        if s[:-1] not in seen:
                            seen.add(s[:-1])
                            todo.append((s[:-1], bytes([ix]) + cod))
                        continue
                if k in self.leaves and (k not in 'mR' or not any((k in self.desc[u] for u in s[:-1]))):
                    if s[:-1] not in seen:
                        seen.add(s[:-1])
                        todo.append((s[:-1], self.leaves[k] + cod))
                    continue
                if k in self.nodes and (not any((k in self.desc[u] for u in s[:-1]))):
                    for seq, op in self.nodes[k]:
                        t = s[:-1] + seq
                        if t not in seen:
                            seen.add(t)
                            todo.append((t, op + cod))
                    continue
                if fn(s):
                    if s not in result or len(cod) < len(result[s]):
                        result[s] = cod
                        first = min(r, first)
                    if len(result) > 160:
                        break
                if r >= min(first + alllevel, limit):
                    continue
                if len(s) > 27:
                    continue
                for i, el in enumerate(s[:-1]):
                    if len(s) - i > 17:
                        continue
                    if el not in self.nodes and el not in self.leaves and (el not in s[i + 1:]):
                        continue
                    if (el not in self.leaves or el in 'mR') and el not in s[i + 1:] and any((el in self.desc[x] for x in s if x != el)):
                        continue
                    key = s[:i] + k + s[i + 1:-1] + el
                    later.setdefault(key, bytes([142 + len(s) - i]) + cod)
            if show:
                print(r, len(prev), len(seen), len(later), len(result), flush=True)
            if r >= min(first + alllevel, limit) or not later:
                break
            if len(later) > beam:

                def rank(s):
                    return len(s) * 0.7 + sum((self.level[x] for x in s)) * 0.11 - 0.62 * len({ch for ch in s if ch not in self.nodes})
                keys = sorted(later, key=rank)[:beam]
                prev = {s: later[s] for s in keys}
            else:
                prev = later
        return result

def header():
    g = DAG()
    g.literal('O')
    g.literal('m', ((1 << 64) - 1) * ((1 << 128) + 1))
    for n, (pair, off) in enumerate(zip(['ef', 'GH', 'AB', 'CD'], [0, 1024, 512, 1536])):
        x = str(n)
        y = str(n + 4)
        g.node(x, 'O', (push(off) + hx('01') if off else b'') + hx('51'), False)
        g.node(y, x, hx('60401c'), False)
        g.node(pair[0], x + 'm', hx('16'), True)
        g.node(pair[1], y + 'm', hx('16'), True)
    g.node('E', 'e', hx('5f5102') + push(bias * ((1 << 128) + 1)) + hx('01'), False)
    g.node('F', 'f', hx('5f5102'), False)
    return g.solve('DEFHGABC', lambda s: s == 'O', 10, 2200)['O']

def interleaved():
    z = header()
    z = z[:1] + push(1536, 6) + z[4:40] + hx('58') + z[42:]
    j = {pc: v for pc, op, v in D.disassemble(b)[0] if v in D.disassemble(b)[1] and b[pc + op - 94] in [86, 87]}
    j.update({521: 1171, 526: 1050, 547: 1036, 552: 557})
    p = [(16, 202, z), (524, 526, push(36)), (529, 530, push(4))]
    low = hx('60801b8060a01c17')
    high = hx('60801c8060a01b1760201c')
    for idx in (690, 693, 696, 699, 1085, 1093, 1101, 1106):
        p.append((idx, idx + 1, (low if idx != 1106 else high) + b[idx:idx + 1]))
    for pc in (1080, 1088, 1096):
        p.append((pc, pc + 3, push(int.from_bytes(b[pc + 1:pc + 3], 'big') - 16)))
    for pc, o, v in steps:
        if v != 132:
            continue
        p.append((pc, pc + 2, push(128)))
        at = pc + 6 if b[pc - 1] == 130 else pc + 4
        p.append((at, at + 1, hx('60801b') + b[at:at + 1]))
    p.extend([(4, 5, b[2349:] + b[4:5]), (2349, len(b), b''), (544, 547, hx('60405280640100000001900462ffffff02602052')), (572, 600, hx('602051')), (1051, 1079, hx('602051'))])
    ins = [(pc, v) for pc, o, v in D.disassemble(b)[0] if 1172 <= pc < 2346 and v != None]
    # In each 19-word row replace only the eight last-layer twiddles.
    # Each is multiplied by the inverse of 2**128 in the coefficient field.
    for i, (pc, v) in enumerate(ins):
        if i % 77 < 76 and i % 77 % 19 == 0:
            p.append((pc, pc + 2, push(v + 4)))
        elif i % 77 < 76 and 18 - i % 77 % 19 in (12, 4, 6, 17, 11, 13, 15, 16):
            p.append((pc, pc + b[pc] - 94, push(v * pow(2, -128, q) % q)))
    for pc in (517, 663, 1046):
        del j[pc]
        p.append((pc, pc + 3, push(4)))
    return rewrite(b, p, j)

C = interleaved()
U = (1 << 256) - 1
ins, ds = D.disassemble(C)
assert len(C) == 2349
rowplan = '20 pfhomklinbqcagjde 80333982328282168435838336163894368416813685168589820293168c81029587163798348036881697168e029902848f02039b028f8202019c02039c0201970280820191039a8882030297018282039402910185810395018385019b818301210323039a848603029b81830125032701029181830129032b8183012d032f'
tileplan = '16 9511108080959e2f30983e9f13148b1884171982821581811a591b59168392128a228327289532808a3399349b1c1d80821e591f5993249d3f449a20218c81269c25818129592a59238131942b2c8a812d59864388494a9a2e59358236378082385939593a3b80823c593d59409041428183468181475948594581814b594c59'


# Preserve the 1-gas saving from PC when a shift sits at byte 64.
# Widening other PUSH instructions to place the shift costs only code space.
def align(z, budget):
    dp = {(20, 0): b''}
    for pc, o, v in D.disassemble(z)[0]:
        if pc > 128:
            dp = {(a, k): r + z[pc:] for (a, k), r in dp.items()}
            break
        raw = z[pc:pc + 1 + (o - 95 if v != None else 0)]
        nv = {}
        for (a, k), r in dp.items():
            nv[a + len(raw), k] = r + raw
            if v == a and v in (64, 128):
                nv[a + 1, k + 1] = r + hx('58')
            if v and a < 128:
                for size in range(len(raw), min(33, len(raw) + budget - (len(r) - pc))):
                    nv.setdefault((a + 1 + size, k), r + push(v, size))
        dp = nv
    return min(((-cnt, len(p), p) for (n, cnt), p in dp.items() if len(p) <= budget + len(z)), default=(0, len(z), z))[2]


# Replay the selected reverse schedule in forward order.
# Bytes 32..47 tag projections, with the low bit selecting operand order.
# Bytes 50..53 load words, 54 shifts by 64, 55..56 scale, 57 emits the mask.
# Other bytes are ordinary EVM opcodes.
def expand(raw):
    body = bytearray()
    for op in raw:
        if 32 <= op < 48:
            j = (op - 32) // 2
            where = [203, 252, 280, 309, 346, 373, 405, 432][j]
            body += C[where:where + 4] + (hx('8260801c91819360801b') if not op % 2 else hx('8160801c9160801b8193')) + C[where + 14:where + 27]
            if j % 4 == 3:
                body += C[336:341]
        elif 50 <= op <= 53:
            off = [0, 1024, 512, 1536][op - 50]
            body += (push(off) + hx('01') if off else b'') + hx('51')
        elif op == 54:
            body += hx('60401c')
        elif op == 55:
            body += hx('5f5102') + push(bias * ((1 << 128) + 1)) + hx('01')
        elif op == 56:
            body += hx('5f5102')
        elif op == 57:
            body += push(((1 << 64) - 1) * ((1 << 128) + 1))
        else:
            body.append(op)
    return bytes(body)


# Replace the whole row body, relocate later absolute addresses and
# permute each row's 17 twiddles according to the chosen initial stack.
def candidate(line):
    sw, order, raw = line.split()
    assert sorted(order) == list("abcdefghijklmnopq")
    assert int(sw) == sum(144 <= tag <= 159 for tag in hx(raw))
    body = expand(hx(raw))
    z = align(body, 2353 - len(C) + 444 - len(body))
    new = bytearray(C[:20] + z + C[464:])
    shift = len(new) - len(C)
    for p, o, v in ins:
        if p >= 1168:
            break
        if v != None and v in ds and (v >= 465):
            if p not in (486, 491, 527, 534) and C[p + o - 94] not in (86, 87) and (v not in (1168, 1038, 1025, 540)):
                continue
            assert o == 97, (p, v)
            pos = p + 1 + (shift if p >= 465 else 0)
            new[pos:pos + 2] = (v + shift).to_bytes(2, 'big')
    frame = [(p, v) for p, o, v in ins if 1169 <= p < len(C) - 3]
    assert len(frame) == 308, len(frame)
    for i in range(0, 308, 77):
        for j in range(4):
            idx = i + 19 * j + 1
            a1 = frame[idx][0]
            end = frame[idx + 17][0]
            nums = [v for p, v in frame[idx:idx + 17]][::-1]
            block = b''.join((push(nums[ord(k) - 97]) for k in order[:17]))
            assert len(block) == end - a1
            new[a1 + shift:end + shift] = block
    return bytes(new)


# Translate edits expressed in offsets of the 26,965 runtime to the new row size.
def edit(code, sections):
    delta = len(code) - len(C)

    def move(p):
        return p + delta if p >= 464 else p
    j = {move(p): move(v) for p, o, v in ins if p in (0, 486, 491, 530, 535, 744, 1159, 1164)}
    return rewrite(code, [(move(p), move(e), r) for p, e, r in sections], j)


# Use the freed space to emit the range-check increment directly.
# The remaining mask goes at offset 64, preserving the original MSIZE.
def inlineinc():
    return [(505, 513, b''), (527, 529, push(64)), (555, 557, push(64)), (1039, 1041, push(64)), (624, 627, push(U // 4294967295 * 8191))]


# Both loop indices are 4 modulo 32 and can never equal 255.
def trim():
    return [(739, 742, push(255)), (1154, 1157, push(255))]

# Recover the expression graph of the sixteen intermediate stores.
# Nodes 0..15 correspond to existing stack slots, later ones to operations.
nodes = []
s = list(range(16))
out = []
for p, o, v in ins:
    if not 750 <= p < 1024:
        continue
    if v != None:
        if p == 750:
            s.append(16)
            nodes.append((-1, -1, push(v)))
        else:
            s.append(-v)
    elif 128 <= o <= 143:
        s.append(s[127 - o])
    elif 144 <= o <= 159:
        s[-1], s[142 - o] = (s[142 - o], s[-1])
    elif o == 89:
        out.append(s.pop())
    elif o == 82:
        pass
    elif o in (1, 2, 3):
        x, y = (s.pop(), s.pop())
        if o == 2:
            if x >= 0:
                x, y = (y, x)
            assert x < 0
            nodes.append((y, -1, push(-x) + hx('02')))
        else:
            nodes.append((y, x, bytes([o])))
        s.append(15 + len(nodes))
    else:
        assert False
assert not s


# Replay the selected expression order. A 0x59 marker emits MSIZE MSTORE.
def pass1(line):
    data = bytearray()
    for k in hx(line.split()[1]):
        if k >= 128:
            data.append(k)
        elif k == 89:
            data += hx('5952')
        else:
            data += nodes[k - 16][2]
    return [(750, 1024, bytes(data))]

def combined(more=()):
    return edit(candidate(rowplan), inlineinc() + trim() + pass1(tileplan) + list(more))

def build(gas):
    if gas == 26204:
        return combined()
    if gas in (25892, 25897):
        # Using the same high-byte mask on the OR of all four words
        # detects the same invalid inputs as four disjoint masked lanes.
        changes = [(597, 621, hx("8184178517861716"))]
        if gas == 25897:
            # Reuse the existing length/selector failure branch. OR in the
            # full CALLVALUE word before PUSH1 4, JUMPI. No truncation.
            assert C[482:486] == hx("17600457")
            changes.append((483, 485, hx("34176004")))
        return combined(changes)
    raise ValueError(gas)


if __name__ == "__main__":
    for gas in (26204, 25892, 25897):
        binary = build(gas)
        stem = root / f"ntt{gas}"
        art = json.loads(stem.with_suffix(".json").read_text())
        report = json.loads(stem.with_suffix(".gas.json").read_text())
        assert binary == bytes.fromhex(art["bytecode"][2:])
        assert art["source"] == stem.with_suffix(".yul").read_text()
        assert hashlib.sha256(binary).hexdigest() == report["sha256"]
        assert hashlib.sha256(art["source"].encode()).hexdigest() == report["source"]["source_sha256"]
        assert len(binary) == report["size"] <= 2353
        assert report["maximum"]["gas"] == report["maximum"]["revm_gas"] == gas
        print(gas, len(binary), report["sha256"])
