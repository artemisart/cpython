import dis
import operator
import sys
import unittest

from test.support import (
    cpython_only, requires_specialization, check_impl_detail)
from test.support.import_helper import import_module

if check_impl_detail(cpython=False):
    raise unittest.SkipTest('implementation detail specific to cpython')

_testinternalcapi = import_module("_testinternalcapi")

THRESHOLD = _testinternalcapi.SPECIALIZATION_THRESHOLD

OPS = [
    ("<", operator.lt),
    ("<=", operator.le),
    ("==", operator.eq),
    ("!=", operator.ne),
    (">", operator.gt),
    (">=", operator.ge),
]

NAN = float("nan")
INF = float("inf")

# Enough executions to get past the post-miss specialization cooldown.
RESPEC = 200


class MyFloat(float):
    pass


class MyInt(int):
    pass


def _compile_expr(expr):
    ns = {}
    src = (
        "def f(a, b, n):\n"
        "    c = None\n"
        "    for _ in range(n):\n"
        f"        c = a {expr} b\n"
        "    return c\n"
    )
    exec(src, ns)
    return ns["f"]


def _compile_branch(expr):
    ns = {}
    src = (
        "def f(a, b, n):\n"
        "    c = 0\n"
        "    for _ in range(n):\n"
        f"        if a {expr} b:\n"
        "            c += 1\n"
        "    return c\n"
    )
    exec(src, ns)
    return ns["f"]


