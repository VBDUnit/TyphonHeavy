# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)
"""Decimal: либо как у Python, либо явный отказ (решение архитектора, 20.10).

Каждый случай здесь был молчаливым расхождением или ложным питоновским текстом. Эталон —
`decimal` Python в контексте нашего Decimal: точность 256, показатель без границ.
Расхождение, оставленное сознательно (неограниченный показатель: где у Python переполнение
или исчезновение порядка, у нас число), сюда не входит. `x / Infinity` сверяется отдельно —
с контекстом Python по умолчанию (вердикт 20.10).
"""

import decimal
import math
import unittest

from typhon_heavy.evaluator import run_source
from typhon_heavy.serotonin import Serotonin
from typhon_heavy.errors import TyphonError, ErrorKind
from typhon_heavy.values import DANGER_decimal as dv

_КОНТЕКСТ = decimal.Context(prec=256, rounding=decimal.ROUND_HALF_EVEN,
                            Emax=decimal.MAX_EMAX, Emin=decimal.MIN_EMIN)


def наш(выражение):
    """Значение у нас: Decimal — его текст, остальное — как есть."""
    v = run_source(Serotonin(10 ** 9), выражение)
    if isinstance(v, dv.Dec):
        return "Decimal:" + run_source(Serotonin(10 ** 9), "str(%s)" % выражение)
    return v


def питона(выражение):
    with decimal.localcontext(_КОНТЕКСТ):
        v = eval(выражение, {"Decimal": decimal.Decimal, "math": math})
    if isinstance(v, decimal.Decimal):
        return "Decimal:" + str(v)
    return v


def D(s):
    return 'Decimal("%s")' % s


class КакУPython(unittest.TestCase):

    СЛУЧАИ = [
        # степень: нулевые и особые основания
        D("0") + " ** -1", D("-0") + " ** -3", D("-0") + " ** -2", D("0E-5") + " ** -1",
        D("-0") + " ** 3", D("-0") + " ** 1", D("-0") + " ** 2",
        D("-Infinity") + " ** -1", D("-Infinity") + " ** -2", D("-Infinity") + " ** 3",
        D("Infinity") + " ** 0", D("NaN") + " ** 0", "2 ** " + D("NaN"), "2 ** " + D("-NaN"),
        D("2.50") + " ** 2", D("10") + " ** -2",
        # деление бесконечности
        D("Infinity") + " // 2", D("-Infinity") + " // 2", D("Infinity") + " // " + D("-0.5"),
        D("Infinity") + " // 0", "2 // " + D("Infinity"),
        # знак нуля у унарных
        "-" + D("0"), "-" + D("-0"), "+" + D("-0"), "-" + D("0E-5"), "abs(%s)" % D("-0"),
        "abs(%s)" % D("-NaN"), "-" + D("NaN"),
        # перевод в int / float / round
        "int(%s)" % D("2.7"), "int(%s)" % D("-2.7"), "int(%s)" % D("1E+30"),
        "float(%s)" % D("2.5"), "float(%s)" % D("-0"), "float(%s)" % D("Infinity"),
        "round(%s)" % D("2.5"), "round(%s)" % D("3.5"), "round(%s)" % D("-2.5"),
        "round(%s)" % D("0.5"), "round(%s)" % D("1E-1000"), "round(%s)" % D("1E+5"),
        "round(%s, 2)" % D("2.675"), "round(%s, -1)" % D("125"), "round(%s, 0)" % D("2.5"),
        "round(%s, 2)" % D("1E+5"), "round(%s, 1)" % D("-0"), "round(%s, -5)" % D("-1.5"),
        "round(%s, 1)" % D("NaN"), "round(%s, 1)" % D("9.96"),
        # разбор текста
        D("١٢٣"), D("١.٥e٢"), D("NaN0"), D("-nan00"), D("Inf_"), D("1__0"),
        # соседний случай той же природы: цифры другой письменности в int()
        'int("١٢٣")', 'int(" -٤٢ ")', 'int("١٢٣", 16)',
        # нецелые степени с точным ответом (вердикт 20.10)
        D("0") + " ** " + D("0.5"), D("-0") + " ** " + D("0.5"), D("0") + " ** " + D("Infinity"),
        D("0") + " ** " + D("-0.5"), D("0") + " ** " + D("-Infinity"),
        D("Infinity") + " ** " + D("0.5"), D("Infinity") + " ** " + D("-0.5"),
        D("2.5") + " ** " + D("Infinity"), D("2.5") + " ** " + D("-Infinity"),
        D("0.5") + " ** " + D("Infinity"), D("0.5") + " ** " + D("-Infinity"),
        D("NaN") + " ** " + D("0.5"),
        # repr Decimal — как у Python
        "repr(%s)" % D("1.5"), "str([%s])" % D("1.5"), "str({%s: (%s,)})" % (D("-0"), D("NaN")),
    ]

    def test_деление_на_бесконечность_как_у_python(self):
        # Сверка — в контексте Python ПО УМОЛЧАНИЮ: показатель нуля — его Etiny, −1000026.
        for выражение in (D("5") + " / " + D("Infinity"), D("-5") + " / " + D("Infinity"),
                          D("0") + " / " + D("-Infinity")):
            with self.subTest(выражение):
                with decimal.localcontext(decimal.Context()):
                    ждём = "Decimal:" + str(eval(выражение, {"Decimal": decimal.Decimal}))
                self.assertEqual(наш(выражение), ждём)

    def test_float_с_decimal_текст_как_у_python(self):
        for выражение in (D("1") + " + 1.5", "1.5 + " + D("1"), D("2") + " ** 1.5",
                          "1.5 ** " + D("2"), D("1") + " // 1.5", "divmod(%s, 1.5)" % D("1"),
                          "pow(%s, 1.5)" % D("2")):
            with self.subTest(выражение):
                try:
                    eval(выражение, {"Decimal": decimal.Decimal})
                except TypeError as e:
                    ждём = "line 1: " + str(e)
                with self.assertRaises(TyphonError) as поймано:
                    run_source(Serotonin(10 ** 9), выражение)
                self.assertEqual(поймано.exception.message, ждём)

    def test_текст_хеша_snan_как_у_python(self):
        try:
            hash(decimal.Decimal("sNaN"))
        except TypeError as e:
            ждём = str(e).rstrip(".")
        with self.assertRaises(TyphonError) as поймано:
            run_source(Serotonin(10 ** 9), "hash(%s)" % D("sNaN"))
        self.assertEqual(поймано.exception.message, "line 1: " + ждём)

    def test_значения_совпадают(self):
        for с in self.СЛУЧАИ:
            with self.subTest(с):
                self.assertEqual(наш(с), питона(с))

    def test_nan_float_со_знаком(self):
        x = run_source(Serotonin(10 ** 9), "float(%s)" % D("-NaN"))
        self.assertTrue(x != x)
        self.assertEqual(math.copysign(1.0, x), -1.0)

    def test_минус_nan_печатается_без_знака(self):
        self.assertEqual(run_source(Serotonin(10 ** 9), 'str(-float("nan"))'), "nan")


