# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Метод или функция модуля, взятые без вызова, — `func-as-value`, а не «нет атрибута».

⚠ Было: `s = math.sqrt` давал «'module' object has no attribute 'sqrt'», `f = 'a'.upper` —
«'str' object has no attribute 'upper'». Атрибут при этом есть; ошибка в том, что функцию нельзя
положить в переменную. Автор скрипта, прочитавший «нет атрибута», ищет опечатку там, где её нет.
Собственные функции и встроенные (`x = f`, `x = len`) уже отвечали правильно — теперь так же
члены.
"""

import unittest

import typhon_heavy

ЗАПАС = 10 ** 7


def _ошибка(исходник):
    r = typhon_heavy.run(исходник, ЗАПАС, DANGER_run_in_current_process=True)
    assert not r.ok, исходник
    return r.error


class ЧленКакЗначение(unittest.TestCase):

    def test_функция_модуля(self):
        e = _ошибка("s = math.sqrt")
        self.assertEqual(e.kind, "python_mismatch")
        self.assertEqual(e.mismatch, "func-as-value")
        self.assertIn("math.sqrt(", e.message)
        self.assertNotIn("has no attribute", e.message)

    def test_метод_строки(self):
        e = _ошибка('f = "a".upper')
        self.assertEqual(e.mismatch, "func-as-value")
        self.assertIn("upper(", e.message)

    def test_метод_списка_аргументом(self):
        e = _ошибка("xs = [1]\nsorted([2], key=xs.count)")
        self.assertEqual(e.mismatch, "func-as-value")

    def test_несуществующий_член_по_прежнему_нет_атрибута(self):
        # Обратная сторона: опечатка остаётся опечаткой.
        e = _ошибка("s = math.sqrtt")
        self.assertNotEqual(e.mismatch, "func-as-value")
        self.assertIn("has no attribute", e.message)

    def test_свойство_читается_как_прежде(self):
        r = typhon_heavy.run("math.pi", ЗАПАС, DANGER_run_in_current_process=True)
        self.assertTrue(r.ok)

    def test_вызов_работает_как_прежде(self):
        r = typhon_heavy.run("math.sqrt(4)", ЗАПАС, DANGER_run_in_current_process=True)
        self.assertEqual(r.value, 2.0)


if __name__ == "__main__":
    unittest.main()
