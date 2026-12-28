# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Отказ фасада скрипту — `FacadeRefusal` — и один файл разметки.

⚠ Найдено сессией фасадов на фасаде звука: механика пропускала к скрипту только свою
ошибку, и отказ с рецептом превращался в безликое «failed inside the package: ValueError».
А фасад новой формы свою ошибку поднять не может — он импортирует только `facade_kit`.
"""

import ast
import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

import typhon_heavy

_КОРЕНЬ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_ТЕСТ = os.path.join(_КОРЕНЬ, "tests_unknown")
ОТКАЗЫ = os.path.join(_ТЕСТ, "_refusal_facade.py")
КИТ = os.path.join(_КОРЕНЬ, "typhon_heavy", "facade_kit.py")


def вызвать(вид):
    typhon_heavy.allow_facade_directory(_ТЕСТ)
    return typhon_heavy.run('з.волна("%s")' % вид, 10 ** 7,
                            values=[typhon_heavy.create("Звук", as_="з")],
                            facade_module=[ОТКАЗЫ], DANGER_run_in_current_process=True)


class ОтказДоходитСТекстом(unittest.TestCase):

    def test_отказ_value_с_РЕЦЕПТОМ(self):
        r = вызвать("WhiteNoise")
        self.assertEqual(r.error.kind, "value")
        self.assertEqual(r.error.message, "line 1: WhiteNoise is blocked here; use Sine instead")

    def test_отказ_type(self):
        r = вызвать("type")
        self.assertEqual(r.error.kind, "type")
        self.assertIn("waveform name", r.error.message)

    def test_законный_вызов_проходит(self):
        self.assertEqual(вызвать("Sine").value, 1)

    def test_сырое_исключение_НЕ_оправдывает_скрипт(self):
        """⚠ Прежний текст говорил «not in your script» — неправда, когда скрипт передал
        неподходящее значение: аргументы по аннотации не проверяются."""
        r = вызвать("сырое")
        self.assertEqual(r.error.kind, "facade")
        self.assertNotIn("not in your script", r.error.message)
        self.assertIn("Check the values you passed", r.error.message)

    def test_неверный_вид_отказа_ОШИБКА_РАЗМЕТКИ(self):
        from typhon_heavy.facade_kit import FacadeError, FacadeRefusal
        with self.assertRaises(FacadeError):
            FacadeRefusal("warning", "x")
        with self.assertRaises(FacadeError):
            FacadeRefusal("value", "   ")


class ОдинФайлРазметки(unittest.TestCase):
    """⚠ Сессия фасадов спросила: «как facade_kit доставляется в голый Python?»

    Раньше `Facade` и `Group` лежали в `DANGER_facade_object.py`, и рядом с фасадом нужны были
    ДВА файла. Теперь — один, копия `facade_kit.py`.
    """

    def test_facade_kit_БЕЗ_зависимостей(self):
        with io.open(КИТ, encoding="utf-8") as file:
            дерево = ast.parse(file.read())
        for узел in ast.walk(дерево):
            if isinstance(узел, ast.ImportFrom):
                self.assertFalse((узел.module or "").startswith("typhon_heavy") or узел.level,
                                 "facade_kit импортирует библиотеку: %s" % узел.module)
            elif isinstance(узел, ast.Import):
                for имя in узел.names:
                    self.assertIn(имя.name.split(".")[0], sys.stdlib_module_names)

    def test_фасад_и_отказ_в_ГОЛОМ_python_ОДНИМ_файлом(self):
        каталог = tempfile.mkdtemp(prefix="typhon_один_")
        try:
            shutil.copy(КИТ, каталог)
            shutil.copy(ОТКАЗЫ, каталог)
            код = ("import sys\n"
                   "sys.path = [p for p in sys.path if 'TyphonHeavy' not in p]\n"
                   "import _refusal_facade as ф\n"
                   "class М:\n"
                   "    class organism:\n"
                   "        @staticmethod\n"
                   "        def stress(n): pass\n"
                   "try:\n"
                   "    ф.Звук(М()).волна('WhiteNoise')\n"
                   "except ValueError as e:\n"
                   "    print('ПОЙМАН', e)\n"
                   "print('typhon' in ' '.join(sys.modules))\n")
            р = subprocess.run([sys.executable, "-c", код], cwd=каталог, capture_output=True,
                               text=True, timeout=60, encoding="utf-8", errors="replace")
            self.assertEqual(р.returncode, 0, р.stderr[-400:])
            self.assertIn("ПОЙМАН WhiteNoise is blocked here", р.stdout)
            self.assertIn("False", р.stdout, "в голом Python подтянулся Typhon")
        finally:
            shutil.rmtree(каталог, ignore_errors=True)

    def test_прежний_модуль_РЕЭКСПОРТ_того_же(self):
        from typhon_heavy.facade_kit import Facade
        from typhon_heavy.values.DANGER_facade_object import Facade as Прежний
        self.assertIs(Facade, Прежний)


if __name__ == "__main__":
    unittest.main()
