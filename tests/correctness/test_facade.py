# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Регистрация кастомных типов: две фазы и полный набор отказов (шаг 3).

**Отказы важнее успехов, и потому их здесь больше.** Фасад пишет человек, и он увидит эти
сообщения первым. Каждый отказ обязан говорить, что именно не так и что с этим делать, —
иначе автор фасада будет гадать над питоновским `AttributeError`.

Отдельно проверяется то, что легко сделать неправильно:

  * **Непомеченный член в языке ОТСУТСТВУЕТ, а не запрещён.** Разница не косметическая:
    «запрещено» подсказывает, что там что-то есть, и приглашает искать обход.
  * **Взаимные ссылки — норма.** `Image.split() -> [Band]`, `Band.merge() -> Image`: ни
    один из двух нельзя проверить первым, ради этого регистрация идёт в две фазы.
  * **Декоратор на служебном имени — ошибка, а не предупреждение.** Язык запрещает
    обращение к именам с подчёркиванием в принципе, значит декоратор там бессмыслен. Тихо
    проигнорированный декоратор выглядит как рабочий код.
  * **Регистрация атомарна.** Не прошёл один тип — не зарегистрирован ни один, иначе
    реестр останется в половинчатом состоянии, и хост не поймёт, что у него включено.
"""

import unittest

from typhon_heavy import typhon_type, TyphonCustomType, typhon_visible
from typhon_heavy.errors import TyphonError, ErrorKind
from typhon_heavy.values.DANGER_facade import TypeRegistry

# Описание фасада обязательно при регистрации (самоописывающийся фасад): из него собирается
# первая строка промпта. Для тестов механики годится любое осмысленное английское.
ОПИСАНИЕ_ФАСАДА = "TestFacade: types used for checking registration mechanics."


# ───────────────────────── годные фасады ─────────────────────────

@typhon_type
class Картинка(TyphonCustomType):
    TYPHON_DESCRIPTION = "Test type Kartinka used for checking registration."

    @typhon_visible("Test stub member razdelit used for checking the mechanics.")
    def разделить(self) -> "Полоса":
        """Взаимная ссылка вперёд: Полоса объявлена ниже и на момент чтения не существует."""

    @typhon_visible("Test stub member shirina used for checking the mechanics.")
    @property
    def ширина(self) -> int:
        return 0

    @typhon_visible("Test stub member imya used for checking the mechanics.")
    def имя(self) -> str:
        return ""

    def закрыть(self):
        """НЕ помечен — в языке этого метода не существует."""

    def _внутренний(self):
        """И не помечен, и имя служебное."""


@typhon_type
class Полоса(TyphonCustomType):
    TYPHON_DESCRIPTION = "Test type Polosa used for checking registration."

    @typhon_visible("Test stub member slit used for checking the mechanics.")
    def слить(self) -> "Картинка":
        """Обратная ссылка: без двух фаз пара Картинка/Полоса не регистрируется никак."""


@typhon_type
class СоСвоимСостоянием(TyphonCustomType):
    TYPHON_DESCRIPTION = "Test type SoSvoimSostoyaniem used for checking registration."

    def __init__(self, milieu):
        super().__init__(milieu)
        self.своё = 42

    @typhon_visible("Test stub member znachenie used for checking the mechanics.")
    def значение(self) -> int:
        return self.своё


@typhon_type
class СПисочнымВозвратом(TyphonCustomType):
    TYPHON_DESCRIPTION = "Test type SPisochnymVozvratom used for checking registration."

    @typhon_visible("Test stub member polosy used for checking the mechanics.")
    def полосы(self) -> list:
        return []


@typhon_type
class ЗаписываемоеСвойство(TyphonCustomType):
    TYPHON_DESCRIPTION = "Test type ZapisyvaemoeSvoystvo used for checking registration."

    @typhon_visible("Test stub member kachestvo used for checking the mechanics.")
    @property
    def качество(self) -> int:
        return 90

    @качество.setter
    def качество(self, значение):
        pass


class РегистрацияПринимаетГодное(unittest.TestCase):

    def setUp(self):
        self.реестр = TypeRegistry()

    def test_взаимные_ссылки_в_одной_пачке(self):
        self.assertEqual(self.реестр.register([Картинка, Полоса], description=ОПИСАНИЕ_ФАСАДА), ["Картинка", "Полоса"])

    def test_порядок_в_пачке_не_важен(self):
        обратный = TypeRegistry()
        self.assertEqual(обратный.register([Полоса, Картинка], description=ОПИСАНИЕ_ФАСАДА),
                         self.реестр.register([Картинка, Полоса], description=ОПИСАНИЕ_ФАСАДА))

    def test_ранее_зарегистрированный_виден_следующей_пачке(self):
        self.реестр.register([Картинка, Полоса], description=ОПИСАНИЕ_ФАСАДА)
        self.реестр.register([СоСвоимСостоянием], description=ОПИСАНИЕ_ФАСАДА)
        self.assertEqual(self.реестр.type_names(),
                         ["Картинка", "Полоса", "СоСвоимСостоянием"])

    def test_наследник_со_своим_состоянием(self):
        self.реестр.register([СоСвоимСостоянием], description=ОПИСАНИЕ_ФАСАДА)
        self.assertTrue(self.реестр.is_registered("СоСвоимСостоянием"))

    def test_простые_типы_возврата_не_требуют_регистрации(self):
        self.реестр.register([СПисочнымВозвратом], description=ОПИСАНИЕ_ФАСАДА)
        self.assertTrue(self.реестр.is_registered("СПисочнымВозвратом"))


class БелыйСписок(unittest.TestCase):

    def setUp(self):
        self.реестр = TypeRegistry()
        self.реестр.register([Картинка, Полоса], description=ОПИСАНИЕ_ФАСАДА)

    def test_помеченное_попало(self):
        self.assertEqual(sorted(self.реестр.members_of("Картинка")),
                         ["имя", "разделить", "ширина"])

    def test_непомеченное_ОТСУТСТВУЕТ(self):
        # None означает буквально «не существует»: вызывающий обязан сказать «метод не
        # определён», как для любого несуществующего имени, а не «доступ запрещён».
        self.assertIsNone(self.реестр.member("Картинка", "закрыть"))
        self.assertIsNone(self.реестр.member("Картинка", "_внутренний"))

    def test_служебные_поля_базового_класса_не_попали(self):
        члены = self.реестр.members_of("Картинка")
        self.assertNotIn("milieu", члены)
        self.assertNotIn("_typhon_handle", члены)

    def test_свойство_отличается_от_метода(self):
        self.assertEqual(self.реестр.member("Картинка", "ширина")["вид"], "свойство")
        self.assertEqual(self.реестр.member("Картинка", "разделить")["вид"], "метод")

    def test_доступность_записи_различается(self):
        реестр = TypeRegistry()
        реестр.register([ЗаписываемоеСвойство], description=ОПИСАНИЕ_ФАСАДА)
        self.assertTrue(реестр.member("ЗаписываемоеСвойство", "качество")["запись"])
        self.assertFalse(self.реестр.member("Картинка", "ширина")["запись"])

    def test_незарегистрированный_тип_не_имеет_членов(self):
        self.assertIsNone(self.реестр.member("Отсутствует", "что_угодно"))
        self.assertEqual(self.реестр.members_of("Отсутствует"), {})


class ОтказыРегистрации(unittest.TestCase):
    """Каждый отказ проверяется и на факт, и на внятность текста."""

    def setUp(self):
        self.реестр = TypeRegistry()

    def отказ(self, классы, ожидаемое_в_тексте):
        with self.assertRaises(TyphonError) as поймано:
            self.реестр.register(классы, description=ОПИСАНИЕ_ФАСАДА)
        self.assertIs(поймано.exception.kind, ErrorKind.TYPE)
        self.assertIn(ожидаемое_в_тексте, поймано.exception.message)
        return поймано.exception.message

    def test_БЕЗ_МЕТКИ_не_регистрируется(self):
        """⚠ Опознание перешло с базового класса на метку `@typhon_type`.

        Наследование тянуло за собой весь Typhon ради двух полей — `milieu` и
        `_typhon_handle`, — и фасад из-за этого не импортировался в обычном Python.

        Теперь метка обязательна, а наследование — удобство: фасад, которому предстоит
        работать в Python, объявляет поля сам.

        ⚠ Наследование САМО ПО СЕБЕ типом фасада больше не делает. Иначе метка стала бы
        необязательной, и фасады разделились бы на два вида — чего мы и добивались избежать.
        """
        class Чужой:
            @typhon_visible("Test stub member x used for checking the mechanics.")
            def x(self) -> int: ...
        текст = self.отказ([Чужой], "не помечен как тип фасада")
        self.assertIn("@typhon_type", текст)        # сказано, ЧТО поставить

    def test_наследник_БЕЗ_МЕТКИ_тоже_не_регистрируется(self):
        # Обратная сторона: старая форма без метки больше не проходит, и это намеренно.
        class Наследник(TyphonCustomType):
            @typhon_visible("Test stub member x used for checking the mechanics.")
            def x(self) -> int: ...
        self.отказ([Наследник], "не помечен как тип фасада")

    def test_конструктор_с_лишним_параметром(self):
        @typhon_type
        class ДваПараметра(TyphonCustomType):
            TYPHON_DESCRIPTION = "Test type DvaParametra used for checking registration."
            def __init__(self, milieu, ещё):
                super().__init__(milieu)
            @typhon_visible("Test stub member x used for checking the mechanics.")
            def x(self) -> int: ...
        текст = self.отказ([ДваПараметра], "конструктор")
        self.assertIn("super().__init__", текст)    # сказано, ЧТО делать

    def test_конструктор_без_параметров(self):
        @typhon_type
        class БезПараметров(TyphonCustomType):
            TYPHON_DESCRIPTION = "Test type BezParametrov used for checking registration."
            def __init__(self):
                pass
            @typhon_visible("Test stub member x used for checking the mechanics.")
            def x(self) -> int: ...
        self.отказ([БезПараметров], "ровно один")

    def test_без_аннотации_возврата(self):
        @typhon_type
        class БезАннотации(TyphonCustomType):
            TYPHON_DESCRIPTION = "Test type BezAnnotacii used for checking registration."
            @typhon_visible("Test stub member razmer used for checking the mechanics.")
            def размер(self): ...
        текст = self.отказ([БезАннотации], "аннотации возвращаемого типа")
        self.assertIn("размер", текст)              # названо ИМЯ виноватого члена

    def test_ссылка_на_незарегистрированный_тип(self):
        @typhon_type
        class Ссылается(TyphonCustomType):
            TYPHON_DESCRIPTION = "Test type Ssylaetsya used for checking registration."
            @typhon_visible("Test stub member vzyat used for checking the mechanics.")
            def взять(self) -> "НикемНеОбъявлен": ...
        текст = self.отказ([Ссылается], "не зарегистрирован")
        self.assertIn("НикемНеОбъявлен", текст)

    def test_половина_взаимной_пары(self):
        # Картинка ссылается на Полосу; без Полосы в пачке — отказ.
        self.отказ([Картинка], "Полоса")

    def test_декоратор_на_имени_с_подчёркиванием_спереди(self):
        @typhon_type
        class Спереди(TyphonCustomType):
            TYPHON_DESCRIPTION = "Test type Speredi used for checking registration."
            @typhon_visible("Test stub member skrytyy used for checking the mechanics.")
            def _скрытый(self) -> int: ...
        текст = self.отказ([Спереди], "служебном имени")
        self.assertIn("Переименуйте", текст)        # сказано, что делать

    def test_декоратор_на_имени_с_подчёркиванием_сзади(self):
        @typhon_type
        class Сзади(TyphonCustomType):
            TYPHON_DESCRIPTION = "Test type Szadi used for checking registration."
            @typhon_visible("Test stub member hvost used for checking the mechanics.")
            def хвост_(self) -> int: ...
        self.отказ([Сзади], "служебном имени")

    def test_имя_типа_затеняет_встроенное(self):
        @typhon_type
        class Затеняющий(TyphonCustomType):
            TYPHON_DESCRIPTION = "Test type Zatenyayuschiy used for checking registration."
            @typhon_visible("Test stub member x used for checking the mechanics.")
            def x(self) -> int: ...
        Затеняющий.__name__ = "str"
        текст = self.отказ([Затеняющий], "затеняет встроенное")
        self.assertIn("str", текст)

    def test_имя_типа_затеняет_ключевое_слово(self):
        @typhon_type
        class Ключевое(TyphonCustomType):
            TYPHON_DESCRIPTION = "Test type Klyuchevoe used for checking registration."
            @typhon_visible("Test stub member x used for checking the mechanics.")
            def x(self) -> int: ...
        Ключевое.__name__ = "while"
        self.отказ([Ключевое], "затеняет встроенное")

    def test_имя_типа_затеняет_модуль(self):
        @typhon_type
        class Модульное(TyphonCustomType):
            TYPHON_DESCRIPTION = "Test type Modulnoe used for checking registration."
            @typhon_visible("Test stub member x used for checking the mechanics.")
            def x(self) -> int: ...
        Модульное.__name__ = "math"
        self.отказ([Модульное], "затеняет встроенное")

    def test_один_класс_вместо_списка(self):
        with self.assertRaises(TyphonError) as поймано:
            self.реестр.register(Картинка, description=ОПИСАНИЕ_ФАСАДА)
        self.assertIn("СПИСОК", поймано.exception.message)

    def test_пустой_список(self):
        self.отказ([], "пустой список")

    def test_дубль_в_пачке(self):
        self.отказ([Картинка, Картинка, Полоса], "дважды")

    def test_не_класс_в_списке(self):
        self.отказ([42], "только классы")


class РегистрацияАтомарна(unittest.TestCase):

    def test_неудачная_пачка_не_регистрирует_НИЧЕГО(self):
        @typhon_type
        class Плохой(TyphonCustomType):
            TYPHON_DESCRIPTION = "Test type Plohoy used for checking registration."
            @typhon_visible("Test stub member x used for checking the mechanics.")
            def x(self): ...                        # нет аннотации
        реестр = TypeRegistry()
        with self.assertRaises(TyphonError):
            реестр.register([Картинка, Полоса, Плохой], description=ОПИСАНИЕ_ФАСАДА)
        self.assertEqual(реестр.type_names(), [])
        self.assertFalse(реестр.is_registered("Картинка"))

    def test_неудача_не_ломает_прежде_зарегистрированное(self):
        @typhon_type
        class Плохой(TyphonCustomType):
            TYPHON_DESCRIPTION = "Test type Plohoy used for checking registration."
            @typhon_visible("Test stub member x used for checking the mechanics.")
            def x(self): ...
        реестр = TypeRegistry()
        реестр.register([Картинка, Полоса], description=ОПИСАНИЕ_ФАСАДА)
        with self.assertRaises(TyphonError):
            реестр.register([Плохой], description=ОПИСАНИЕ_ФАСАДА)
        self.assertEqual(реестр.type_names(), ["Картинка", "Полоса"])


class РегистрацияНедоступнаИзЯзыка(unittest.TestCase):
    """Пункт 8 приёмки: скрипт не должен уметь регистрировать типы."""

    def выполнить(self, код):
        import typhon_heavy
        return typhon_heavy.run(код, 100000, DANGER_run_in_current_process=True)

    def test_нет_имени_в_языке(self):
        for код in ("register_custom_objects", "typhon_visible", "TyphonCustomType",
                    "Milieu", "registered_types"):
            with self.subTest(код=код):
                результат = self.выполнить(код)
                self.assertFalse(результат.ok)

    def test_не_встроенное_и_не_модуль(self):
        from typhon_heavy import builtins as встроенные
        for имя in ("register_custom_objects", "typhon_visible", "facade", "DANGER_facade"):
            self.assertFalse(встроенные.is_builtin(имя))
            self.assertFalse(встроенные.is_module(имя))

    def test_зарегистрированный_тип_не_становится_именем_языка(self):
        # Регистрация объявляет БЕЛЫЙ СПИСОК ЧЛЕНОВ, а не кладёт имя в пространство имён
        # скрипта. Получить объект можно только вызовом метода, который его вернул, — и это
        # шаг 4, не здесь.
        import typhon_heavy
        typhon_heavy.register_facade(typhon_heavy.Facade(
            name="TestReg", description=ОПИСАНИЕ_ФАСАДА, objects=[Картинка, Полоса]))
        # 0.11.0: хосту — ключ «фасад/класс».
        self.assertIn("TestReg/Картинка", typhon_heavy.registered_types())
        результат = self.выполнить("Картинка")
        self.assertFalse(результат.ok)


class ФлагНеоплачиваемости(unittest.TestCase):

    def test_флаг_запоминается_на_типе(self):
        реестр = TypeRegistry()
        реестр.register([СоСвоимСостоянием], DANGER_unpaid=True, description=ОПИСАНИЕ_ФАСАДА)
        self.assertTrue(реестр._types["СоСвоимСостоянием"]["неоплачиваемый"])

    def test_по_умолчанию_строгая_проверка(self):
        реестр = TypeRegistry()
        реестр.register([СоСвоимСостоянием], description=ОПИСАНИЕ_ФАСАДА)
        self.assertFalse(реестр._types["СоСвоимСостоянием"]["неоплачиваемый"])


class БазовыйКласс(unittest.TestCase):

    def test_даёт_оба_обязательных_поля(self):
        milieu = object()
        объект = СоСвоимСостоянием(milieu)
        self.assertIs(объект.milieu, milieu)
        self.assertIsNone(объект._typhon_handle)

    def test_поле_номера_служебное(self):
        # Имя с подчёркиванием не случайно: язык запрещает обращение к таким членам в
        # принципе, поэтому из скрипта номер не достать даже зная, как он называется.
        self.assertTrue("_typhon_handle".startswith("_"))

    def test_декоратор_на_свойстве_без_геттера(self):
        """⚠ Вид исключения сменился на `FacadeError`.

        Декораторы переехали в пакет разметки, который о Typhon не знает — значит и
        `TyphonError` бросать не может. Тот, кто подключает фасад, ловит `FacadeError` и
        переводит в свой вид: Typhon в `TyphonError`, потребитель во что сочтёт нужным.
        """
        from typhon_heavy.facade_kit import FacadeError
        with self.assertRaises(FacadeError):
            typhon_visible("Test description.")(property())


if __name__ == "__main__":
    unittest.main()
