# -*- coding: utf-8 -*-
# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)
"""Исключения из запрета ссылок: режим `deny_except` и список папок (0.11.1).

Было: два флажка `deny_symlinks` / `deny_multilink`. На Windows у каждого файла в
`C:/Windows/Fonts` второе имя в `C:/Windows/WinSxS`, и запрет файлов с несколькими именами не
пускал ни одного системного шрифта. Стало: режим `link_mode` (`deny`, `deny_except`, `allow`)
и список папок `link_exceptions`, где при `deny_except` ссылки пускаются ТОЛЬКО на чтение.

Проверки — на живой файловой системе, сквозь фронтенд и слой:

    файл с двумя именами в папке списка читается; вне списка — отказ; запись — отказ и там
    папка в списке, но не открыта правилом — отказ, как раньше
    симлинк в папке списка: цель в разрешённом — читается; вне — отказ; цикл — отказ
    `deny` и `allow` ведут себя как прежние оба флажка `True` и оба `False`
    на Windows путь сравнивается с папкой списка без учёта регистра
"""

import os
import shutil
import sys
import tempfile
import unittest

_ФАСАДЫ = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))), "facades")
if _ФАСАДЫ not in sys.path:
    sys.path.insert(0, _ФАСАДЫ)

import milieu_fs as M                                            # noqa: E402
import fs_layer                                                  # noqa: E402
from fs_layer import RuledCore, _НЕТ_ФАЙЛА                       # noqa: E402
from fs_rules import LinkExceptions, RuleError                   # noqa: E402


def _ссылки_есть():
    каталог = tempfile.mkdtemp()
    try:
        os.symlink(каталог, os.path.join(каталог, "s"))
        open(os.path.join(каталог, "f"), "w").close()
        os.link(os.path.join(каталог, "f"), os.path.join(каталог, "h"))
        return True
    except (OSError, NotImplementedError, AttributeError):
        return False
    finally:
        shutil.rmtree(каталог, ignore_errors=True)


@unittest.skipUnless(_ссылки_есть(), "симлинки и жёсткие ссылки недоступны")
class Шрифты(unittest.TestCase):
    """Раскладка, как у шрифтов: папка с файлами, у которых второе имя лежит снаружи.

        база/
          working/agent_7/работа.txt     rw
          working/agent_1/секрет.txt     hide_and_deny
          fonts/        ro   в списке    a.ttf — второе имя в winsxs/a.ttf; real.ttf — одно
          шрифты_rw/    rw   в списке    h.ttf — второе имя в winsxs/h.ttf
          other_ro/     ro   НЕ в списке o.ttf — второе имя в winsxs/o.ttf; plain.ttf — одно
          winsxs/       правила нет      вторые имена
          спрятано/     правила нет, но В СПИСКЕ    s.ttf — второе имя в winsxs/s.ttf
    """

    режим = "deny_except"

    def setUp(self):
        self.база = tempfile.mkdtemp()
        Б = self.база
        for п in ("working/agent_7", "working/agent_1", "fonts", "шрифты_rw", "other_ro",
                  "winsxs", "спрятано"):
            os.makedirs(os.path.join(Б, п))
        self._файл("working/agent_7/работа.txt", "своё")
        self._файл("working/agent_1/секрет.txt", "ЧУЖОЕ")
        self._файл("fonts/real.ttf", "REAL")
        self._файл("other_ro/plain.ttf", "PLAIN")
        for имя, папка in (("a.ttf", "fonts"), ("h.ttf", "шрифты_rw"), ("o.ttf", "other_ro"),
                           ("s.ttf", "спрятано")):
            self._файл("winsxs/" + имя, "ШРИФТ " + имя)
            os.link(self._п("winsxs/" + имя), self._п(папка + "/" + имя))
        self.К = Б.replace("\\", "/")
        К = self.К
        self.правила = [[К + "/working", "rw"], [К + "/working/agent_*", "hide_and_deny"],
                        [К + "/working/agent_7", "rw"], [К + "/fonts", "ro"],
                        [К + "/шрифты_rw", "rw"], [К + "/other_ro", "ro"]]
        self.список = [К + "/fonts", К + "/шрифты_rw", К + "/спрятано"]
        self.собрать()

    def собрать(self, **флаги):
        параметры = {"link_mode": self.режим}
        if self.режим == "deny_except":
            параметры["link_exceptions"] = self.список
        параметры.update(флаги)
        self.организм = M.Organism(serotonin=200_000_000)
        self.слой = RuledCore(M.DefaultCore(base=self.база), self.правила,
                              serotonin=self.организм, **параметры)
        self.sfs = M.Milieu(organism=self.организм, core=self.слой).sfs

    def tearDown(self):
        shutil.rmtree(self.база, ignore_errors=True)

    def _п(self, относительный):
        return os.path.join(self.база, *относительный.split("/"))

    def _файл(self, относительный, текст):
        with open(self._п(относительный), "w", encoding="utf-8") as f:
            f.write(текст)

    def симлинк(self, цель, где):
        os.symlink(цель, self._п(где))

    def исход(self, действие, *аргументы):
        """`("ok", результат)` или `(тип исключения, текст)`."""
        try:
            return "ok", действие(*аргументы)
        except Exception as e:                                   # noqa: BLE001
            return type(e).__name__, (e.args[1] if len(e.args) > 1 else str(e))

    def читается(self, путь):
        return self.исход(self.sfs.read_bytes, путь)[0] == "ok"