class ОшибкаКакУPython(unittest.TestCase):
    """Python здесь поднимает ошибку — мы тоже, а не отдаём значение."""

    СЛУЧАИ = [
        (D("0") + " ** 0", ErrorKind.VALUE), (D("-0") + " ** 0", ErrorKind.VALUE),
        ("0 ** " + D("0"), ErrorKind.VALUE), (D("0E-5") + " ** " + D("-0"), ErrorKind.VALUE),
        (D("NaN") + " ** " + D("sNaN"), ErrorKind.VALUE),
        (D("Infinity") + " // " + D("Infinity"), ErrorKind.VALUE),
        ("abs(%s)" % D("sNaN"), ErrorKind.VALUE),
        ("hash(%s)" % D("sNaN"), ErrorKind.TYPE),
        ("{%s: 1}" % D("sNaN"), ErrorKind.TYPE),
        ("{%s}" % D("sNaN"), ErrorKind.TYPE),
        ("float(%s)" % D("sNaN"), ErrorKind.VALUE),
        ("math.isnan(%s)" % D("sNaN"), ErrorKind.VALUE),
        ("math.sqrt(%s)" % D("sNaN"), ErrorKind.VALUE),
        ("int(%s)" % D("NaN"), ErrorKind.VALUE), ("int(%s)" % D("Infinity"), ErrorKind.VALUE),
        ("round(%s)" % D("NaN"), ErrorKind.VALUE), ("round(%s)" % D("-Infinity"), ErrorKind.VALUE),
        ("round(%s, 2)" % D("Infinity"), ErrorKind.VALUE),
        ("round(%s, 2)" % D("1E+300"), ErrorKind.VALUE),       # шире точности 256
        (D("1e"), ErrorKind.VALUE), (D("."), ErrorKind.VALUE), (D("nan1e1"), ErrorKind.VALUE),
        # отрицательное основание в нецелой степени — у Python `InvalidOperation`
        (D("-2") + " ** " + D("0.5"), ErrorKind.VALUE), (D("-0.5") + " ** " + D("Infinity"), ErrorKind.VALUE),
        (D("-Infinity") + " ** " + D("0.5"), ErrorKind.VALUE),
    ]

    def test_ошибки(self):
        for выражение, вид in self.СЛУЧАИ:
            with self.subTest(выражение):
                with self.assertRaises(Exception):
                    питона(выражение)
                with self.assertRaises(TyphonError) as поймано:
                    run_source(Serotonin(10 ** 9), выражение)
                self.assertEqual(поймано.exception.kind, вид)

    def test_текст_разбора_про_decimal(self):
        # было: «invalid literal for int()» и «could not convert string to float»
        for запись in ("", "abc", "1e", "."):
            with self.subTest(запись):
                with self.assertRaises(TyphonError) as поймано:
                    run_source(Serotonin(10 ** 9), D(запись))
                self.assertIn("could not convert string to Decimal", поймано.exception.message)

    def test_int_float_round_не_врут_про_тип(self):
        # было: питоновский текст «…not 'Decimal'» / «doesn't define __round__»
        for выражение in ("int(%s)" % D("NaN"), "round(%s)" % D("NaN")):
            with self.assertRaises(TyphonError) as поймано:
                run_source(Serotonin(10 ** 9), выражение)
            self.assertNotIn("Decimal'", поймано.exception.message)
            self.assertNotIn("__round__", поймано.exception.message)


