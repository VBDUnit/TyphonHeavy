# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)
"""Expression and augmented assignment must reach the same operation exactly once."""

import unittest
from unittest.mock import patch

import typhon_heavy as typhon
from typhon_heavy import evaluator
from typhon_heavy.errors import ErrorKind, Position, TyphonError
from typhon_heavy.lang import ast_nodes as ast, parser
from typhon_heavy.serotonin import Serotonin
from typhon_heavy.values import DANGER_ops as ops


# All twelve CPython expressions give distinct results, so swapping two
# handlers cannot pass on this input. Matrix multiplication requires a facade.
INTEGER_CASES = {
    '+': 19 + 5, '-': 19 - 5, '*': 19 * 5, '/': 19 / 5, '//': 19 // 5,
    '%': 19 % 5, '**': 19 ** 5, '<<': 19 << 5, '>>': 19 >> 5,
    '&': 19 & 5, '|': 19 | 5, '^': 19 ^ 5,
}


def run(source):
    return typhon.run(source, 100_000, DANGER_run_in_current_process=True)


class BinaryDispatchTest(unittest.TestCase):
    def test_operator_coverage(self):
        signs = {*INTEGER_CASES, '@'}
        self.assertEqual(set(parser._BINOP_BP), signs)
        self.assertEqual(set(ops._БИНАРНЫЕ), signs)
        self.assertEqual(parser._AUG_OPS, {op + '=' for op in INTEGER_CASES})

    def test_both_paths_use_the_registered_operation_once(self):
        for op, expected in INTEGER_CASES.items():
            operation = ops._БИНАРНЫЕ[op]
            for source in (f'19 {op} 5', f'x = 19\nx {op}= 5\nx'):
                with self.subTest(source=source):
                    calls = []

                    def observe(budget, left, right):
                        before = budget.remaining
                        result = operation(budget, left, right)
                        calls.append((left, right, before - budget.remaining))
                        return result

                    with patch.dict(ops._БИНАРНЫЕ, {op: observe}):
                        result = run(source)
                    self.assertTrue(result.ok, result.error)
                    self.assertIs(type(result.value), type(expected))
                    self.assertEqual(result.value, expected)
                    self.assertEqual(len(calls), 1)
                    self.assertEqual(calls[0][:2], (19, 5))
                    self.assertGreater(calls[0][2], 0)

    def test_evaluator_has_no_second_list_of_known_operators(self):
        # A future parser node only needs its handler registered in the operations layer.
        ev = evaluator.Evaluator(Serotonin(100_000))
        with patch.dict(ops._БИНАРНЫЕ, {'test': ops.sub}):
            expr = ast.BinOp(ast.Num(7), 'test', ast.Num(3))
            stmt = ast.AugAssign(ast.Name('x'), 'test=', ast.Num(3))
            self.assertEqual(ev.eval_node(expr), 4)
            self.assertEqual(ev._augmented_value(stmt, 7), 4)

    def test_missing_operation_reports_an_internal_error_at_the_original_site(self):
        pos = Position(3, 5)
        ev = evaluator.Evaluator(Serotonin(100_000))
        with patch.dict(ops._БИНАРНЫЕ):
            del ops._БИНАРНЫЕ['-']
            with self.assertRaises(TyphonError) as ordinary:
                ev.eval_node(ast.BinOp(ast.Num(7), '-', ast.Num(3), pos=pos))
            self.assertEqual(ordinary.exception.kind, ErrorKind.INTERNAL)
            self.assertEqual(ordinary.exception.position, pos)
            self.assertIn("unknown operator '-'", ordinary.exception.message)
            with self.assertRaises(TyphonError) as augmented:
                ev._augmented_value(ast.AugAssign(ast.Name('x'), '-=', ast.Num(3)), 7)
            self.assertEqual(augmented.exception.kind, ErrorKind.INTERNAL)
            self.assertIn("unknown augmented operator '-'", augmented.exception.message)

    def test_indexed_target_is_read_before_rhs_and_written_back_once(self):
        for op, expected in INTEGER_CASES.items():
            with self.subTest(op=op):
                result = run(f"""events = []
items = [19]
def receiver(): events.append('receiver'); return items
def key(): events.append('key'); return 0
def rhs():
    events.append('rhs')
    items[0] = 100
    return 5
receiver()[key()] {op}= rhs()
[items[0], events]""")
                self.assertTrue(result.ok, result.error)
                self.assertEqual(result.value, [expected, ['receiver', 'key', 'rhs']])

    def test_failures_in_both_forms(self):
        cases = [('None', op, '3', ErrorKind.TYPE) for op in INTEGER_CASES]
        cases.extend(('7', op, '0', ErrorKind.ZERO_DIVISION) for op in ('/', '//', '%'))
        cases.extend((left, op, '1000000', ErrorKind.BURNOUT)
                     for left, op in (('2', '**'), ('1', '<<'), ('[1]', '*')))
        for left, op, right, kind in cases:
            for source in (f'{left} {op} {right}', f'x = {left}\nx {op}= {right}\nx'):
                with self.subTest(source=source):
                    result = run(source)
                    self.assertFalse(result.ok)
                    self.assertEqual(result.error.kind, kind)

    def test_augmented_mutation_keeps_aliases(self):
        result = run("""items = [1]
alias = items
items += (2,)
items *= 2
data = {'a': 1}
other = data
data |= [('b', 2)]
[alias, other, items is alias, data is other]""")
        self.assertTrue(result.ok, result.error)
        self.assertEqual(result.value, [[1, 2, 1, 2], {'a': 1, 'b': 2}, True, True])