class ЖёсткиеСсылки(Шрифты):

    def test_в_папке_списка_читается(self):
        self.assertEqual(self.sfs.read_bytes("fonts/a.ttf"), "ШРИФТ a.ttf".encode("utf-8"))
        self.assertTrue(self.sfs.exists("fonts/a.ttf"))
        self.assertIn("a.ttf", self.sfs.listdir("fonts"))

    def test_вне_списка_отказ_прежним_текстом(self):
        self.assertEqual(self.исход(self.sfs.read_bytes, "other_ro/o.ttf"),
                         ("PermissionError",
                          "Permission denied: file has more than one name (hard link)"))
        # Файл с одним именем рядом читается: отказ — по ссылке, а не по папке.
        self.assertTrue(self.читается("other_ro/plain.ttf"))

    def test_запись_отказ_даже_в_папке_списка(self):
        # Запись меняет файл и под вторым именем — в `winsxs`, куда правила не пускают.
        for действие, аргументы in (
                (self.sfs.write_bytes, ("шрифты_rw/h.ttf", b"x")),
                (self.sfs.append_bytes, ("шрифты_rw/h.ttf", b"x")),
                (self.sfs.rename, ("шрифты_rw/h.ttf", "шрифты_rw/new.ttf")),
                (self.sfs.remove, ("шрифты_rw/h.ttf",))):
            with self.subTest(действие.__name__):
                вид, текст = self.исход(действие, *аргументы)
                self.assertEqual(вид, "PermissionError")
                self.assertIn("more than one name", текст)
        with open(self._п("winsxs/h.ttf"), encoding="utf-8") as f:
            self.assertEqual(f.read(), "ШРИФТ h.ttf")
        # Читать там же можно.
        self.assertTrue(self.читается("шрифты_rw/h.ttf"))

    def test_открытие_на_чтение_и_запись_разом_отказ(self):
        вид, _ = self.исход(self.слой.open, self.К + "/шрифты_rw/h.ttf",
                            M.OpenFlags.READ | M.OpenFlags.WRITE)
        self.assertEqual(вид, "PermissionError")

    def test_папка_в_списке_но_закрыта_правилом(self):
        # Исключение не даёт доступа само: правила первыми, и `спрятано` скрыто умолчанием.
        self.assertEqual(self.исход(self.sfs.read_bytes, "спрятано/s.ttf"),
                         ("FileNotFoundError", _НЕТ_ФАЙЛА))

    def test_граница_по_сегменту(self):
        # `fonts` в списке не покрывает `fonts_x`.
        К = self.К
        os.makedirs(self._п("fonts_x"))
        os.link(self._п("winsxs/a.ttf"), self._п("fonts_x/a.ttf"))
        self.правила.append([К + "/fonts_x", "ro"])
        self.собрать()
        self.assertIn("more than one name", self.исход(self.sfs.read_bytes, "fonts_x/a.ttf")[1])

    def test_создавать_ссылки_нельзя(self):
        self.assertEqual(self.исход(self.слой.link, self.К + "/fonts/real.ttf",
                                    self.К + "/шрифты_rw/n.ttf")[0], "PermissionError")
        self.assertEqual(self.исход(self.слой.symlink, self.К + "/fonts/real.ttf",
                                    self.К + "/шрифты_rw/n.ttf")[0], "PermissionError")


