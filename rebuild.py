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

def build():
    z = header()
    assert z[1:4] == push(1536) and z[40:42] == push(64)
    z = z[:1] + push(1536, 10) + z[4:40] + hx('58') + z[42:]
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
        p.append((at, at + 1, hx('60605116') + b[at:at + 1]))
    p.extend([(539, 540, hx('8063ff0000000260605280')), (606, 639, hx('606051')), (544, 547, hx('60405280640100000001900462ffffff02602052')), (572, 600, hx('602051')), (1051, 1079, hx('602051')), (1172, 1174, hx('5f1960801c606052') + b[1172:1174]), (8, 11, push(2176))])
    ins = [(pc, v) for pc, o, v in D.disassemble(b)[0] if 1172 <= pc < 2346 and v != None]
    for i, (pc, v) in enumerate(ins):
        if i % 77 in [18, 37, 56, 75]:
            p.append((pc, pc + b[pc] - 94, push(v + 32)))
    return rewrite(b, p, j)

if __name__ == '__main__':
    c = build()
    a = json.loads((root/'ntt27410.json').read_text())
    v = json.loads((root/'ntt27410.verified.json').read_text())
    assert c == bytes.fromhex(a['bytecode'][2:])
    assert a['source'] == (root/'ntt27410.yul').read_text()
    assert hashlib.sha256(c).hexdigest() == v['bytecode_sha256']
    assert hashlib.sha256(a['source'].encode()).hexdigest() == v['report']['source']['source_sha256']
    print(len(c), v['metric_value'], v['bytecode_sha256'])
