# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Эталонный фасад: приёмка всего Typhon++ (шаг 9).

Это не тесты «ещё одной фичи», а проверка того, что всё построенное за шаги 0–8 работает
**вместе**: тип-значение, два реестра, граница вызова, кортизол, фабрика, `analyze`, снос
между задачами.

Проверяется на живом фасаде (`facades/tablefacade.py`) и живом сценарии, а не на
синтетическом переборе вызовов. Результат сверяется с очевидным эталоном: сумма колонки —
это сумма колонки, её можно посчитать в уме.

⚠ **Прогон подряд на ОДНОМ воркере** (пункт 6 приёмки) через `typhon_heavy.run` не
воспроизводится: пул может выдать разные процессы, и тест будет зелёным, ничего не
проверив. Воркер берётся из пула явно и удерживается между задачами.
"""

import os
import unittest

import typhon_heavy
from typhon_heavy.errors import ErrorKind, TyphonError
from typhon_heavy.values import DANGER_factory as factory
from typhon_heavy.values import DANGER_loader as loader
from tests.correctness._one_worker import ОдинВоркер

_КОРЕНЬ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
КАТАЛОГ_ФАСАДОВ = os.path.join(_КОРЕНЬ, "facades")
МОДУЛЬ = os.path.join(КАТАЛОГ_ФАСАДОВ, "tablefacade.py")

ЗАПАС = 10 * 10 ** 6


def настроить():
    typhon_heavy.allow_facade_directory(КАТАЛОГ_ФАСАДОВ)


class ФасадРаботает(unittest.TestCase):
    """Пункт 1 приёмки: скрипт создаёт объекты, зовёт методы, получает ВЕРНЫЙ результат."""

    @classmethod
    def setUpClass(cls):
        настроить()

    def прогон(self, код, **kw):
        параметры = {"values": [typhon_heavy.create("Таблица", as_="т")],
                     "facade_module": МОДУЛЬ}
        параметры.update(kw)
        return typhon_heavy.run(код, ЗАПАС, **параметры)

    def значение(self, код, **kw):
        r = self.прогон(код, **kw)
        self.assertTrue(r.ok, r.error.message if r.error else "неизвестный отказ")
        return r.value

    def test_сумма_совпадает_с_эталоном(self):
        # Эталон считается прямо здесь, а не берётся числом: тест должен ловить изменение
        # поведения, а не совпадать с записанной когда-то константой.
        значения = [120, 95, 143, 88, 176]
        код = "к = т.создать_колонку('a', [120, 95, 143, 88, 176])\nк.сумма()"
        self.assertEqual(self.значение(код), float(sum(значения)))

    def test_среднее_и_максимум(self):
        значения = [10, 20, 60]
        self.assertEqual(self.значение("к = т.создать_колонку('a', [10,20,60])\nк.среднее()"),
                         float(sum(значения)) / len(значения))
        self.assertEqual(self.значение("к = т.создать_колонку('a', [10,20,60])\nк.максимум()"),
                         float(max(значения)))

    def test_свойство_на_чтение(self):
        код = ("т.создать_колонку('a', [1,2,3])\n"
               "т.создать_колонку('b', [4,5])\n"
               "str(т.ширина) + ':' + str(т.строк)")
        self.assertEqual(self.значение(код), "2:3")

    def test_свойство_на_запись(self):
        self.assertEqual(self.значение("т.имя = 'отчёт'\nт.имя"), "отчёт")

    def test_свойство_только_для_чтения(self):
        r = self.прогон("т.строк = 99")
        self.assertFalse(r.ok)
        self.assertIn("is read-only", r.error.message)

    def test_метод_принимает_хэндл(self):
        код = ("к = т.создать_колонку('a', [1,2,3])\n"
               "т2 = к.таблица()\n"
               "т2.добавить_колонку(к)")
        self.assertEqual(self.значение(код), 2)

    def test_метод_возвращает_контейнер_хэндлов(self):
        код = ("т.создать_колонку('a', [1,2])\n"
               "т.создать_колонку('b', [3,4])\n"
               "с = 0\n"
               "for к in т.колонки():\n"
               "    с = с + к.сумма()\n"
               "с")
        self.assertEqual(self.значение(код), 10.0)

    def test_взаимная_ссылка(self):
        # Колонка возвращает свою таблицу — тип, который на момент её объявления ещё не
        # существовал. Ради этого регистрация двухфазная.
        код = "к = т.создать_колонку('a', [1])\nк.таблица().ширина"
        self.assertEqual(self.значение(код), 1)

    def test_нет_результата_даёт_none(self):
        # Идиома языка: «нет результата → none, объект истинен».
        self.assertIsNone(self.значение("т.найти('нет такой')"))
        self.assertIs(self.значение("к = т.создать_колонку('a',[1])\nbool(т.найти('a'))"), True)

    def test_чтение_файла(self):
        путь = os.path.join(_КОРЕНЬ, "tests", "correctness", "_csv_образец.csv")
        with open(путь, "w", encoding="utf-8") as f:
            f.write("значение\n10.5\n20.25\n30.0\n")
        try:
            код = "к = т.прочитать_csv(путь)\nstr(к.длина) + ':' + str(к.сумма())"
            результат = self.значение(код, values=[typhon_heavy.create("Таблица", as_="т"),
                                                   ("путь", путь)])
            self.assertEqual(результат, "3:60.75")
        finally:
            os.remove(путь)


class ЖивойСценарий(unittest.TestCase):
    """Пункт 1 приёмки на осмысленной работе, а не на переборе вызовов."""

    СКРИПТ = """