class Симлинки(Шрифты):

    def test_цель_в_разрешённом_читается(self):
        self.симлинк(self._п("fonts/real.ttf"), "fonts/alias.ttf")
        self.assertEqual(self.sfs.read_bytes("fonts/alias.ttf"), b"REAL")
        # Цель в другой разрешённой папке, не в списке, — тоже: правила её пускают на чтение.
        self.симлинк(self._п("other_ro/plain.ttf"), "fonts/plain.ttf")
        self.assertEqual(self.sfs.read_bytes("fonts/plain.ttf"), b"PLAIN")

    def test_относительная_цель_с_выходом_вверх(self):
        self.симлинк("../other_ro/plain.ttf", "fonts/rel.ttf")
        self.assertEqual(self.sfs.read_bytes("fonts/rel.ttf"), b"PLAIN")

    def test_цель_вне_разрешённого_отказ(self):
        for цель in (self._п("working/agent_1/секрет.txt"), self._п("winsxs/a.ttf"),
                     "../working/agent_1/секрет.txt"):
            with self.subTest(цель):
                if os.path.lexists(self._п("fonts/x.ttf")):
                    os.unlink(self._п("fonts/x.ttf"))
                self.симлинк(цель, "fonts/x.ttf")
                вид, текст = self.исход(self.sfs.read_bytes, "fonts/x.ttf")
                self.assertEqual((вид, текст),
                                 ("PermissionError",
                                  "Permission denied: symbolic links are not allowed"))

    def test_отказ_не_выдаёт_путь_цели(self):
        self.симлинк(self._п("working/agent_1/секрет.txt"), "fonts/x.ttf")
        try:
            self.sfs.read_bytes("fonts/x.ttf")
        except PermissionError as e:
            self.assertNotIn("agent_1", str(e))
        else:
            self.fail("прочиталось")

    def test_нет_цели_отказ_а_не_нет_файла(self):
        # «Нет такого файла» сказало бы, что там, куда правила не пускают, пусто.
        self.симлинк(self._п("working/agent_1/нет.txt"), "fonts/x.ttf")
        self.assertEqual(self.исход(self.sfs.read_bytes, "fonts/x.ttf")[0], "PermissionError")

    def test_цикл_отказ(self):
        self.симлинк(self._п("fonts/l2"), "fonts/l1")
        self.симлинк(self._п("fonts/l1"), "fonts/l2")
        self.assertEqual(self.исход(self.sfs.read_bytes, "fonts/l1")[0], "PermissionError")

    def test_предел_переходов(self):
        # Цепочка ровно в предел проходит, на один длиннее — отказ.
        предел = fs_layer.ПРЕДЕЛ_ПЕРЕХОДОВ
        for н in range(предел + 1):
            self.симлинк(self._п("fonts/c%d" % (н + 1)) if н < предел else
                         self._п("fonts/real.ttf"), "fonts/c%d" % н)
        self.assertEqual(self.sfs.read_bytes("fonts/c1"), b"REAL")
        self.assertEqual(self.исход(self.sfs.read_bytes, "fonts/c0")[0], "PermissionError")

    def test_звено_в_середине_пути(self):
        os.makedirs(self._п("fonts/семейство"))
        self._файл("fonts/семейство/x.ttf", "X")
        self.симлинк(self._п("fonts/семейство"), "fonts/мост")
        self.assertEqual(self.sfs.read_bytes("fonts/мост/x.ttf"), b"X")
        self.симлинк(self._п("working/agent_1"), "fonts/в_чужое")
        self.assertEqual(self.исход(self.sfs.read_bytes, "fonts/в_чужое/секрет.txt")[0],
                         "PermissionError")

    def test_симлинк_в_цели_проверяется_так_же(self):
        # Вторая ссылка лежит в other_ro — не в списке: отказ, хоть цель и разрешена.
        self.симлинк(self._п("other_ro/plain.ttf"), "other_ro/второй.ttf")
        self.симлинк(self._п("other_ro/второй.ttf"), "fonts/первый.ttf")
        try:
            self.sfs.read_bytes("fonts/первый.ttf")
        except PermissionError as e:
            # Отказ называет путь скрипта, а не звено, до которого дошёл переход.
            self.assertIn("первый.ttf", str(e))
            self.assertNotIn("other_ro", str(e))
        else:
            self.fail("прочиталось")
        # В списке — проходит.
        self.симлинк(self._п("fonts/real.ttf"), "fonts/второй.ttf")
        self.симлинк(self._п("fonts/второй.ttf"), "fonts/третий.ttf")
        self.assertEqual(self.sfs.read_bytes("fonts/третий.ttf"), b"REAL")

    def test_жёсткая_ссылка_в_цели_только_если_цель_в_списке(self):
        self.симлинк(self._п("other_ro/o.ttf"), "fonts/на_o.ttf")
        self.assertIn("more than one name", self.исход(self.sfs.read_bytes, "fonts/на_o.ttf")[1])
        self.симлинк(self._п("fonts/a.ttf"), "fonts/на_a.ttf")
        self.assertEqual(self.sfs.read_bytes("fonts/на_a.ttf"), "ШРИФТ a.ttf".encode("utf-8"))

    def test_симлинк_вне_списка_отказ(self):
        self.симлинк(self._п("working/agent_7/работа.txt"), "working/agent_7/ссылка.txt")
        self.assertEqual(self.исход(self.sfs.read_bytes, "working/agent_7/ссылка.txt"),
                         ("PermissionError", "Permission denied: symbolic links are not allowed"))

    def test_запись_через_симлинк_в_списке_отказ(self):
        self.симлинк(self._п("шрифты_rw/h.ttf"), "шрифты_rw/s.ttf")
        os.makedirs(self._п("шрифты_rw/одно"))
        self._файл("шрифты_rw/одно/f.ttf", "F")
        self.симлинк(self._п("шрифты_rw/одно/f.ttf"), "шрифты_rw/на_f.ttf")
        вид, текст = self.исход(self.sfs.write_bytes, "шрифты_rw/на_f.ttf", b"x")
        self.assertEqual((вид, текст),
                         ("PermissionError", "Permission denied: symbolic links are not allowed"))

    def test_ядро_без_readlink_отказ(self):
        self.симлинк(self._п("fonts/real.ttf"), "fonts/alias.ttf")

        class БезReadlink:
            def __init__(self, внутри):
                self._в = внутри

            def __getattr__(self, имя):
                if имя == "readlink":
                    raise AttributeError(имя)
                return getattr(self._в, имя)

        слой = RuledCore(БезReadlink(M.DefaultCore(base=self.база)), self.правила,
                         link_mode="deny_except", link_exceptions=self.список)
        sfs = M.Milieu(core=слой).sfs
        self.assertEqual(self.исход(sfs.read_bytes, "fonts/alias.ttf")[0], "PermissionError")

    def test_журнал_хоста_видит_цель(self):
        self.симлинк(self._п("other_ro/plain.ttf"), "fonts/plain.ttf")
        self.sfs.read_bytes("fonts/plain.ttf")
        прочитано = self.слой.audit.snapshot()["read"]
        self.assertIn(self.К + "/fonts/plain.ttf", прочитано)
        self.assertIn(self.К + "/other_ro/plain.ttf", прочитано)

    def test_переход_платит(self):
        # Каждый переход — ещё одна проверка правил, и чтение через ссылку дороже прямого
        # хотя бы на цену двух проверок (переход и цель).
        self.симлинк(self._п("fonts/real.ttf"), "fonts/alias.ttf")
        до = self.организм.serotonin
        self.sfs.read_bytes("fonts/real.ttf")
        прямо = до - self.организм.serotonin
        до = self.организм.serotonin
        self.sfs.read_bytes("fonts/alias.ttf")
        через = до - self.организм.serotonin
        self.assertGreaterEqual(через - прямо, 2 * fs_layer.ЦЕНА_ПРОВЕРКИ)


