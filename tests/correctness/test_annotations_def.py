# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Аннотации в `def` — тот же внятный отказ, что у `x: int = 5`.

⚠ Было: `def f(a: int)` давал голое «expected ','», `def f(a) -> int` — «expected ':'». Сами по
себе тексты верные и бесполезные: модель пишет аннотации рефлекторно, и ей нужно объяснение,
а не неожиданный токен. Для присваивания (`x: int = 5`) отказ был внятным давно.
Найдено исполнителем промпта при сверке промпта с поведением.
"""

import unittest

import typhon_heavy

ЗАПАС = 10 ** 7


def _ошибка(исходник):
    r = typhon_heavy.run(исходник, ЗАПАС, DANGER_run_in_current_process=True)
    assert not r.ok, исходник
    return r.error


class АннотацииВDef(unittest.TestCase):

    def test_аннотация_параметра(self):
        for исходник in ("def f(a: int):\n    a", "def f(a, b: str):\n    a"):
            with self.subTest(исходник=исходник):
                e = _ошибка(исходник)
                self.assertEqual(e.kind, "python_mismatch")
                self.assertEqual(e.mismatch, "annotation")

    def test_аннотация_возврата(self):
        e = _ошибка("def f(a) -> int:\n    a")
        self.assertEqual(e.kind, "python_mismatch")
        self.assertEqual(e.mismatch, "annotation")

    def test_обрубок_не_помечается(self):
        # `def f(a:)` — неверно и в Python; «аннотаций нет» увело бы от настоящей причины.
        e = _ошибка("def f(a:):\n    a")
        self.assertNotEqual(e.mismatch, "annotation")

    def test_тот_же_текст_что_у_присваивания(self):
        self.assertEqual(_ошибка("def f(a: int):\n    a").message.split(": ", 1)[1],
                         _ошибка("x: int = 5").message.split(": ", 1)[1])

    def test_функции_без_аннотаций_работают(self):
        r = typhon_heavy.run("def f(a, b):\n    return a - b\nf(5, 3)", ЗАПАС,
                             DANGER_run_in_current_process=True)
        self.assertEqual(r.value, 2)

    def test_вычитание_и_сравнение_рядом_с_def_не_задеты(self):
        r = typhon_heavy.run("def f(a):\n    return a\nf(5) - 1 > 3", ЗАПАС,
                             DANGER_run_in_current_process=True)
        self.assertEqual(r.value, True)


if __name__ == "__main__":
    unittest.main()
