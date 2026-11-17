# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""`enumerate`, `zip`, `reversed` проверяют источник ПРИ КОНСТРУИРОВАНИИ.

Раньше проверка откладывалась до обхода, и это прямо нарушало принцип «пугаться ДО
действия». Практическое следствие: скрипт писал `enumerate(что-то не то)` в одной строке, а
падал в цикле через двадцать — а если объект успевал уехать дальше, то и в другом месте.

⚠ **Главный риск правки — превратить проверку в обход.** «Проверить перечисляемость», взяв и
материализовав источник, легко; тогда ленивая последовательность становится жадной, и
`enumerate(миллион)` начинает стоить как миллион. Отсюда класс `ПроверкаНеСталаОбходом` —
он важнее остальных.
"""

import unittest

import typhon_heavy
from typhon_heavy import evaluator
from typhon_heavy.errors import ErrorKind
from typhon_heavy.lang import parse, tokenize
from typhon_heavy.serotonin import Serotonin
from typhon_heavy.values import DANGER_ops as ops

ОГРОМНЫЙ = 50 * 10 ** 9


def прогон(код, запас=500000):
    return typhon_heavy.run(код, запас, DANGER_run_in_current_process=True)


class ОтказПриКонструировании(unittest.TestCase):

    def test_enumerate_отказывает_сразу(self):
        # Не при обходе: значение вообще не должно получиться.
        for код in ("enumerate(5)", "enumerate(None)", "enumerate(1.5)"):
            with self.subTest(код=код):
                r = прогон(код)
                self.assertFalse(r.ok)
                self.assertIn("is not iterable", r.error.message)
                self.assertNotEqual(r.error.kind, ErrorKind.INTERNAL)

    def test_reversed_отказывает_сразу(self):
        r = прогон("reversed(5)")
        self.assertFalse(r.ok)
        self.assertIn("reversed", r.error.message)

    def test_zip_называет_номер_аргумента(self):
        # При трёх источниках иначе непонятно, в каком ошибка.
        первый = прогон("zip(5, [1,2])")
        второй = прогон("zip([1,2], 5)")
        третий = прогон("zip([1], [2], 5)")
        self.assertIn("argument 1", первый.error.message)
        self.assertIn("argument 2", второй.error.message)
        self.assertIn("argument 3", третий.error.message)

    def test_объект_НЕ_создаётся(self):
        # Ключевое отличие от прежнего поведения: раньше объект возвращался, и ошибка
        # приходила потом. Здесь присваивание уже падает.
        r = прогон("x = enumerate(5)\n1")
        self.assertFalse(r.ok)

    def test_отказ_приходит_на_той_же_строке(self):
        # Ради этого всё и делалось: раньше отказ приходил в цикле, через двадцать строк.
        r = прогон("a = 5\n"
                   "b = enumerate(a)\n"
                   "c = 1\n"
                   "d = 2\n"
                   "for x in b:\n"
                   "    c = c + 1\n"
                   "c")
        self.assertFalse(r.ok)
        self.assertIn("enumerate", r.error.message)


class ЗаконноеРаботаетКакРаньше(unittest.TestCase):

    def test_обычные_последовательности(self):
        self.assertEqual(прогон("list(enumerate([1,2,3]))").value,
                         [(0, 1), (1, 2), (2, 3)])
        self.assertEqual(прогон("list(reversed([1,2,3]))").value, [3, 2, 1])
        self.assertEqual(прогон("list(zip([1,2],[3,4]))").value, [(1, 3), (2, 4)])

    def test_zip_без_аргументов(self):
        # `zip()` законен — пустая последовательность.
        r = прогон("list(zip())")
        self.assertTrue(r.ok, r.error.message if r.error else "")
        self.assertEqual(r.value, [])

    def test_строка_и_байты_перечисляемы(self):
        self.assertEqual(прогон("list(enumerate('ab'))").value, [(0, "a"), (1, "b")])
        self.assertEqual(len(прогон("list(enumerate(b'ab'))").value), 2)

    def test_словарь_и_множество(self):
        self.assertEqual(прогон("list(enumerate({1: 2}))").value, [(0, 1)])
        self.assertEqual(len(прогон("list(enumerate({1, 2}))").value), 2)

    def test_вложенные_ленивые(self):
        # LazySeq перечисляем: range, zip, сам enumerate.
        self.assertEqual(прогон("list(enumerate(range(3)))").value,
                         [(0, 0), (1, 1), (2, 2)])
        self.assertEqual(прогон("list(enumerate(zip([1],[2])))").value, [(0, (1, 2))])
        self.assertEqual(прогон("list(zip(range(2), 'ab'))").value,
                         [(0, "a"), (1, "b")])
        self.assertEqual(прогон("list(reversed(range(3)))").value, [2, 1, 0])


class ПроверкаНеСталаОбходом(unittest.TestCase):
    """⚠ ГЛАВНЫЙ РИСК. Проверка обязана смотреть тип, а не содержимое."""

    def цена(self, преамбула, выражение, повторов=20):
        def один(тело):
            сер = Serotonin(ОГРОМНЫЙ)
            код = "%s\nc = 0\nfor i in range(%d):\n    %s\nc" % (преамбула, повторов, тело)
            до = сер.remaining
            evaluator.Evaluator(сер, {}).run(parse(сер, tokenize(сер, код)))
            return до - сер.remaining

        return (один("c = " + выражение) - один("c = 0")) / повторов

    def test_цена_НЕ_зависит_от_длины(self):
        # Прямое доказательство, что материализации нет: три элемента и сто тысяч стоят
        # одинаково.
        малый = self.цена("a = [1,2,3]", "enumerate(a)")
        большой = self.цена("a = [0] * 100000", "enumerate(a)")
        self.assertEqual(малый, большой,
                         "цена enumerate выросла с длиной — проверка стала обходом")

    def test_то_же_для_zip_и_reversed(self):
        for имя, выражение in (("zip", "zip(a, a)"), ("reversed", "reversed(a)")):
            with self.subTest(встройка=имя):
                малый = self.цена("a = [1,2,3]", выражение)
                большой = self.цена("a = [0] * 100000", выражение)
                self.assertEqual(малый, большой)

    def test_цена_проверки_невелика(self):
        # Она добавилась к прежней цене — но на единицу-две, а не в разы.
        self.assertLess(self.цена("a = [1,2,3]", "enumerate(a)"), 30)

    def test_проверка_не_трогает_содержимое_ВООБЩЕ(self):
        # ⚠ Тест появился из мутационной проверки, и она вскрыла дыру в остальных.
        #
        # Мутация подменила предикат на материализацию через `iter_elements` с ОТДЕЛЬНЫМ
        # счётчиком серотонина — и все проверки «цена не выросла» остались зелёными: обход
        # шёл за чужой счёт. То есть бесплатная работа, а это хуже дорогой.
        #
        # Ловится временем: перебор миллиона занимает секунды, проверка типа — микросекунды.
        # Порог с запасом в сотни раз, чтобы тест не зависел от нагрузки машины.
        import time

        сер = Serotonin(ОГРОМНЫЙ)
        дерево = parse(сер, tokenize(сер, "x = range(3000000)\n1"))
        evaluator.Evaluator(сер, {}).run(дерево)

        from typhon_heavy.values import DANGER_lazy as _lazy
        огромный = _lazy.make_range(0, 3000000, 1)

        начало = time.monotonic()
        for _ in range(50):
            ops.is_iterable(огромный)
        прошло = time.monotonic() - начало
        self.assertLess(прошло, 0.5,
                        "проверка перечисляемости трогает содержимое: 50 вызовов заняли "
                        "%.2f с" % прошло)

    def test_ленивость_сохранилась(self):
        # Если бы конструирование материализовало источник, бесконечная последовательность
        # не построилась бы. `range` большой длины — дешёвый её заменитель: обход стоил бы
        # миллион, конструирование стоит единицы.
        сер = Serotonin(100000)
        дерево = parse(сер, tokenize(сер, "x = enumerate(range(1000000))\n1"))
        до = сер.remaining
        evaluator.Evaluator(сер, {}).run(дерево)
        self.assertLess(до - сер.remaining, 1000,
                        "конструирование по миллиону — источник материализуется")


class ПредикатОтдельно(unittest.TestCase):
    """Один источник правды о том, что перечисляемо."""

    def test_предикат_согласован_с_обходом(self):
        # Всё, что предикат считает перечисляемым, обязано обходиться, и наоборот.
        сер = Serotonin(ОГРОМНЫЙ)
        from typhon_heavy.values import DANGER_dictionary as ddict
        from typhon_heavy.values import DANGER_set as sv
        перечисляемые = ["ab", b"ab", [1, 2], (1, 2),
                         ddict.new(сер, [(1, 2)]), sv.new(сер, [1, 2])]
        for значение in перечисляемые:
            with self.subTest(тип=type(значение).__name__):
                self.assertTrue(ops.is_iterable(значение))
                ops.iter_elements(сер, значение)     # не должно бросить

        for значение in (5, 1.5, None, True):
            with self.subTest(тип=type(значение).__name__):
                self.assertFalse(ops.is_iterable(значение))

    def test_предикат_НЕ_списывает(self):
        # Списывает вызывающий: у него есть контекст, за что платит.
        сер = Serotonin(ОГРОМНЫЙ)
        до = сер.remaining
        ops.is_iterable([1, 2, 3])
        self.assertEqual(сер.remaining, до)

    def test_ensure_списывает(self):
        сер = Serotonin(ОГРОМНЫЙ)
        до = сер.remaining
        ops.ensure_iterable(сер, [1, 2], "test")
        self.assertLess(сер.remaining, до)


if __name__ == "__main__":
    unittest.main()
