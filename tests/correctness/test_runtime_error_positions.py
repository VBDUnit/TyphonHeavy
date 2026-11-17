# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)
"""Ошибки времени исполнения приходят с номером строки (решение архитектора, 20.10).

Было: позицию несли только ошибки разбора, а `'a'.foo`, `len(1, 2)`, `1 / 0` приходили с
`position = None`, и автор скрипта не знал, где ошибка. Теперь строку ставит исполнитель
инструкции — тем же «line N:» впереди текста, что у ошибок разбора. Проверяется через
настоящий путь (`typhon_heavy.run`, отдельный процесс): позиция обязана доехать.
"""

import unittest

import typhon_heavy


def ошибка(исходник):
    r = typhon_heavy.run(исходник, 10 ** 7)
    assert not r.ok, исходник
    return r.error


class СтрокаЕсть(unittest.TestCase):

    @classmethod
    def tearDownClass(cls):
        typhon_heavy.api._shutdown()

    def _строка(self, исходник, строка, вид, текст):
        e = ошибка(исходник)
        self.assertEqual(e.kind, вид)
        self.assertIsNotNone(e.position, исходник)
        self.assertEqual(e.position.line, строка)
        self.assertEqual(e.message, "line %d: %s" % (строка, текст))
        self.assertEqual(e.to_dict()["position"]["line"], строка)

    def test_примеры_из_записки(self):
        self._строка('x = 1\ny = "a".foo', 2, "type", "'str' object has no attribute 'foo'")
        self._строка("x = 1\ny = 1 / 0", 2, "zero_division", "division by zero")
        e = ошибка("x = 1\nlen(1, 2)")
        self.assertEqual((e.kind, e.position.line), ("type", 2))
        self.assertTrue(e.message.startswith("line 2: "))

    def test_самая_внутренняя_инструкция(self):
        исходник = "total = 0\nfor i in range(5):\n    if i == 3:\n        total = total + [][i]\n"
        e = ошибка(исходник)
        self.assertEqual((e.kind, e.position.line), ("index", 4))

    def test_внутри_функции_строка_тела(self):
        e = ошибка("def f(a):\n    return a / 0\n\nx = 1\nf(2)")
        self.assertEqual(e.position.line, 2)

    def test_расхождение_с_python(self):
        e = ошибка("x = 1\ns = math.sqrt")
        self.assertEqual((e.kind, e.mismatch, e.position.line), ("python_mismatch", "func-as-value", 2))

    def test_строка_не_повторяется(self):
        # имя не найдено: позицию ставил и раньше разбор узла — второй раз не добавляется
        e = ошибка("x = 1\ny = q")
        self.assertEqual(e.message.count("line "), 1)


class ГдеСтрокиНет(unittest.TestCase):

    @classmethod
    def tearDownClass(cls):
        typhon_heavy.api._shutdown()

    def test_выгорание_без_строки(self):
        # Строка, на которой кончился запас, случайна: она уведёт искать не там.
        e = ошибка("x = 0\nwhile True:\n    x = x + 1")
        self.assertEqual(e.kind, "burnout")
        self.assertIsNone(e.position)
        self.assertFalse(e.message.startswith("line "))

    def test_exec_помечает_строка_скрипта(self):
        # Строки кода из `exec` считаются от начала аргумента — их не ставим.
        e = ошибка('x = 1\ny = 2\nexec("a = 1\\nb = a / 0")')
        self.assertEqual((e.kind, e.position.line), ("zero_division", 3))

    def test_функция_из_exec_помечается_вызовом(self):
        e = ошибка('x = 1\nexec("def g():\\n    return 1 / 0")\nz = 2\ng()')
        self.assertEqual(e.position.line, 4)

    def test_разбор_в_eval_называет_чья_строка(self):
        e = ошибка('x = 1\ny = eval("1 +")')
        self.assertEqual((e.kind, e.position.line), ("syntax", 2))
        self.assertTrue(e.message.startswith("line 2: in the code passed to eval(), line 1: "))


if __name__ == "__main__":
    unittest.main()
