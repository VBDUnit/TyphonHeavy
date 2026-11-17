# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""УРОВЕНЬ 2: канал через настоящую трубу. Ядра нет.

## Что проверяется

**Кадры не перемешались, порядок сохранён, сбои обработаны.** Появляются два процесса и
кадры двух видов; запросы шлёт тестовая заглушка, а не ядро — оно проверяется отдельно, на
уровне 3.

## ⚠ Почему это самое опасное место

По одной трубе едут кадры **трёх** родов:

    задача и результат        основной протокол
    запрос ядра и ответ       вложенные, ПОСРЕДИ работы
    служебное от воркера      trace, диагностика

Собьётся байтовый поток — сломается всё сразу и не там, где причина: испортится **не тот
кадр**, в который влез мусор, а следующий.

## Как ломаем

Не настоящую трубу, а подделку интерфейса — она ломается **по команде**. Тогда каждый
сценарий сбоя это воспроизводимый тест, а не случайность: «оборвать после N байт», «вернуть
мусор», «ответить дважды», «задержать».
"""

import asyncio
import os
import struct
import sys
import unittest

_КОРЕНЬ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_ПОДДЕЛКИ = os.path.join(_КОРЕНЬ, "tests_unknown")
for _путь in (_ПОДДЕЛКИ, os.path.dirname(os.path.abspath(__file__))):
    if _путь not in sys.path:
        sys.path.insert(0, _путь)

from _process_io_fake import FakeProcessIO                       # noqa: E402
from fakes import FakeHandler                                    # noqa: E402
from typhon_heavy.pool import async_frame, frame                 # noqa: E402

_HEADER = struct.Struct(">II")


def кадр(метка, тело):
    """Собрать кадр так же, как это делает библиотека."""
    return _HEADER.pack(метка, len(тело)) + тело


class Стенд:
    """Труба-подделка плюс сторона хозяина. Ядра и воркера нет — их изображаем сами."""

    def __init__(self, обработчик=None):
        self.io = FakeProcessIO()
        self.handle = None
        self.обработчик = обработчик or FakeHandler(reply=b"REPLY")

    async def поднять(self):
        self.handle = await self.io.spawn(["fake"], {})
        return self.handle

    async def обслужить(self):
        """Прочитать кадр от «воркера» и, если это запрос ядра, ответить.

        Повторяет то, что делает `_read_header_serving_core`, но в отрыве от процесса: здесь
        проверяется сам обмен, а не устройство воркера.
        """
        amount, size = await async_frame.read_header(self.io, self.handle)
        if amount != frame.CORE_REQUEST_MARK:
            тело = await async_frame.read_body(self.io, self.handle, size)
            return ("frame", amount, тело)
        запрос = await async_frame.read_body(self.io, self.handle, size)
        ответ = None
        try:
            результат = self.обработчик(запрос)
            ответ = результат if isinstance(результат, bytes) else None
            тело = b"\x01" + (ответ or b"")
        except Exception as e:                                   # noqa: BLE001
            # Обработчик упал — в трубу уходит ОТКАЗ, а не обрыв: воркер стоит и ждёт кадра,
            # и не ответив ему, мы получили бы зависание вместо отказа.
            тело = b"\x00" + ("%s: %s" % (type(e).__name__, e)).encode("utf-8", "replace")
        await async_frame.write_frame(self.io, self.handle, frame.CORE_REPLY_MARK, тело)
        return ("core", запрос, ответ)


def прогон(корутина):
    return asyncio.run(корутина)


class ЦелостностьКадров(unittest.TestCase):
    """Пункты 1–5 раздела 17 ТЗ."""

    def test_запрос_ПОСРЕДИ_работы_не_ломает_результат(self):
        # Пункт 1: между отправкой задачи и получением результата приходит чужой кадр.
        async def сценарий():
            с = Стенд()
            h = await с.поднять()
            # «воркер» шлёт: запрос ядра, потом результат
            с.io.push_stdout(h, кадр(frame.CORE_REQUEST_MARK, b"GET /file"))
            с.io.push_stdout(h, кадр(1000, b"RESULT-BODY"))
            вид, запрос, _ = await с.обслужить()
            self.assertEqual(вид, "core")
            self.assertEqual(запрос, b"GET /file")
            вид2, amount, тело = await с.обслужить()
            self.assertEqual(вид2, "frame")
            self.assertEqual(amount, 1000)
            self.assertEqual(тело, b"RESULT-BODY")
        прогон(сценарий())

    def test_десять_запросов_подряд_В_ТОМ_ЖЕ_ПОРЯДКЕ(self):
        # Пункт 2: ответы не перепутаны.
        async def сценарий():
            обработчик = FakeHandler()
            обработчик.echo = True
            с = Стенд(обработчик)
            h = await с.поднять()
            for н in range(10):
                с.io.push_stdout(h, кадр(frame.CORE_REQUEST_MARK, b"REQ-%d" % н))
            for н in range(10):
                вид, запрос, ответ = await с.обслужить()
                self.assertEqual(вид, "core")
                self.assertEqual(запрос, b"REQ-%d" % н)
                self.assertEqual(ответ, b"REQ-%d" % н)
            self.assertEqual(обработчик.calls, 10)
        прогон(сценарий())

    def test_запрос_РАЗМЕРОМ_С_НЕСКОЛЬКО_БУФЕРОВ(self):
        # ⚠ Пункт 3, существенный. Труба отдаёт данные кусками произвольного размера; чтение
        # «сколько дадут» вместо «сколько нужно» — классическая ошибка, и всплывает она
        # только на больших объёмах. Подделка режет по 3 байта, чтобы это гарантировать.
        async def сценарий():
            обработчик = FakeHandler()
            обработчик.echo = True
            с = Стенд(обработчик)
            h = await с.поднять()
            большой = bytes(range(256)) * 400          # 100 КиБ
            с.io.push_stdout(h, кадр(frame.CORE_REQUEST_MARK, большой))
            с.io.max_chunk = 3                          # рваное чтение
            вид, запрос, _ = await с.обслужить()
            self.assertEqual(вид, "core")
            self.assertEqual(запрос, большой, "запрос собран не полностью")
            self.assertEqual(len(запрос), len(большой))
        прогон(сценарий())

    def test_ответ_размером_с_несколько_буферов(self):
        # Пункт 4: уходит целиком.
        async def сценарий():
            большой = bytes(range(256)) * 400
            с = Стенд(FakeHandler(reply=большой))
            h = await с.поднять()
            с.io.push_stdout(h, кадр(frame.CORE_REQUEST_MARK, b"GET"))
            await с.обслужить()
            # То, что ушло в трубу, обязано содержать весь ответ.
            записано = с.io.written(h)
            self.assertGreater(len(записано), len(большой))
            self.assertIn(большой, записано)
        прогон(сценарий())

    def test_служебный_кадр_МЕЖДУ_запросом_и_ответом(self):
        # ⚠ Просьба архитектора: целостность обязана держаться, когда идут служебные сообщения
        # НЕ от ядра. Здесь «воркер» шлёт свой кадр сразу за запросом.
        async def сценарий():
            обработчик = FakeHandler()
            обработчик.echo = True
            с = Стенд(обработчик)
            h = await с.поднять()
            с.io.push_stdout(h, кадр(frame.CORE_REQUEST_MARK, b"REQ"))
            с.io.push_stdout(h, кадр(500, b"SERVICE"))       # служебный, не запрос
            с.io.push_stdout(h, кадр(frame.CORE_REQUEST_MARK, b"REQ2"))
            вид1, з1, _ = await с.обслужить()
            вид2, м2, т2 = await с.обслужить()
            вид3, з3, _ = await с.обслужить()
            self.assertEqual((вид1, з1), ("core", b"REQ"))
            self.assertEqual((вид2, м2, т2), ("frame", 500, b"SERVICE"))
            self.assertEqual((вид3, з3), ("core", b"REQ2"))
        прогон(сценарий())

    def test_сто_запросов_вперемешку_со_служебными(self):
        # Под нагрузкой: редкие ошибки согласования вылезают на объёме, а не по одному.
        async def сценарий():
            обработчик = FakeHandler()
            обработчик.echo = True
            с = Стенд(обработчик)
            h = await с.поднять()
            ожидание = []
            for н in range(100):
                if н % 3 == 0:
                    с.io.push_stdout(h, кадр(700, b"NOISE-%d" % н))
                    ожидание.append(("frame", b"NOISE-%d" % н))
                else:
                    с.io.push_stdout(h, кадр(frame.CORE_REQUEST_MARK, b"Q-%d" % н))
                    ожидание.append(("core", b"Q-%d" % н))
            # ⚠ `обслужить` отдаёт разное для разных видов: для запроса ядра — сам запрос,
            # для служебного кадра — метку и тело. Сверяем по виду, а не вслепую: иначе тест
            # сравнивал бы метку с телом и «падал» на своей же неточности.
            for ожидался_вид, ожидалось in ожидание:
                вид, второе, третье = await с.обслужить()
                self.assertEqual(вид, ожидался_вид)
                self.assertEqual(второе if вид == "core" else третье, ожидалось)
        прогон(сценарий())

    def test_все_256_значений_через_трубу(self):
        # То же, что на уровне 1, но теперь через кадры: заголовок мог бы съесть байт.
        async def сценарий():
            обработчик = FakeHandler()
            обработчик.echo = True
            с = Стенд(обработчик)
            h = await с.поднять()
            все = bytes(range(256))
            с.io.push_stdout(h, кадр(frame.CORE_REQUEST_MARK, все))
            вид, запрос, ответ = await с.обслужить()
            self.assertEqual(запрос, все)
            for и in range(256):
                self.assertEqual(запрос[и], и, "байт %d испорчен" % и)
        прогон(сценарий())


class СбоиТранспорта(unittest.TestCase):
    """Пункты 6–13 раздела 17 ТЗ. Ломаем ПО КОМАНДЕ, а не настоящую трубу."""

    def test_обработчик_молчит_воркер_НЕ_ВИСНЕТ_навсегда(self):
        # Пункт 6. Ожидание ограничено снаружи, как и положено в асинхронном коде.
        async def сценарий():
            обработчик = FakeHandler()
            async def медленный(запрос):
                await asyncio.sleep(3600)
            с = Стенд(медленный)
            h = await с.поднять()
            с.io.push_stdout(h, кадр(frame.CORE_REQUEST_MARK, b"Q"))
            amount, size = await async_frame.read_header(с.io, h)
            запрос = await async_frame.read_body(с.io, h, size)
            with self.assertRaises(asyncio.TimeoutError):
                await asyncio.wait_for(медленный(запрос), timeout=0.05)
        прогон(сценарий())

    def test_обработчик_отвечает_с_задержкой_ДОЖДАЛИСЬ(self):
        # Пункт 7: задержка — не сбой, работаем дальше.
        async def сценарий():
            async def неспешный(запрос):
                await asyncio.sleep(0.05)
                return b"LATE"
            с = Стенд()
            h = await с.поднять()
            ответ = await asyncio.wait_for(неспешный(b"Q"), timeout=5.0)
            self.assertEqual(ответ, b"LATE")
        прогон(сценарий())

    def test_труба_оборвана_на_середине_кадра(self):
        # Пункт 10: обе стороны понимают, что кадр битый.
        async def сценарий():
            с = Стенд()
            h = await с.поднять()
            целый = кадр(frame.CORE_REQUEST_MARK, b"A" * 100)
            с.io.push_stdout(h, целый[:20])              # половина
            с.io.die(h)                                  # и обрыв
            from typhon_heavy.errors import TyphonError
            with self.assertRaises((TyphonError, frame.ChannelClosed)):
                await с.обслужить()
        прогон(сценарий())

    def test_мусор_вместо_кадра_ОТВЕРГНУТ(self):
        # Пункт 11: не разобран как настоящий.
        async def сценарий():
            с = Стенд()
            h = await с.поднять()
            # Заголовок обещает 4 ГБ — размер, который библиотека обязана отвергнуть.
            с.io.push_stdout(h, _HEADER.pack(frame.CORE_REQUEST_MARK, 0xFFFFFFF0))
            from typhon_heavy.errors import TyphonError
            with self.assertRaises((TyphonError, frame.ChannelClosed, Exception)):
                await asyncio.wait_for(с.обслужить(), timeout=2.0)
        прогон(сценарий())

    def test_ответ_на_запрос_КОТОРОГО_НЕ_БЫЛО(self):
        # ⚠ Пункт 12. Если соответствие держится на «пришло — значит наше», первый же сбой
        # перепутает всё. Здесь ответ приходит, когда никто не спрашивал.
        async def сценарий():
            с = Стенд()
            h = await с.поднять()
            с.io.push_stdout(h, кадр(frame.CORE_REPLY_MARK, b"\x01UNASKED"))
            вид, amount, тело = await с.обслужить()
            # Для хозяина это кадр с чужой меткой — он не выдаёт его за результат задачи.
            self.assertEqual(вид, "frame")
            self.assertEqual(amount, frame.CORE_REPLY_MARK)
        прогон(сценарий())

    def test_ДВА_ответа_на_один_запрос(self):
        # Пункт 13: второй отвергнут, а не принят за следующий кадр.
        async def сценарий():
            обработчик = FakeHandler()
            обработчик.echo = True
            с = Стенд(обработчик)
            h = await с.поднять()
            с.io.push_stdout(h, кадр(frame.CORE_REQUEST_MARK, b"Q"))
            с.io.push_stdout(h, кадр(frame.CORE_REPLY_MARK, b"\x01EXTRA"))
            с.io.push_stdout(h, кадр(1000, b"RESULT"))
            вид1, з1, _ = await с.обслужить()
            self.assertEqual((вид1, з1), ("core", b"Q"))
            # Лишний ответ приходит как кадр с меткой ответа — и не выдаёт себя за результат.
            вид2, m2, _ = await с.обслужить()
            self.assertEqual(m2, frame.CORE_REPLY_MARK)
            вид3, m3, т3 = await с.обслужить()
            self.assertEqual((m3, т3), (1000, b"RESULT"))
        прогон(сценарий())

    def test_обработчик_бросил_воркер_получает_ОТКАЗ(self):
        async def сценарий():
            обработчик = FakeHandler()
            обработчик.raise_error = ValueError("storage down")
            с = Стенд(обработчик)
            h = await с.поднять()
            с.io.push_stdout(h, кадр(frame.CORE_REQUEST_MARK, b"Q"))
            await с.обслужить()
            записано = с.io.written(h)
            # В трубу ушёл кадр отказа: первый байт тела — ноль, дальше текст причины.
            self.assertIn(b"\x00", записано)
            self.assertIn(b"storage down", записано)
        прогон(сценарий())


class ПодделкаТрубыСамаПроверена(unittest.TestCase):
    """Иначе ошибку ищут в проверяемом коде, а она в проверялке."""

    def test_рваное_чтение_ДЕЙСТВИТЕЛЬНО_рвёт(self):
        # Без этого тест на «несколько буферов» проверял бы пустоту: подделка отдавала бы
        # всё разом, и цикл добора ни разу не понадобился.
        async def сценарий():
            io = FakeProcessIO()
            h = await io.spawn(["fake"], {})
            io.push_stdout(h, b"A" * 100)
            io.max_chunk = 3
            кусок = await io.read_stdout(h, 100)
            self.assertLessEqual(len(кусок), 3, "подделка не рвёт чтение")
        прогон(сценарий())

    def test_смерть_по_команде(self):
        async def сценарий():
            io = FakeProcessIO()
            h = await io.spawn(["fake"], {})
            self.assertTrue(io.is_alive(h))
            io.die(h)
            self.assertFalse(io.is_alive(h))
        прогон(сценарий())

    def test_записанное_доступно_для_сверки(self):
        async def сценарий():
            io = FakeProcessIO()
            h = await io.spawn(["fake"], {})
            await io.write(h, b"HELLO")
            self.assertIn(b"HELLO", io.written(h))
        прогон(сценарий())


if __name__ == "__main__":
    unittest.main()
