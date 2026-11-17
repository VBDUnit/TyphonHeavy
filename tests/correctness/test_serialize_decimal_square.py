# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Перевод коэффициента Decimal между числом и текстом оплачивается квадратично.

⚠ Найдено при проверке: расчёт цены сам не должен быть бомбой. Распаковка
Decimal из кадра делала `str(коэффициент)`, упаковка — `int("".join(цифры))`; обе работы
квадратичны по длине, а плата была линейной. Остановить враждебный кадр с мегабайтным
коэффициентом могла только стена CPython (`sys.set_int_max_str_digits`, 4300 цифр), а хост
вправе её снять. Теперь — доплата `stress_square` до перевода: обычный Decimal (до 256 цифр)
доплачивает десятки единиц, мегабайтный выгорает.
"""

import decimal
import sys
import time
import unittest

from typhon_heavy.errors import TyphonError, ErrorKind
from typhon_heavy.serotonin import Serotonin
from typhon_heavy.values import DANGER_serialize as S


class КвадратичныйПеревод(unittest.TestCase):

    def setUp(self):
        self._было = sys.get_int_max_str_digits() if hasattr(sys, "get_int_max_str_digits") else None
        if self._было is not None:
            sys.set_int_max_str_digits(0)          # снять стену CPython: проверяем формулу, не её

    def tearDown(self):
        if self._было is not None:
            sys.set_int_max_str_digits(self._было)

    def test_огромный_коэффициент_выгорает_при_распаковке(self):
        тело = S.pack(Serotonin(10 ** 12), decimal.Decimal("7" * 1_000_000))
        начало = time.monotonic()
        with self.assertRaises(TyphonError) as поймано:
            S.unpack(Serotonin(50_000_000), тело)
        self.assertEqual(поймано.exception.kind, ErrorKind.BURNOUT)
        self.assertLess(time.monotonic() - начало, 2.0, "выгорело, но после квадратичной работы")

    def test_огромный_коэффициент_выгорает_при_упаковке(self):
        with self.assertRaises(TyphonError) as поймано:
            S.pack(Serotonin(50_000_000), decimal.Decimal("7" * 1_000_000))
        self.assertEqual(поймано.exception.kind, ErrorKind.BURNOUT)

    def test_обычный_decimal_доплачивает_мало(self):
        # Доплату меряем против той же работы без неё: на Decimal языка (256 цифр) она —
        # малая доля линейной платы, а не новый порядок цены.
        d = decimal.Decimal("1." + "3" * 255)          # 256 значащих цифр — потолок языка

        def цены():
            s = Serotonin(10 ** 9)
            тело = S.pack(s, d)
            s2 = Serotonin(10 ** 9)
            self.assertEqual(S.unpack(s2, тело), d)
            return 10 ** 9 - s.remaining, 10 ** 9 - s2.remaining

        с_доплатой = цены()
        прежняя = S.stress_square
        S.stress_square = lambda serotonin, x: None
        try:
            без_доплаты = цены()
        finally:
            S.stress_square = прежняя
        for с, без in zip(с_доплатой, без_доплаты):
            self.assertLess(с, без * 1.2)

class ДлинныйDecimalОтХоста(unittest.TestCase):
    """⚠ Decimal длиннее 4300 цифр от хоста ронял исполнитель сырым `ValueError`: склейка
    коэффициента шла через `int(текст)`, а CPython по умолчанию не переводит такой текст в
    число. Теперь склейка — кусками; квадратичная доплата за длину стоит до неё."""

    def test_5000_цифр_упаковываются_и_распаковываются(self):
        d = decimal.Decimal("9" * 5000)
        s = Serotonin(10 ** 9)
        тело = S.pack(s, d)
        self.assertEqual(S.unpack(Serotonin(10 ** 9), тело), d)

    def test_вход_хоста_в_исполнителе(self):
        import typhon_heavy
        r = typhon_heavy.run("str(x)[:3]", 10 ** 8, inputs={"x": decimal.Decimal("9" * 5000)})
        self.assertTrue(r.ok, r.error and r.error.debug)

if __name__ == "__main__":
    unittest.main()
