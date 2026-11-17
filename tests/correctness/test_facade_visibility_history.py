# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""`facade_module=None` в исполнителе: видимость не зависит от истории исполнителя.

Было: реестр типов процессный и переживает задачу. Запуск без `facade_module` видел типы,
загруженные ПРЕДЫДУЩИМИ задачами того же исполнителя, а на свежем исполнителе — нет. Один и
тот же вызов давал разный результат в зависимости от того, какой процесс достался задаче.

Стало: каждая задача в исполнителе видит ровно свои фасады. Не объявила ни одного — не
видит ни одного, как свежий исполнитель.
"""

import os
import unittest

import typhon_heavy
from typhon_heavy import api
from typhon_heavy.errors import ErrorKind

_КОРЕНЬ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
КАТАЛОГ_ФАСАДОВ = os.path.join(_КОРЕНЬ, "tests_unknown")
МОДУЛЬ_ФАСАДОВ = os.path.join(КАТАЛОГ_ФАСАДОВ, "_facades_sample.py")
ЗАПАС = 5 * 10 ** 6


class ВидимостьБезИстории(unittest.TestCase):

    def setUp(self):
        typhon_heavy.allow_facade_directory(КАТАЛОГ_ФАСАДОВ)
        # Один исполнитель на все задачи теста: иначе история могла бы не проявиться.
        typhon_heavy.configure(max_workers=1)

    def tearDown(self):
        typhon_heavy.configure(max_workers=16)
        api._shutdown()

    def создать(self, **параметры):
        return typhon_heavy.run("img.имя()", ЗАПАС,
                                values=[typhon_heavy.create("Картинка", as_="img")],
                                **параметры)

    def test_вторая_задача_не_видит_фасадов_первой(self):
        первая = self.создать(facade_module=МОДУЛЬ_ФАСАДОВ)
        self.assertTrue(первая.ok, первая.error.message if первая.error else "")
        пул = api._синхронный.pool
        вторая = self.создать()
        self.assertIs(api._синхронный.pool, пул)
        self.assertEqual(пул._total, 1, "задачи ушли в разные исполнители")
        self.assertFalse(вторая.ok, "задача без facade_module увидела тип прошлой задачи")
        self.assertEqual(вторая.error.kind, ErrorKind.NAME)

    def test_имя_типа_тоже_не_видно(self):
        первая = self.создать(facade_module=МОДУЛЬ_ФАСАДОВ)
        self.assertTrue(первая.ok)
        r = typhon_heavy.run("Картинка", ЗАПАС)
        self.assertFalse(r.ok)
        self.assertEqual(r.error.kind, ErrorKind.NAME)

    def test_после_каталога_тоже(self):
        # Каталог загружает фасады в исполнитель — и это тоже история.
        typhon_heavy.catalog([МОДУЛЬ_ФАСАДОВ])
        r = self.создать()
        self.assertFalse(r.ok)
        self.assertEqual(r.error.kind, ErrorKind.NAME)

    def test_одинаково_на_свежем_и_на_бывшем_в_работе(self):
        свежий = self.создать()
        self.assertTrue(self.создать(facade_module=МОДУЛЬ_ФАСАДОВ).ok)
        бывший = self.создать()
        self.assertEqual((свежий.ok, свежий.error.kind), (бывший.ok, бывший.error.kind))

    def test_объявленный_пакет_виден_по_прежнему(self):
        self.assertTrue(self.создать().ok is False)
        r = self.создать(facade_module=МОДУЛЬ_ФАСАДОВ)
        self.assertTrue(r.ok, r.error.message if r.error else "")
        self.assertEqual(r.value, "картинка")


if __name__ == "__main__":
    unittest.main()
