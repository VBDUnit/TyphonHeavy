# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Пути Windows в наборе правил ФС.

Было: набор правил принимал только `/…`, и правило «папка шрифтов ОС — только чтение»
(`C:/Windows/Fonts`) роняло сборку файловой системы прогона на Windows — `run_python` падал на
`print(1)`. Файловый интерфейс того же пакета (`milieu_fs.split`) пути Windows понимал, слой
правил — нет.

Теперь корень пути — три вида, как у файлового интерфейса: `/…`, `C:/…`, `//сервер/ресурс/…`.
Корень сравнивается целиком; буква диска — без регистра всегда, остальное — по `fold`
набора, а `fold` слоя по умолчанию — по платформе (Windows — без регистра).
"""

import os
import sys
import unittest
from unittest import mock

_ФАСАДЫ = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))), "facades")
if _ФАСАДЫ not in sys.path:
    sys.path.insert(0, _ФАСАДЫ)

import milieu_fs as M                                            # noqa: E402
import fs_layer                                                  # noqa: E402
from fs_layer import RuledCore                                   # noqa: E402
from fs_rules import Access, RuleError, RuleSet                  # noqa: E402


class Дошло(Exception):
    """Обращение прошло правила и дошло до ядра — то есть доступ дан."""


class ЯдроВиндоус(M.DefaultCore):
    """Ядро с правилами путей Windows, но без диска: открыть — значит «дошло»."""

    _WIN = True

    def lstat(self, path):
        return {"kind": "file", "nlink": 1}

    def stat(self, path):
        return {"kind": "file", "nlink": 1, "size": 0}

    def open(self, path, flags):
        raise Дошло(path)


def _попытка(действие, *аргументы):
    try:
        действие(*аргументы)
    except Дошло:
        return "доступ"
    except FileNotFoundError:
        return "нет файла"
    except PermissionError:
        return "запрещено"
    return "без обращения"


class ПримерИзПисьма(unittest.TestCase):
    """Шрифты Windows только для чтения и рабочая папка — сквозь фронтенд и слой правил."""

    def setUp(self):
        слой = RuledCore(ЯдроВиндоус(base="C:/work"),
                         [("C:/Windows/Fonts", "ro"), ("C:/work", "rw")], fold=True)
        self.sfs = M.Milieu(core=слой).sfs

    def test_чтение_шрифтов_в_любом_регистре_и_разделителе(self):
        for путь in ("C:/Windows/Fonts/a.ttf", "c:\\windows\\fonts\\a.ttf",
                     "C:\\Windows\\Fonts\\a.ttf", "c:/WINDOWS/fonts/a.ttf"):
            with self.subTest(путь):
                self.assertEqual(_попытка(self.sfs.read_bytes, путь), "доступ")

    def test_запись_в_шрифты_отказ(self):
        self.assertEqual(_попытка(self.sfs.write_bytes, "C:/Windows/Fonts/a.ttf", b"x"),
                         "запрещено")
        self.assertEqual(_попытка(self.sfs.write_bytes, "c:\\windows\\fonts\\a.ttf", b"x"),
                         "запрещено")

    def test_рабочая_папка_читается_и_пишется(self):
        self.assertEqual(_попытка(self.sfs.read_bytes, "C:/work/f"), "доступ")
        self.assertEqual(_попытка(self.sfs.write_bytes, "C:/work/f", b"x"), "доступ")
        self.assertEqual(_попытка(self.sfs.write_bytes, "f.txt", b"x"), "доступ")   # от базы

    def test_граница_по_разделителю_и_другой_диск(self):
        for путь in ("C:/work_x/f", "D:/work/f", "D:/Windows/Fonts/a.ttf", "C:/f"):
            with self.subTest(путь):
                self.assertEqual(_попытка(self.sfs.read_bytes, путь), "нет файла")
                self.assertEqual(_попытка(self.sfs.write_bytes, путь, b"x"), "нет файла")


class Корни(unittest.TestCase):

    def test_три_вида_корня(self):
        набор = RuleSet([("/mnt/feed", "ro"), ("C:/Windows/Fonts", "ro"),
                         ("\\\\srv\\share\\data", "rw")])
        self.assertEqual(набор.resolve("/mnt/feed/x"), Access.RO)
        self.assertEqual(набор.resolve("C:/Windows/Fonts/a.ttf"), Access.RO)
        self.assertEqual(набор.resolve("//srv/share/data/x"), Access.RW)

    def test_корни_не_накрывают_друг_друга(self):
        набор = RuleSet([("/", "rw"), ("C:/", "ro")])
        self.assertEqual(набор.resolve("/data/x"), Access.RW)
        self.assertEqual(набор.resolve("C:/data/x"), Access.RO)
        self.assertEqual(набор.resolve("D:/data/x"), Access.HIDE)
        self.assertEqual(набор.resolve("//srv/share/x"), Access.HIDE)
        сеть = RuleSet([("//srv/share", "rw")])
        self.assertEqual(сеть.resolve("//srv/other/x"), Access.HIDE)
        self.assertEqual(сеть.resolve("//srv2/share/x"), Access.HIDE)
        self.assertEqual(сеть.resolve("/srv/share/x"), Access.HIDE)

    def test_граница_по_сегменту(self):
        набор = RuleSet([("C:/data", "rw"), ("//srv/share/data", "rw")])
        self.assertEqual(набор.resolve("C:/data_чужое/x"), Access.HIDE)
        self.assertEqual(набор.resolve("//srv/share/datax"), Access.HIDE)
        self.assertEqual(набор.resolve("C:/data"), Access.RW)

    def test_буква_диска_без_регистра_даже_с_регистром_набора(self):
        набор = RuleSet([("c:/Data", "rw")], fold=False)
        self.assertEqual(набор.resolve("C:/Data/x"), Access.RW)
        self.assertEqual(набор.resolve("c:/Data/x"), Access.RW)
        self.assertEqual(набор.resolve("C:/data/x"), Access.HIDE)     # сегмент — с регистром
        self.assertEqual(набор.describe()[0].split()[0], "C:/Data")

    def test_без_регистра_сегменты_и_сервер(self):
        набор = RuleSet([("C:/Work", "rw"), ("C:/Work/agent_*", "hide_and_deny"),
                         ("//SRV/Share", "ro")], fold=True)
        self.assertEqual(набор.resolve("c:/work/x"), Access.RW)
        self.assertEqual(набор.resolve("C:/WORK/AGENT_1/секрет"), Access.HIDE)
        self.assertEqual(набор.resolve("//srv/share/x"), Access.RO)

    def test_сетевой_с_регистром_если_набор_с_регистром(self):
        self.assertEqual(RuleSet([("//SRV/Share", "ro")]).resolve("//srv/share/x"), Access.HIDE)

    def test_правило_внутри_и_листинг_по_корням(self):
        набор = RuleSet([("C:/work", "rw"), ("C:/work/тайна", "hide_and_deny"),
                         ("/work", "rw")])
        self.assertTrue(набор.rule_inside("C:/work"))
        self.assertFalse(набор.rule_inside("/work"))
        self.assertFalse(набор.rule_inside("D:/work"))
        self.assertEqual(набор.filter_listing("C:/work", ["a", "тайна"]), ["a"])
        self.assertEqual(набор.filter_listing("/work", ["a", "тайна"]), ["a", "тайна"])
        self.assertEqual(набор.explicit("C:/work/тайна/x"), Access.HIDE)
        self.assertIsNone(набор.explicit("D:/x"))

    def test_недостижимое_и_дубликат_видят_корень(self):
        # Одинаковый режим на разных дисках — не недостижимость.
        RuleSet([("C:/", "rw"), ("D:/data", "rw"), ("/data", "rw")])
        with self.assertRaises(RuleError):
            RuleSet([("C:/", "rw"), ("C:/data", "rw")])
        with self.assertRaises(RuleError):
            RuleSet([("C:/x", "ro"), ("c:/x/", "rw")])


class ОтказыПриСборке(unittest.TestCase):

    def test_не_абсолютные_и_неполные(self):
        for плохой in ("C:x", "C:", "relative/x", "//srv", "//srv/", "1:/x", "ä:/x"):
            with self.subTest(плохой):
                with self.assertRaises(RuleError):
                    RuleSet([(плохой, "ro")])

    def test_шаблон_в_корне(self):
        for плохой in ("*:/x", "?:/x", "//*/share/x", "//srv/sh*/x"):
            with self.subTest(плохой):
                with self.assertRaises(RuleError):
                    RuleSet([(плохой, "ro")])

    def test_точки_в_сегментах_и_в_корне(self):
        for плохой in ("C:/a/../b", "C:/./a", "//srv/../x", "//../share/x"):
            with self.subTest(плохой):
                with self.assertRaises(RuleError):
                    RuleSet([(плохой, "ro")])

    def test_ненормализованный_путь_при_проверке(self):
        набор = RuleSet([("C:/work", "rw")])
        for плохой in ("C:\\work\\x", "C:/work/../x", "C:/work//x", "work/x", "C:work", "//srv"):
            with self.subTest(плохой):
                with self.assertRaises(RuleError):
                    набор.resolve(плохой)

    def test_unix_как_прежде(self):
        набор = RuleSet([("/w", "rw"), ("/w/agent_*", "hide_and_deny"), ("/w/agent_7", "rw")])
        self.assertEqual(набор.resolve("/w/agent_7/x"), Access.RW)
        self.assertEqual(набор.resolve("/w/agent_1/x"), Access.HIDE)
        self.assertEqual(набор.describe()[0].split()[0], "/w")
        with self.assertRaises(RuleError):
            набор.resolve("/w/agent_7/../agent_1")


class РегистрСлояПоПлатформе(unittest.TestCase):
    """Слой собирает набор по платформе: Windows — без регистра, иначе — с ним."""

    def _режим(self, платформа, путь):
        with mock.patch.object(fs_layer.sys, "platform", платформа):
            слой = RuledCore(ЯдроВиндоус(base="C:/w"),
                             [("C:/Work", "rw"), ("C:/Work/agent_*", "hide_and_deny")])
        return слой._rules.resolve(путь)

    def test_windows_без_регистра_скрытое_не_открыть_сменой_регистра(self):
        self.assertEqual(self._режим("win32", "C:/WORK/AGENT_1/x"), Access.HIDE)
        self.assertEqual(self._режим("win32", "c:/work/x"), Access.RW)

    def test_unix_с_регистром(self):
        self.assertEqual(self._режим("linux", "C:/work/x"), Access.HIDE)
        self.assertEqual(self._режим("linux", "C:/Work/x"), Access.RW)

    def test_явный_fold_побеждает_платформу(self):
        слой = RuledCore(ЯдроВиндоус(base="C:/w"), [("C:/Work", "rw")], fold=True)
        self.assertEqual(слой._rules.resolve("c:/work/x"), Access.RW)


if __name__ == "__main__":
    unittest.main()