class РежимDeny(Шрифты):
    """`deny` — как прежние оба флажка `True`: исключений нет."""

    режим = "deny"

    def test_жёсткая_ссылка_отказ_везде(self):
        self.assertIn("more than one name", self.исход(self.sfs.read_bytes, "fonts/a.ttf")[1])

    def test_симлинк_отказ_везде(self):
        self.симлинк(self._п("fonts/real.ttf"), "fonts/alias.ttf")
        self.assertIn("symbolic link", self.исход(self.sfs.read_bytes, "fonts/alias.ttf")[1])

    def test_тексты_те_же_что_в_deny_except_вне_списка(self):
        # Агент не узнаёт, что список существует: отказ в папке не из списка при
        # `deny_except` — буква в букву отказ при `deny`.
        при_deny = self.исход(self.sfs.read_bytes, "other_ro/o.ttf")
        self.режим = "deny_except"
        self.собрать()
        self.assertEqual(self.исход(self.sfs.read_bytes, "other_ro/o.ttf"), при_deny)

    def test_умолчание_слоя_deny(self):
        слой = RuledCore(M.DefaultCore(base=self.база), self.правила)
        sfs = M.Milieu(core=слой).sfs
        self.assertEqual(self.исход(sfs.read_bytes, "fonts/a.ttf")[0], "PermissionError")


