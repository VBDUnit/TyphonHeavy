# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Граница вызова: методы, свойства, контейнеры, проверка платежа (шаги 4–5).

Главное здесь — **проверка «метод обязан заплатить»** (п. 7.4 спеки). Проверить статически,
тратит ли метод гормоны, невозможно; постфактум — можно, замером до и после. Строго
меньше: равенство уже ошибка. Так дисциплина «не забудь списать» превращается в структуру
«забыл — упало на первом же вызове».

Второе по важности — **оплата каждого шага, до шага**. Разворот хэндла, проверка белого
списка, каждый аргумент, каждый узел контейнера, заворачивание возврата. Без этого
открываются дыры, которые выглядят безобидно: тысяча хэндлов в списке по цене одного,
бесплатная проверка белого списка в бесконечном цикле, неоплаченный обход аргумента.

Фасады ниже — заглушки для тестов, а не эталонный образец.
"""

import unittest

from typhon_heavy import typhon_type, TyphonCustomType, typhon_visible, typhon_release, evaluator
from typhon_heavy.errors import TyphonError, ErrorKind
from typhon_heavy.lang.lexer import tokenize
from typhon_heavy.lang.parser import parse
from typhon_heavy.milieu import Milieu
from typhon_heavy.serotonin import Serotonin
from typhon_heavy.values import DANGER_registry as registry
from typhon_heavy.values.DANGER_facade import TypeRegistry
from typhon_heavy.values.DANGER_handles import CustomObjectHandler

БОЛЬШОЙ = 5 * 10 ** 6


# ───────────────────────── фасады-заглушки ─────────────────────────

@typhon_type
class Полоса(TyphonCustomType):
    TYPHON_DESCRIPTION = "Test type Polosa used for checking the mechanics."

    @typhon_visible("Test stub member kto used for checking the mechanics.")
    def кто(self) -> str:
        self.milieu.organism.stress(1)
        return "полоса"


@typhon_type
class Картинка(TyphonCustomType):
    TYPHON_DESCRIPTION = "Test type Kartinka used for checking the mechanics."

    def __init__(self, milieu, ширина=800):
        super().__init__(milieu)
        self._ширина = ширина
        self._качество = 90

    @typhon_visible("Test stub member imya used for checking the mechanics.")
    def имя(self) -> str:
        self.milieu.organism.stress(1)
        return "картинка"

    @typhon_visible("Test stub member izmenit used for checking the mechanics.")
    def изменить(self, ширина: int) -> "Картинка":
        self.milieu.organism.stress(5)
        return Картинка(self.milieu, ширина)

    @typhon_visible("Test stub member sebya used for checking the mechanics.")
    def себя(self) -> "Картинка":
        self.milieu.organism.stress(1)
        return self                       # ТОТ ЖЕ объект — номер обязан совпасть

    @typhon_visible("Test stub member razdelit used for checking the mechanics.")
    def разделить(self) -> list:
        self.milieu.organism.stress(1)
        return [Полоса(self.milieu), Полоса(self.milieu)]

    @typhon_visible("Test stub member poschitat used for checking the mechanics.")
    def посчитать(self, что: list) -> int:
        self.milieu.organism.stress(1)

        def счёт(x):
            if isinstance(x, (list, tuple)):
                return sum(счёт(и) for и in x)
            if isinstance(x, dict):
                return sum(счёт(з) for з in x.values())
            return 1 if isinstance(x, Полоса) else 0

        return счёт(что)

    @typhon_visible("Test stub member nichego used for checking the mechanics.")
    def ничего(self) -> None:
        self.milieu.organism.stress(1)

    @typhon_visible("Test stub member slovar used for checking the mechanics.")
    def словарь(self) -> dict:
        self.milieu.organism.stress(1)
        return {"a": 1, "b": Полоса(self.milieu)}

    @typhon_visible("Test stub member chuzhoy tip used for checking the mechanics.")
    def чужой_тип(self) -> list:
        # ⚠ Аннотация ЧЕСТНАЯ (список и правда список), а вот содержимое — тип, которого в
        # языке нет. Так проверяется именно ЗАВОРАЧИВАНИЕ, а не сверка с аннотацией:
        # раньше метод объявлял `-> str` и возвращал объект, и после появления проверки
        # возврата (п. 0-тер.2 ТЗ-Д) до заворачивания дело просто не доходило.
        self.milieu.organism.stress(1)
        return [object()]

    @typhon_visible("Test stub member vret v annotacii used for checking the mechanics.")
    def врёт_в_аннотации(self) -> str:
        # А здесь аннотация врёт намеренно — это проверяет уже сверку с аннотацией.
        self.milieu.organism.stress(1)
        return 42

    @typhon_visible("Test stub member nezaregistrirovannyy used for checking the mechanics.")
    def незарегистрированный(self) -> list:
        # Аннотация честная; незарегистрированный тип лежит ВНУТРИ списка, и отвергнуть
        # его обязано заворачивание — на глубине, а не на верхнем уровне.
        self.milieu.organism.stress(1)
        return [НеЗарегистрирован(self.milieu)]

    @typhon_visible("Test stub member zhadnyy used for checking the mechanics.")
    def жадный(self) -> int:
        return 0                          # НЕ платит

    @typhon_visible("Test stub member schedryy used for checking the mechanics.")
    def щедрый(self) -> int:
        self.milieu.organism.serotonin.remaining += 100      # ПОДКАЧАЛ
        return 0

    @typhon_visible("Test stub member paduchiy used for checking the mechanics.")
    def падучий(self) -> int:
        self.milieu.organism.stress(1)
        raise ValueError("настоящая причина падения")

    @typhon_visible("Test stub member shirina used for checking the mechanics.")
    @property
    def ширина(self) -> int:
        self.milieu.organism.stress(1)
        return self._ширина

    @typhon_visible("Test stub member kachestvo used for checking the mechanics.")
    @property
    def качество(self) -> int:
        self.milieu.organism.stress(1)
        return self._качество

    @качество.setter
    def качество(self, значение):
        self.milieu.organism.stress(1)
        self._качество = значение

    def невидимый(self) -> int:
        """Существует в питоне, но НЕ помечен — в языке его нет."""
        self.milieu.organism.stress(1)
        return 1


@typhon_type
class НеЗарегистрирован(TyphonCustomType):
    TYPHON_DESCRIPTION = "Test type NeZaregistrirovan used for checking the mechanics."

    @typhon_visible("Test stub member chto used for checking the mechanics.")
    def что(self) -> str:
        self.milieu.organism.stress(1)
        return "меня нет в реестре типов"


@typhon_type
class Чужая(TyphonCustomType):
    """Обёртка над «чужой библиотекой»: платить не умеет, регистрируется unpaid."""
    TYPHON_DESCRIPTION = "Test type Chuzhaya used for checking the mechanics."

    @typhon_visible("Test stub member besplatno used for checking the mechanics.")
    def бесплатно(self) -> int:
        return 42

    @typhon_visible("Test stub member podkachivaet used for checking the mechanics.")
    def подкачивает(self) -> int:
        self.milieu.organism.serotonin.remaining += 10
        return 0


ТИПЫ = TypeRegistry()
ТИПЫ.register([Картинка, Полоса], description="TestFacade: types used for checking the call mechanics.")
ТИПЫ.register([Чужая], DANGER_unpaid=True, description="TestFacade: types used for checking the call mechanics.")


# ───────────────────────── оснастка ─────────────────────────

class Стенд:
    """Готовый прогон с фасадами в пространстве имён."""

    def __init__(self, запас=БОЛЬШОЙ, потолок=None):
        self.серотонин = Serotonin(запас)
        self.milieu = Milieu(self.серотонин, cortisol_cap=потолок)
        self.реестр = registry.InstanceRegistry()
        self.имена = {}
        self.добавить("h", Картинка(self.milieu), "Картинка")
        self.добавить("c", Чужая(self.milieu), "Чужая")
        for i in range(3):
            self.добавить("p%d" % i, Полоса(self.milieu), "Полоса")

    def добавить(self, имя, объект, имя_типа):
        номер = self.реестр.get_or_add(self.серотонин, объект, имя_типа)
        self.имена[имя] = CustomObjectHandler(номер, имя_типа, self.реестр.метка)
        return номер

    def выполнить(self, код):
        дерево = parse(self.серотонин, tokenize(self.серотонин, код))
        ев = evaluator.Evaluator(self.серотонин, dict(self.имена),
                                 registry=self.реестр, type_registry=ТИПЫ,
                                 milieu=self.milieu)
        return ев.run(дерево)

    def цена(self, код):
        до = self.серотонин.remaining
        self.выполнить(код)
        return до - self.серотонин.remaining


# ───────────────────────── шаг 4: вызов ─────────────────────────

class ВызовМетода(unittest.TestCase):

    def setUp(self):
        self.с = Стенд()

    def test_метод_из_белого_списка_вызывается(self):
        self.assertEqual(self.с.выполнить("h.имя()"), "картинка")

    def test_метод_с_аргументом(self):
        результат = self.с.выполнить("h.изменить(100).ширина")
        self.assertEqual(результат, 100)

    def test_непомеченный_метод_НЕ_СУЩЕСТВУЕТ(self):
        # Не «запрещён», а «нет такого»: «запрещено» подсказывает, что там что-то есть.
        with self.assertRaises(TyphonError) as поймано:
            self.с.выполнить("h.невидимый()")
        self.assertIn("has no attribute", поймано.exception.message)

    def test_несуществующий_метод(self):
        with self.assertRaises(TyphonError) as поймано:
            self.с.выполнить("h.такогоНет()")
        self.assertIn("has no attribute", поймано.exception.message)

    def test_метод_без_скобок_не_значение(self):
        # Иначе скрипт получил бы в переменную питоновскую функцию — кусок устройства.
        with self.assertRaises(TyphonError) as поймано:
            self.с.выполнить("h.имя")
        self.assertIn("is a method, not a property", поймано.exception.message)

    def test_возврат_ничего_даёт_none(self):
        self.assertIsNone(self.с.выполнить("h.ничего()"))

    def test_недействительный_хэндл_не_вызывает_метод(self):
        мёртвый = self.с.имена["p0"]
        self.с.реестр.release(self.с.серотонин, мёртвый._value_id)
        with self.assertRaises(TyphonError) as поймано:
            self.с.выполнить("p0.кто()")
        self.assertIn("stale reference", поймано.exception.message)
        self.assertIn("недействительный", поймано.exception.debug)


class Свойства(unittest.TestCase):

    def setUp(self):
        self.с = Стенд()

    def test_чтение(self):
        self.assertEqual(self.с.выполнить("h.ширина"), 800)

    def test_запись(self):
        self.assertEqual(self.с.выполнить("h.качество = 50\nh.качество"), 50)

    def test_только_для_чтения_даёт_внятный_отказ(self):
        with self.assertRaises(TyphonError) as поймано:
            self.с.выполнить("h.ширина = 5")
        self.assertIn("is read-only", поймано.exception.message)

    def test_свойство_со_скобками(self):
        with self.assertRaises(TyphonError) as поймано:
            self.с.выполнить("h.ширина()")
        self.assertIn("is a property, not a method", поймано.exception.message)

    def test_геттер_обязан_платить(self):
        цена = self.с.цена("h.ширина")
        self.assertGreater(цена, 10)          # надбавка за границу плюс тело геттера

    def test_служебные_имена_недоступны(self):
        for код in ("h._ширина", "h._typhon_handle", "h.milieu"):
            with self.subTest(код=код):
                with self.assertRaises(TyphonError):
                    self.с.выполнить(код)


class ПроверкаПлатежа(unittest.TestCase):
    """П. 7.4 спеки — сердце интеграции."""

    def setUp(self):
        self.с = Стенд()

    def test_не_заплатил_равенство_это_ошибка(self):
        with self.assertRaises(TyphonError) as поймано:
            self.с.выполнить("h.жадный()")
        self.assertIn("не списал серотонин", поймано.exception.debug)
        # Скрипту — нейтральный текст: чей метод сломан, без устройства учёта.
        self.assertIn("failed inside the package", поймано.exception.message)
        self.assertNotIn("серотонин", поймано.exception.message)
        self.assertNotIn("serotonin", поймано.exception.message)

    def test_ошибка_называет_метод_поимённо(self):
        # Иначе разработчик адаптера будет неделю искать, что не так.
        with self.assertRaises(TyphonError) as поймано:
            self.с.выполнить("h.жадный()")
        self.assertIn("Картинка.жадный", поймано.exception.message)

    def test_подкачал_серотонин_это_ошибка(self):
        with self.assertRaises(TyphonError) as поймано:
            self.с.выполнить("h.щедрый()")
        self.assertIn("ВЕРНУЛ серотонин", поймано.exception.debug)
        self.assertIn("Картинка.щедрый", поймано.exception.message)

    def test_исходное_исключение_не_затирается(self):
        # Автор фасада должен увидеть НАСТОЯЩУЮ причину падения, а не жалобу на гормоны.
        with self.assertRaises(TyphonError) as поймано:
            self.с.выполнить("h.падучий()")
        self.assertIn("ValueError", поймано.exception.message)
        self.assertNotIn("не списал", поймано.exception.message)

    def test_неоплачиваемый_тип_платить_не_обязан(self):
        self.assertEqual(self.с.выполнить("c.бесплатно()"), 42)

    def test_но_подкачивать_нельзя_и_ему(self):
        # Ловит полу-интегрированную библиотеку с багом в арифметике.
        with self.assertRaises(TyphonError) as поймано:
            self.с.выполнить("c.подкачивает()")
        self.assertIn("ВЕРНУЛ серотонин", поймано.exception.debug)

    def test_надбавка_действует_и_на_неоплачиваемом(self):
        # Флаг снимает требование к телу метода и только к нему: цикл вызовов чужого
        # метода по-прежнему выгорает.
        self.assertGreater(self.с.цена("c.бесплатно()"), 10)


class ЗаворачиваниеВозврата(unittest.TestCase):

    def setUp(self):
        self.с = Стенд()

    def test_простое_значение(self):
        self.assertEqual(self.с.выполнить("h.имя()"), "картинка")

    def test_кастомный_объект_становится_хэндлом(self):
        from typhon_heavy.values import DANGER_handles
        значение = self.с.выполнить("h.изменить(1)")
        self.assertTrue(DANGER_handles.is_handle(значение))

    def test_тот_же_объект_даёт_тот_же_номер(self):
        # `img2 = img.crop(...)` вернул ТОТ ЖЕ объект — два хэндла на одно было бы двумя
        # освобождениями при сносе.
        первый = self.с.выполнить("h.себя()")
        второй = self.с.выполнить("h.себя()")
        self.assertEqual(первый._value_id, второй._value_id)
        self.assertEqual(первый._value_id, self.с.имена["h"]._value_id)

    def test_возвращённый_хэндл_живой(self):
        self.assertIs(self.с.выполнить("bool(h.изменить(1))"), True)

    def test_у_возвращённого_можно_звать_методы(self):
        self.assertEqual(self.с.выполнить("h.изменить(300).изменить(400).ширина"), 400)

    def test_незарегистрированный_тип_отвергается(self):
        with self.assertRaises(TyphonError) as поймано:
            self.с.выполнить("h.незарегистрированный()")
        # Скрипту — нейтральный английский текст; подробность для автора фасада — в debug.
        self.assertIn("the package has a bug", поймано.exception.message)
        self.assertIn("не зарегистрирован", поймано.exception.debug)

    def test_тип_которого_в_языке_нет(self):
        with self.assertRaises(TyphonError) as поймано:
            self.с.выполнить("h.чужой_тип()")
        self.assertIn("the package has a bug", поймано.exception.message)
        self.assertIn("не существует", поймано.exception.debug)

    def test_ложная_аннотация_возврата_ловится(self):
        # ТЗ-Д, п. 0-тер.2: питон аннотации не проверяет, метод с `-> str` вернёт что
        # угодно. Ошибка адресована АВТОРУ ФАСАДА — скрипт здесь ни при чём.
        with self.assertRaises(TyphonError) as поймано:
            self.с.выполнить("h.врёт_в_аннотации()")
        self.assertIn("объявил возврат str", поймано.exception.debug)
        self.assertIn("Картинка.врёт_в_аннотации", поймано.exception.message)

    def test_логическое_не_проходит_за_целое(self):
        # В Python True является целым: метод с `-> int`, вернувший True, прошёл бы молча.
        from typhon_heavy.values import DANGER_calls as calls
        with self.assertRaises(TyphonError):
            calls._проверить_возврат(self.с.серотонин, "Т", "м", int, True)
        calls._проверить_возврат(self.с.серотонин, "Т", "м", bool, True)   # а так — можно

    def test_честная_аннотация_проходит(self):
        self.assertEqual(self.с.выполнить("h.имя()"), "картинка")
        self.assertEqual(self.с.выполнить("h.ширина"), 800)
        self.assertEqual(len(self.с.выполнить("h.разделить()")), 2)


# ───────────────────────── шаг 5: контейнеры ─────────────────────────

class КонтейнерыТуда(unittest.TestCase):

    def setUp(self):
        self.с = Стенд()

    def test_список_хэндлов_разворачивается(self):
        self.assertEqual(self.с.выполнить("h.посчитать([p0, p1])"), 2)

    def test_вложенные_списки(self):
        self.assertEqual(self.с.выполнить("h.посчитать([[p0], [[p1]]])"), 2)

    def test_словарь_со_значениями_хэндлами(self):
        self.assertEqual(self.с.выполнить("h.посчитать({'a': p0, 'b': p1})"), 2)

    def test_кортеж(self):
        self.assertEqual(self.с.выполнить("h.посчитать([(p0, p1)])"), 2)

    def test_смесь_простого_и_хэндлов(self):
        self.assertEqual(self.с.выполнить("h.посчитать([1, 'x', p0, None])"), 1)

    def test_пустой_контейнер(self):
        self.assertEqual(self.с.выполнить("h.посчитать([])"), 0)

    def test_один_невалидный_отменяет_ВЕСЬ_вызов(self):
        # Не частично, не с подстановкой none: метод, получивший половину аргументов,
        # сделает половину работы над не тем.
        self.с.реестр.release(self.с.серотонин, self.с.имена["p1"]._value_id)
        with self.assertRaises(TyphonError) as поймано:
            self.с.выполнить("h.посчитать([p0, p1, p2])")
        self.assertIn("stale reference", поймано.exception.message)
        self.assertIn("недействительный", поймано.exception.debug)

    def test_невалидный_на_глубине_тоже_отменяет(self):
        self.с.реестр.release(self.с.серотонин, self.с.имена["p2"]._value_id)
        with self.assertRaises(TyphonError):
            self.с.выполнить("h.посчитать([[1, [p2]]])")

    def test_хэндл_ключом_словаря_по_прежнему_запрещён(self):
        # Запрет из шага 1 обязан держаться и здесь.
        with self.assertRaises(TyphonError):
            self.с.выполнить("h.посчитать({p0: 1})")


class КонтейнерыОбратно(unittest.TestCase):

    def setUp(self):
        self.с = Стенд()

    def test_список_объектов_становится_списком_хэндлов(self):
        from typhon_heavy.values import DANGER_handles
        результат = self.с.выполнить("h.разделить()")
        self.assertEqual(len(результат), 2)
        for э in результат:
            self.assertTrue(DANGER_handles.is_handle(э))

    def test_у_элементов_можно_звать_методы(self):
        self.assertEqual(self.с.выполнить("h.разделить()[0].кто()"), "полоса")

    def test_словарь_с_объектом_в_значении(self):
        # ⚠ Имя типа без номера: он ключ реестра и скрипту не показывается.
        результат = self.с.выполнить("str(h.словарь())")
        self.assertIn("<Полоса>", результат)
        self.assertNotIn("#", результат)

    def test_печать_списка_хэндлов(self):
        результат = self.с.выполнить("str(h.разделить())")
        self.assertIn("<Полоса>", результат)
        self.assertNotIn("#", результат)


class ОплатаКаждогоШага(unittest.TestCase):
    """П. 11-бис приёмки: ни одного бесплатного шага."""

    def setUp(self):
        self.с = Стенд()

    def test_дыра_из_ТЗ_много_хэндлов_дороже_одного(self):
        # f([h]*1000) обязан стоить существенно дороже, чем f([h]).
        один = self.с.цена("h.посчитать([p0])")
        двадцать = self.с.цена("h.посчитать([" + ", ".join(["p0"] * 20) + "])")
        self.assertGreater(двадцать, один * 3)

    def test_глубокий_контейнер_дороже_плоского(self):
        плоский = self.с.цена("h.посчитать([1, 2, 3])")
        глубокий = self.с.цена("h.посчитать([[[[[1, 2, 3]]]]])")
        self.assertGreater(глубокий, плоский)

    def test_проверка_белого_списка_платит(self):
        # Иначе `img.метода_нет()` в бесконечном цикле бесплатен.
        до = self.с.серотонин.remaining
        try:
            self.с.выполнить("h.такогоНет()")
        except TyphonError:
            pass
        self.assertLess(self.с.серотонин.remaining, до)

    def test_разворот_недействительного_хэндла_платит(self):
        self.с.реестр.release(self.с.серотонин, self.с.имена["p0"]._value_id)
        до = self.с.серотонин.remaining
        try:
            self.с.выполнить("p0.кто()")
        except TyphonError:
            pass
        self.assertLess(self.с.серотонин.remaining, до)

    def test_надбавка_идёт_поверх_обычного_расхода(self):
        # ⚠ Сравнивать `1 + 1` с `h.имя()` напрямую НЕЛЬЗЯ: цена включает разбор исходника,
        # а строки разной длины разбираются по-разному, и разница в разборе съедает
        # надбавку. Поэтому сравниваются два ОДИНАКОВЫХ по разбору вызова, из которых один
        # пересекает границу, а другой нет.
        обычный = self.с.цена("'аб'.upper()")      # метод встроенного типа: границы нет
        через_границу = self.с.цена("h.имя()")     # тот же синтаксис, но фасад
        self.assertGreater(через_границу, обычный)
        # И сама надбавка действительно списана: вызов дороже суммы обязательных единиц
        # (начали, разворот, белый список, возврат) на величину порядка ЦЕНЫ_ГРАНИЦЫ.
        from typhon_heavy.values.DANGER_calls import ЦЕНА_ГРАНИЦЫ
        self.assertGreater(через_границу, ЦЕНА_ГРАНИЦЫ + 4)

    def test_надбавка_списывается_между_белым_списком_и_телом(self):
        # ⚠ Добавлен после мутационной проверки: тест выше оставался зелёным при
        # `ЦЕНА_ГРАНИЦЫ = 0` — остальные шаги вызова (разбор, разворот, возврат) сами
        # набирают больше `0 + 4`, и сравнение ничего не проверяло.
        #
        # Здесь меряется ровно отрезок, где стоит надбавка. Свойство, вызванное как метод,
        # отвергается сразу после белого списка — это цена всего, что ДО надбавки. Метод,
        # падающий в теле, проходит надбавку и платит единицу в теле — и больше ничего.
        # Разница — надбавка плюс тело.
        from typhon_heavy.values import DANGER_calls as calls

        def цена(имя_члена):
            стенд = Стенд()
            до = стенд.серотонин.remaining
            with self.assertRaises(TyphonError):
                calls.вызвать_метод(стенд.серотонин, стенд.реестр, ТИПЫ,
                                    стенд.имена["h"], имя_члена, [], {})
            return до - стенд.серотонин.remaining

        надбавка_и_тело = цена("падучий") - цена("ширина")
        # Пересечение границы обязано стоить ощутимо — не меньше десяти единиц сверх
        # обязательных шагов, а не одну-две.
        self.assertGreaterEqual(надбавка_и_тело - 1, 10)

    def test_возврат_контейнера_платит_за_каждый_объект(self):
        # ⚠ Мерится ЗАВОРАЧИВАНИЕ, а не два разных метода: у разных методов своя цена тела
        # и своих аргументов, и она перебивает разницу. Здесь один и тот же вид возврата
        # разной длины.
        from typhon_heavy.values import DANGER_calls as calls

        def цена(сколько):
            стенд = Стенд()
            до = стенд.серотонин.remaining
            calls.завернуть_возврат(
                стенд.серотонин, стенд.реестр, ТИПЫ,
                [Полоса(стенд.milieu) for _ in range(сколько)])
            return до - стенд.серотонин.remaining

        self.assertGreater(цена(1), цена(0))
        self.assertGreater(цена(5), цена(1))
        self.assertGreater(цена(10), цена(5))

    def test_голодный_запас_выгорает_на_границе(self):
        стенд = Стенд()
        стенд.серотонин.remaining = 5
        with self.assertRaises(TyphonError):
            стенд.выполнить("h.имя()")


class ГлубинаНеЛомаетИнтерпретатор(unittest.TestCase):
    """П. 8 приёмки шага 5: выгорание В ПРОЦЕССЕ обхода, а не RecursionError."""

    def test_глубоко_вложенный_аргумент_выгорает(self):
        с = Стенд(запас=200000)
        код = "h.посчитать(" + "[" * 300 + "1" + "]" * 300 + ")"
        try:
            с.выполнить(код)
        except TyphonError:
            pass                              # выгорание или отказ — оба честные
        except RecursionError:
            self.fail("RecursionError вместо честного выгорания")

    def test_глубокий_возврат_выгорает(self):
        @typhon_type
        class Глубокий(TyphonCustomType):
            TYPHON_DESCRIPTION = "Test type Glubokiy used for checking the mechanics."
            @typhon_visible("Test stub member postroit used for checking the mechanics.")
            def построить(self) -> list:
                self.milieu.organism.stress(1)
                x = [1]
                for _ in range(300):
                    x = [x]
                return x

        типы = TypeRegistry()
        типы.register([Глубокий], description="TestFacade: types used for checking the call mechanics.")
        сер = Serotonin(200000)
        м = Milieu(сер)
        реестр = registry.InstanceRegistry()
        объект = Глубокий(м)
        номер = реестр.get_or_add(сер, объект, "Глубокий")
        имена = {"g": CustomObjectHandler(номер, "Глубокий", реестр.метка)}
        дерево = parse(сер, tokenize(сер, "g.построить()"))
        try:
            evaluator.Evaluator(сер, имена, registry=реестр,
                                type_registry=типы, milieu=м).run(дерево)
        except TyphonError:
            pass
        except RecursionError:
            self.fail("RecursionError вместо честного выгорания")


if __name__ == "__main__":
    unittest.main()


class ОплатаОтдельныхШагов(unittest.TestCase):
    """Проверка КОНКРЕТНЫХ списаний, а не общего роста цены.

    ⚠ Эти тесты появились после мутационной проверки. Прежние сравнивали цены между собой
    («двадцать хэндлов дороже одного») и оставались зелёными, когда оплату аргумента или
    оплату узла контейнера убирали: рост давал разворот хэндла, который платит отдельно.
    Тест, который остаётся зелёным после порчи проверяемого кода, не проверяет ничего.

    Здесь механизмы меряются напрямую, минуя разбор исходника: длина строки кода тоже
    стоит серотонина, и на коротких выражениях она перебивает измеряемую разницу.
    """

    def setUp(self):
        self.с = Стенд()

    def _цена_разворота(self, значение):
        from typhon_heavy.values import DANGER_calls as calls
        до = self.с.серотонин.remaining
        calls.развернуть_значение(self.с.серотонин, self.с.реестр, значение)
        return до - self.с.серотонин.remaining

    def test_каждый_узел_контейнера_платит_даже_без_хэндлов(self):
        # Список ПРОСТЫХ значений: хэндлов нет вовсе, поэтому платит только обход узлов.
        # Если убрать оплату узла, все три станут одинаковыми.
        пусто = self._цена_разворота([])
        три = self._цена_разворота([1, 2, 3])
        десять = self._цена_разворота(list(range(10)))
        self.assertGreater(три, пусто)
        self.assertGreater(десять, три)

    def test_глубина_дороже_ширины(self):
        # depth_cost растёт экспонентой по уровню: возврат из библиотеки не должен быть
        # дешёвым способом загнать интерпретатор в глубокую рекурсию.
        плоский = self._цена_разворота([1, 1, 1, 1, 1, 1])
        глубокий = self._цена_разворота([[[[[[1]]]]]])
        self.assertGreater(глубокий, плоский)

    def test_каждый_аргумент_платит_отдельно(self):
        # Аргументы ПРОСТЫЕ: если убрать `stress(1)` за аргумент, разницы не останется.
        from typhon_heavy.values import DANGER_calls as calls

        def цена(сколько):
            стенд = Стенд()
            объект, _ = стенд.реестр.resolve(стенд.серотонин, стенд.имена["h"]._value_id)
            до = стенд.серотонин.remaining
            try:
                calls.вызвать_метод(стенд.серотонин, стенд.реестр, ТИПЫ,
                                    стенд.имена["h"], "посчитать",
                                    [[]] + [0] * сколько, {})
            except TyphonError:
                pass
            return до - стенд.серотонин.remaining

        self.assertGreater(цена(5), цена(0))
        self.assertGreater(цена(20), цена(5))

    def test_каждый_узел_возврата_платит(self):
        from typhon_heavy.values import DANGER_calls as calls

        def цена(значение):
            стенд = Стенд()
            до = стенд.серотонин.remaining
            calls.завернуть_возврат(стенд.серотонин, стенд.реестр, ТИПЫ, значение)
            return до - стенд.серотонин.remaining

        self.assertGreater(цена([1, 2, 3]), цена([]))
        self.assertGreater(цена([[[1]]]), цена([1]))

    def test_за_аргумент_платят_ДВА_слоя(self):
        # Каждый слой списывает сам и не полагается на вызывающего. За аргумент
        # платит и сам вызов («аргумент вообще есть»), и обход значения («узел структуры»).
        #
        # ⚠ Этот тест появился из мутационной проверки: удаление ОДНОГО из двух списаний
        # тесты не ловили, потому что рост цены давал второй слой. Это не дыра — аргумент
        # остаётся оплаченным, — но перекрытие страховок надо проверять явно, иначе оно
        # тихо выродится в один слой, и следующая правка снимет последний.
        #
        # Проверяется не точная цена (это была бы бухгалтерия, ломающаяся от любой правки),
        # а наличие ОБОИХ слоёв: рост не меньше двух единиц на аргумент.
        from typhon_heavy.values import DANGER_calls as calls

        def цена(сколько):
            стенд = Стенд()
            до = стенд.серотонин.remaining
            try:
                calls.вызвать_метод(стенд.серотонин, стенд.реестр, ТИПЫ,
                                    стенд.имена["h"], "посчитать",
                                    [[]] + [0] * сколько, {})
            except TyphonError:
                pass
            return до - стенд.серотонин.remaining

        прирост = цена(20) - цена(0)
        # Один слой дал бы ровно по единице на аргумент. Порог в полтора раза выше ловит
        # исчезновение любого из двух, не привязываясь к точной цене.
        self.assertGreater(прирост, 30, "за аргумент платит только один слой из двух")
