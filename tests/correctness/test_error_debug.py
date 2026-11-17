# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Два текста ошибки: public едет агенту, debug остаётся у нас.

⚠ Главная проверка — шаг 2 ТЗ: сокрытие держится не на переводе, а на факте, что `debug`
физически не кладётся в кадр результата. Агент через воркер получает только `message`.
"""

import os
import unittest

import typhon_heavy
from typhon_heavy.errors import ErrorKind, Position, TyphonError


class ДваТекста(unittest.TestCase):

    def test_public_обязателен_debug_необязателен(self):
        e = TyphonError(ErrorKind.VALUE, "division by zero")
        self.assertEqual(e.message, "division by zero")
        # ⚠ Нет debug → его роль играет public.
        self.assertEqual(e.debug, "division by zero")

    def test_debug_отдельно_от_public(self):
        e = TyphonError(ErrorKind.VALUE, "stale reference",
                        debug="недействительный хэндл #7 в реестре прогона")
        self.assertEqual(e.message, "stale reference")
        self.assertEqual(e.debug, "недействительный хэндл #7 в реестре прогона")

    def test_str_это_PUBLIC(self):
        """⚠ `str(e)` печатает public, не debug: он не должен быть вторым каналом к агенту."""
        e = TyphonError(ErrorKind.VALUE, "stale reference", debug="внутренняя правда")
        self.assertIn("stale reference", str(e))
        self.assertNotIn("внутренняя правда", str(e))

    def test_to_dict_НЕ_содержит_debug(self):
        e = TyphonError(ErrorKind.KEY, "key not found", debug="ключ 9 не в словаре")
        d = e.to_dict()
        self.assertEqual(d["message"], "key not found")
        self.assertNotIn("ключ 9", str(d))


class DebugНеЕдетЧерезВоркер(unittest.TestCase):
    """⚠ Главная проверка ТЗ: через настоящий воркер до хозяина доезжает только public."""

    @classmethod
    def tearDownClass(cls):
        typhon_heavy.api._shutdown()

    def test_агент_видит_public_а_не_debug(self):
        # `[1][9]` → IndexError, public "index out of range". debug (если задан) не доедет.
        r = typhon_heavy.run("[1][9]", 10 ** 7)
        self.assertFalse(r.ok)
        self.assertEqual(r.error.message, "line 1: index out of range")
        # У доехавшей ошибки debug либо отсутствует, либо равен public — но не «внутренняя».
        self.assertEqual(getattr(r.error, "debug", r.error.message), r.error.message)

    def test_кадр_собирается_из_message_а_не_debug(self):
        """Прямо: _error_to_repr берёт message, debug там не появляется."""
        from typhon_heavy.pool import message
        e = TyphonError(ErrorKind.VALUE, "PUBLIC-текст", debug="DEBUG-секрет")
        repr_ = message._error_to_repr(e)
        self.assertIn("PUBLIC-текст", str(repr_))
        self.assertNotIn("DEBUG-секрет", str(repr_))


if __name__ == "__main__":
    unittest.main()
