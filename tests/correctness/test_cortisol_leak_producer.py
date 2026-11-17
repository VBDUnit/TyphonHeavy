# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Детектор утечки кортизола: экземпляр типа строится через метод ДРУГОГО типа фасада.

Было: `tools/cortisol_leak.py facades/tablefacade.py` завершался с кодом 1. Конструктор
`Колонка` без чисел кортизол не заряжает, заряжающих методов у колонки нет — заряжает
`Таблица.создать_колонку`. Детектор строил колонку пустым конструктором, путь заряда не
проходил, и вердикт на тип не распространялся: образцовый фасад инструментом целиком не
проверялся.

Стало: если конструктор не довёл до заряда, детектор ищет в том же фасаде метод другого типа,
аннотированный возвратом этого типа, зовёт его с подобранными аргументами и проверяет
полученный настоящий экземпляр. Без участия автора фасада.
"""
import os
import subprocess
import sys
import tempfile
import textwrap
import unittest

КОРЕНЬ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ДЕТЕКТОР = os.path.join(КОРЕНЬ, "tools", "cortisol_leak.py")


def _запустить(путь):
    окружение = dict(os.environ)
    окружение["PYTHONPATH"] = КОРЕНЬ
    return subprocess.run([sys.executable, ДЕТЕКТОР, путь], capture_output=True, text=True,
                          cwd=КОРЕНЬ, env=окружение)


def _результаты_в_отдельном_процессе(путь):
    """Словари вердиктов по типам. Отдельный процесс: модуль фасадов регистрируется в общем
    реестре типов, и два фасада в одном процессе смешались бы."""
    код = textwrap.dedent("""
        import importlib.util, json, sys
        спец = importlib.util.spec_from_file_location("cortisol_leak", %r)
        д = importlib.util.module_from_spec(спец); спец.loader.exec_module(д)
        р = д.проверить_модуль(%r)
        print(json.dumps([{к: (з if isinstance(з, (int, str, bool, type(None))) else repr(з))
                           for к, з in x.items()} for x in р], ensure_ascii=False))
    """) % (ДЕТЕКТОР, путь)
    окружение = dict(os.environ)
    окружение["PYTHONPATH"] = КОРЕНЬ
    вывод = subprocess.run([sys.executable, "-c", код], capture_output=True, text=True,
                           cwd=КОРЕНЬ, env=окружение, check=True).stdout
    import json
    return {р["тип"]: р for р in json.loads(вывод.strip().splitlines()[-1])}


_ТЕЧЁТ_ЧЕРЕЗ_ФАБРИКУ = '''
from facade_kit import Facade, typhon_type, typhon_visible, typhon_release


@typhon_type
class Буфер:
    """Заряжает при создании с данными, освобождения не объявляет. Создаётся только
    методом Хозяин.создать — пустой конструктор ничего не заряжает."""
    TYPHON_DESCRIPTION = "A buffer that holds values."

    def __init__(self, milieu, значения=None):
        self.milieu = milieu
        self._typhon_handle = None
        if значения:
            self.milieu.organism.charge(8 * len(значения))

    @typhon_visible("Number of stored values.")
    def размер(self) -> int:
        self.milieu.organism.stress(1)
        return 0


@typhon_type
class Хозяин:
    TYPHON_DESCRIPTION = "Creates buffers."

    def __init__(self, milieu):
        self.milieu = milieu
        self._typhon_handle = None

    @typhon_visible("Create a buffer from values.")
    def создать(self, значения: list) -> "Буфер":
        self.milieu.organism.stress(1)
        return Буфер(self.milieu, значения)

    @typhon_visible("Release this owner and everything it holds.")
    @typhon_release
    def освободить(self) -> None:
        self.milieu.organism.stress(1)


ФАСАД = Facade(name="LeakViaProducer", description="LeakViaProducer: test facade.",
               objects=[Хозяин, Буфер])
'''


class ДетекторСтроитЭкземплярЧерезДругойТип(unittest.TestCase):
    def test_эталонный_фасад_код_0(self):
        р = _запустить(os.path.join("facades", "tablefacade.py"))
        self.assertEqual(р.returncode, 0, р.stdout + р.stderr)
        self.assertNotIn("путь заряда не пройден", р.stdout)
        self.assertIn("утечек нет", р.stdout)
        # путь, которым получена колонка, назван в выводе
        self.assertIn("Таблица.создать_колонку", р.stdout)

    def test_эталонный_фасад_честный_вердикт_по_обоим_типам(self):
        р = _результаты_в_отдельном_процессе(os.path.join(КОРЕНЬ, "facades", "tablefacade.py"))
        self.assertEqual(set(р), {"Таблица", "Колонка"})
        колонка = р["Колонка"]
        self.assertIsNone(колонка["ошибка"])
        self.assertGreater(колонка["в_работе"], 0, "путь заряда колонки не пройден")
        self.assertEqual(колонка["утечка"], 0)
        self.assertEqual(колонка["источник"], "Таблица.создать_колонку")
        self.assertGreater(колонка["позвали_методов"], 0)
        таблица = р["Таблица"]
        self.assertGreater(таблица["в_работе"], 0)
        self.assertEqual(таблица["утечка"], 0)
        self.assertEqual(таблица["источник"], "конструктор")

    def test_заведомо_текущий_фасад_краснеет(self):
        р = _запустить(os.path.join("tests_unknown", "_leaky_facades.py"))
        self.assertEqual(р.returncode, 1, р.stdout + р.stderr)
        self.assertIn("ТИПОВ С УТЕЧКОЙ", р.stdout)

    def test_утечка_у_типа_из_фабрики_краснеет(self):
        # Тип заряжает только когда его строит метод другого типа, и не объявляет release.
        # Детектор обязан дойти до заряда через фабрику и поймать остаток.
        with tempfile.TemporaryDirectory() as каталог:
            путь = os.path.join(каталог, "течёт_через_фабрику.py")
            with open(путь, "w", encoding="utf-8") as f:
                f.write(_ТЕЧЁТ_ЧЕРЕЗ_ФАБРИКУ)
            р = _результаты_в_отдельном_процессе(путь)
            вывод = _запустить(путь)
        буфер = р["Буфер"]
        self.assertEqual(буфер["источник"], "Хозяин.создать")
        self.assertGreater(буфер["в_работе"], 0)
        self.assertGreater(буфер["утечка"], 0)
        self.assertEqual(вывод.returncode, 1, вывод.stdout + вывод.stderr)


if __name__ == "__main__":
    unittest.main()
