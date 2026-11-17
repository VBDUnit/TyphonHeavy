# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Методы поиска и обрезки платят пропорционально длине строки или байтов — и до работы.

Поймано при добивке: у одиннадцати методов (`str.find`, `str.count`, `str.removeprefix`,
`str.removesuffix`, `bytes.find`, `bytes.rfind`, `bytes.count`, `bytes.partition`,
`bytes.rpartition`, `bytes.removeprefix`, `bytes.removesuffix`) списание за длину стояло
после `return` и не исполнялось: метод стоил столько же на строке в миллион символов, сколько
на пустой. Соседи (`str.rfind`, `str.partition`) платили верно.
"""

import unittest

from typhon_heavy.serotonin import Serotonin
from typhon_heavy.errors import TyphonError
from typhon_heavy.values import DANGER_ops as ops


ЗАПАС = 10 ** 9


def расход(value, name, *args):
    """Точный расход вызова метода (без разрешения имени)."""
    m = ops.resolve_method(Serotonin(ЗАПАС), value, name)
    s = Serotonin(ЗАПАС)
    m(s, list(args), {})
    return ЗАПАС - s.remaining


# (имя, аргументы) — для строк; у байтов те же, в байтах.
СЛУЧАИ = [
    ("find", ("z",)),
    ("count", ("z",)),
    ("removeprefix", ("z",)),
    ("removesuffix", ("z",)),
]
СЛУЧАИ_БАЙТЫ = [
    ("find", (b"z",)),
    ("rfind", (b"z",)),
    ("count", (b"z",)),
    ("partition", (b"z",)),
    ("rpartition", (b"z",)),
    ("removeprefix", (b"z",)),
    ("removesuffix", (b"z",)),
]
# Эталонные соседи, которые платили верно: новая плата обязана быть такой же.
СОСЕДИ = [("rfind", ("z",)), ("partition", ("z",))]


class TestPayByLength(unittest.TestCase):
    МАЛО = 1_000
    МНОГО = 100_000

    def _растёт(self, сделать, имя, args):
        малый = расход(сделать(self.МАЛО), имя, *args)
        большой = расход(сделать(self.МНОГО), имя, *args)
        # Плата за длину — не меньше разницы длин.
        self.assertGreaterEqual(большой - малый, self.МНОГО - self.МАЛО,
                                "%s: %d -> %d" % (имя, малый, большой))

    def test_str_methods_grow_with_length(self):
        for имя, args in СЛУЧАИ + СОСЕДИ:
            with self.subTest(имя=имя):
                self._растёт(lambda n: "a" * n, имя, args)

    def test_bytes_methods_grow_with_length(self):
        for имя, args in СЛУЧАИ_БАЙТЫ:
            with self.subTest(имя=имя):
                self._растёт(lambda n: b"a" * n, имя, args)

    def test_same_price_as_neighbours(self):
        # str.find стоит как str.rfind, bytes.partition — как str.partition.
        s = "a" * self.МНОГО
        self.assertEqual(расход(s, "find", "z"), расход(s, "rfind", "z"))
        b = b"a" * self.МНОГО
        self.assertEqual(расход(b, "find", b"z"), расход(b, "rfind", b"z"))
        self.assertEqual(расход(b, "partition", b"z"), расход(s, "partition", "z"))

    def test_burns_before_work_on_starved_budget(self):
        # Запаса хватает на аргументы, но не на длину: метод обязан выгореть, а не отработать.
        for value, имя, args in [("a" * self.МНОГО, n, a) for n, a in СЛУЧАИ] + \
                                [(b"a" * self.МНОГО, n, a) for n, a in СЛУЧАИ_БАЙТЫ]:
            with self.subTest(имя=имя, тип=type(value).__name__):
                m = ops.resolve_method(Serotonin(ЗАПАС), value, имя)
                with self.assertRaises(TyphonError):
                    m(Serotonin(1_000), list(args), {})


if __name__ == "__main__":
    unittest.main()


class TestArgumentTypeTexts(unittest.TestCase):
    """Тексты отказов по типу аргумента — по-английски, с питоновскими именами типов.

    Поймано при добивке: имя типа подставлялось по-русски, и скрипт видел
    «split() argument must be строку or None, not int»."""

    def _текст(self, value, name, *args):
        m = ops.resolve_method(Serotonin(ЗАПАС), value, name)
        with self.assertRaises(TyphonError) as cm:
            m(Serotonin(ЗАПАС), list(args), {})
        return cm.exception.message

    def test_sep_or_none_names_python_type(self):
        for value, тип in (("a", "str"), (b"a", "bytes")):
            for name in ("strip", "lstrip", "rstrip", "split", "rsplit"):
                with self.subTest(тип=тип, name=name):
                    текст = self._текст(value, name, 1)
                    self.assertEqual(текст, "%s() argument must be %s or None, not int"
                                     % (name, тип))

    def test_affix_matches_python(self):
        for value, тип in (("a", "str"), (b"a", "bytes")):
            for name in ("startswith", "endswith"):
                with self.subTest(тип=тип, name=name):
                    self.assertEqual(self._текст(value, name, 1),
                                     "%s first arg must be %s or a tuple of %s, not int"
                                     % (name, тип, тип))
                    self.assertEqual(self._текст(value, name, (1,)),
                                     "tuple for %s must only contain %s, not int" % (name, тип))
