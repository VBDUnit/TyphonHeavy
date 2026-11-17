# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Анализ до запуска знает про подпрограммы: `def`, параметры, локальные, `global`.

Было: для `def g(a): return a + k` во `free` попадали `g` и `a` — хосту предлагалось дать
имя функции и её параметр, хотя скрипт объявляет их сам. Проверка «скрипт читает только
переданное» теряла смысл.

Стало, как у TyphonLight: имена функций и их локальные во `free` не входят, а лежат в
отдельных полях `functions` ({имя: число параметров}) и `locals`.

Проверяется и сверкой с исполнением: что анализ назвал `free`, то и нужно дать — прогон с
этими входами проходит, а без любого из них падает с `name`.
"""

import unittest

import typhon_heavy
from typhon_heavy.errors import ErrorKind

ЗАПАС = 10 ** 7


def анализ(код, в_текущем=True):
    a = typhon_heavy.analyze(код, ЗАПАС, DANGER_run_in_current_process=в_текущем)
    if not a.ok:
        raise AssertionError("анализ не прошёл: %r" % (a.error,))
    return a


# (код, ожидаемый free, ожидаемые functions, обязательные locals)
СЛУЧАИ = [
    ("def g(a):\n    return a + k\ng(1)",
     {"k"}, {"g": 1}, {"a"}),
    ("def f(x):\n    y = x * 2\n    return y + z\nf(1)",
     {"z"}, {"f": 1}, {"x", "y"}),
    ("n = 3\ndef f():\n    return n + m\nf()",
     {"m"}, {"f": 0}, set()),
    ("def f():\n    global t\n    t = 5\nf()\nt",
     set(), {"f": 0}, set()),
    ("def f(a, b):\n    for i in range(a):\n        if i > b:\n            s = i\n"
     "    return a + b\nf(3, 1) + q",
     {"q"}, {"f": 2}, {"a", "b", "i", "s"}),
    ("def f(a):\n    return a\ndef h(b):\n    return f(b) + c\nh(2)",
     {"c"}, {"f": 1, "h": 1}, {"a", "b"}),
]


class ФункцииНеВоFree(unittest.TestCase):

    def test_случаи_в_текущем_процессе(self):
        for код, free, функции, локальные in СЛУЧАИ:
            with self.subTest(код=код):
                a = анализ(код)
                self.assertEqual(set(a.free), free)
                self.assertEqual(a.functions, функции)
                self.assertTrue(локальные <= set(a.locals),
                                "locals=%r" % (sorted(a.locals),))

    def test_поля_доезжают_через_воркер(self):
        код, free, функции, локальные = СЛУЧАИ[1]
        a = анализ(код, в_текущем=False)
        self.assertEqual(set(a.free), free)
        self.assertEqual(a.functions, функции)
        self.assertTrue(локальные <= set(a.locals))

    def test_global_делает_запись_внешней(self):
        a = анализ("def f():\n    global t\n    t = 5\nf()\nt")
        self.assertIn("t", a.assigns)
        self.assertNotIn("t", a.locals)

    def test_обращения_к_членам_внутри_функции_не_теряются(self):
        a = анализ("def f():\n    return img.ширина\nf()")
        self.assertEqual(a.member_calls.get("img"), ("ширина",))
        self.assertEqual(set(a.free), {"img"})

    def test_без_функций_поля_пустые(self):
        a = анализ("x = 1\nx + y")
        self.assertEqual(a.functions, {})
        self.assertEqual(set(a.locals), set())
        self.assertEqual(set(a.free), {"y"})


class АнализСовпадаетСИсполнением(unittest.TestCase):
    """Что анализ сказал, то и правда: дать ровно `free` — достаточно, без любого — мало."""

    def test_free_достаточно_и_необходимо(self):
        for код, *_ in СЛУЧАИ:
            with self.subTest(код=код):
                a = анализ(код)
                входы = {имя: 1 for имя in a.free}
                r = typhon_heavy.run(код, ЗАПАС, inputs=входы or None,
                                     DANGER_run_in_current_process=True)
                self.assertTrue(r.ok, r.error.message if r.error else "")
                for лишний in a.free:
                    неполные = {к: з for к, з in входы.items() if к != лишний}
                    r = typhon_heavy.run(код, ЗАПАС, inputs=неполные or None,
                                         DANGER_run_in_current_process=True)
                    self.assertFalse(r.ok, "без %r прогон прошёл" % лишний)
                    self.assertEqual(r.error.kind, ErrorKind.NAME)


if __name__ == "__main__":
    unittest.main()