class РежимAllow(Шрифты):
    """`allow` — как прежние оба флажка `False`."""

    режим = "allow"

    def test_ссылки_пускаются(self):
        self.assertEqual(self.sfs.read_bytes("other_ro/o.ttf"), "ШРИФТ o.ttf".encode("utf-8"))
        self.симлинк(self._п("other_ro/plain.ttf"), "working/agent_7/ссылка.txt")
        self.assertEqual(self.sfs.read_bytes("working/agent_7/ссылка.txt"), b"PLAIN")
        self.sfs.write_bytes("шрифты_rw/h.ttf", b"new")
        with open(self._п("winsxs/h.ttf"), "rb") as f:
            self.assertEqual(f.read(), b"new")


@unittest.skipUnless(_ссылки_есть(), "симлинки и жёсткие ссылки недоступны")
class СквозьЗапуск(unittest.TestCase):
    """Режим и список доезжают от `run` до слоя — в текущем процессе и через исполнитель."""

    КОРЕНЬ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

    @classmethod
    def setUpClass(cls):
        import typhon_heavy
        typhon_heavy.allow_core_directory(os.path.join(cls.КОРЕНЬ, "facades"))

    def setUp(self):
        self.база = tempfile.mkdtemp()
        for п in ("fonts", "winsxs", "work"):
            os.makedirs(os.path.join(self.база, п))
        with open(os.path.join(self.база, "winsxs", "a.ttf"), "w") as f:
            f.write("FONT")
        os.link(os.path.join(self.база, "winsxs", "a.ttf"),
                os.path.join(self.база, "fonts", "a.ttf"))
        self.К = self.база.replace("\\", "/")

    def tearDown(self):
        shutil.rmtree(self.база, ignore_errors=True)

    def прогон(self, в_процессе, **ссылки):
        import typhon_heavy
        return typhon_heavy.run(
            "f = open('%s/fonts/a.ttf')\nf.read()" % self.К, 10 ** 7,
            core_module=os.path.join(self.КОРЕНЬ, "facades", "realcore.py"),
            fs_base=self.К + "/work",
            fs_rules=[[self.К + "/work", "rw"], [self.К + "/fonts", "ro"]],
            script_files=True, DANGER_run_in_current_process=в_процессе, **ссылки)

    def test_deny_except_читает_шрифт(self):
        for в_процессе in (True, False):
            with self.subTest(в_процессе=в_процессе):
                r = self.прогон(в_процессе, link_mode="deny_except",
                                link_exceptions=[self.К + "/fonts"])
                self.assertTrue(r.ok, r.error and (r.error.message, r.error.debug))
                self.assertEqual(r.value, "FONT")

    def test_умолчание_и_чужой_список_отказ(self):
        for в_процессе in (True, False):
            for ссылки in ({}, {"link_mode": "deny_except",
                                "link_exceptions": [self.К + "/work"]}):
                with self.subTest(в_процессе=в_процессе, ссылки=ссылки):
                    r = self.прогон(в_процессе, **ссылки)
                    self.assertFalse(r.ok)
                    self.assertIn("more than one name", r.error.message)

    def test_allow_читает(self):
        r = self.прогон(False, link_mode="allow")
        self.assertTrue(r.ok, r.error and (r.error.message, r.error.debug))

    def test_плохой_путь_списка_ошибка_настройки_хоста(self):
        from typhon_heavy.errors import ErrorKind
        r = self.прогон(False, link_mode="deny_except", link_exceptions=["fonts"])
        self.assertFalse(r.ok)
        self.assertEqual(r.error.kind, ErrorKind.HOST_SETUP)
        self.assertIn("папка-исключение", r.error.debug)

    def test_проверки_параметров(self):
        import typhon_heavy
        параметры = dict(core_module=os.path.join(self.КОРЕНЬ, "facades", "realcore.py"),
                         fs_base=self.К, fs_rules=[[self.К, "rw"]], serotonin=10 ** 6)
        # Без ссылок объект собирается: отказы ниже — именно за ссылки.
        typhon_heavy.TyphonHeavyRunParameters(source="1", **параметры)
        for плохие in ({"link_mode": "нет"}, {"link_mode": True},
                       {"link_exceptions": [self.К]},
                       {"link_mode": "allow", "link_exceptions": [self.К]},
                       {"link_mode": "deny_except", "link_exceptions": self.К},
                       {"link_mode": "deny_except", "link_exceptions": [""]}):
            with self.subTest(плохие=плохие), self.assertRaises(ValueError):
                typhon_heavy.TyphonHeavyRunParameters(source="1", **параметры, **плохие)
        with self.assertRaises(ValueError):
            typhon_heavy.TyphonHeavyRunParameters(source="1", serotonin=10 ** 6,
                                                  link_mode="allow")
        объект = typhon_heavy.TyphonHeavyRunParameters(
            source="1", link_mode="deny_except", link_exceptions=[self.К], **параметры)
        self.assertEqual(объект.link_exceptions, (self.К,))
        self.assertIn("link_mode='deny_except'", repr(объект))


