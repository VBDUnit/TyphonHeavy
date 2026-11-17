# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Встроенная `sorted()`: та же сортировка, что у `list.sort`, — не квадратичная.

⚠ Было: `sorted()` сортировала вставками. Результат верный и устойчивый, но число сравнений
квадратично, и тот же список стоил в `sorted()` на порядки дороже, чем в `list.sort()`.
Найдено при замене Timsort в `list.sort` своей сортировкой слиянием.
"""

import random
import unittest

import typhon_heavy

ЗАПАС = 10 ** 9


def _ty(исходник):
    r = typhon_heavy.run(исходник, ЗАПАС, DANGER_run_in_current_process=True)
    assert r.ok, r.error
    return r.value, ЗАПАС - r.serotonin_remaining


class SortedКакPython(unittest.TestCase):

    def test_совпадает_с_python_и_устойчива(self):
        rnd = random.Random(20261020)
        for _ in range(60):
            n = rnd.randint(0, 40)
            # равные по значению, но различимые элементы: устойчивость видна по типу
            xs = [rnd.choice([1, 1.0, True, 2, 2.0, 0, False, 3]) for _ in range(n)]
            for reverse in (False, True):
                with self.subTest(xs=xs, reverse=reverse):
                    got, _ = _ty("sorted(%r, reverse=%r)" % (xs, reverse))
                    want = sorted(xs, reverse=reverse)
                    self.assertEqual([(type(a), a) for a in got], [(type(a), a) for a in want])

    def test_строки(self):
        xs = ["b", "a", "c", "a", "B", ""]
        for reverse in (False, True):
            got, _ = _ty("sorted(%r, reverse=%r)" % (xs, reverse))
            self.assertEqual(got, sorted(xs, reverse=reverse))


class SortedНеКвадратична(unittest.TestCase):

    def test_рост_расхода_как_n_log_n(self):
        rnd = random.Random(7)
        def цена(n):
            xs = [rnd.randint(0, 10 ** 6) for _ in range(n)]
            return _ty("xs = %r\nsorted(xs)" % xs)[1] - _ty("xs = %r\n0" % xs)[1]
        малое, большое = цена(1000), цена(4000)
        # n·log n: вчетверо больше элементов — примерно в 4.8 раза дороже; вставками было
        # бы около 16.
        self.assertLess(большое / малое, 7)

    def test_sorted_не_дороже_list_sort_заметно(self):
        rnd = random.Random(11)
        xs = [rnd.randint(0, 10 ** 6) for _ in range(2000)]
        _, через_sorted = _ty("xs = %r\nsorted(xs)" % xs)
        _, через_sort = _ty("xs = %r\nxs.sort()\nxs" % xs)
        self.assertLess(через_sorted, через_sort * 1.5)


if __name__ == "__main__":
    unittest.main()
