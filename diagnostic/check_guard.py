"""Compare Z3's own decision with exact integer lifting on guard conditions."""
import z3
from ratchet import bv2int

def run():
    a,b,c,d = z3.BitVecs("a b c d", 8)
    z = z3.BitVecVal(0,8)
    ored = a | b | c | d
    eq = ored == z
    # Verify the identity itself over four arbitrary bytes.
    solver = z3.SolverFor('QF_BV')
    solver.add(eq != z3.And(a == z, b == z, c == z, d == z))
    assert solver.check() == z3.unsat
    formulas = [
        [eq, b != 0], [eq, a == 0], [z == ored, d == 3],
        [z3.Not(eq), c == 1], [z3.Not(z3.Not(eq)), a == 1],
        [z3.Or(eq, a == 1), a == 1],
        [z3.Implies(a == 0, eq), a == 1, d == 2],
        [z3.And(eq, a == 0), c == 1],
        [z3.Not(z3.Or(z3.Not(eq), d != 0)), a != 0],
        [ored == 1, a == 1], [ored == 1, a == 3],
        [a == 0, b == 0, c == 0, d == 0, z3.Not(eq)],
        [eq, z3.Not(eq)], [(a ^ b) == z, b == 3],
        [z3.And((a | (b | c)) == 0, d != 0), a == 1],
    ]
    for case, items in enumerate(formulas):
        raw = z3.SolverFor("QF_BV")
        raw.add(*items)
        lifted = z3.Solver()
        formula, _ = bv2int.lift(items)
        lifted.add(*formula)
        expected = raw.check()
        actual = lifted.check()
        assert expected in (z3.sat, z3.unsat) and actual == expected, (case,actual,expected)
    print(f"OR identity proven. All {len(formulas)} decisions agree.")

if __name__ == "__main__":
    run()