class КадрИсполнителю(unittest.TestCase):
    """Кадр — периметр: режим и список проверяются на приёме, как остальные параметры."""

    def test_принимает_законное(self):
        from typhon_heavy.pool import message
        message._проверить_параметры({"link_mode": "deny_except",
                                      "link_exceptions": ["/usr/share/fonts"]})
        message._проверить_параметры({"link_mode": "allow"})

    def test_отвергает_порченое(self):
        from typhon_heavy.errors import TyphonError
        from typhon_heavy.pool import message
        for плохое in ({"link_mode": "всё"}, {"link_mode": True}, {"link_mode": ["deny"]},
                       {"link_exceptions": "/fonts"}, {"link_exceptions": [1]},
                       {"link_exceptions": [""]}, {"link_exceptions": ["/f"] * 129},
                       {"link_exceptions": ["/" + "a" * 5000]},
                       {"deny_symlinks": True}):
            with self.subTest(плохое=str(плохое)[:60]), self.assertRaises(TyphonError):
                message._проверить_параметры(плохое)

    def test_умолчание_едет_прежним_кадром(self):
        # Режим `deny` и пустой список в кадр не попадают: исполнитель собирает слой прежним
        # вызовом, а слой из старой поставки рядом с ядром не спотыкается о новые имена.
        import typhon_heavy
        from typhon_heavy import api
        ядра = os.path.join(СквозьЗапуск.КОРЕНЬ, "facades")
        typhon_heavy.allow_core_directory(ядра)
        ядро = os.path.join(ядра, "realcore.py")
        for режим, список in (("deny", None), ("deny", [])):
            параметры = api._собрать_параметры_фс(ядро, [["/w", "rw"]], "/w", режим, список)
            self.assertEqual(sorted(параметры), ["core_module", "fs_base", "fs_rules"])
        параметры = api._собрать_параметры_фс(ядро, [["/w", "rw"]], "/w", "deny_except",
                                              ("/f",))
        self.assertEqual((параметры["link_mode"], параметры["link_exceptions"]),
                         ("deny_except", ["/f"]))


