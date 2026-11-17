# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Хэндл объекта библиотеки: два разрешённых действия и запертый периметр (шаг 1).

Что закрепляется. Хэндл — новый тип значения, вписанный в язык. В отличие от незнакомого
типа, которому запрещено всё, хэндлу разрешено ровно два действия:

    равенство   тождеством: сам себе равен, другому хэндлу — нет
    печать      <Имя> и ничего больше

Всё остальное обязано отвергаться так же, как у типа, которого язык не знает. Проверки
ниже устроены как перебор запрещённого, а не как выборка примеров: течь опасна именно
там, куда не подумали заглянуть.

  ⚠ `bool(handle)` ОТВЕРГАЕТСЯ, и это осознанное состояние, а не пропуск. Осмысленный
    ответ на вопрос «истинен ли хэндл» требует знать, жив ли объект, а таблица живых
    появляется вместе с реестром. Пока её нет, истина была бы ложью для освобождённого
    хэндла. Тест закрепляет отказ, чтобы истина не появилась случайно, до реестра.

Про подстановку. Хэндл кладётся в пространство имён интерпретатора напрямую, минуя шлюз.
Иначе никак: шлюз хэндлы не пропускает, и это правильно — уехав в кадр обмена и
вернувшись, хэндл стал бы номером из чужого, уже мёртвого прогона.
"""

import unittest

from typhon_heavy import evaluator
from typhon_heavy.errors import TyphonError, ErrorKind
from typhon_heavy.lang.lexer import tokenize
from typhon_heavy.lang.parser import parse
from typhon_heavy.serotonin import Serotonin
from typhon_heavy.values import DANGER_convert as convert
from typhon_heavy.values import DANGER_handles as handles
from typhon_heavy.values import DANGER_ops as ops
from typhon_heavy.values import DANGER_serialize as serialize

from tests_unknown._handle_sample import make_handle

БОЛЬШОЙ = 5 * 10 ** 6


def выполнить(код, **имена):
    """Исполнить исходник, положив хэндлы в пространство имён напрямую."""
    сер = Serotonin(БОЛЬШОЙ)
    дерево = parse(сер, tokenize(сер, код))
    пространство = {"h": make_handle("Image"), "h2": make_handle("Image")}
    пространство["hsame"] = пространство["h"]
    пространство.update(имена)
    return evaluator.Evaluator(сер, пространство).run(дерево)


class РазрешённоеРаботает(unittest.TestCase):
    """Два действия обязаны работать — иначе хэндл бесполезен как значение."""

    def test_сам_себе_равен(self):
        # На тождестве держатся `x in [x]` и `list.index`: без него скрипт не нашёл бы
        # собственный объект в собственном списке.
        self.assertIs(выполнить("h == hsame"), True)
        self.assertIs(выполнить("h != hsame"), False)

    def test_разным_хэндлам_не_равен(self):
        self.assertIs(выполнить("h == h2"), False)
        self.assertIs(выполнить("h != h2"), True)

    def test_с_другим_типом_ложь_а_не_отказ(self):
        # Законное разнотипное сравнение падать не имеет права: `1 == "a"` в языке
        # отвечает False, и хэндл не должен быть исключением.
        for код in ("h == 1", "h == 'a'", "h == None", "h == [1]", "h == {1: 2}"):
            with self.subTest(код=код):
                self.assertIs(выполнить(код), False)

    def test_членство_и_поиск_в_списке(self):
        self.assertIs(выполнить("h in [h]"), True)
        self.assertIs(выполнить("h in [1, 2]"), False)
        self.assertEqual(выполнить("[h].index(h)"), 0)
        self.assertEqual(выполнить("[h, h2].count(h)"), 1)

    def test_печатается_ИМЕНЕМ_БЕЗ_НОМЕРА(self):
        """⚠ Номер убран: он ключ реестра, то есть пропуск к настоящему объекту.

        Скрипту он не нужен ни для чего — всё делается через методы объекта. Зато по нему
        видно, сколько объектов создано и в каком порядке. И главное: увидев `#1`, `#2`,
        модель начнёт их сравнивать, опознаватель станет частью наблюдаемого поведения, и
        убрать его будет уже нельзя.

        Имя типа оставлено намеренно: скрипт должен понимать, что у него в руках.
        """
        h = make_handle("Image", 7)
        self.assertEqual(выполнить("str(h)", h=h), "<Image>")
        self.assertEqual(выполнить("repr(h)", h=h), "<Image>")
        self.assertEqual(выполнить("f'{h}'", h=h), "<Image>")
        self.assertEqual(выполнить("'{}'.format(h)", h=h), "<Image>")

    def test_печатается_внутри_коллекций(self):
        h = make_handle("Image", 7)
        self.assertEqual(выполнить("str([h])", h=h), "[<Image>]")
        self.assertEqual(выполнить("str((h,))", h=h), "(<Image>,)")
        self.assertEqual(выполнить("str({'k': h})", h=h), "{'k': <Image>}")

    def test_ДВА_объекта_одного_типа_НЕРАЗЛИЧИМЫ(self):
        """⚠ Главный тест первого слоя.

        Убрать номер из одного места легко; неразличимость проверяется только сравнением
        двух объектов. Останься хоть какое-то различие — канал не закрыт.
        """
        a = make_handle("Image", 7)
        b = make_handle("Image", 999)
        self.assertEqual(выполнить("str(a)", a=a), выполнить("str(b)", b=b))
        self.assertEqual(выполнить("str([a])", a=a), выполнить("str([b])", b=b))
        self.assertEqual(выполнить("f'{a}'", a=a), выполнить("f'{b}'", b=b))

    def test_для_ХОСТА_номер_остался(self):
        """⚠ Граница там же, где у `trace`: скрипту — без опознавателя, хозяину — с ним.

        По нему разбирают, какой объект не освободили и в каком порядке создавались.
        """
        from typhon_heavy.values.DANGER_handles import render_for_host
        h = make_handle("Image", 7)
        self.assertEqual(render_for_host(h), "<Image #7>")

    def test_в_выводе_нет_адреса_памяти(self):
        # Адрес — это и утечка расположения объекта, пригодная для обхода рандомизации,
        # и невоспроизводимость вывода: один и тот же скрипт печатал бы разное.
        текст = выполнить("str(h)")
        self.assertNotIn("0x", текст)
        self.assertNotIn("object at", текст)


class ЗапрещённоеОтвергается(unittest.TestCase):
    """Перебор, а не выборка: проверяется каждая категория операций языка."""

    ЗАПРЕЩЕНО = [
        # логический контекст — до появления реестра ответить нечестно
        "bool(h)", "not h", "h and 1", "h or 1", "1 if h else 2",
        # арифметика
        "h + 1", "1 + h", "h - 1", "h * 2", "h / 2", "h // 2", "h % 2", "h ** 2",
        "-h", "+h", "h + h2",
        # порядок
        "h < h2", "h > 1", "h <= 1", "h >= 1", "sorted([h, h2])", "max(h, h2)", "min(h, h2)",
        # длина, индексирование, срезы
        "len(h)", "h[0]", "h[0:1]",
        # хэширование
        "hash(h)", "{h: 1}", "{h}",
        # приведение
        "int(h)", "float(h)", "str(h) + h",
        # перечисление
        "list(h)", "sum(h)", "any(h)", "all(h)",
        # строки
        "'a'.join([h])", "'a' + h", "f'{h:>10}'", "'{:>5}'.format(h)",
        # члены и вызов
        "h.close()", "h.read", "h()",
    ]

    def test_периметр_заперт(self):
        for код in self.ЗАПРЕЩЕНО:
            with self.subTest(код=код):
                with self.assertRaises(TyphonError) as поймано:
                    выполнить(код)
                # Вид ошибки — не INTERNAL: internal означает «сломалась библиотека» и не
                # должен уходить наружу как реакция на значение.
                self.assertIsNot(поймано.exception.kind, ErrorKind.INTERNAL)

    def test_итерация_отвергается(self):
        with self.assertRaises(TyphonError):
            выполнить("for x in h:\n    pass")

    def test_служебные_имена_недоступны(self):
        # Язык запрещает обращение к членам с подчёркиванием в принципе (раздел 4.9 в Typhon.md),
        # поэтому номер и имя типа из капсулы не достать даже зная, как они называются.
        for код in ("h._value_id", "h._type_name"):
            with self.subTest(код=код):
                with self.assertRaises(TyphonError):
                    выполнить(код)

    def test_нет_питоновских_исключений(self):
        # Сырое питоновское исключение наружу не уходит никогда: это и раскрытие
        # внутреннего устройства, и признак того, что отказ не был предусмотрен.
        for код in self.ЗАПРЕЩЕНО:
            with self.subTest(код=код):
                try:
                    выполнить(код)
                except TyphonError:
                    pass


class ХэндлНеПересекаетШлюз(unittest.TestCase):
    """Уехав в другой процесс и вернувшись, хэндл стал бы ссылкой в никуда."""

    def setUp(self):
        self.сер = Serotonin(БОЛЬШОЙ)
        self.h = make_handle("Image")

    def test_сериализация_отвергает(self):
        with self.assertRaises(TyphonError) as поймано:
            serialize.pack(self.сер, self.h)
        self.assertIs(поймано.exception.kind, ErrorKind.TYPE)

    def test_отказ_рекурсивен(self):
        # Проверка на глубине — обязательна: отказ, стоящий только на верхнем уровне,
        # пропустил бы хэндл внутри списка, и это не заметил бы ни один поверхностный тест.
        for значение in ([self.h], {"k": self.h}, [[[self.h]]], ([self.h],), [{"k": [self.h]}]):
            with self.subTest(значение=type(значение).__name__):
                with self.assertRaises(TyphonError):
                    serialize.pack(self.сер, значение)

    def test_шлюз_значений_отвергает_в_обе_стороны(self):
        with self.assertRaises(TyphonError):
            convert.from_typhon(self.сер, self.h)
        with self.assertRaises(TyphonError):
            convert.to_typhon(self.сер, self.h)
        with self.assertRaises(TyphonError):
            convert.from_typhon(self.сер, [[self.h]])


class КапсулаЗащищена(unittest.TestCase):
    """Санитарная граница: капсула, собранная не нашим кодом, до реестра не доберётся."""

    def test_номер_обязан_быть_целым(self):
        for плохой in ("7", 1.5, None, [7]):
            with self.subTest(плохой=плохой):
                with self.assertRaises(ValueError):
                    handles.CustomObjectHandler(плохой, "Image", object())

    def test_логическое_за_номер_не_проходит(self):
        # В Python True является целым, и без отдельной проверки `True` создал бы хэндл
        # с номером 1 — то есть чужой объект по подставному номеру.
        with self.assertRaises(ValueError):
            handles.CustomObjectHandler(True, "Image", object())

    def test_отрицательный_номер_отвергается(self):
        with self.assertRaises(ValueError):
            handles.CustomObjectHandler(-1, "Image", object())

    def test_граница_ста_двадцати_восьми_бит(self):
        предел = (1 << 128) - 1
        handles.CustomObjectHandler(предел, "Image", object())    # ровно на границе — можно
        with self.assertRaises(ValueError):
            handles.CustomObjectHandler(предел + 1, "Image", object())

    def test_имя_типа_обязано_быть_непустым(self):
        for плохое in ("", None, 7):
            with self.subTest(плохое=плохое):
                with self.assertRaises(ValueError):
                    handles.CustomObjectHandler(1, плохое, object())

    def test_капсула_неизменяема(self):
        h = make_handle("Image")
        with self.assertRaises(AttributeError):
            h._value_id = 999
        with self.assertRaises(AttributeError):
            del h._value_id

    def test_питоновский_repr_не_раскрывает_устройства(self):
        # Страховка на случай, если капсула попадёт в питоновский вывод в обход
        # DANGER_render: наружу всё равно уходит <Имя>, а не адрес памяти.
        h = make_handle("Image", 7)
        # ⚠ И страховочный путь БЕЗ НОМЕРА: обходной путь обязан быть не хуже штатного,
        # иначе достаточно одной ошибки в нашем коде, чтобы опознаватель утёк.
        self.assertEqual(repr(h), "<Image>")
        self.assertEqual(str(h), "<Image>")
        self.assertNotIn("0x", repr(h))
        self.assertNotIn("#", repr(h))


class ВписанВДиспетчеризацию(unittest.TestCase):
    """Полнота держится структурой, а не памятью того, кто правил код."""

    def test_входит_в_категорию_объектоподобных(self):
        # Категория — единственная точка, через которую хэндл получает равенство.
        # Если тип из неё выпадет, он провалится в хвост _deep_equal и перестанет быть
        # равен самому себе — молчаливо, потому что хвост падает только на сравнении.
        self.assertTrue(ops.is_object_like(make_handle("Image")))

    def test_хвост_равенства_остался_падающим(self):
        # Правка не должна была смягчить хвост: значение, которого язык не знает,
        # обязано по-прежнему давать отказ, а не тихую ложь.
        from tests_unknown._unknown_sample import make_sample
        сер = Serotonin(БОЛЬШОЙ)
        with self.assertRaises(TyphonError):
            ops.equal(сер, make_sample("Чужой"), make_sample("Чужой"))

    def test_незнакомый_тип_по_прежнему_не_печатается(self):
        from tests_unknown._unknown_sample import make_sample
        from typhon_heavy.values import DANGER_render as render
        сер = Serotonin(БОЛЬШОЙ)
        with self.assertRaises(TyphonError):
            render.to_text(сер, make_sample("Чужой"))

    def test_фабрика_недостижима_из_языка(self):
        # В языке нет import, а модуль не зарегистрирован во встроенных, поэтому имени
        # для обращения не существует вовсе.
        from typhon_heavy import builtins as встроенные
        self.assertFalse(встроенные.is_module("handles"))
        self.assertFalse(встроенные.is_module("DANGER_handles"))
        for код in ("handles", "DANGER_handles", "CustomObjectHandler"):
            with self.subTest(код=код):
                with self.assertRaises(TyphonError):
                    выполнить(код)


if __name__ == "__main__":
    unittest.main()
