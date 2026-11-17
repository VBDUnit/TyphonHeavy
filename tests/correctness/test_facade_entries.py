# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Точки входа фасада и разделы в каталоге (ТЗ №3, п. 1–2).

П. 1. Раньше хост сам решал, что создать в скрипте: `create("PillowLimitedSubset", as_="Image")`
— то есть знал устройство каждого фасада. Теперь фасад объявляет точки входа сам
(`Facade(entries={"Image": ...})`), каталог отдаёт их словарём «имя → имя типа», а промпт
называет точки входа именами в скрипте.

П. 2. В записи каталога — `groups` (имя группы → описание) и `group_prompts` (имя группы →
промпт группы): то же, что `help_group` у хоста, но собранное в воркере, без загрузки фасада в
процесс хоста.
"""

import os
import sys
import unittest

import typhon_heavy
from typhon_heavy import Facade, Group, typhon_type, typhon_visible
from typhon_heavy.errors import TyphonError
from typhon_heavy.facade_kit import FacadeError
from typhon_heavy.values.DANGER_facade import TypeRegistry

_КОРЕНЬ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
КАТАЛОГ = os.path.join(_КОРЕНЬ, "tests_unknown")
ФАСАД = os.path.join(КАТАЛОГ, "_entries_facade.py")


@typhon_type
class Альфа:
    TYPHON_DESCRIPTION = "Test type Alpha used for checking entry points."

    def __init__(self, milieu):
        self.milieu = milieu

    @typhon_visible("Test member used for checking entry points.")
    def ping(self) -> int:
        self.milieu.organism.stress(1)
        return 1


@typhon_type
class Бета:
    TYPHON_DESCRIPTION = "Test type Beta used for checking entry points."

    def __init__(self, milieu):
        self.milieu = milieu

    @typhon_visible("Test member used for checking entry points.")
    def pong(self) -> int:
        self.milieu.organism.stress(1)
        return 2


def _фасад(**доп):
    return Facade(name="EntriesProbe",
                  description="EntriesProbe: test types used for checking entry points.",
                  objects=[Альфа, Бета], **доп)


class ПроверкиКонструктора(unittest.TestCase):

    def test_тип_не_из_objects(self):
        class Чужой:
            pass
        with self.assertRaises(FacadeError):
            _фасад(entries={"X": Чужой})

    def test_имя_не_идентификатор(self):
        for плохое in ("1x", "a-b", "", "for", "_скрыто", 5):
            with self.subTest(плохое):
                with self.assertRaises(FacadeError):
                    _фасад(entries={плохое: Альфа})

    def test_тип_дважды(self):
        with self.assertRaises(FacadeError):
            _фасад(entries={"A": Альфа, "B": Альфа})

    def test_не_словарь(self):
        with self.assertRaises(FacadeError):
            _фасад(entries=[("A", Альфа)])

    def test_без_точек_входа_как_раньше(self):
        self.assertEqual(_фасад().entries, {})

    def test_кириллица_допустима(self):
        self.assertEqual(_фасад(entries={"Картинки": Альфа}).entries, {"Картинки": Альфа})


class Регистрация(unittest.TestCase):

    def test_затенение_встроенного_отказ_до_регистрации(self):
        реестр = TypeRegistry()
        for имя in ("len", "math", "print", "Decimal", "tre"):
            with self.subTest(имя):
                with self.assertRaises(TyphonError):
                    реестр.register_facade(_фасад(entries={имя: Альфа}))
                self.assertEqual(реестр.type_names(), [], "отказ оставил половину фасада")

    def test_точки_входа_по_именам_типов(self):
        реестр = TypeRegistry()
        реестр.register_facade(_фасад(entries={"A": Альфа}))
        # 0.11.0: реестр держит точки входа КЛЮЧОМ «фасад/класс» (каталог — именем класса).
        self.assertEqual(реестр.entries_of("EntriesProbe"), {"A": "EntriesProbe/Альфа"})

    def test_промпт_называет_точку_входа_именем_в_скрипте(self):
        реестр = TypeRegistry()
        реестр.register_facade(_фасад(entries={"A": Альфа}))
        промпт = реестр.get_facades_prompt(only="EntriesProbe", budget=10 ** 6)
        self.assertIn("## A\n", промпт)
        self.assertNotIn("## Альфа", промпт)
        self.assertIn("`A.member(...)`", промпт)
        self.assertIn("## Бета", промпт, "тип без точки входа назван как прежде")
        self.assertIn("\nA:\n", промпт, "полный список имён — тоже по имени в скрипте")
        self.assertIn("Its type is `Альфа`", промпт, "имя типа нужно: оно в сигнатурах")


@typhon_type
class Скрытая:
    TYPHON_DESCRIPTION = "Test entry point whose every member lives in a section."

    def __init__(self, milieu):
        self.milieu = milieu

    @typhon_visible("extra::Test member kept in a section, not in the working set.")
    def deep(self) -> int:
        self.milieu.organism.stress(1)
        return 3

    @typhon_visible("extra::Second test member kept in a section, not in the working set.")
    def deeper(self) -> int:
        self.milieu.organism.stress(1)
        return 4


class ПромптТочекВхода(unittest.TestCase):
    """ТЗ №4, п. 4 — сверка промпта Pillow нашла два общих дефекта, правило не про Pillow."""

    def test_точка_входа_с_членами_только_в_разделах_не_пропадает(self):
        # Тип, все члены которого ушли в разделы, в рабочем наборе молчит — но точка входа
        # уже стоит в скрипте под своим именем, и узнать о ней из раздела агент не может.
        реестр = TypeRegistry()
        реестр.register_facade(Facade(
            name="EntriesProbe", description="EntriesProbe: test types used for checking entry points.",
            objects=[Альфа, Скрытая], groups=[Group("extra", "Test section for checking entry points")],
            entries={"Глубина": Скрытая}))
        промпт = реестр.get_facades_prompt(only="EntriesProbe")
        self.assertIn("## Глубина\n", промпт)
        self.assertIn("`Глубина` is ready in the script", промпт)
        self.assertIn("MORE, ON REQUEST below", промпт)
        self.assertNotIn("deep(", промпт, "член раздела в рабочий набор не вылез")
        раскрытый = реестр.get_facades_prompt(only="EntriesProbe", groups=["extra"])
        self.assertIn("deep(", раскрытый)
        self.assertNotIn("MORE, ON REQUEST below", раскрытый)

    def test_тип_не_точка_входа_с_членами_в_разделах_молчит_как_прежде(self):
        реестр = TypeRegistry()
        реестр.register_facade(Facade(
            name="EntriesProbe", description="EntriesProbe: test types used for checking entry points.",
            objects=[Альфа, Скрытая], groups=[Group("extra", "Test section for checking entry points")]))
        self.assertNotIn("## Скрытая", реестр.get_facades_prompt(only="EntriesProbe"))

    def test_тип_с_именем_занятым_точкой_входа_помечен(self):
        # Точка входа `Альфа` — тип `Бета`, а тип `Альфа` — отдельный. В скрипте имя `Альфа` —
        # точка входа: имя переменной разрешается раньше имени типа.
        реестр = TypeRegistry()
        реестр.register_facade(_фасад(entries={"Альфа": Бета}))
        промпт = реестр.get_facades_prompt(only="EntriesProbe")
        self.assertEqual(промпт.count("## Альфа\n"), 1)
        self.assertIn("## Альфа (type)\n", промпт)
        self.assertIn("the name `Альфа` is the entry point of type `Бета`", промпт)


class Каталог(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        typhon_heavy.allow_facade_directory(КАТАЛОГ)

    @classmethod
    def tearDownClass(cls):
        typhon_heavy.api._shutdown()

    def test_каталог_отдаёт_точки_входа_и_разделы(self):
        запись = typhon_heavy.catalog([ФАСАД])[ФАСАД]
        self.assertNotIn("error", запись, запись.get("error"))
        self.assertEqual(запись["entries"], {"Image": "ImagingSubset", "ImageDraw": "DrawSubset"})
        self.assertEqual(запись["groups"], {"vector": "SVG input and output for vector graphics"})
        промпт_группы = запись["group_prompts"]["vector"]
        self.assertIn("from_svg", промпт_группы)
        self.assertIn("to_svg", промпт_группы)
        self.assertIn("## Image", промпт_группы)
        self.assertIn("## Image\n", запись["prompt"])
        self.assertNotIn("## ImagingSubset", запись["prompt"])

    def test_фасад_не_загружается_в_процесс_хоста(self):
        typhon_heavy.catalog([ФАСАД])
        self.assertFalse([м for м in sys.modules if "_entries_facade" in м],
                         "каталог загрузил фасад в процесс хоста")

    def test_хост_создаёт_по_каталогу_не_зная_фасада(self):
        """Ровно то, что делает модуль системы: имена берёт из каталога."""
        запись = typhon_heavy.catalog([ФАСАД])[ФАСАД]
        создать = [typhon_heavy.create(тип, as_=имя) for имя, тип in запись["entries"].items()]
        r = typhon_heavy.run("Image.new().width() + ImageDraw.primitives()", 10 ** 7,
                             values=создать, facade_module=[ФАСАД])
        self.assertTrue(r.ok, r.error and r.error.debug)
        self.assertEqual(r.value, 7)

    def test_каталог_асинхронно_то_же(self):
        import asyncio

        async def сценарий():
            try:
                return await typhon_heavy.catalog_async([ФАСАД])
            finally:
                await typhon_heavy.aclose()
        запись = asyncio.run(сценарий())[ФАСАД]
        self.assertEqual(запись["entries"]["Image"], "ImagingSubset")
        self.assertIn("vector", запись["group_prompts"])


if __name__ == "__main__":
    unittest.main()
