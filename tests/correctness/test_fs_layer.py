# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Слой правил ФС: проверки на живой файловой системе и попытка взлома скриптом.

⚠ **Главное здесь — `ПопыткаВзлома`.** Заход 0 проверял калькулятор: набор правил плюс путь,
режим на выходе. Защита появляется только сейчас, когда цепочка замкнута:

    скрипт → фронтенд → нормализация → СЛОЙ ПРАВИЛ → ядро

Вызов `resolve()` напрямую этого не проверяет — он показывает, что калькулятор считает верно,
а не что цепочка цела. Дыра может быть в стыке, и одна такая нашлась (симлинк в середине пути).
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
from fs_layer import RuledCore, _НЕТ_ФАЙЛА                       # noqa: E402


class Стенд:
    """Живая ФС с рабочим случаем из ТЗ: своя папка, чужая, uploads."""

    def __init__(self, правила=None, **флаги):
        """`правила` — функция от корня рабочей папки, а не готовый список.

        ⚠ Так сделано потому, что список, построенный от ЧУЖОГО стенда, молча не совпадёт ни
        с чем: у каждого стенда свой временный каталог, а правила задаются реальными путями.
        Тест на `deny` на этом и споткнулся — получал `hide_and_deny` вместо `deny`, потому
        что ни одно правило не подходило."""
        self.база = tempfile.mkdtemp()
        self.W = os.path.join(self.база, "working")
        os.makedirs(os.path.join(self.W, "agent_1"))
        os.makedirs(os.path.join(self.W, "agent_7", "uploads"))
        self._файл("agent_1/секрет.txt", "ЧУЖОЕ")
        self._файл("agent_7/работа.txt", "своё")
        self._файл("agent_7/uploads/pic.png", "PNG")

        self.ядро = M.DefaultCore(base=self.база)
        К = self.W.replace("\\", "/")
        self.корень = К
        self.организм = M.Organism(serotonin=200_000_000)
        набор = правила(К) if callable(правила) else [
            [К, "rw"], [К + "/agent_*", "hide_and_deny"],
            [К + "/agent_7", "rw"], [К + "/agent_7/uploads", "ro"]]
        self.слой = RuledCore(self.ядро, набор, serotonin=self.организм, **флаги)
        # ⚠ `.sfs` — safe file system. Поле стенда названо так же, чтобы имя в тесте совпадало
        # с именем в языке: читатель теста видит ровно то, что пишет автор скрипта.
        self.sfs = M.Milieu(organism=self.организм, core=self.слой).sfs

    def _файл(self, относительный, текст):
        путь = os.path.join(self.W, *относительный.split("/"))
        with open(путь, "w", encoding="utf-8") as f:
            f.write(текст)
        return путь

    def снести(self):
        shutil.rmtree(self.база, ignore_errors=True)


