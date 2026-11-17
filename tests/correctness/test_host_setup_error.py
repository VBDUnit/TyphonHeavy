# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Ошибка настройки хоста — отдельный вид `host_setup`, причина доезжает до хозяина.

Было: правило ФС с путём, который набор не принимал, роняло сборку файловой системы прогона, и
хозяин получал вид `value` с текстом «file access is restricted here». Причина лежала в `debug`
и из исполнителя не выходила. Модуль говорил агенту «an invalid value», агент чинил
исправный скрипт, оператору нечего было показать.

Теперь: вид `host_setup` — машинный признак «дело не в скрипте»; `error.debug` у этого вида
доезжает до хозяина; `message` — прежний нейтральный текст, причины в нём нет.
"""

import os
import unittest

import typhon_heavy
from typhon_heavy import api
from typhon_heavy.errors import ErrorKind, TyphonError
from typhon_heavy.pool import message
from typhon_heavy.serotonin import Serotonin

_КОРЕНЬ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_ЯДРА = os.path.join(_КОРЕНЬ, "facades")
_ФАСАДЫ = os.path.join(_КОРЕНЬ, "tests_unknown")
_СЛОМАННЫЕ_ЯДРА = os.path.join(_ФАСАДЫ, "cores_broken")
_ЯДРО = os.path.join(_ЯДРА, "realcore.py")
_ЯДРО_С_КАНАЛОМ = os.path.join(_ЯДРА, "channelcore.py")
_ЯДРО_БЕЗ_СБОРКИ = os.path.join(_СЛОМАННЫЕ_ЯДРА, "core_without_build.py")
_ФАСАД_ФС = os.path.join(_ФАСАДЫ, "_fs_facade.py")
_СЛОМАННЫЙ_ФАСАД = os.path.join(_ФАСАДЫ, "_broken_facade.py")
ЗАПАС = 10 ** 7


def _с_файлами(ядро, правила, **ещё):
    return typhon_heavy.run("f.exists('/w/x')", 200 * 10 ** 6,
                            values=[typhon_heavy.create("Files", as_="f")],
                            facade_module=_ФАСАД_ФС, core_module=ядро, fs_base="/w",
                            fs_rules=правила, **ещё)


class СквозьИсполнитель(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        typhon_heavy.allow_core_directory(_ЯДРА)
        typhon_heavy.allow_core_directory(_СЛОМАННЫЕ_ЯДРА)
        typhon_heavy.allow_facade_directory(_ФАСАДЫ)

    @classmethod
    def tearDownClass(cls):
        api._shutdown()

    def _ошибка_настройки(self, r, в_причине):
        self.assertFalse(r.ok)
        self.assertEqual(r.error.kind, ErrorKind.HOST_SETUP)
        self.assertIn(в_причине, r.error.debug)
        # Агенту — только нейтральный текст: причины, путей и русских слов в нём нет.
        self.assertNotIn(в_причине, r.error.message)
        self.assertNotEqual(r.error.debug, r.error.message)
        self.assertTrue(r.error.message.isascii(), r.error.message)

    def test_правило_которое_набор_не_принимает(self):
        r = _с_файлами(_ЯДРО, [["/w", "rw"], ["fonts/relative", "ro"]])
        self._ошибка_настройки(r, "fonts/relative")
        self.assertEqual(r.error.message, "file access is restricted here")

    def test_ядро_без_build_core(self):
        r = _с_файлами(_ЯДРО_БЕЗ_СБОРКИ, [["/w", "rw"]])
        self._ошибка_настройки(r, "build_core")

    def test_фасад_не_загрузился(self):
        r = typhon_heavy.run("1", ЗАПАС, facade_module=_СЛОМАННЫЙ_ФАСАД)
        self._ошибка_настройки(r, "сломан намеренно")
        self.assertEqual(r.error.message, "the package could not be loaded")

    def test_канал_к_ядру_не_ответил(self):
        def обработчик(запрос):
            raise RuntimeError("хранилище хозяина недоступно")
        r = _с_файлами(_ЯДРО_С_КАНАЛОМ, [["/w", "rw"]], on_core_request=обработчик)
        self.assertFalse(r.ok)
        self.assertEqual(r.error.kind, ErrorKind.HOST_SETUP, r.error.debug)
        # Канал отказывает посреди скрипта — на строке обращения, поэтому позиция впереди.
        self.assertEqual(r.error.message, "line 1: the request could not be completed")
        self.assertIn("хранилище хозяина недоступно", r.error.debug)

    def test_ошибка_скрипта_причину_не_везёт(self):
        r = typhon_heavy.run("[1][9]", ЗАПАС)
        self.assertEqual(r.error.kind, ErrorKind.INDEX)
        self.assertEqual(r.error.debug, r.error.message)

    def test_исправный_прогон_с_правилом_windows_собирается(self):
        # Правило на папку шрифтов Windows рядом с обычным. На Unix
        # путь C:/… до правил не доходит, но сам набор обязан собраться — раньше он падал.
        r = _с_файлами(_ЯДРО, [["/w", "rw"], ["C:/Windows/Fonts", "ro"]])
        self.assertTrue(r.ok, r.error and r.error.debug)


class Кадр(unittest.TestCase):
    """Причина едет пятым полем ошибки и только у `host_setup`."""

    def _туда_обратно(self, ошибка):
        тело = message.pack_result(Serotonin(10 ** 7), False, None, ошибка)
        return message.unpack_result(Serotonin(10 ** 7), тело)[2]

    def test_host_setup_везёт_причину(self):
        e = self._туда_обратно(TyphonError(ErrorKind.HOST_SETUP, "text", debug="причина"))
        self.assertEqual((e.kind, e.message, e.debug), ("host_setup", "text", "причина"))

    def test_другие_виды_не_везут(self):
        e = self._туда_обратно(TyphonError(ErrorKind.VALUE, "text", debug="секрет"))
        self.assertEqual(e.debug, "text")
        self.assertIsNone(message._error_to_repr(
            TyphonError(ErrorKind.VALUE, "text", debug="секрет"))[4])

    def test_длинная_причина_обрезается(self):
        e = self._туда_обратно(TyphonError(ErrorKind.HOST_SETUP, "t", debug="я" * 10000))
        self.assertEqual(len(e.debug), message.ПРЕДЕЛ_ПОДРОБНОСТИ)

    def test_подделанный_кадр_отвергается(self):
        from typhon_heavy.errors import TyphonError as Э
        for плохое in (("value", "t", None, None, "причина у чужого вида"),
                       ("host_setup", "t", None, None, 5),
                       ("host_setup", "t", None, None, "x" * (message.ПРЕДЕЛ_ПОДРОБНОСТИ + 1)),
                       ("host_setup", "t", None, None)):
            with self.subTest(плохое=плохое[:2] + (type(плохое[-1]).__name__,)):
                with self.assertRaises(Э) as поймано:
                    message._repr_to_error(плохое)
                self.assertEqual(поймано.exception.kind, ErrorKind.PROTOCOL_VIOLATION)


if __name__ == "__main__":
    unittest.main()
