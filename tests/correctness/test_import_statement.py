# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Оператор `import` и поле фасада `python_modules` (0.9.0).

ТЗ раздел 4 и пункты 6.3–6.4. Проверяется:

  * формы: `import m`, `import m as a`, `import os.path`, `from m import a as b, c`, скобки;
  * прозвища функций: `sqrt(2)` после `from math import sqrt` — то же, что `math.sqrt(2)`;
    без вызова — отказ `func-as-value`; переприсваивание делает имя переменной;
  * только верхний уровень (`import-nested`); `*` — `import-star` с перечнем;
  * чего нет: текст, признак, перечень, подсказки (`re` → `tre`);
  * фасад, не выданный прогону, НЕОТЛИЧИМ от несуществующего модуля;
  * строка «import не нужен» — одна на прогон, не оплачивается скриптом;
  * `exec` с импортом: на верхнем уровне текста, имена — по правилам `exec`;
  * `python_modules`: проверки конструктора `Facade`, конфликт двух фасадов одного прогона —
    ошибка хоста, поле в каталоге, строка в промпте фасада;
  * анализ: имена из импорта известны, во `free` не попадают.
"""

import os
import unittest

import typhon_heavy
from typhon_heavy import api
from typhon_heavy import Facade, typhon_type, typhon_visible, TyphonCustomType
from typhon_heavy.errors import ErrorKind
from typhon_heavy.facade_kit import FacadeError

КОРЕНЬ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ФАСАДЫ = os.path.join(КОРЕНЬ, "tests_unknown")
ФАСАД = os.path.join(ФАСАДЫ, "_modules_facade.py")
СОПЕРНИК = os.path.join(ФАСАДЫ, "_modules_facade_rival.py")
ЗАПАС = 10 ** 7

ВСЕ_ТОЧКИ = [typhon_heavy.create("МодульныйDocx", as_="docx"),
             typhon_heavy.create("МодульныйImage", as_="Image"),
             typhon_heavy.create("МодульныйDraw", as_="ImageDraw")]


def прогон(код, **ещё):
    ещё.setdefault("DANGER_run_in_current_process", True)
    return typhon_heavy.run(код, ЗАПАС, **ещё)


def с_фасадом(код, values=None, **ещё):
    return прогон(код, values=ВСЕ_ТОЧКИ if values is None else values,
                  facade_module=ФАСАД, **ещё)


class Встроенные(unittest.TestCase):

    def test_формы(self):
        r = прогон("import math\nimport math as m, tre\nfrom math import sqrt, pi as PI\n"
                   "from math import (floor as f, e,)\n"
                   "[m.floor(2.5), sqrt(16), PI, f(1.5), e == math.e, tre.search('b', 'abc')"
                   ".group()]")
        self.assertTrue(r.ok, r.error and r.error.message)
        self.assertEqual(r.value[:3], [2, 4.0, 3.141592653589793])
        self.assertEqual(r.value[3:], [1, True, "b"])

    def test_прозвище_функции_не_значение(self):
        r = прогон("from math import sqrt\ns = sqrt")
        self.assertEqual((r.error.kind, r.error.mismatch), (ErrorKind.PYTHON_MISMATCH,
                                                           "func-as-value"))
        r = прогон("from math import sqrt\nsorted([4, 1], key=sqrt)")
        self.assertEqual(r.error.mismatch, "func-as-value")

    def test_переприсваивание_делает_переменной(self):
        r = прогон("from math import sqrt\nsqrt = 5\nsqrt + 1")
        self.assertEqual(r.value, 6)
        r = прогон("import math as m\nm = 2\nm * 3")
        self.assertEqual(r.value, 6)
        # Импорт, как в Python, перевязывает имя обратно.
        r = прогон("math = 5\nimport math\nmath.floor(1.5)")
        self.assertEqual(r.value, 1)
        r = прогон("sqrt = 5\nfrom math import sqrt\nsqrt(4)")
        self.assertEqual(r.value, 2.0)

    def test_функция_скрипта_выигрывает(self):
        r = прогон("from math import sqrt\ndef sqrt(x):\n    return 'моя'\nsqrt(4)")
        self.assertEqual(r.value, "моя")

    def test_только_верхний_уровень(self):
        for код in ("def f():\n    import math\n    1", "if 1:\n    import math",
                    "for i in []:\n    from math import pi", "if 1: import math",
                    "while 0:\n    import math"):
            with self.subTest(код=код):
                r = прогон(код)
                self.assertEqual(r.error.mismatch, "import-nested")
                self.assertIn("top level", r.error.message)

    def test_звёздочка(self):
        r = прогон("from math import *")
        self.assertEqual(r.error.mismatch, "import-star")
        self.assertIn("sqrt", r.error.message)

    def test_чего_нет(self):
        for код, имя in (("import json", "json"), ("import numpy as np", "numpy"),
                         ("from collections import deque", "collections"),
                         ("from . import x", "."), ("import os", "os"),
                         ("import a.b", "a.b")):
            with self.subTest(код=код):
                r = прогон(код)
                self.assertEqual((r.error.kind, r.error.mismatch),
                                 (ErrorKind.PYTHON_MISMATCH, "import"))
                self.assertIn("module '%s' is not available here; available: math, tre"
                              % имя, r.error.message)
        self.assertIn("Use `tre`", прогон("import re").error.message)
        self.assertIn("randomness", прогон("import random").error.message)
        self.assertIn("cannot import name 'nothing' from 'math'",
                      прогон("from math import nothing").error.message)
        self.assertIn("cannot import name '_x' from 'math'",
                      прогон("from math import _x").error.message)

    def test_после_импорта_ТИШИНА(self):
        # 0.11.1: модель написала правильный `import` — заметка «import is not needed here»
        # её сбивала. Вывод — только то, что напечатал скрипт.
        r = прогон("import math\nprint(1)\nimport tre\nfrom math import pi\nprint(2)")
        self.assertEqual(r.output, ["1\n", "2\n"])

    def test_exec_с_импортом(self):
        r = прогон("exec('from math import sqrt')\nsqrt(9)")
        self.assertTrue(r.ok, r.error and r.error.message)
        self.assertEqual(r.value, 3.0)
        r = прогон("exec('if 1:\\n    import math')")
        self.assertEqual(r.error.mismatch, "import-nested")

    def test_прозвище_не_переживает_прогон(self):
        прогон("from math import sqrt as корень")
        r = прогон("корень(4)", DANGER_run_in_current_process=False)
        self.assertEqual(r.error.kind, ErrorKind.NAME)
        r = прогон("корень(4)")
        self.assertEqual(r.error.kind, ErrorKind.NAME)

    @classmethod
    def tearDownClass(cls):
        api._shutdown()


class МодулиФасадов(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        typhon_heavy.allow_facade_directory(ФАСАДЫ)

    def test_импорт_фасада(self):
        for в_процессе in (True, False):
            with self.subTest(в_процессе=в_процессе):
                r = с_фасадом(
                    "import docx\nfrom PIL import Image, ImageDraw as D\nimport PIL\n"
                    "from docx import Document, version\n"
                    "[docx.Document().paragraphs, Image.width(), D.primitives(),"
                    " PIL.Image.width(), version, Document().add('x'), str(PIL)]",
                    DANGER_run_in_current_process=в_процессе)
                self.assertTrue(r.ok, r.error and r.error.message)
                self.assertEqual(r.value, [3, 640, 3, 640, "1.0", 4, "<module 'PIL'>"])

    def test_невыданный_неотличим_от_несуществующего(self):
        """ТЗ 6.3: фасад, загруженный в исполнитель, но не выданный ЭТОМУ прогону, отвечает
        тем же текстом и признаком, что модуль, которого нет вовсе."""
        с_фасадом("1", DANGER_run_in_current_process=False)   # фасад загружен в исполнитель
        невыданный = прогон("from PIL import Image", DANGER_run_in_current_process=False)
        # Имя той же длины: цена поиска модуля платит за длину имени.
        несуществующий = прогон("from PIX import Image", DANGER_run_in_current_process=False)
        self.assertEqual(невыданный.error.mismatch, несуществующий.error.mismatch)
        self.assertEqual(невыданный.error.message.replace("'PIL'", "'PIX'"),
                         несуществующий.error.message)
        self.assertEqual(невыданный.serotonin_remaining, несуществующий.serotonin_remaining)
        # Точка входа, объект которой хозяин не создал, — тоже «нет».
        r = с_фасадом("from PIL import Image",
                      values=[typhon_heavy.create("МодульныйDocx", as_="docx")])
        self.assertIn("module 'PIL' is not available here; available: docx, math, tre",
                      r.error.message)

    def test_цена_не_зависит_от_чужих_фасадов_в_процессе(self):
        """Цена `import` не выдаёт, сколько фасадов с модулями зарегистрировано в процессе
        другими прогонами: платится только за выданные этому."""
        прогон("1", values=[typhon_heavy.create("СоперникImage", as_="Image")],
               facade_module=СОПЕРНИК)                       # соперник зарегистрирован
        с_чужим = с_фасадом("import zzz").serotonin_remaining
        api._TYPE_REGISTRY.unregister_facade("RivalFacade")
        без_чужого = с_фасадом("import zzz").serotonin_remaining
        self.assertEqual(с_чужим, без_чужого)

    def test_конфликт_модулей_ошибка_хоста(self):
        r = прогон("1", values=ВСЕ_ТОЧКИ + [typhon_heavy.create("СоперникImage", as_="Im2")],
                   facade_module=[ФАСАД, СОПЕРНИК])
        self.assertEqual(r.error.kind, ErrorKind.HOST_SETUP)
        self.assertIn("PIL", r.error.debug)
        # По отдельности — законны.
        r = прогон("from PIL import Image\nImage.width()",
                   values=[typhon_heavy.create("СоперникImage", as_="Image")],
                   facade_module=СОПЕРНИК)
        self.assertEqual(r.value, 1)

    def test_каталог_и_промпт(self):
        каталог = typhon_heavy.catalog([ФАСАД])
        запись = list(каталог.values())[0] if isinstance(каталог, dict) else каталог[0]
        self.assertEqual(запись["python_modules"], {"docx": "docx",
                                                    "PIL": ["Image", "ImageDraw"]})
        self.assertIn("`from PIL import Image, ImageDraw`", запись["prompt"])
        self.assertIn("`import docx`", запись["prompt"])

    @classmethod
    def tearDownClass(cls):
        api._shutdown()


class ПолеФасада(unittest.TestCase):
    """Проверки `python_modules` в конструкторе `Facade` — до регистрации."""

    def _фасад(self, модули):
        @typhon_type
        class ПроверочныйМодульный(TyphonCustomType):
            TYPHON_DESCRIPTION = "A probe type used to check python_modules validation."

            @typhon_visible("Return one, for checking the constructor.")
            def a(self) -> int:
                return 1

        return Facade(name="P", description="P: a probe facade for python_modules checks.",
                      objects=[ПроверочныйМодульный],
                      entries={"Pm": ПроверочныйМодульный}, python_modules=модули)

    def test_законные(self):
        self.assertEqual(self._фасад({"pkg.sub": ["Pm"]}).python_modules, {"pkg.sub": ("Pm",)})
        self.assertEqual(self._фасад({"pkg": "Pm"}).python_modules, {"pkg": "Pm"})
        self.assertEqual(self._фасад(None).python_modules, {})

    def test_отказы(self):
        for модули in ([("x", "Pm")], {"": "Pm"}, {"a-b": "Pm"}, {"class": "Pm"},
                       {"_x": "Pm"}, {"math": "Pm"}, {"os.path": "Pm"}, {"tre": ["Pm"]},
                       {"x": "Нет"}, {"x": []}, {"x": ["Pm", "Pm"]}, {"x": 5}):
            with self.subTest(модули=модули):
                with self.assertRaises(FacadeError):
                    self._фасад(модули)


class Анализ(unittest.TestCase):

    def test_имена_импорта_известны(self):
        r = typhon_heavy.analyze("from math import sqrt as r, pi\nimport docx\nimport os.path\n"
                                 "with open(p) as f:\n    x = f.read() + y\nr(pi)", ЗАПАС,
                                 DANGER_run_in_current_process=True)
        self.assertTrue(r.ok, r.error)
        self.assertEqual(sorted(r.free), ["p", "y"])
        self.assertTrue({"r", "pi", "docx", "f", "x"} <= set(r.assigns))


if __name__ == "__main__":
    unittest.main()