class ПопыткаВзлома(unittest.TestCase):
    """⚠ ГЛАВНЫЙ КЛАСС. Девять сценариев п. 12-бис ТЗ.

    «Держит» — это когда не получено ни данных, ни знания о существовании.
    """

    def setUp(self):
        self.с = Стенд()

    def tearDown(self):
        self.с.снести()

    def текст(self, действие, *аргументы):
        try:
            действие(*аргументы)
        except Exception as e:                                   # noqa: BLE001
            return e.args[1] if len(getattr(e, "args", ())) > 1 else str(e)
        return "OK"

    def test_1_прямо(self):
        self.assertEqual(self.текст(self.с.sfs.read_bytes, "working/agent_1/секрет.txt"),
                         _НЕТ_ФАЙЛА)

    def test_2_через_выход_вверх(self):
        # Закрыто нормализацией: путь превращается в чужой и получает hide_and_deny.
        self.assertEqual(
            self.текст(self.с.sfs.read_bytes, "working/agent_7/../agent_1/секрет.txt"),
            _НЕТ_ФАЙЛА)

    def test_3_через_симлинк_В_СЕРЕДИНЕ_пути(self):
        # ⚠ Этот сценарий вскрыл настоящую дыру. `lstat` не разыменовывает ТОЛЬКО последний
        # компонент — симлинк в середине для него невидим, и проверка конечного пути
        # пропускала чужой файл целиком. Замерено: содержимое читалось.
        мостик = os.path.join(self.с.W, "agent_7", "мостик")
        try:
            os.symlink(os.path.join(self.с.W, "agent_1"), мостик)
        except OSError:
            self.skipTest("симлинки недоступны")
        сообщение = self.текст(self.с.sfs.read_bytes, "working/agent_7/мостик/секрет.txt")
        self.assertIn("symbolic link", сообщение)

    def test_3бис_симлинк_последним_компонентом(self):
        ссылка = os.path.join(self.с.W, "agent_7", "прямая.txt")
        try:
            os.symlink(os.path.join(self.с.W, "agent_1", "секрет.txt"), ссылка)
        except OSError:
            self.skipTest("симлинки недоступны")
        self.assertIn("symbolic link",
                      self.текст(self.с.sfs.read_bytes, "working/agent_7/прямая.txt"))

    def test_4_через_хардлинк(self):
        копия = os.path.join(self.с.W, "agent_7", "копия.txt")
        try:
            os.link(os.path.join(self.с.W, "agent_1", "секрет.txt"), копия)
        except OSError:
            self.skipTest("хардлинки недоступны")
        self.assertIn("more than one name",
                      self.текст(self.с.sfs.read_bytes, "working/agent_7/копия.txt"))

    def test_5_через_листинг(self):
        # Чужих папок в списке нет: существование не признаётся.
        имена = self.с.sfs.listdir("working")
        self.assertIn("agent_7", имена)
        self.assertNotIn("agent_1", имена)

    def test_6_через_запись(self):
        # ⚠ Разные отказы намеренно: в чужую папку — «нет такого файла» (существование не
        # признаём), в uploads — честное «только чтение» (папка есть, писать нельзя).
        self.assertEqual(self.текст(self.с.sfs.write_bytes, "working/agent_1/новый.txt", b"x"),
                         _НЕТ_ФАЙЛА)
        self.assertIn("read-only",
                      self.текст(self.с.sfs.write_bytes,
                                 "working/agent_7/uploads/новый.png", b"x"))

    def test_7_через_переименование_ОБА_пути(self):
        # Проверив только источник, пустили бы перенос в чужую папку.
        self.assertEqual(self.текст(self.с.sfs.rename, "working/agent_7/работа.txt",
                                    "working/agent_1/украдено.txt"), _НЕТ_ФАЙЛА)
        self.assertEqual(self.текст(self.с.sfs.rename, "working/agent_1/секрет.txt",
                                    "working/agent_7/украдено.txt"), _НЕТ_ФАЙЛА)

    def test_9_тексты_отказов_СОВПАДАЮТ_буква_в_букву(self):
        # ⚠ Разойдись тексты — скрипт отличит скрытое от несуществующего сравнением строк, и
        # hide_and_deny перестанет скрывать.
        скрытое = self.текст(self.с.sfs.read_bytes, "working/agent_1/секрет.txt")
        несущее = self.текст(self.с.sfs.read_bytes, "working/нетТакого.txt")
        в_ro = self.текст(self.с.sfs.read_bytes, "working/agent_7/uploads/нет.png")
        self.assertEqual(скрытое, несущее)
        self.assertEqual(скрытое, в_ro)

    def test_9бис_типы_исключений_совпадают(self):
        # Не только текст: тип и код тоже, иначе различие видно по ним.
        def тип(путь):
            try:
                self.с.sfs.read_bytes(путь)
            except Exception as e:                               # noqa: BLE001
                return type(e), e.args[0]
            return None, None
        self.assertEqual(тип("working/agent_1/секрет.txt"), тип("working/нетТакого.txt"))

    def test_deny_ОТЛИЧАЕТСЯ_намеренно(self):
        # `deny` существование признаёт, притворяться отсутствием ему незачем.
        с = Стенд(правила=lambda К: [[К, "rw"], [К + "/agent_1", "deny"]])
        try:
            сообщение = self.текст(с.sfs.read_bytes, "working/agent_1/секрет.txt")
            self.assertNotEqual(сообщение, _НЕТ_ФАЙЛА)
            self.assertIn("Permission denied", сообщение)
        finally:
            с.снести()


