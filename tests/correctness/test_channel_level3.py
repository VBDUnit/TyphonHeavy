# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""УРОВЕНЬ 3: ядро с поддельным каналом. Процессов нет.

## Что проверяется

**Ядро правильно пользуется каналом и правильно ведёт себя, когда канал отказал.**

Ядро создано в текущем процессе, канал подменён функцией. Ни труб, ни воркеров — они
проверены на уровнях 1 и 2, и поломка здесь означает, что виновато ядро.

## ⚠ Пункт 1 — главный по производительности

Счётчик вызовов **обязателен**. Чтение файла кусками по 4 КБ не должно давать множества
обращений к каналу: у ядра семь примитивов работают с открытым файлом, и превращая каждый в
обмен, на один файл получишь десятки.

Правильно: один запрос «дай файл целиком», дальше работа в памяти. Счётчик покажет сразу — а
без него это остаётся благим намерением в докстринге.

> Это проверка **эталонного** ядра, которое даётся в поставке. Чужие ядра проверяет их автор
> — но эталон должен показывать, как надо.
"""

import os
import sys
import unittest

_КОРЕНЬ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for _путь in (os.path.join(_КОРЕНЬ, "tests_unknown"), os.path.join(_КОРЕНЬ, "facades")):
    if _путь not in sys.path:
        sys.path.insert(0, _путь)

from channelcore import ChannelCore                              # noqa: E402
from fakes import FakeChannel                                    # noqa: E402
from typhon_heavy.core_channel import ChannelError               # noqa: E402


СОДЕРЖИМОЕ = {
    "/w/big.bin": bytes(range(256)) * 400,          # 100 КиБ
    "/w/small.txt": b"hello",
}


def ответчик(запрос):
    """Хозяин, отвечающий по договору эталонного ядра.

    ⚠ Договор — между ядром и хозяином. Библиотека его не знает; здесь он воспроизведён,
    потому что мы играем обе роли.
    """
    if запрос.startswith(b"GET "):
        путь = запрос[4:].decode("utf-8")
        return СОДЕРЖИМОЕ.get(путь, b"")
    if запрос.startswith(b"STAT "):
        путь = запрос[5:].decode("utf-8")
        if путь in СОДЕРЖИМОЕ:
            return b"F %d" % len(СОДЕРЖИМОЕ[путь])
        if путь == "/w":
            return b"D"
        return b""
    if запрос.startswith(b"LIST "):
        return b"big.bin\nsmall.txt"
    if запрос.startswith(b"PUT "):
        return b"OK"
    return b""


class СчётчикОбменов(unittest.TestCase):
    """⚠ ПУНКТ 1, главный по производительности."""

    def стенд(self):
        канал = FakeChannel(answer=ответчик)
        return ChannelCore(base="/w", channel=канал), канал

    def test_чтение_файла_целиком_ОДИН_обмен(self):
        ядро, канал = self.стенд()
        handle = ядро.open("/w/big.bin", 0)
        буфер = bytearray(4096)
        прочитано = 0
        while True:
            сколько = ядро.readinto(handle, memoryview(буфер))
            if not сколько:
                break
            прочитано += сколько
        ядро.close(handle)

        self.assertEqual(прочитано, 100 * 1024)
        # ⚠ 100 КиБ кусками по 4 КБ — это 25 вызовов readinto. Обмен обязан быть ОДИН.
        self.assertEqual(канал.exchanges, 1,
                         "ядро дёргает канал на каждый кусок: %d обменов на один файл"
                         % канал.exchanges)

    def test_readinto_НЕ_трогает_канал(self):
        # Пункт 2: ядро не зовёт канал там, где может обойтись памятью.
        ядро, канал = self.стенд()
        handle = ядро.open("/w/small.txt", 0)
        было = канал.exchanges
        for _ in range(10):
            ядро.readinto(handle, memoryview(bytearray(2)))
        self.assertEqual(канал.exchanges, было)

    def test_seek_НЕ_трогает_канал(self):
        ядро, канал = self.стенд()
        handle = ядро.open("/w/big.bin", 0)
        было = канал.exchanges
        for позиция in (0, 100, 50000, 99999):
            ядро.seek(handle, позиция, 0)
        self.assertEqual(канал.exchanges, было)

    def test_write_НЕ_трогает_канал(self):
        ядро, канал = self.стенд()
        handle = ядро.open("/w/small.txt", 0)
        было = канал.exchanges
        for _ in range(5):
            ядро.write(handle, b"data")
        self.assertEqual(канал.exchanges, было, "запись дёргает канал на каждый кусок")

    def test_закрытие_ПОСЛЕ_записи_отдаёт_одним_обменом(self):
        ядро, канал = self.стенд()
        handle = ядро.open("/w/small.txt", 0)
        for _ in range(5):
            ядро.write(handle, b"data")
        было = канал.exchanges
        ядро.close(handle)
        self.assertEqual(канал.exchanges, было + 1, "изменённый файл отдаётся не одним обменом")

    def test_закрытие_ПРОЧИТАННОГО_канал_не_трогает(self):
        # Не писали — отдавать нечего, и обмен был бы работой на ровном месте.
        ядро, канал = self.стенд()
        handle = ядро.open("/w/small.txt", 0)
        ядро.readinto(handle, memoryview(bytearray(5)))
        было = канал.exchanges
        ядро.close(handle)
        self.assertEqual(канал.exchanges, было)

    def test_десять_файлов_десять_обменов(self):
        # Линейно по числу файлов, а не по числу кусков.
        ядро, канал = self.стенд()
        for _ in range(10):
            handle = ядро.open("/w/big.bin", 0)
            ядро.readinto(handle, memoryview(bytearray(8192)))
            ядро.close(handle)
        self.assertEqual(канал.exchanges, 10)


class ДанныеДоходятЦелыми(unittest.TestCase):

    def стенд(self):
        канал = FakeChannel(answer=ответчик)
        return ChannelCore(base="/w", channel=канал), канал

    def test_содержимое_совпадает_байт_в_байт(self):
        ядро, _ = self.стенд()
        handle = ядро.open("/w/big.bin", 0)
        собрано = bytearray()
        буфер = bytearray(4096)
        while True:
            сколько = ядро.readinto(handle, memoryview(буфер))
            if not сколько:
                break
            собрано.extend(буфер[:сколько])
        ядро.close(handle)
        self.assertEqual(bytes(собрано), СОДЕРЖИМОЕ["/w/big.bin"])

    def test_seek_и_чтение_с_середины(self):
        ядро, _ = self.стенд()
        handle = ядро.open("/w/big.bin", 0)
        ядро.seek(handle, 1000, 0)
        буфер = bytearray(10)
        ядро.readinto(handle, memoryview(буфер))
        self.assertEqual(bytes(буфер), СОДЕРЖИМОЕ["/w/big.bin"][1000:1010])

    def test_листинг(self):
        ядро, _ = self.стенд()
        self.assertEqual(ядро.listdir("/w"), ["big.bin", "small.txt"])

    def test_stat(self):
        ядро, _ = self.стенд()
        сведения = ядро.stat("/w/small.txt")
        self.assertEqual(сведения["kind"], "file")
        self.assertEqual(сведения["size"], 5)
        self.assertIsNone(ядро.stat("/w/нет.txt"))


class КаналОтказал(unittest.TestCase):
    """Пункты 3–5 раздела 18 ТЗ."""

    def test_канал_НЕ_ПОДКЛЮЧЁН_ядро_говорит_явно(self):
        # Пункт 5: не падает с непонятной ошибкой, а называет причину.
        ядро = ChannelCore(base="/w", channel=None)
        with self.assertRaises(OSError) as поймано:
            ядро.open("/w/small.txt", 0)
        self.assertIn("only over a channel", str(поймано.exception))

    def test_канал_вернул_ОТКАЗ_ядро_отдаёт_ошибку_наверх(self):
        # Пункт 3: не падает и не отдаёт мусор.
        канал = FakeChannel(answer=ответчик)
        канал.fail_with = ChannelError.__new__(ChannelError)
        ядро = ChannelCore(base="/w", channel=канал)
        with self.assertRaises(BaseException):
            ядро.open("/w/small.txt", 0)

    def test_канал_вернул_НЕОЖИДАННЫЕ_байты_ядро_не_рушится(self):
        # Пункт 4. Хозяин ответил не по договору — ядро обязано это пережить.
        for мусор in (b"", b"\x00\xff\x01", b"GARBAGE", bytes(range(256))):
            with self.subTest(мусор=мусор[:8]):
                канал = FakeChannel(answer=lambda з, м=мусор: м)
                ядро = ChannelCore(base="/w", channel=канал)
                handle = ядро.open("/w/x", 0)          # не должно бросить
                ядро.readinto(handle, memoryview(bytearray(4)))
                ядро.close(handle)

    def test_битый_ответ_на_stat_не_рушит_ядро(self):
        # `STAT` ждёт b"F <число>", а получает мусор: разбор обязан устоять.
        for мусор in (b"F", b"F abc", b"X", b"\xff"):
            with self.subTest(мусор=мусор):
                канал = FakeChannel(answer=lambda з, м=мусор: м)
                ядро = ChannelCore(base="/w", channel=канал)
                сведения = ядро.stat("/w/x")
                self.assertTrue(сведения is None or isinstance(сведения, dict))

    def test_битый_листинг_не_рушит_ядро(self):
        канал = FakeChannel(answer=lambda з: b"\xff\xfe\x00")
        ядро = ChannelCore(base="/w", channel=канал)
        имена = ядро.listdir("/w")
        self.assertIsInstance(имена, list)


class ЭталонноеЯдроПоказываетКакНадо(unittest.TestCase):
    """Чужие ядра проверяет их автор, но эталон обязан показывать образец."""

    def test_в_коде_сказано_что_канал_не_трогается(self):
        # Не косметика: следующий, кто будет писать ядро, скопирует этот файл. Пометки в
        # ключевых местах — часть образца, как и сам код.
        import inspect
        исходник = inspect.getsource(ChannelCore)
        for метод in ("readinto", "write", "seek"):
            начало = исходник.index("def %s(" % метод)
            кусок = исходник[начало:начало + 400]
            self.assertIn("КАНАЛ НЕ ТРОГАЕТСЯ", кусок,
                          "у %s нет пометки о том, что канал не трогается" % метод)

    def test_счётчик_обменов_доступен(self):
        # Без него проверка «тянет целиком» невозможна, и требование остаётся благим
        # намерением в докстринге.
        ядро = ChannelCore(base="/w", channel=FakeChannel(answer=ответчик))
        self.assertEqual(ядро.exchanges, 0)
        ядро.open("/w/small.txt", 0)
        self.assertEqual(ядро.exchanges, 1)


if __name__ == "__main__":
    unittest.main()