class CompareOpFloatLongSpecializationTests(unittest.TestCase):
    def assert_specialized(self, f, opname):
        instructions = dis.get_instructions(f, adaptive=True)
        opnames = {instruction.opname for instruction in instructions}
        self.assertIn(opname, opnames)

    def assert_no_opcode(self, f, opname):
        instructions = dis.get_instructions(f, adaptive=True)
        opnames = {instruction.opname for instruction in instructions}
        self.assertNotIn(opname, opnames)

    @cpython_only
    @requires_specialization
    def test_specialize_float_long(self):
        for expr, op in OPS:
            with self.subTest(expr=expr, order="float-long"):
                f = _compile_expr(expr)
                self.assertIs(f(1.5, 2, THRESHOLD), op(1.5, 2))
                self.assert_specialized(f, "COMPARE_OP_FLOAT_LONG")
                self.assert_no_opcode(f, "COMPARE_OP")
                self.assert_no_opcode(f, "COMPARE_OP_LONG_FLOAT")
            with self.subTest(expr=expr, order="long-float"):
                f = _compile_expr(expr)
                self.assertIs(f(2, 1.5, THRESHOLD), op(2, 1.5))
                self.assert_specialized(f, "COMPARE_OP_LONG_FLOAT")
                self.assert_no_opcode(f, "COMPARE_OP")
                self.assert_no_opcode(f, "COMPARE_OP_FLOAT_LONG")

    @cpython_only
    @requires_specialization
    def test_specialize_float_long_branch(self):
        # An `if a <op> b:` comparison is compiled as COMPARE_OP with the
        # fifth-lowest oparg bit set (fused TO_BOOL). The specialization
        # must keep working for that form.
        for expr, op in OPS:
            with self.subTest(expr=expr, order="float-long"):
                f = _compile_branch(expr)
                self.assertEqual(f(1.5, 2, THRESHOLD),
                                 sum(op(1.5, 2) for _ in range(THRESHOLD)))
                self.assert_specialized(f, "COMPARE_OP_FLOAT_LONG")
                self.assert_no_opcode(f, "COMPARE_OP")
            with self.subTest(expr=expr, order="long-float"):
                f = _compile_branch(expr)
                self.assertEqual(f(2, 1.5, THRESHOLD),
                                 sum(op(2, 1.5) for _ in range(THRESHOLD)))
                self.assert_specialized(f, "COMPARE_OP_LONG_FLOAT")
                self.assert_no_opcode(f, "COMPARE_OP")

    @cpython_only
    @requires_specialization
    def test_exact_semantics_grid(self):
        floats = [
            NAN, INF, -INF, -0.0, 0.0, 0.5, 1.5, -1.5, 2.0, -2.0,
            2.0**30, -2.0**30, 2.0**53, -2.0**53, 1e300, -1e300,
        ]
        bits = sys.int_info.bits_per_digit
        limit = (1 << bits) - 1
        ints = [
            0, 1, -1, 2, -2, 3,
            limit - 1, -(limit - 1), limit, -limit,  # compact boundary
            limit + 1, -(limit + 1),                # just outside compact
            2**53 - 1, 2**53, 2**53 + 1,
            2**63, -(2**63), 10**400,               # big ints
        ]
        for expr, op in OPS:
            for x in floats:
                with self.subTest(expr=expr, order="float-long", x=x):
                    f_fl = _compile_expr(expr)
                    f_fl(x, 2, THRESHOLD)
                    if type(x) is float:
                        self.assert_specialized(f_fl, "COMPARE_OP_FLOAT_LONG")
                    for y in ints:
                        with self.subTest(y=y):
                            expected = op(x, y)
                            res = f_fl(x, y, 1)
                            self.assertIs(res, expected)
                            self.assertIs(type(res), bool)
            for x in floats:
                with self.subTest(expr=expr, order="long-float", x=x):
                    f_lf = _compile_expr(expr)
                    f_lf(2, x, THRESHOLD)
                    if type(x) is float:
                        self.assert_specialized(f_lf, "COMPARE_OP_LONG_FLOAT")
                    for y in ints:
                        with self.subTest(y=y):
                            expected = op(y, x)
                            res = f_lf(y, x, 1)
                            self.assertIs(res, expected)
                            self.assertIs(type(res), bool)

    @cpython_only
    @requires_specialization
    def test_bool_and_subclass_semantics(self):
        values = [
            True, False, MyInt(2), MyInt(0), MyInt(-1),
            MyFloat(1.5), MyFloat(float("nan")), MyFloat(0.0),
        ]
        for expr, op in OPS:
            f = _compile_expr(expr)
            f(1.5, 2, THRESHOLD)
            self.assert_specialized(f, "COMPARE_OP_FLOAT_LONG")
            for v in values:
                with self.subTest(expr=expr, float_first=v):
                    self.assertIs(f(1.5, v, 1), op(1.5, v))
                    self.assertIs(f(v, 2, 1), op(v, 2))
                    self.assertIs(f(v, 1.5, 1), op(v, 1.5))
            f2 = _compile_expr(expr)
            f2(2, 1.5, THRESHOLD)
            self.assert_specialized(f2, "COMPARE_OP_LONG_FLOAT")
            for v in values:
                with self.subTest(expr=expr, long_first=v):
                    self.assertIs(f2(v, 1.5, 1), op(v, 1.5))
                    self.assertIs(f2(2, v, 1), op(2, v))
                    self.assertIs(f2(1.5, v, 1), op(1.5, v))

    @cpython_only
    @requires_specialization
    def test_non_exact_types_do_not_specialize(self):
        pairs = [
            (1.5, True), (True, 1.5), (1.5, False),
            (1.5, 2**30), (2**30, 1.5),
            (1.5, 2**40), (2**40, 1.5),
            (1.5, 10**400), (10**400, 1.5),
            (MyFloat(1.5), 2), (2, MyFloat(1.5)),
            (MyInt(2), 1.5), (1.5, MyInt(2)),
        ]
        for a, b in pairs:
            for expr, op in OPS:
                with self.subTest(expr=expr, a=a, b=b):
                    f = _compile_expr(expr)
                    expected = op(a, b)
                    res = None
                    for _ in range(THRESHOLD * 2):
                        res = f(a, b, 1)
                    self.assertIs(res, expected)
                    self.assert_no_opcode(f, "COMPARE_OP_FLOAT_LONG")
                    self.assert_no_opcode(f, "COMPARE_OP_LONG_FLOAT")
                    opnames = {
                        i.opname for i in dis.get_instructions(f, adaptive=True)
                    }
                    self.assertIn("COMPARE_OP", opnames)

    @cpython_only
    @requires_specialization
    def test_mixed_operand_flips_deopt_correctly(self):
        f = _compile_expr("<")
        f(1.5, 2, THRESHOLD)
        self.assert_specialized(f, "COMPARE_OP_FLOAT_LONG")
        # Right operand becomes an exact float: the TOS int guard misses.
        self.assertIs(f(1.5, 2.0, 1), True)
        self.assertIs(f(1.5, 0.5, 1), False)
        # Right operand becomes a float subclass: also misses.
        self.assertIs(f(1.5, MyFloat(2.0), 1), True)
        # Left operand becomes an exact int: the NOS float guard misses.
        self.assertIs(f(1, 2, 1), True)
        self.assertIs(f(2, 1, 1), False)
        # Left operand becomes a float subclass: also misses.
        self.assertIs(f(MyFloat(1.5), 2, 1), True)
        # Back to the specialized shape after a hot loop.
        f(1.5, 2, RESPEC)
        self.assert_specialized(f, "COMPARE_OP_FLOAT_LONG")

        g = _compile_expr("<")
        g(2, 1.5, THRESHOLD)
        self.assert_specialized(g, "COMPARE_OP_LONG_FLOAT")
        # Right operand becomes an exact int: the TOS float guard misses.
        self.assertIs(g(2, 1, 1), False)
        self.assertIs(g(1, 2.0, 1), True)
        # Left operand becomes a float / subclass: the NOS int guard misses.
        self.assertIs(g(1.0, 1.5, 1), True)
        self.assertIs(g(MyFloat(1.0), 1.5, 1), True)
        g(2, 1.5, RESPEC)
        self.assert_specialized(g, "COMPARE_OP_LONG_FLOAT")

    @cpython_only
    @requires_specialization
    def test_change_of_specialized_opcode_and_back(self):
        # De-specialization and re-specialization of a hot COMPARE_OP site:
        # float vs compact int -> float vs float -> float vs compact int,
        # and compact int vs float -> int vs int -> compact int vs float.
        f = _compile_expr("<")
        f(1.5, 2, THRESHOLD)
        self.assert_specialized(f, "COMPARE_OP_FLOAT_LONG")
        self.assert_no_opcode(f, "COMPARE_OP_FLOAT")
        # Enough float/float executions to pass the cooldown and
        # specialize the same site as COMPARE_OP_FLOAT.
        f(1.5, 2.0, RESPEC)
        self.assert_specialized(f, "COMPARE_OP_FLOAT")
        self.assert_no_opcode(f, "COMPARE_OP_FLOAT_LONG")
        self.assert_no_opcode(f, "COMPARE_OP")
        # And back to the mixed specialization.
        f(1.5, 2, RESPEC)
        self.assert_specialized(f, "COMPARE_OP_FLOAT_LONG")
        self.assert_no_opcode(f, "COMPARE_OP_FLOAT")
        self.assert_no_opcode(f, "COMPARE_OP")

        g = _compile_expr(">")
        g(2, 1.5, THRESHOLD)
        self.assert_specialized(g, "COMPARE_OP_LONG_FLOAT")
        g(3, 2, RESPEC)
        self.assert_specialized(g, "COMPARE_OP_INT")
        self.assert_no_opcode(g, "COMPARE_OP_LONG_FLOAT")
        self.assert_no_opcode(g, "COMPARE_OP")
        g(2, 1.5, RESPEC)
        self.assert_specialized(g, "COMPARE_OP_LONG_FLOAT")
        self.assert_no_opcode(g, "COMPARE_OP_INT")
        self.assert_no_opcode(g, "COMPARE_OP")

    @cpython_only
    @requires_specialization
    def test_overriding_and_reflected_methods(self):
        # Exact float and compact int operands never call Python-level
        # comparison methods.  Subclasses that override them must keep the
        # generic dispatch both when the site is cold and after it has been
        # specialized on exact operands (the guard must miss).
        sentinel = object()

        class WeirdInt(int):
            def __lt__(self, other):
                return sentinel
            __le__ = __eq__ = __ne__ = __gt__ = __ge__ = __lt__

        class WeirdFloat(float):
            def __lt__(self, other):
                return sentinel
            __le__ = __eq__ = __ne__ = __gt__ = __ge__ = __lt__

        class ReflectedRight:
            def __gt__(self, other):
                return sentinel
            __ge__ = __lt__ = __le__ = __eq__ = __ne__ = __gt__

        for expr, _op in OPS:
            f = _compile_expr(expr)
            # Cold: subclass on the left (or as reflected right operand).
            self.assertIs(f(WeirdInt(2), 1.5, 1), sentinel)
            self.assertIs(f(WeirdFloat(1.5), 2, 1), sentinel)
            self.assertIs(f(1.5, ReflectedRight(), 1), sentinel)
            # Specialize the site on exact operands.  The cold calls above
            # may already have triggered a failed specialization attempt,
            # so run past the post-miss cooldown.
            f(1.5, 2, RESPEC)
            self.assert_specialized(f, "COMPARE_OP_FLOAT_LONG")
            # The overrides are still called (guard miss -> generic path).
            self.assertIs(f(WeirdInt(2), 1.5, 1), sentinel)
            self.assertIs(f(WeirdFloat(1.5), 2, 1), sentinel)
            self.assertIs(f(1.5, ReflectedRight(), 1), sentinel)
            # An int subclass on the right is not an override call; float's
            # own comparison converts it like int.
            expected = _op(1.5, WeirdInt(2))
            self.assertIs(f(1.5, WeirdInt(2), 1), expected)


if __name__ == "__main__":
    unittest.main()