т.имя = "Продажи"
кварталы = ["Q1", "Q2", "Q3", "Q4"]
данные = [[120, 95, 143], [88, 176, 134], [210, 187, 165], [156, 198, 173]]

итоги = []
i = 0
for имя in кварталы:
    к = т.создать_колонку(имя, данные[i])
    итоги = итоги + [к.сумма()]
    i = i + 1

лучший = ""
максимум = 0
j = 0
for имя in кварталы:
    if итоги[j] > максимум:
        максимум = итоги[j]
        лучший = имя
    j = j + 1

всего = 0
for з in итоги:
    всего = всего + з

# ⚠ ОТЧЁТ СОБИРАЕТСЯ ДО ОСВОБОЖДЕНИЯ, и это неочевидно.
#
# Естественный порядок мысли — «посчитал, прибрался, вернул результат», и первая версия
# этого скрипта была написана именно так. Она падает: после `т.освободить()` обращение к
# `т.имя` даёт честную ошибку «недействительный хэндл». Формально всё правильно, но
# написать неправильно легко, и языковая модель напишет так же.
отчёт = т.имя + ": всего " + str(всего) + ", лучший " + лучший

for к in т.колонки():
    к.освободить()
т.освободить()

отчёт
"""

    @classmethod
    def setUpClass(cls):
        настроить()

    def test_сценарий_даёт_верный_результат(self):
        данные = [[120, 95, 143], [88, 176, 134], [210, 187, 165], [156, 198, 173]]
        суммы = [sum(д) for д in данные]
        ожидается = "Продажи: всего %s, лучший Q%d" % (
            float(sum(суммы)), суммы.index(max(суммы)) + 1)

        r = typhon_heavy.run(self.СКРИПТ, ЗАПАС,
                          values=[typhon_heavy.create("Таблица", as_="т")],
                          facade_module=МОДУЛЬ)
        self.assertTrue(r.ok, r.error.message if r.error else "")
        self.assertEqual(r.value, ожидается)

    def test_analyze_предсказал_ровно_то_что_произошло(self):
        # Пункт 4 приёмки: декларация ДО совпадает с фактом ПОСЛЕ.
        а = typhon_heavy.analyze(self.СКРИПТ, 500000)
        self.assertTrue(а.ok)
        self.assertEqual(set(а.member_calls["т"]),
                         {"имя", "создать_колонку", "колонки", "освободить"})
        self.assertEqual(set(а.member_calls["к"]), {"сумма", "освободить"})
        self.assertFalse(а.dynamic_members)

    def test_analyze_ничего_не_создал(self):
        # Пункт 3 из п. 0-тер: «проверка до запуска», которая что-то исполняет, — это частичный
        # запуск, то есть ровно то, от чего она защищает.
        #
        # Проверяется счётчиком конструкторов на подставном типе: `analyze` не должен
        # тронуть ни один. Реестром типов это не проверить — фасад загружается в ВОРКЕРЕ,
        # и в основном процессе его типов нет вовсе.
        from typhon_heavy import typhon_type, TyphonCustomType, typhon_visible

        @typhon_type
        class Следящий(TyphonCustomType):
            TYPHON_DESCRIPTION = "Test type Sledyaschiy used for checking the mechanics."
            создано = 0

            def __init__(self, milieu):
                super().__init__(milieu)
                Следящий.создано += 1

            @typhon_visible("Test stub member summa used for checking the mechanics.")
            def сумма(self) -> float:
                self.milieu.organism.stress(1)
                return 0.0

        было = Следящий.создано
        а = typhon_heavy.analyze(self.СКРИПТ, 500000, DANGER_run_in_current_process=True)
        self.assertTrue(а.ok)
        self.assertEqual(Следящий.создано, было)


class ВыгораниеЧестное(unittest.TestCase):
    """Пункт 2 приёмки: Burnout, а не питоновское исключение и не зависание."""

    @classmethod
    def setUpClass(cls):
        настроить()

    def test_длинный_цикл_вызовов_выгорает(self):
        код = ("i = 0\n"
               "while i < 1000000:\n"
               "    x = т.ширина\n"
               "    i = i + 1\n"
               "i")
        r = typhon_heavy.run(код, 2 * 10 ** 6,
                          values=[typhon_heavy.create("Таблица", as_="т")],
                          facade_module=МОДУЛЬ)
        self.assertFalse(r.ok)
        self.assertEqual(r.error.kind, ErrorKind.BURNOUT)

    def test_много_объектов_выгорает_по_цене_номера(self):
        # П. 7.2 спеки: N-й объект прогона стоит N, поэтому поток созданий сам себя топит.
        код = ("i = 0\n"
               "while i < 100000:\n"
               "    к = т.создать_колонку('c', [1])\n"
               "    i = i + 1\n"
               "i")
        r = typhon_heavy.run(код, 2 * 10 ** 6,
                          values=[typhon_heavy.create("Таблица", as_="т")],
                          facade_module=МОДУЛЬ)
        self.assertFalse(r.ok)
        self.assertEqual(r.error.kind, ErrorKind.BURNOUT)


class МетодЗабывшийЗаплатить(unittest.TestCase):
    """Пункт 7 приёмки — проверяется НАМЕРЕННО сломанным методом."""

    @classmethod
    def setUpClass(cls):
        настроить()

    def test_ошибка_называет_метод_поимённо(self):
        from typhon_heavy import TyphonCustomType, typhon_type, typhon_visible
        from typhon_heavy.values.DANGER_facade import TypeRegistry
        from typhon_heavy.values import DANGER_calls as calls
        from typhon_heavy.values import DANGER_registry as registry
        from typhon_heavy.values.DANGER_handles import CustomObjectHandler
        from typhon_heavy.milieu import Milieu
        from typhon_heavy.serotonin import Serotonin

        @typhon_type
        class Жадный(TyphonCustomType):
            TYPHON_DESCRIPTION = "Test type Zhadnyy used for checking the mechanics."
            @typhon_visible("Test stub member darom used for checking the mechanics.")
            def даром(self) -> int:
                return 1                      # СЛОМАНО НАМЕРЕННО: списания нет

        типы = TypeRegistry()
        типы.register([Жадный], description="TestFacade: types used for checking the call mechanics.")
        сер = Serotonin(ЗАПАС)
        м = Milieu(сер)
        реестр = registry.InstanceRegistry()
        номер = реестр.get_or_add(сер, Жадный(м), "Жадный")

        with self.assertRaises(TyphonError) as поймано:
            calls.вызвать_метод(сер, реестр, типы,
                                CustomObjectHandler(номер, "Жадный", реестр.метка), "даром", [], {})
        self.assertIn("Жадный.даром", поймано.exception.message)
        self.assertIn("не списал серотонин", поймано.exception.debug)


class КортизолИСнос(unittest.TestCase):
    """Пункты 3 и 5 приёмки: снос освобождает всё, кортизол РОВНО в старте."""

    @classmethod
    def setUpClass(cls):
        настроить()

    def стенд(self):
        from typhon_heavy.values.DANGER_facade import TypeRegistry
        from typhon_heavy.values import DANGER_registry as registry
        from typhon_heavy.milieu import Milieu
        from typhon_heavy.serotonin import Serotonin

        модуль = loader.load_facade_module(МОДУЛЬ)
        типы = TypeRegistry()
        типы.register([модуль.Таблица, модуль.Колонка], description="TestFacade: types used for checking the call mechanics.")
        сер = Serotonin(ЗАПАС)
        м = Milieu(сер)
        return модуль, типы, сер, м, registry.InstanceRegistry()

    def test_кортизол_возвращается_РОВНО_в_старт(self):
        модуль, типы, сер, м, реестр = self.стенд()
        старт = м.organism.cortisol.current

        таблица = модуль.Таблица(м)
        реестр.get_or_add(сер, таблица, "Таблица")
        for н in range(5):
            к = таблица.создать_колонку("c%d" % н, list(range(100)))
            реестр.get_or_add(сер, к, "Колонка")
        self.assertGreater(м.organism.cortisol.current, старт)   # память занята

        реестр.teardown(сер, типы.release_of)
        self.assertEqual(м.organism.cortisol.current, старт)     # РОВНО, не «примерно»

    def test_реестр_пуст_после_сноса(self):
        модуль, типы, сер, м, реестр = self.стенд()
        таблица = модуль.Таблица(м)
        реестр.get_or_add(сер, таблица, "Таблица")
        for н in range(3):
            реестр.get_or_add(сер, таблица.создать_колонку("c%d" % н, [1, 2]), "Колонка")
        self.assertEqual(реестр.live_count(), 4)
        реестр.teardown(сер, типы.release_of)
        self.assertEqual(реестр.live_count(), 0)

    def test_явное_освобождение_и_снос_не_разряжают_дважды(self):
        модуль, типы, сер, м, реестр = self.стенд()
        старт = м.organism.cortisol.current
        таблица = модуль.Таблица(м)
        реестр.get_or_add(сер, таблица, "Таблица")
        к = таблица.создать_колонку("a", list(range(50)))
        реестр.get_or_add(сер, к, "Колонка")
        к.освободить()                                   # явно
        реестр.teardown(сер, типы.release_of)            # и снос
        self.assertEqual(м.organism.cortisol.current, старт)

    def test_детектор_утечки_чист_на_эталонном_фасаде(self):
        # ⚠ Образец, по которому будут писать остальные: утечка здесь разошлась бы по всем.
        import importlib.util
        путь = os.path.join(_КОРЕНЬ, "tools", "cortisol_leak.py")
        спец = importlib.util.spec_from_file_location("cortisol_leak", путь)
        детектор = importlib.util.module_from_spec(спец)
        спец.loader.exec_module(детектор)

        for р in детектор.проверить_модуль(МОДУЛЬ):
            with self.subTest(тип=р["тип"]):
                self.assertIsNone(р.get("ошибка"))
                self.assertEqual(р["утечка"], 0)
                if р["код_заряжает"]:
                    self.assertTrue(р["объявлен_release"],
                                    "%s заряжает кортизол без @typhon_release" % р["тип"])


class ПодрядНаОдномВоркере(unittest.TestCase):
    """Пункт 6 приёмки. ⚠ Через typhon_heavy.run НЕ воспроизводится — берём воркер явно."""

    @classmethod
    def setUpClass(cls):
        настроить()

    def setUp(self):
        self.worker = ОдинВоркер()

    def tearDown(self):
        self.worker.закрыть()

    def задача(self, код, creates=(("Таблица", "т"),)):
        return self.worker.run_task(код, ЗАПАС, None, 60, "run",
                                    list(creates), {"facade_module": МОДУЛЬ})

    def test_второй_прогон_не_видит_следов_первого(self):
        первый = self.задача("к = т.создать_колонку('секрет', [111])\nстрок = т.строк\nстрок")
        self.assertTrue(первый.ok, первый.error.message if первый.error else "")
        второй = self.задача("т.ширина")
        self.assertTrue(второй.ok)
        self.assertEqual(второй.value, 0, "таблица второго прогона не пуста")

    def test_имя_прошлого_прогона_не_определено(self):
        self.задача("к = т.создать_колонку('a', [1])\n1")
        r = self.задача("к")
        self.assertFalse(r.ok)
        self.assertEqual(r.error.kind, ErrorKind.NAME)

    def test_номера_хэндлов_не_повторяются(self):
        """Номера процессно-глобальны: хэндл из прошлой задачи в новой не найдётся.

        ⚠ Проверялось ПЕЧАТЬЮ — два прогона давали разные номера. Печать больше номера не
        содержит, и проверка через неё сравнивала бы две одинаковые строки.

        Свойство проверяется там, где живёт, — на генераторе. Через язык оно не наблюдаемо, и
        это ровно то, чего мы добивались.
        """
        from typhon_heavy.values.DANGER_registry import IdGenerator
        генератор = IdGenerator()
        номера = {генератор.new_id() for _ in range(200)}
        self.assertEqual(len(номера), 200, "генератор повторил номер")

    def test_проверка_способна_покраснеть(self):
        # ⚠ Пункт 6 — про способ проверки, а не про результат. Дефект шагов 7–8 нашёлся
        # только прогоном всего набора в одном процессе. Здесь убеждаемся, что тест выше
        # вообще может провалиться: если бы второй прогон ВИДЕЛ следы первого, `т.ширина`
        # вернула бы не ноль.
        r = self.задача("т.создать_колонку('a', [1])\nт.ширина")
        self.assertEqual(r.value, 1, "в пределах ОДНОГО прогона колонка обязана быть видна")

    def test_воркер_остаётся_жив(self):
        for _ in range(3):
            self.assertTrue(self.задача("т.ширина").ok)
        self.assertTrue(self.worker.is_alive())


class ХэндлНеВылезаетНаружу(unittest.TestCase):
    """Пункт 8 приёмки."""

    @classmethod
    def setUpClass(cls):
        настроить()

    def прогон(self, код):
        return typhon_heavy.run(код, ЗАПАС,
                             values=[typhon_heavy.create("Таблица", as_="т")],
                             facade_module=МОДУЛЬ)

    def test_результат_run_не_содержит_хэндлов(self):
        for код in ("т", "[т]", "{'k': т}", "[[[т]]]", "т.создать_колонку('a',[1])"):
            with self.subTest(код=код):
                r = self.прогон(код)
                self.assertFalse(r.ok)
                self.assertNotEqual(r.error.kind, ErrorKind.INTERNAL)

    def test_печать_даёт_ИМЯ_БЕЗ_НОМЕРА(self):
        """⚠ Номер убран: он ключ реестра, то есть пропуск к настоящему объекту.

        Имя типа оставлено — скрипт должен понимать, что у него в руках. Убирается только
        опознаватель.
        """
        r = self.прогон("str(т)")
        self.assertTrue(r.ok)
        self.assertEqual(r.value, "<Таблица>")
        self.assertNotIn("#", r.value)               # опознавателя нет
        self.assertNotIn("0x", r.value)              # адреса памяти нет
        self.assertNotIn("object at", r.value)

    def test_сериализация_отвергает(self):
        from typhon_heavy.serotonin import Serotonin
        from typhon_heavy.values import DANGER_serialize as serialize
        from typhon_heavy.values.DANGER_handles import CustomObjectHandler
        сер = Serotonin(ЗАПАС)
        h = CustomObjectHandler(1, "Таблица", object())
        for значение in (h, [h], {"k": h}, [[[h]]]):
            with self.subTest(значение=type(значение).__name__):
                with self.assertRaises(TyphonError):
                    serialize.pack(сер, значение)


if __name__ == "__main__":
    unittest.main()
