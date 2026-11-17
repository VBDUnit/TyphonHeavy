# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Оператор `with` (0.9.0): общий механизм, как `using` в C#.

ТЗ раздел 2 и пункт 6.5. Проверяется:

  * разбор: формы с именем, без имени, несколько, скобочная, вложенный, внутри `def`;
  * выход закрывает ВСЕГДА — конец блока, `break`, `continue`, `return`, `exit(...)` — и
    в порядке, обратном входу;
  * ошибка внутри блока: `with` не закрывает сам (закрывает снос прогона), исходная ошибка
    не подменяется;
  * закрытое вручную внутри блока не закрывается второй раз и не падает;
  * незакрываемое значение — ошибка вида `type` с текстом Python;
  * объект фасада с освобождающим методом закрывается тем же путём, что вызов метода;
  * без флага файлов `with` работает для объектов фасадов, а `with open(...)` падает на
    самом `open`.
"""

import os
import shutil
import tempfile
import unittest

import typhon_heavy
from typhon_heavy import api
from typhon_heavy.errors import ErrorKind

КОРЕНЬ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ФАСАДЫ = os.path.join(КОРЕНЬ, "tests_unknown")
ФАСАД = os.path.join(ФАСАДЫ, "_modules_facade.py")
ЯДРА = os.path.join(КОРЕНЬ, "facades")
ЯДРО = os.path.join(ЯДРА, "realcore.py")
ЗАПАС = 10 ** 7


def _класс_документа():
    return api._TYPE_REGISTRY.class_of("МодульныйДокумент")     # голое имя — однозначно


class _Фасадный(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        typhon_heavy.allow_facade_directory(ФАСАДЫ)
        typhon_heavy.allow_core_directory(ЯДРА)

    def прогон(self, код, **ещё):
        return typhon_heavy.run(код, ЗАПАС, values=[typhon_heavy.create("МодульныйDocx",
                                                                          as_="docx")],
                                facade_module=ФАСАД, DANGER_run_in_current_process=True, **ещё)

    def закрытий_за(self, код):
        """Сколько освобождений случилось за прогон — включая снос."""
        self.прогон("1")                              # фасад загружен, класс доступен
        класс_до = _класс_документа()
        до = класс_до.закрытий
        r = self.прогон(код)
        # Прогон с `facade_module` вправе перезагрузить фасад — тогда класс новый и счётчик
        # начат с нуля.
        класс = _класс_документа()
        return r, класс.закрытий - (до if класс is класс_до else 0)


class Выход(_Фасадный):

    def test_конец_блока_и_имя_после(self):
        r, n = self.закрытий_за("with docx.Document() as d:\n    x = d.paragraphs\nx")
        self.assertTrue(r.ok, r.error and r.error.message)
        self.assertEqual((r.value, n), (3, 1))
        # После блока имя есть, объект закрыт: обычный отказ закрытого объекта.
        r = self.прогон("with docx.Document() as d:\n    1\nd.paragraphs")
        self.assertEqual((r.error.kind, r.error.message), (ErrorKind.TYPE,
                                                           "line 3: stale reference"))

    def test_break_continue_return_exit(self):
        for код in (
                "for i in range(3):\n    with docx.Document() as d:\n        break",
                "for i in range(1):\n    with docx.Document() as d:\n        continue",
                "def f():\n    with docx.Document() as d:\n        return 5\nf()",
                "with docx.Document() as d:\n    exit(7)"):
            with self.subTest(код=код):
                r, n = self.закрытий_за(код)
                self.assertTrue(r.ok, r.error and r.error.message)
                self.assertEqual(n, 1)

    def test_несколько_без_имени_скобки_вложенный(self):
        r, n = self.закрытий_за(
            "a = docx.Document()\n"
            "with a, docx.Document() as b:\n"
            "    with (docx.Document() as c, docx.Document() as e,):\n"
            "        1\n")
        self.assertTrue(r.ok, r.error and r.error.message)
        self.assertEqual(n, 4)

    def test_ошибка_внутри_не_подменяется(self):
        r, n = self.закрытий_за("with docx.Document() as d:\n    1 / 0")
        self.assertEqual(r.error.kind, ErrorKind.ZERO_DIVISION)
        self.assertEqual(n, 1)                          # закрыл снос прогона, один раз

    def test_закрытое_вручную_не_закрывается_дважды(self):
        r, n = self.закрытий_за("with docx.Document() as d:\n    d.close()\n1")
        self.assertTrue(r.ok, r.error and r.error.message)
        self.assertEqual(n, 1)

    def test_незакрываемое(self):
        for код, тип in (("with 5 as x:\n    1", "int"), ("with [1]:\n    1", "list"),
                         ("with docx:\n    1", "МодульныйDocx")):
            with self.subTest(код=код):
                r = self.прогон(код)
                self.assertEqual(r.error.kind, ErrorKind.TYPE)
                self.assertIn("'%s' object does not support the context manager protocol"
                              % тип, r.error.message)

    def test_вход_с_закрытым(self):
        r = self.прогон("d = docx.Document()\nd.close()\nwith d:\n    1")
        self.assertEqual(r.error.message, "line 3: stale reference")

    def test_with_внутри_def_делает_имя_локальным(self):
        r = self.прогон("d = 1\ndef f():\n    with docx.Document() as d:\n        1\n    d\n"
                        "f()\nd")
        self.assertTrue(r.ok, r.error and r.error.message)
        self.assertEqual(r.value, 1)

    def test_ключевые_слова(self):
        for код in ("with = 5", "as = 1", "x = with"):
            with self.subTest(код=код):
                r = self.прогон(код)
                self.assertFalse(r.ok)
                self.assertIn(r.error.kind, (ErrorKind.SYNTAX, ErrorKind.PYTHON_MISMATCH))

    @classmethod
    def tearDownClass(cls):
        api._shutdown()


class Файлы(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        typhon_heavy.allow_core_directory(ЯДРА)

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        with open(os.path.join(self.tmp, "a.txt"), "w") as f:
            f.write("строка\n")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def прогон(self, код, файлы=True):
        return typhon_heavy.run(код, ЗАПАС, core_module=ЯДРО, fs_base=self.tmp,
                                fs_rules=[[self.tmp, "rw"]], script_files=файлы,
                                DANGER_run_in_current_process=True)

    def test_файл_закрывается(self):
        r = self.прогон("with open('a.txt') as f:\n    x = f.read()\n[x, f.closed]")
        self.assertEqual(r.value, ["строка\n", True])
        r = self.прогон("with open('o.txt', 'w') as f, open('a.txt') as g:\n"
                        "    f.write(g.read())\n[f.closed, g.closed, open('o.txt').read()]")
        self.assertEqual(r.value, [True, True, "строка\n"])

    def test_закрытый_файл_на_входе(self):
        r = self.прогон("f = open('a.txt')\nf.close()\nwith f:\n    1")
        self.assertEqual(r.error.message, "line 3: I/O operation on closed file.")

    def test_без_флага_падает_open_а_не_with(self):
        r = self.прогон("with open('a.txt') as f:\n    1", файлы=False)
        self.assertEqual(r.error.mismatch, "blocked-builtin")


if __name__ == "__main__":
    unittest.main()