class СборкаСлоя(unittest.TestCase):
    """Ошибки настройки — при сборке, а не молча."""

    ПРАВИЛА = [["/w", "rw"]]

    def собрать(self, **флаги):
        return RuledCore(M.DefaultCore(base="/w"), self.ПРАВИЛА, **флаги)

    def test_неизвестный_режим(self):
        with self.assertRaises(ValueError):
            self.собрать(link_mode="deny_all")
        with self.assertRaises(ValueError):
            self.собрать(link_mode=True)

    def test_список_без_deny_except(self):
        # Молча не действующий список — хост уверен, что шрифты читаются по исключению.
        for режим in ("deny", "allow"):
            with self.subTest(режим), self.assertRaises(ValueError):
                self.собрать(link_mode=режим, link_exceptions=["/fonts"])

    def test_пустой_список_при_deny_except_законен(self):
        self.собрать(link_mode="deny_except", link_exceptions=[])

    def test_путь_списка_абсолютный_и_без_шаблона(self):
        for плохой in ("fonts", "/fonts/*", "/a/../b", "C:fonts", ""):
            with self.subTest(плохой), self.assertRaises(RuleError):
                self.собрать(link_mode="deny_except", link_exceptions=[плохой])
        with self.assertRaises(RuleError):
            self.собрать(link_mode="deny_except", link_exceptions="/fonts")

    def test_старых_флажков_нет(self):
        with self.assertRaises(TypeError):
            self.собрать(deny_symlinks=False)


class СравнениеКакУПравил(unittest.TestCase):
    """Список сравнивает пути тем же способом, что правила."""

    def test_windows_без_регистра(self):
        список = LinkExceptions(["C:/Windows/Fonts"], fold=True)
        for путь in ("C:/Windows/Fonts", "C:/WINDOWS/fonts/arial.ttf", "c:/windows/Fonts/a/b"):
            with self.subTest(путь):
                self.assertTrue(список.covers(путь))
        for путь in ("C:/Windows/Fonts2/a", "D:/Windows/Fonts/a", "/Windows/Fonts/a"):
            with self.subTest(путь):
                self.assertFalse(список.covers(путь))

    def test_unix_с_регистром(self):
        список = LinkExceptions(["/usr/share/fonts"], fold=False)
        self.assertTrue(список.covers("/usr/share/fonts/truetype/a.ttf"))
        self.assertFalse(список.covers("/usr/share/Fonts/a.ttf"))

    def test_сетевой_корень(self):
        список = LinkExceptions(["//srv/share/fonts"], fold=True)
        self.assertTrue(список.covers("//SRV/Share/fonts/a.ttf"))
        self.assertFalse(список.covers("//srv/other/fonts/a.ttf"))

    def test_слой_берёт_регистр_у_правил(self):
        class ЯдроВиндоус(M.DefaultCore):
            _WIN = True

            def lstat(self, path):
                return {"kind": "file", "nlink": 2}

            def open(self, path, flags):
                return "дошло"

        слой = RuledCore(ЯдроВиндоус(base="C:/w"), [("C:/Windows/Fonts", "ro")], fold=True,
                         link_mode="deny_except", link_exceptions=["C:/Windows/Fonts"])
        for путь in ("C:/Windows/Fonts/a.ttf", "c:\\windows\\fonts\\a.ttf",
                     "C:/WINDOWS/FONTS/A.TTF"):
            with self.subTest(путь):
                self.assertEqual(слой.open(слой.normalize(путь), M.OpenFlags.READ), "дошло")
        # Вне списка — тот же файл с двумя именами получает отказ.
        слой = RuledCore(ЯдроВиндоус(base="C:/w"), [("C:/Windows/Fonts", "ro")], fold=True,
                         link_mode="deny_except", link_exceptions=["C:/Windows/Other"])
        with self.assertRaises(PermissionError):
            слой.open(слой.normalize("c:/windows/fonts/a.ttf"), M.OpenFlags.READ)


if __name__ == "__main__":
    unittest.main()