class ЯвныйОтказ(unittest.TestCase):
    """У Python есть, здесь нет — отказ с признаком, а не ложное «нет атрибута»."""

    def test_методы_decimal_python(self):
        for член in ("sqrt()", "ln()", "log10()", "exp()", "quantize(Decimal(1))", "normalize()",
                     "to_integral_value()", "real"):
            with self.subTest(член):
                with self.assertRaises(TyphonError) as поймано:
                    run_source(Serotonin(10 ** 9), "Decimal(2).%s" % член)
                e = поймано.exception
                self.assertEqual(e.kind, ErrorKind.PYTHON_MISMATCH)
                self.assertEqual(e.mismatch, "decimal-method")
                self.assertNotIn("no attribute", e.message)

    def test_нецелая_степень_с_неточным_ответом(self):
        # у Python ответ зависит от точности контекста — у нас явный отказ
        for выражение in (D("2.5") + " ** " + D("0.5"), D("1") + " ** " + D("Infinity"),
                          D("4") + " ** " + D("0.5"), "2 ** " + D("0.5"), D("1.0") + " ** " + D("0.3")):
            with self.subTest(выражение):
                with self.assertRaises(TyphonError) as поймано:
                    run_source(Serotonin(10 ** 9), выражение)
                e = поймано.exception
                self.assertEqual((e.kind, e.mismatch), (ErrorKind.PYTHON_MISMATCH, "decimal-fractional-power"))
                self.assertNotIn("restricted", e.message)

    def test_опечатка_остаётся_нет_атрибута(self):
        with self.assertRaises(TyphonError) as поймано:
            run_source(Serotonin(10 ** 9), "Decimal(2).sqrtt()")
        self.assertIn("has no attribute 'sqrtt'", поймано.exception.message)

    def test_nan_с_нагрузкой(self):
        for запись in ("NaN123", "+NaN1", "sNaN7", "-nan01"):
            with self.subTest(запись):
                with self.assertRaises(TyphonError) as поймано:
                    run_source(Serotonin(10 ** 9), D(запись))
                self.assertEqual(поймано.exception.mismatch, "nan-payload")


class ОкруглениеНеБомба(unittest.TestCase):
    """`round` над неограниченным показателем: проверка ширины — до построения."""

    def _цена(self, выражение):
        s = Serotonin(10 ** 9)
        try:
            run_source(s, выражение)
        except TyphonError:
            pass
        return 10 ** 9 - s.remaining

    def test_огромное_число_знаков_отказ_дёшево(self):
        self.assertLess(self._цена("round(%s, 10 ** 9)" % D("1.5")), 10 ** 4)

    def test_огромный_отрицательный_показатель_дёшево(self):
        self.assertLess(self._цена("round(%s, -(10 ** 9))" % D("1.5")), 10 ** 4)
        self.assertLess(self._цена("round(%s)" % D("1E-1000000000")), 10 ** 4)

    def test_большое_целое_выгорает(self):
        with self.assertRaises(TyphonError) as поймано:
            run_source(Serotonin(10 ** 6), "round(%s)" % D("1E+100000000"))
        self.assertEqual(поймано.exception.kind, ErrorKind.BURNOUT)


if __name__ == "__main__":
    unittest.main()
