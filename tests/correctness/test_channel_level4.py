# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""УРОВЕНЬ 4: всё вместе. Настоящие процессы, настоящее ядро, настоящий обработчик.

## Что собрано

```
вызывающий процесс
    интерфейс запуска процессов
        ВОРКЕР (отдельный процесс)
            фронтенд файловой системы
                слой правил доступа
                    ЯДРО с каналом
                        канал обратно к вызывающему
                            обработчик
```

Три подставляемые части на разных уровнях, два процесса, кадры двух видов и вложенные запросы
посреди работы. Всё, что ниже, проверено уровнями 1–3: поломка здесь означает, что виновата
**сборка**, а не части.

## ⚠ Пункт 6 существенный при пуле

Воркер один, задачи разные. Если соответствие обработчика и задачи держится на глобальном
состоянии — второй прогон получит чужой обработчик. Проверяется двумя прогонами подряд с
**разными** обработчиками через один воркер.
"""

import os
import sys
import unittest

import typhon_heavy

_КОРЕНЬ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_ЯДРА = os.path.join(_КОРЕНЬ, "facades")
_ФАСАДЫ = os.path.join(_КОРЕНЬ, "tests_unknown")


ДАННЫЕ_ХОЗЯИНА = {
    "/w/photo.png": b"\x89PNG\r\n\x1a\n" + bytes(range(256)) * 40,   # ~10 КиБ, опасные байты
    "/w/notes.txt": "заметки на русском".encode("utf-8"),
    "/w/private/secret.txt": b"CHUZHOE",
}


class Хозяин:
    """Обработчик запросов ядра. Данные лежат у него в памяти.

    ⚠ Договор — между ядром и хозяином, и здесь он воспроизведён по эталонному ядру.
    Библиотека его не знает: для неё это непрозрачные байты.
    """

    def __init__(self, метка=b""):
        self.метка = метка
        self.запросы = []

    def __call__(self, запрос):
        self.запросы.append(запрос)
        if запрос.startswith(b"GET "):
            путь = запрос[4:].decode("utf-8")
            данные = ДАННЫЕ_ХОЗЯИНА.get(путь, b"")
            return self.метка + данные if данные and self.метка else данные
        if запрос.startswith(b"STAT "):
            путь = запрос[5:].decode("utf-8")
            if путь in ДАННЫЕ_ХОЗЯИНА:
                return b"F %d" % len(ДАННЫЕ_ХОЗЯИНА[путь])
            if путь in ("/w", "/w/private"):
                return b"D"
            return b""
        if запрос.startswith(b"LIST "):
            путь = запрос[5:].decode("utf-8")
            основа = путь.rstrip("/") + "/"
            имена = set()
            for п in ДАННЫЕ_ХОЗЯИНА:
                if п.startswith(основа):
                    имена.add(п[len(основа):].split("/")[0])
            return "\n".join(sorted(имена)).encode("utf-8")
        return b""


def настроить():
    typhon_heavy.allow_core_directory(_ЯДРА)
    typhon_heavy.allow_facade_directory(_ФАСАДЫ)


def параметры(скрипт, обработчик, правила=None):
    return typhon_heavy.TyphonHeavyRunParameters(
        source=скрипт,
        serotonin=200 * 10 ** 6,
        values=[typhon_heavy.create("Files", as_="f")],
        facade_module=os.path.join(_ФАСАДЫ, "_fs_facade.py"),
        core_module=os.path.join(_ЯДРА, "channelcore.py"),
        fs_base="/w",
        fs_rules=правила or [["/w", "rw"], ["/w/private", "hide_and_deny"]],
        on_core_request=обработчик,
    )


class СквознойПрогон(unittest.TestCase):
    """Пункт 1: скрипт обращается к ФС, ядро спрашивает хозяина, скрипт получает данные."""

    @classmethod
    def setUpClass(cls):
        настроить()

    def tearDown(self):
        typhon_heavy.api._shutdown()

    def test_скрипт_читает_файл_ИЗ_ПАМЯТИ_ХОЗЯИНА(self):
        # ⚠ Скрипт не знает, откуда взялись файлы. Для него это обычная папка.
        хозяин = Хозяин()
        r = typhon_heavy.run(параметры('len(f.read_bytes("/w/notes.txt"))', хозяин))
        self.assertTrue(r.ok, r.error.message if r.error else "")
        self.assertEqual(r.value, len(ДАННЫЕ_ХОЗЯИНА["/w/notes.txt"]))
        self.assertTrue(any(з.startswith(b"GET") for з in хозяин.запросы))

    def test_байты_доезжают_ЦЕЛЫМИ_через_всю_цепочку(self):
        # PNG-заголовок содержит 0x89, \r\n, 0x1a — те самые байты, что портятся чаще всего.
        хозяин = Хозяин()
        r = typhon_heavy.run(параметры('f.read_bytes("/w/photo.png")', хозяин))
        self.assertTrue(r.ok, r.error.message if r.error else "")
        self.assertEqual(r.value, ДАННЫЕ_ХОЗЯИНА["/w/photo.png"])

    def test_листинг_через_канал(self):
        хозяин = Хозяин()
        r = typhon_heavy.run(параметры('f.listdir("/w")', хозяин))
        self.assertTrue(r.ok, r.error.message if r.error else "")
        self.assertIn("notes.txt", r.value)


class ПравилаРаботаютПоверхКанала(unittest.TestCase):
    """Пункт 2: правила доступа не знают, что за ядром."""

    @classmethod
    def setUpClass(cls):
        настроить()

    def tearDown(self):
        typhon_heavy.api._shutdown()

    def test_скрытая_папка_скрыта_И_ЗДЕСЬ(self):
        # Ядро отдало бы байты — но слой правил до него не дошёл.
        хозяин = Хозяин()
        r = typhon_heavy.run(параметры('f.try_read("/w/private/secret.txt")', хозяин))
        self.assertTrue(r.ok, r.error.message if r.error else "")
        self.assertIn("No such file", r.value)

    def test_ядро_НЕ_СПРАШИВАЛО_про_скрытое(self):
        # ⚠ Существенно: правила отсекают ДО обращения к ядру, и хозяин даже не узнаёт, что
        # скрипт интересовался чужой папкой.
        хозяин = Хозяин()
        typhon_heavy.run(параметры('f.try_read("/w/private/secret.txt")', хозяин))
        for запрос in хозяин.запросы:
            self.assertNotIn(b"private", запрос,
                             "запрос о скрытом пути ушёл хозяину")

    def test_только_чтение_поверх_канала(self):
        хозяин = Хозяин()
        правила = [["/w", "rw"], ["/w/ro", "ro"]]
        r = typhon_heavy.run(параметры('f.try_write("/w/ro/x.txt")', хозяин, правила))
        self.assertTrue(r.ok, r.error.message if r.error else "")
        self.assertIn("read-only", r.value)


class ЗапасИУчёт(unittest.TestCase):
    """Пункты 3 и 4."""

    @classmethod
    def setUpClass(cls):
        настроить()

    def tearDown(self):
        typhon_heavy.api._shutdown()

    def test_запрос_по_каналу_СПИСЫВАЕТ_запас(self):
        # Пункт 4: списывается ДО отправки. Здесь проверяется факт списания сквозь всю
        # цепочку: обмен по каналу дороже обычной операции на порядки.
        хозяин = Хозяин()
        без_чтения = typhon_heavy.run(параметры('1', хозяин))
        с_чтением = typhon_heavy.run(параметры('len(f.read_bytes("/w/notes.txt"))', хозяин))
        self.assertLess(с_чтением.serotonin_remaining, без_чтения.serotonin_remaining)

    def test_перебор_обменов_упирается_в_запас(self):
        # Бесплатного способа дёргать хозяина в цикле нет.
        хозяин = Хозяин()
        скрипт = ("i = 0\n"
                  "while i < 100000:\n"
                  "    f.try_read(\"/w/notes.txt\")\n"
                  "    i = i + 1\n"
                  "i")
        r = typhon_heavy.run(параметры(скрипт, хозяин))
        self.assertFalse(r.ok)


class ДваПрогонаЧерезОдинВоркер(unittest.TestCase):
    """⚠ ПУНКТ 6, существенный при пуле."""

    @classmethod
    def setUpClass(cls):
        настроить()

    def tearDown(self):
        typhon_heavy.api._shutdown()

    def test_РАЗНЫЕ_обработчики_не_путаются(self):
        # Воркер один, задачи разные. Если соответствие держится на глобальном состоянии,
        # второй прогон получит чужой обработчик — и данные приедут не те.
        первый = Хозяин(метка=b"FIRST-")
        второй = Хозяин(метка=b"SECOND-")

        r1 = typhon_heavy.run(параметры('f.read_bytes("/w/notes.txt")', первый))
        r2 = typhon_heavy.run(параметры('f.read_bytes("/w/notes.txt")', второй))

        self.assertTrue(r1.ok and r2.ok)
        self.assertTrue(r1.value.startswith(b"FIRST-"),
                        "первый прогон получил чужие данные")
        self.assertTrue(r2.value.startswith(b"SECOND-"),
                        "второй прогон получил обработчик первого")
        self.assertTrue(первый.запросы and второй.запросы)

    def test_состояние_прошлого_прогона_не_осталось(self):
        # Пункт 5: воркер переиспользован, но следов нет.
        хозяин = Хозяин()
        typhon_heavy.run(параметры('x = f.read_bytes("/w/notes.txt")\n1', хозяин))
        r = typhon_heavy.run(параметры('x', хозяин))
        self.assertFalse(r.ok, "имя из прошлого прогона доступно")

    def test_десять_прогонов_подряд(self):
        # Под нагрузкой: редкие ошибки согласования вылезают на объёме.
        for н in range(10):
            with self.subTest(прогон=н):
                хозяин = Хозяин(метка=b"R%d-" % н)
                r = typhon_heavy.run(параметры('f.read_bytes("/w/notes.txt")', хозяин))
                self.assertTrue(r.ok, r.error.message if r.error else "")
                self.assertTrue(r.value.startswith(b"R%d-" % н))


class СбоиОбработчикаСквозь(unittest.TestCase):
    """Три случая, обработанные явно, — теперь сквозь всю цепочку."""

    @classmethod
    def setUpClass(cls):
        настроить()

    def tearDown(self):
        typhon_heavy.api._shutdown()

    def test_обработчик_бросил_ВОРКЕР_ЖИВ(self):
        def падучий(запрос):
            raise ValueError("storage unavailable")
        r = typhon_heavy.run(параметры('f.try_read("/w/notes.txt")', падучий))
        self.assertTrue(r.ok, "прогон должен продолжиться: упал обработчик, а не скрипт")
        # Причина доехала до скрипта через ошибку файловой операции.
        self.assertNotEqual(r.value, "OK")

    def test_после_сбоя_обработчика_воркер_БЕРЁТ_СЛЕДУЮЩУЮ_задачу(self):
        def падучий(запрос):
            raise RuntimeError("boom")
        typhon_heavy.run(параметры('f.try_read("/w/notes.txt")', падучий))
        хозяин = Хозяин()
        r = typhon_heavy.run(параметры('len(f.read_bytes("/w/notes.txt"))', хозяин))
        self.assertTrue(r.ok, "воркер не пережил сбой обработчика")
        self.assertEqual(r.value, len(ДАННЫЕ_ХОЗЯИНА["/w/notes.txt"]))


if __name__ == "__main__":
    unittest.main()


class АсинхронныйПутьСКаналом(unittest.TestCase):
    """⚠ Написано после того, как я записал этот путь в НЕЗАКРЫТОЕ.

    Уровень 4 гонял синхронный `run`, а обслуживание запросов есть в обоих путях. Асинхронный
    написан так же — но «так же» это не «проверено»: ровно на такой уверенности и жил дефект
    с платой не из того счётчика.
    """

    @classmethod
    def setUpClass(cls):
        настроить()

    def прогнать(self, скрипт, обработчик):
        import asyncio

        async def сценарий():
            п = параметры(скрипт, обработчик)
            r = await typhon_heavy.run_async(
                п.source, п.serotonin, values=п.values, facade_module=п.facade_module,
                core_module=п.core_module, fs_rules=п.fs_rules, fs_base=п.fs_base,
                on_core_request=п.on_core_request)
            await typhon_heavy.aclose()
            return r
        return asyncio.run(сценарий())

    def test_сквозной_прогон_через_run_async(self):
        хозяин = Хозяин()
        r = self.прогнать('len(f.read_bytes("/w/notes.txt"))', хозяин)
        self.assertTrue(r.ok, r.error.message if r.error else "")
        self.assertEqual(r.value, len(ДАННЫЕ_ХОЗЯИНА["/w/notes.txt"]))
        self.assertTrue(хозяин.запросы, "ядро не спросило хозяина")

    def test_байты_целыми_через_асинхронный_путь(self):
        хозяин = Хозяин()
        r = self.прогнать('f.read_bytes("/w/photo.png")', хозяин)
        self.assertTrue(r.ok, r.error.message if r.error else "")
        self.assertEqual(r.value, ДАННЫЕ_ХОЗЯИНА["/w/photo.png"])

    def test_правила_работают_и_здесь(self):
        хозяин = Хозяин()
        r = self.прогнать('f.try_read("/w/private/secret.txt")', хозяин)
        self.assertTrue(r.ok, r.error.message if r.error else "")
        self.assertIn("No such file", r.value)

    def test_обмен_платит_и_здесь(self):
        # ⚠ Тот самый дефект: плата шла из счётчика воркера, а не прогона. В асинхронном пути
        # канал строится тем же воркером, значит проверять надо и тут.
        хозяин = Хозяин()
        без = self.прогнать('1', хозяин)
        с_чтением = self.прогнать('len(f.read_bytes("/w/notes.txt"))', хозяин)
        потрачено = без.serotonin_remaining - с_чтением.serotonin_remaining
        self.assertGreater(потрачено, 4096,
                           "обмен по каналу почти ничего не стоил: %d" % потрачено)


class ПодНагрузкой(unittest.TestCase):
    """Редкие ошибки согласования вылезают на объёме, а не по одному."""

    @classmethod
    def setUpClass(cls):
        настроить()

    def tearDown(self):
        typhon_heavy.api._shutdown()

    def test_сто_обменов_в_одном_прогоне(self):
        хозяин = Хозяин()
        скрипт = ("i = 0\n"
                  "n = 0\n"
                  "while i < 100:\n"
                  "    n = n + len(f.read_bytes(\"/w/notes.txt\"))\n"
                  "    i = i + 1\n"
                  "n")
        r = typhon_heavy.run(параметры(скрипт, хозяин))
        self.assertTrue(r.ok, r.error.message if r.error else "")
        self.assertEqual(r.value, 100 * len(ДАННЫЕ_ХОЗЯИНА["/w/notes.txt"]))
        # Каждое чтение — свои обмены; порядок ответов ни разу не сбился.
        self.assertGreaterEqual(len(хозяин.запросы), 100)

    def test_запрос_на_мегабайт(self):
        # Крупный ответ через кадр: труба отдаёт кусками, и цикл добора обязан собрать всё.
        большой = bytes(range(256)) * 4096          # 1 МиБ
        ДАННЫЕ_ХОЗЯИНА["/w/huge.bin"] = большой
        try:
            хозяин = Хозяин()
            r = typhon_heavy.run(параметры('len(f.read_bytes("/w/huge.bin"))', хозяин))
            self.assertTrue(r.ok, r.error.message if r.error else "")
            self.assertEqual(r.value, 1024 * 1024)
        finally:
            del ДАННЫЕ_ХОЗЯИНА["/w/huge.bin"]

    def test_мегабайт_доезжает_ПОБАЙТОВО(self):
        # Не только длина: на объёме портятся именно отдельные байты.
        образец = bytes(range(256)) * 2048          # 512 КиБ
        ДАННЫЕ_ХОЗЯИНА["/w/pattern.bin"] = образец
        try:
            хозяин = Хозяин()
            r = typhon_heavy.run(параметры('f.read_bytes("/w/pattern.bin")', хозяин))
            self.assertTrue(r.ok, r.error.message if r.error else "")
            self.assertEqual(r.value, образец)
        finally:
            del ДАННЫЕ_ХОЗЯИНА["/w/pattern.bin"]
