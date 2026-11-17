# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Граница вызова фасада: что уходит аргументом (0.9.1).

До 0.9.1 разворот аргумента отдавал фасаду «как есть» всё, что не хэндл и не контейнер:
файл скрипта, модули `os`/`tre`/`math`, тип-значение, ленивые последовательности, шаблон,
наш внутренний `Dec`. Теперь — белый список:

    None, bool, int, float, str, bytes        как есть
    Decimal                                   питоновский decimal.Decimal
    list, tuple, dict, set                    питоновские, вглубь (и ключи, и элементы)
    объект своего фасада                      сам объект

Всё прочее — отказ `type` до вызова. Проверка — ПЕРЕБОРОМ всех типов языка
(`значения_всех_типов`), а не списком, выписанным здесь: новый тип, попавший в язык без
решения на границе, покрасит тест.
"""

import os
import shutil
import tempfile
import unittest

import typhon_heavy
from typhon_heavy import api
from typhon_heavy.errors import ErrorKind, TyphonError
from typhon_heavy.serotonin import Serotonin
from typhon_heavy.values import DANGER_calls as calls
from tests.correctness.test_type_dispatch import значения_всех_типов

КОРЕНЬ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ФАСАДЫ = os.path.join(КОРЕНЬ, "tests_unknown")
ЭХО = os.path.join(ФАСАДЫ, "_echo_facade.py")
ЯДРА = os.path.join(КОРЕНЬ, "facades")
ЯДРО = os.path.join(ЯДРА, "realcore.py")
ЗАПАС = 10 ** 7

# Что фасад вправе получить: питоновские типы.
_ДОПУСТИМЫЕ = (type(None), bool, int, float, str, bytes, list, tuple, dict, set)


class БелыйСписокПеребором(unittest.TestCase):

    def test_каждый_тип_языка_либо_питоновский_либо_отказ(self):
        import decimal
        for имя, значение in значения_всех_типов():
            with self.subTest(тип=имя):
                try:
                    итог = calls.развернуть_значение(Serotonin(10 ** 9), None, значение)
                except TyphonError as e:
                    self.assertEqual(e.kind, ErrorKind.TYPE)
                    self.assertIn("cannot be passed to a package method", e.message)
                    continue
                self.assertIsInstance(итог, _ДОПУСТИМЫЕ + (decimal.Decimal,),
                                      "в фасад ушёл %r" % type(итог))

    def test_ленивые_модули_типы_шаблоны_не_уходят(self):
        for имя, значение in значения_всех_типов():
            if имя in ("range", "enumerate", "zip", "reversed", "tre", "math"):
                with self.subTest(тип=имя):
                    with self.assertRaises(TyphonError):
                        calls.развернуть_значение(Serotonin(10 ** 9), None, значение)


class СквозьЯзык(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        typhon_heavy.allow_facade_directory(ФАСАДЫ)
        typhon_heavy.allow_core_directory(ЯДРА)

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        with open(os.path.join(self.tmp, "a.bin"), "wb") as f:
            f.write(b"x")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def прогон(self, код, в_процессе=True):
        return typhon_heavy.run(код, ЗАПАС, values=[typhon_heavy.create("ЭхоГраницы",
                                                                       as_="echo")],
                                facade_module=ЭХО, core_module=ЯДРО, fs_base=self.tmp,
                                fs_rules=[[self.tmp, "rw"]], script_files=True,
                                DANGER_run_in_current_process=в_процессе)

    def test_разрешённое_приходит_питоновским(self):
        for в_процессе in (True, False):
            with self.subTest(в_процессе=в_процессе):
                r = self.прогон("[echo.kind(None), echo.kind(Decimal('1.5')),"
                                " echo.kind({Decimal('2'): [1, (b'a', 1.5)]}),"
                                " echo.kind({1, 'a'})]", в_процессе)
                self.assertTrue(r.ok, r.error and r.error.message)
                self.assertEqual(r.value, [
                    "builtins.NoneType", "decimal.Decimal",
                    "dict[decimal.Decimal:list[builtins.int,tuple[builtins.bytes,"
                    "builtins.float]]]",
                    "set[builtins.int,builtins.str]"])

    def test_внутреннее_не_уходит(self):
        # ⚠ 0.10.0: двоичный файл больше не здесь — он уходит жетоном (тест ниже и
        # `test_script_file_token`). Текстовый — отказ с рецептом.
        for код in ("echo.kind(open('a.bin'))", "echo.kind(os)", "echo.kind(os.path)",
                    "echo.kind(tre)", "echo.kind(math)", "echo.kind(int)",
                    "echo.kind(range(3))", "echo.kind(tre.compile('a'))",
                    "echo.kind([1, open('a.bin')])", "echo.kind({'k': os})"):
            with self.subTest(код=код):
                r = self.прогон(код)
                self.assertFalse(r.ok)
                self.assertEqual(r.error.kind, ErrorKind.TYPE, r.error.message)

    def test_файл_жетоном_текстовый_с_рецептом(self):
        # 0.10.0: в 0.9.1 здесь был отказ «pass its path, or its bytes»; теперь двоичный файл
        # уходит жетоном — и только он, не сам файл скрипта.
        r = self.прогон("f = open('a.bin', 'rb')\n[echo.kind(f), echo.kind([f])]")
        self.assertTrue(r.ok, r.error and r.error.message)
        self.assertEqual(r.value, ["typhon_heavy.facade_kit.ScriptFileToken",
                                   "list[typhon_heavy.facade_kit.ScriptFileToken]"])
        r = self.прогон("f = open('a.bin')\necho.kind(f)")
        self.assertIn("open it with 'rb' or 'wb'", r.error.message)

    @classmethod
    def tearDownClass(cls):
        api._shutdown()


if __name__ == "__main__":
    unittest.main()
