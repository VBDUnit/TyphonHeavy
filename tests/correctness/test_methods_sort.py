# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""`list.sort`: расход не зависит от версии Python, плата соразмерна работе и вносится до неё.

Поймано при добивке: сортировка шла питоновским Timsort с оплатой каждого сравнения, а число
сравнений у Timsort меняется от версии к версии (в 3.13 на образце из 200 случайных чисел оно
другое, чем в 3.11/3.12). Обещание «тот же код, те же данные — тот же расход» нарушалось.
Теперь сортировка своя — восходящее слияние, — и число сравнений задаёт только она.
"""

import json
import os
import random
import shutil
import subprocess
import sys
import unittest

from typhon_heavy.serotonin import Serotonin
from typhon_heavy.errors import TyphonError, ErrorKind
from typhon_heavy.values import DANGER_ops as ops

КОРЕНЬ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ЗАПАС = 10 ** 12


def образцы():
    r = random.Random(12345)
    return {
        "rand200": [r.randrange(10 ** 6) for _ in range(200)],
        "sorted200": list(range(200)),
        "rev200": list(range(200, 0, -1)),
        "dups200": [r.randrange(5) for _ in range(200)],
        "str100": ["k%05d" % r.randrange(10 ** 5) for _ in range(100)],
        "tuples60": [(r.randrange(4), "x" * r.randrange(3)) for _ in range(60)],
    }


def расход(lst, запас=ЗАПАС):
    m = ops.resolve_method(Serotonin(ЗАПАС), lst, "sort")
    s = Serotonin(запас)
    m(s, [], {})
    return запас - s.remaining


# Скрипт для чужого интерпретатора: печатает расход по каждому образцу в JSON.
_СКРИПТ = r"""
import json, sys
sys.path.insert(0, sys.argv[1])
from tests.correctness.test_methods_sort import образцы, расход
print(json.dumps({k: расход(list(v)) for k, v in образцы().items()}))
"""


class TestSortDeterministic(unittest.TestCase):

    def test_matches_python_order(self):
        for имя, v in образцы().items():
            with self.subTest(имя=имя):
                lst = list(v)
                расход(lst)
                self.assertEqual(lst, sorted(v))

    def test_stable(self):
        # Равные по сравнению, но различимые значения: 1 и True, 0 и False, 2 и 2.0.
        v = [1, True, 0, 2, False, 2.0, 1.0, 0.0]
        lst = list(v)
        расход(lst)
        self.assertEqual([(type(x).__name__, x) for x in lst],
                         [(type(x).__name__, x) for x in sorted(v)])

    def test_same_cost_on_every_python(self):
        # Один и тот же образец на всех доступных интерпретаторах 3.11–3.13 стоит одинаково.
        здесь = {k: расход(list(v)) for k, v in образцы().items()}
        проверено = 0
        for имя in ("python3.11", "python3.12", "python3.13"):
            путь = shutil.which(имя)
            if not путь or os.path.realpath(путь) == os.path.realpath(sys.executable):
                continue
            вывод = subprocess.run([путь, "-c", _СКРИПТ, КОРЕНЬ], capture_output=True,
                                   text=True, timeout=300, cwd=КОРЕНЬ)
            if вывод.returncode != 0:
                continue                      # интерпретатор без нужных пакетов — не судья
            проверено += 1
            with self.subTest(интерпретатор=имя):
                self.assertEqual(json.loads(вывод.stdout.strip().splitlines()[-1]), здесь)
        if not проверено:
            self.skipTest("других интерпретаторов Python нет")

    def test_cost_grows_as_n_log_n(self):
        r = random.Random(7)
        малый = расход([r.randrange(10 ** 6) for _ in range(500)])
        большой = расход([r.randrange(10 ** 6) for _ in range(4000)])
        # ×8 по длине → ×8·(log 4000 / log 500) ≈ ×10.7; квадратичная дала бы ×64.
        self.assertLess(большой / малый, 14)
        self.assertGreater(большой / малый, 8)

    def test_sorted_input_is_cheap(self):
        # Уже упорядоченные половины склеиваются одним сравнением: n−1 сравнение на всё.
        self.assertLess(расход(list(range(1000))), расход(образцы()["rand200"] * 5))

    def test_mixed_types_fail_cleanly_and_list_unchanged(self):
        lst = [3, "a", 1]
        m = ops.resolve_method(Serotonin(ЗАПАС), lst, "sort")
        with self.assertRaises(TyphonError) as cm:
            m(Serotonin(ЗАПАС), [], {})
        self.assertEqual(cm.exception.kind, ErrorKind.TYPE)
        self.assertEqual(lst, [3, "a", 1])

    def test_burns_on_starved_budget(self):
        lst = list(range(1000, 0, -1))
        m = ops.resolve_method(Serotonin(ЗАПАС), lst, "sort")
        with self.assertRaises(TyphonError) as cm:
            m(Serotonin(5_000), [], {})
        self.assertEqual(cm.exception.kind, ErrorKind.BURNOUT)


if __name__ == "__main__":
    unittest.main()