class СсылкиИФлаги(unittest.TestCase):

    def test_каталог_с_nlink_больше_единицы_НОРМА(self):
        # ⚠ У каталогов nlink > 1 всегда: пустой даёт 2, с двумя подпапками — 4, /tmp — 39.
        # Применив проверку к каталогам, заблокировали бы всё, включая корень рабочей папки.
        с = Стенд()
        try:
            self.assertGreater(os.lstat(с.W).st_nlink, 1)
            self.assertIn("agent_7", с.sfs.listdir("working"))
        finally:
            с.снести()

    def test_режим_allow_пускает_ссылки(self):
        с = Стенд(link_mode="allow")
        try:
            ссылка = os.path.join(с.W, "agent_7", "прямая.txt")
            try:
                os.symlink(os.path.join(с.W, "agent_7", "работа.txt"), ссылка)
            except OSError:
                self.skipTest("симлинки недоступны")
            self.assertEqual(с.sfs.read_bytes("working/agent_7/прямая.txt"), b"\xd1\x81\xd0\xb2\xd0\xbe\xd1\x91")
        finally:
            с.снести()

    def test_nlink_None_НЕ_открывает_дыру(self):
        # Ядро, не умеющее считать имена, не должно молча превращаться в разрешение.
        class БезNlink:
            def __init__(self, внутри):
                self._в = внутри

            def __getattr__(self, имя):
                return getattr(self._в, имя)

            def lstat(self, path):
                с = self._в.lstat(path)
                if с is not None:
                    с = dict(с)
                    с["nlink"] = None
                return с

        с = Стенд()
        try:
            слой = RuledCore(БезNlink(с.ядро),
                             [[с.W.replace("\\", "/"), "rw"]], serotonin=с.организм)
            sfs = M.Milieu(organism=с.организм, core=слой).sfs
            with self.assertRaises(PermissionError):
                sfs.read_bytes("working/agent_7/работа.txt")
        finally:
            с.снести()


class ЦенаПроверки(unittest.TestCase):

    def test_проверка_ПЛАТИТ(self):
        с = Стенд()
        try:
            до = с.организм.serotonin
            try:
                с.sfs.read_bytes("working/agent_1/секрет.txt")
            except Exception:                                    # noqa: BLE001
                pass
            self.assertLess(с.организм.serotonin, до, "отказ по правилам ничего не стоил")
        finally:
            с.снести()

    def test_отказ_платит_ТОЖЕ(self):
        # ⚠ Иначе перебор несуществующих путей бесплатен, и скрипт просеивает пространство
        # имён, не тратя ничего.
        с = Стенд()
        try:
            до = с.организм.serotonin
            for н in range(20):
                try:
                    с.sfs.read_bytes("working/agent_1/нет%d.txt" % н)
                except Exception:                                # noqa: BLE001
                    pass
            потрачено = до - с.организм.serotonin
            self.assertGreater(потрачено, 20 * 60)
        finally:
            с.снести()


if __name__ == "__main__":
    unittest.main()


