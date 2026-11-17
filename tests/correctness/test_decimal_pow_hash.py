# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Decimal: хэш тихого NaN.

`_dec_hash` для NaN брал `hash(float("nan"))`, а в Python 3.10+ это значение зависит от адреса
   объекта. Теперь — константа (`sys.hash_info.nan`), как и у sNaN; хэш одинаков между вызовами
   и между процессами.
"""
import os
import subprocess
import sys
import unittest
from decimal import Decimal as PyD, InvalidOperation, localcontext

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, ROOT)

import typhon_heavy
from typhon_heavy.errors import TyphonError, ErrorKind
from typhon_heavy.serotonin import Serotonin
from typhon_heavy.values import DANGER_decimal as dv
from typhon_heavy.values.DANGER_parse_numbers import parse_decimal_text

B = 10 ** 7


def D(s):
    return parse_decimal_text(Serotonin(10 ** 12), str(s))


def _py_pow(a, n):
    with localcontext():                     # контекст по умолчанию: InvalidOperation трапится
        return PyD(a) ** n




class TestNanHashDeterministic(unittest.TestCase):
    def test_constant_like_snan(self):
        self.assertEqual(dv._dec_hash(D("NaN")), sys.hash_info.nan)
        self.assertEqual(dv._dec_hash(D("-NaN")), sys.hash_info.nan)

    def test_snan_unhashable_like_python(self):
        # Как у Python: sNaN не хэшируется (было — та же константа, что у NaN).
        with self.assertRaises(TyphonError) as c:
            dv._dec_hash(D("sNaN"))
        self.assertEqual(c.exception.kind, ErrorKind.TYPE)

    def test_two_objects_same_value(self):
        a, b = D("NaN"), D("NaN")
        self.assertIsNot(a, b)
        keep = [float("nan") for _ in range(50)]     # занять адреса: id-хэш разошёлся бы
        self.assertEqual(dv._dec_hash(a), dv._dec_hash(b))
        self.assertEqual(hash(a), hash(b))
        del keep

    def test_across_processes(self):
        code = ("import sys; sys.path.insert(0, %r)\n"
                "from typhon_heavy.serotonin import Serotonin\n"
                "from typhon_heavy.values import DANGER_decimal as dv\n"
                "from typhon_heavy.values.DANGER_parse_numbers import parse_decimal_text as p\n"
                "junk = [object() for _ in range(%d)]\n"
                "print(dv._dec_hash(p(Serotonin(10**9), 'NaN')))\n")
        outs = set()
        for n in (0, 777, 4321):
            out = subprocess.run([sys.executable, "-I", "-c", code % (ROOT, n)],
                                 capture_output=True, text=True, check=True).stdout.strip()
            outs.add(out)
        self.assertEqual(outs, {str(sys.hash_info.nan)})


if __name__ == "__main__":
    unittest.main()
