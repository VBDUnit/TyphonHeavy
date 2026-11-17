# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Настройки модулей-поставщиков: от хозяина — исполнителю — фасаду.

Хозяин объявляет блок 078 `{модуль: {секция: {ключ: значение}}}` (`set_provider_settings`), блок
едет исполнителю при запуске, а фасад читает его модулем `provider_settings` — тем же, что в
исполнителе SafeShell: `get(модуль)` → секции или `{}`, `SETTINGS` — всё, только для чтения.
"""

import datetime
import os
import unittest

import typhon_heavy
from typhon_heavy import provider_settings as настройки
from typhon_heavy import serial078
from typhon_heavy.host import describe_worker

_КОРЕНЬ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
КАТАЛОГ = os.path.join(_КОРЕНЬ, "tests_unknown")
ФАСАД = os.path.join(КАТАЛОГ, "_settings_facade.py")
ЗАПАС = 10 ** 7

ОБРАЗЕЦ = {
    "images": {"decode": {"auto_orient": True, "max_pixels": 50000000},
               "encode": {"jpeg_quality": 90, "formats": ["png", "jpeg"]}},
    "audio": {"general": {"rate": 48000, "since": datetime.datetime(2026, 10, 27)}},
}


def _прогнать(код, **доп):
    return typhon_heavy.run(код, ЗАПАС, values=[typhon_heavy.create("SettingsProbe", as_="Probe")],
                            facade_module=[ФАСАД], **доп)


class Объявление(unittest.TestCase):

    def tearDown(self):
        typhon_heavy.set_provider_settings(None)

    def test_блок_проверяется_при_объявлении(self):
        плохие = [
            "не байты",
            b"\x00" * 10,                                             # не 078
            serial078.dumps([1, 2]),                                  # верх — не словарь
            serial078.dumps({"images": {"decode": "не словарь"}}),
            serial078.dumps({"images": {"decode": {"k": b"bytes"}}}),  # байты — не настройка
            serial078.dumps({"images": {"decode": {"k": {1, 2}}}}),    # множество — тоже
            serial078.dumps({"images": {"decode": {"k": {1: "x"}}}}),  # ключ таблицы — не строка
            serial078.dumps({"": {}}),
            serial078.dumps("x" * (настройки.ПРЕДЕЛ_БЛОКА + 1)),
        ]
        for блок in плохие:
            with self.subTest(блок=repr(блок)[:40]):
                with self.assertRaises(ValueError):
                    typhon_heavy.set_provider_settings(блок)
                self.assertIsNone(typhon_heavy.get_provider_settings(), "плохой блок запомнился")

    def test_блок_едет_в_описании_запуска(self):
        self.assertNotIn(настройки.PROVIDER_SETTINGS_VARIABLE, describe_worker()["env"])
        блок = serial078.dumps(ОБРАЗЕЦ)
        typhon_heavy.set_provider_settings(блок)
        self.assertEqual(typhon_heavy.get_provider_settings(), блок)
        запись = describe_worker()["env"][настройки.PROVIDER_SETTINGS_VARIABLE]
        self.assertEqual(bytes.fromhex(запись), блок)
        typhon_heavy.set_provider_settings(None)
        self.assertNotIn(настройки.PROVIDER_SETTINGS_VARIABLE, describe_worker()["env"])

    def test_сжатый_блок_принимается_а_бомба_нет(self):
        typhon_heavy.set_provider_settings(serial078.dumps(ОБРАЗЕЦ, compress=True))
        бомба = serial078.dumps({"m": {"s": {"k": "x" * (настройки.ПРЕДЕЛ_РАСЖАТОГО + 1)}}},
                                compress=True)
        self.assertLess(len(бомба), настройки.ПРЕДЕЛ_БЛОКА)
        with self.assertRaises(ValueError):
            typhon_heavy.set_provider_settings(бомба)


class МодульНастроек(unittest.TestCase):

    def test_get_и_SETTINGS(self):
        модуль = настройки.собрать_модуль(ОБРАЗЕЦ)
        self.assertEqual(модуль.get("images"), ОБРАЗЕЦ["images"])
        self.assertEqual(модуль.get("нет такого"), {})
        self.assertEqual(sorted(модуль.SETTINGS), ["audio", "images"])
        self.assertEqual(модуль.SETTINGS["images"]["encode"]["formats"], ("png", "jpeg"))

    def test_SETTINGS_только_для_чтения_а_get_отдаёт_копию(self):
        модуль = настройки.собрать_модуль(ОБРАЗЕЦ)
        with self.assertRaises(TypeError):
            модуль.SETTINGS["images"]["decode"]["auto_orient"] = False
        копия = модуль.get("images")
        копия["decode"]["auto_orient"] = False
        копия["encode"]["formats"].append("gif")
        self.assertIs(модуль.get("images")["decode"]["auto_orient"], True)
        self.assertEqual(модуль.get("images")["encode"]["formats"], ["png", "jpeg"])

    def test_исходный_словарь_не_связан_с_модулем(self):
        исходный = {"images": {"decode": {"auto_orient": True}}}
        модуль = настройки.собрать_модуль(исходный)
        исходный["images"]["decode"]["auto_orient"] = False
        self.assertIs(модуль.get("images")["decode"]["auto_orient"], True)


class ВИсполнителе(unittest.TestCase):
    """Сквозь настоящего исполнителя: фасад делает `import provider_settings`."""

    @classmethod
    def setUpClass(cls):
        typhon_heavy.allow_facade_directory(КАТАЛОГ)

    @classmethod
    def tearDownClass(cls):
        typhon_heavy.set_provider_settings(None)
        typhon_heavy.api._shutdown()

    def test_без_блока_модуль_есть_и_пуст(self):
        typhon_heavy.set_provider_settings(None)
        r = _прогнать("[Probe.modules(), Probe.sections('images')]")
        self.assertTrue(r.ok, r.error and r.error.debug)
        self.assertEqual(r.value, [[], "[]"])

    def test_фасад_видит_блок_хозяина(self):
        typhon_heavy.set_provider_settings(serial078.dumps(ОБРАЗЕЦ))
        r = _прогнать("[Probe.modules(), Probe.sections('images'), Probe.sections('нет')]")
        self.assertTrue(r.ok, r.error and r.error.debug)
        self.assertEqual(r.value, [["audio", "images"],
                                   repr(sorted(ОБРАЗЕЦ["images"].items())), "[]"])

    def test_смена_блока_видна_следующим_исполнителям(self):
        typhon_heavy.set_provider_settings(serial078.dumps(
            {"images": {"decode": {"auto_orient": True}}}))
        первый = _прогнать("Probe.sections('images')")
        typhon_heavy.set_provider_settings(serial078.dumps(
            {"images": {"decode": {"auto_orient": False}}}))
        второй = _прогнать("Probe.sections('images')")
        self.assertTrue(первый.ok and второй.ok)
        self.assertIn("True", первый.value)
        self.assertIn("False", второй.value)

    def test_фасад_не_портит_настройки_другим(self):
        typhon_heavy.set_provider_settings(serial078.dumps(ОБРАЗЕЦ))
        r = _прогнать("Probe.try_change('images')")
        self.assertTrue(r.ok, r.error and r.error.debug)
        self.assertEqual(r.value, "read-only; get still ['decode', 'encode']")

    def test_каталог_тоже_видит_настройки(self):
        # Каталог исполняет фасад в исполнителе: импорт `provider_settings` обязан пройти.
        typhon_heavy.set_provider_settings(serial078.dumps(ОБРАЗЕЦ))
        запись = typhon_heavy.catalog([ФАСАД])[ФАСАД]
        self.assertNotIn("error", запись, запись.get("error"))
        self.assertEqual(запись["entries"], {"Probe": "SettingsProbe"})

    def test_внутрипроцессный_прогон_видит_тот_же_модуль(self):
        typhon_heavy.set_provider_settings(serial078.dumps(ОБРАЗЕЦ))
        r = _прогнать("Probe.sections('audio')", DANGER_run_in_current_process=True)
        self.assertTrue(r.ok, r.error and r.error.debug)
        self.assertEqual(r.value, repr(sorted(ОБРАЗЕЦ["audio"].items())))


class ИспорченныйБлокВПути(unittest.TestCase):

    def test_загрузчик_отказывает_а_не_отдаёт_пустое(self):
        from typhon_heavy.values import DANGER_loader
        with self.assertRaises(ValueError):
            DANGER_loader.поставить_настройки_поставщиков(b"\x09\xf8\x2f\x01 mangled")

    def test_чужой_модуль_с_тем_же_именем_не_затирается(self):
        import sys
        import types
        from typhon_heavy.values import DANGER_loader
        прежний = sys.modules.get("provider_settings")
        свой = types.ModuleType("provider_settings")
        sys.modules["provider_settings"] = свой
        try:
            self.assertIs(DANGER_loader.поставить_настройки_поставщиков(
                serial078.dumps(ОБРАЗЕЦ)), свой)
            self.assertIs(sys.modules["provider_settings"], свой)
        finally:
            if прежний is None:
                sys.modules.pop("provider_settings", None)
            else:
                sys.modules["provider_settings"] = прежний


if __name__ == "__main__":
    unittest.main()