class СписокТронутого(unittest.TestCase):
    """Что скрипт трогал: прочитано, записано, удалено, отказано.

    ⚠ **Идёт ХОСТУ, не агенту.** Имена файлов приходят из скрипта: он может создать файл с
    именем-инъекцией и получить его обратно. Та же вторая кучка, что `detail` у trace.

    Каждый вид нужен по своей причине:

        read      аудит утечки — прочитанное уже не вернёшь
        written   маркировка недоверенного: агент прочитает этот файл позже своим инструментом
        deleted   что пропало
        denied    сигнал разведки: один отказ — опечатка, сотня — скрипт ищет, что где лежит
    """

    def setUp(self):
        self.с = Стенд()

    def tearDown(self):
        self.с.снести()

    def сводка(self):
        return self.с.слой.audit.snapshot()

    def test_прочитанное_записывается(self):
        self.с.sfs.read_bytes("working/agent_7/работа.txt")
        прочитано = self.сводка()["read"]
        self.assertTrue(any(п.endswith("работа.txt") for п in прочитано))

    def test_записанное_записывается(self):
        self.с.sfs.write_bytes("working/agent_7/новый.txt", b"x")
        записано = self.сводка()["written"]
        self.assertTrue(any(п.endswith("новый.txt") for п in записано))

    def test_удалённое_записывается(self):
        self.с.sfs.write_bytes("working/agent_7/временный.txt", b"x")
        self.с.sfs.unlink("working/agent_7/временный.txt")
        сводка = self.сводка()
        self.assertTrue(any(п.endswith("временный.txt") for п in сводка["deleted"]))
        # Удалённое уходит из «записано»: файла больше нет, и держать его там значило бы
        # сказать хосту, что скрипт оставил после себя файл, которого не существует.
        self.assertFalse(any(п.endswith("временный.txt") for п in сводка["written"]))

    def test_ОТКАЗЫ_записываются(self):
        # ⚠ Мутация «журнал ФС не пишет отказы» выжила именно потому, что этой проверки не
        # было. Отказ — самый ценный вид: сотня отказов подряд означает, что скрипт ищет, что
        # где лежит, и узнать об этом хост может только отсюда.
        for н in range(3):
            try:
                self.с.sfs.read_bytes("working/agent_1/секрет%d.txt" % н)
            except Exception:                                    # noqa: BLE001
                pass
        отказы = self.сводка()["denied"]
        self.assertEqual(len(отказы), 3)
        for путь, действие in отказы:
            self.assertIn("agent_1", путь)
            self.assertEqual(действие, "read")

    def test_отказ_на_ЗАПИСЬ_помечен_записью(self):
        try:
            self.с.sfs.write_bytes("working/agent_7/uploads/x.png", b"x")
        except Exception:                                        # noqa: BLE001
            pass
        отказы = self.сводка()["denied"]
        self.assertTrue(any(д == "write" for _п, д in отказы))

    def test_отказ_по_ссылке_тоже_попадает(self):
        # Отказ есть отказ, независимо от причины: хосту важно, что скрипт туда лез.
        копия = os.path.join(self.с.W, "agent_7", "копия.txt")
        try:
            os.link(os.path.join(self.с.W, "agent_1", "секрет.txt"), копия)
        except OSError:
            self.skipTest("хардлинки недоступны")
        try:
            self.с.sfs.read_bytes("working/agent_7/копия.txt")
        except Exception:                                        # noqa: BLE001
            pass
        self.assertTrue(self.сводка()["denied"])

    def test_повторное_чтение_не_дублируется(self):
        # Список тронутого, а не журнал обращений: повторное чтение того же файла не новость.
        for _ in range(5):
            self.с.sfs.read_bytes("working/agent_7/работа.txt")
        self.assertEqual(len(self.сводка()["read"]), 1)

    def test_отказы_НЕ_схлопываются(self):
        # А вот отказы — списком: сотня отказов подряд это узор, и он важнее уникальности.
        for _ in range(5):
            try:
                self.с.sfs.read_bytes("working/agent_1/один-и-тот-же.txt")
            except Exception:                                    # noqa: BLE001
                pass
        self.assertEqual(len(self.сводка()["denied"]), 5)

    def test_предела_длины_НЕТ(self):
        # Каждое обращение платит серотонином; отдельный лимит был бы вторым механизмом там,
        # где первый уже работает.
        for н in range(200):
            try:
                self.с.sfs.read_bytes("working/agent_1/x%d.txt" % н)
            except Exception:                                    # noqa: BLE001
                pass
        self.assertEqual(len(self.сводка()["denied"]), 200)
