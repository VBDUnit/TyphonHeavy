# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Промпт фасадов при пустом реестре — пустая строка.

Было: `get_facades_prompt()` без единого зарегистрированного фасада возвращал шапку
«AVAILABLE LIBRARY» и хвост «THE LIST ABOVE IS COMPLETE» — то есть уверял модель, что
библиотека есть и её список полон, хотя в списке ничего. `get_language_and_facades_prompt`
приклеивал эту пустую шапку к описанию языка.

Стало: пустой реестр — пустая строка, и общий промпт — только язык.
"""

import unittest

import typhon_heavy
from typhon_heavy import api
from typhon_heavy.values import DANGER_facade as _facade


class ПустойРеестр(unittest.TestCase):

    def setUp(self):
        self._прежний = api._TYPE_REGISTRY
        api._TYPE_REGISTRY = _facade.TypeRegistry()

    def tearDown(self):
        api._TYPE_REGISTRY = self._прежний

    def test_реестр_отдаёт_пустую_строку(self):
        self.assertEqual(_facade.TypeRegistry().get_facades_prompt(), "")

    def test_публичная_функция_отдаёт_пустую_строку(self):
        self.assertEqual(typhon_heavy.get_facades_prompt(), "")

    def test_общий_промпт_только_язык(self):
        self.assertEqual(typhon_heavy.get_language_and_facades_prompt(),
                         typhon_heavy.get_language_prompt())


if __name__ == "__main__":
    unittest.main()
