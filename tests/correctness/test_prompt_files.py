# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Описание языка принимает параметры запуска (0.9.0, ТЗ раздел 5).

  * без параметров и с выключенным флагом — одно и то же описание, без `open` и `os`;
  * с флагом — ровно три отличия: нет строки «no open()», есть раздел FILES, раздел WITH
    называет файлы;
  * параметры — `TyphonHeavyRunParameters` или словарь тех же полей; прочее — отказ;
  * `get_language_and_facades_prompt` по-прежнему принимает `only` первым аргументом.
"""

import re
import unittest

import typhon_heavy
from typhon_heavy import TyphonHeavyRunParameters as Параметры

ПРАВИЛА = [["/w", "rw"]]


class ОписаниеЯзыка(unittest.TestCase):

    def test_без_флага_нет_файлов(self):
        for params in (None, {}, {"script_files": False},
                       Параметры(source="1", serotonin=1000)):
            with self.subTest(params=params):
                текст = typhon_heavy.get_language_prompt(params)
                self.assertEqual(текст, typhon_heavy.get_language_prompt())
                self.assertNotIn("open(", текст.replace("no open()", ""))
                self.assertIsNone(re.search(r"\bos\.", текст))
                self.assertIn("no open()", текст)
                self.assertIn("## WITH", текст)

    def test_с_флагом_ровно_три_отличия(self):
        без = typhon_heavy.get_language_prompt()
        с = typhon_heavy.get_language_prompt(Параметры(
            source="1", serotonin=1000, core_module="/c.py", fs_rules=ПРАВИЛА, fs_base="/w",
            script_files=True))
        self.assertEqual(с, typhon_heavy.get_language_prompt({"script_files": True}))
        self.assertNotIn("no open()", с)
        self.assertIn("## FILES", с)
        self.assertIn("os.path.exists", с)
        self.assertIn("and files from `open`", с)
        # Остальное совпадает: убираем три отличия и сравниваем.
        разделы_с = с.split("\n\n---\n\n")
        разделы_без = без.split("\n\n---\n\n")
        разделы_с = [р for р in разделы_с if not р.startswith("## FILES")]
        self.assertEqual(len(разделы_с), len(разделы_без))
        разные = [(а, б) for а, б in zip(разделы_с, разделы_без) if а != б]
        self.assertEqual(len(разные), 2)
        for а, б in разные:
            self.assertTrue(а.startswith("## WITH") or а.startswith("## WHAT IS FORBIDDEN HERE"))

    def test_импорт_описан_правдиво(self):
        текст = typhon_heavy.get_language_prompt()
        self.assertNotIn("There is no `import`", текст)
        self.assertIn("Imports bind only the modules available", текст)

    def test_неверные_параметры(self):
        for плохое in (5, "x", {"script_files": 1}):
            with self.subTest(плохое=плохое):
                with self.assertRaises(ValueError):
                    typhon_heavy.get_language_prompt(плохое)

    def test_совместимость_only_первым(self):
        # Без зарегистрированных фасадов `only=[]` — пустой набор: только язык.
        self.assertEqual(typhon_heavy.get_language_and_facades_prompt([]),
                         typhon_heavy.get_language_prompt())
        self.assertEqual(typhon_heavy.get_language_and_facades_prompt(
            {"script_files": True}, only=[]),
            typhon_heavy.get_language_prompt({"script_files": True}))


if __name__ == "__main__":
    unittest.main()
