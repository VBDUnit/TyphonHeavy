# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Асинхронный путь: печать, диагностика, снятие, запросы ядра, цена обмена.

Регрессии пачки исправлений асинхронного пути:

  * печать больше буфера трубы без `on_output` вешала прогон намертво, и таймаут задачи не
    спасал: снятие ждало процесс, который не мог умереть, пока stderr не дочитан;
  * с `on_output` печать терялась: недоразобранный хвост кадра выбрасывался, а последний
    глоток читал один кусок;
  * синхронный обработчик запросов ядра исполнялся прямо в цикле событий и не снимался по
    пределу ожидания;
  * воркер полагался на то, что хост прислал `facade_module`;
  * обмен по каналу стоил по-разному в воркере и в текущем процессе.
"""

import asyncio
import io
import os
import struct
import sys
import time
import unittest

import typhon_heavy
from typhon_heavy import api
from typhon_heavy.errors import ErrorKind
from typhon_heavy.output_stream import оформить_кадр
from typhon_heavy.pool import frame, message, process_io
from typhon_heavy.pool.async_process import AsyncWorkerProcess
from typhon_heavy.serotonin import Serotonin

from tests.correctness._process_io_fake import FakeProcessIO

_КОРЕНЬ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_ФАСАДЫ = os.path.join(_КОРЕНЬ, "tests_unknown")
_МОДУЛЬ_ФАСАДОВ = os.path.join(_ФАСАДЫ, "_facades_sample.py")

ЗАПАС = 200_000_000
ПЕЧАТЕЙ = 3000
# 3000 строк по 100 символов: ~300 КБ — в несколько раз больше буфера трубы (64 КБ в Linux).
СКРИПТ_ПЕЧАТИ = ("for i in range(%d):\n"
                 "    print(f'{i:04d}' + 'x' * 95)\n"
                 "1" % ПЕЧАТЕЙ)
_HEADER = struct.Struct(">II")


def _кадр(метка, тело):
    return _HEADER.pack(метка, len(тело)) + тело


def _готовность():
    return struct.pack(">I", frame.READY_MAGIC)


def _прогнать(корутина, таймаут):
    """Свой цикл и внешний сторож: зависание должно стать падением теста, а не вечностью."""
    цикл = asyncio.new_event_loop()
    try:
        return цикл.run_until_complete(asyncio.wait_for(корутина, таймаут))
    finally:
        цикл.close()


def _асинхронно(скрипт, таймаут_задачи=None, на_вывод=None, внешний=90, **параметры):
    async def сценарий():
        try:
            kw = dict(параметры)
            if на_вывод is not None:
                kw["on_output"] = на_вывод
            if таймаут_задачи is not None:
                kw["timeout"] = таймаут_задачи
            return await typhon_heavy.run_async(скрипт, ЗАПАС, **kw)
        finally:
            await asyncio.wait_for(typhon_heavy.aclose(), 20)
    return _прогнать(сценарий(), внешний)


# ───────────────────── 1. печать больше буфера трубы ─────────────────────

class ПечатьБольшеБуфера(unittest.TestCase):

    def tearDown(self):
        api._shutdown()

    def test_без_on_output_прогон_завершается_и_вывод_полный(self):
        начало = time.monotonic()
        try:
            r = _асинхронно(СКРИПТ_ПЕЧАТИ, таймаут_задачи=30, внешний=60)
        except asyncio.TimeoutError:
            self.fail("run_async без on_output завис на печати больше буфера трубы")
        self.assertTrue(r.ok, r.error and r.error.message)
        self.assertEqual(len(r.output), ПЕЧАТЕЙ)
        self.assertEqual(r.output[0], "0000" + "x" * 95 + "\n")
        self.assertEqual(r.output[-1], "%04d" % (ПЕЧАТЕЙ - 1) + "x" * 95 + "\n")
        self.assertLess(time.monotonic() - начало, 30)

    def test_таймаут_при_забитом_stderr_снимается_быстро(self):
        # Печатает больше буфера и уходит в долгий цикл: задача обязана сняться по сторожу,
        # а не висеть на снятии процесса.
        скрипт = СКРИПТ_ПЕЧАТИ + "\nn = 0\nwhile True:\n    n = n + 1\n"
        начало = time.monotonic()
        try:
            r = _асинхронно(скрипт, таймаут_задачи=2, внешний=40)
        except asyncio.TimeoutError:
            self.fail("задача с забитым stderr не снялась по таймауту")
        прошло = time.monotonic() - начало
        self.assertFalse(r.ok)
        self.assertIn(r.error.kind, (ErrorKind.TIMEOUT, ErrorKind.BURNOUT))
        self.assertLess(прошло, 20, "снятие заняло %.1f с" % прошло)


class СнятиеНеЗависает(unittest.TestCase):
    """`kill` двери по умолчанию на процессе, чей stderr никто не читает и чья труба полна."""

    def test_kill_при_полной_трубе_stderr(self):
        код = ("import sys, time\n"
               "sys.stderr.buffer.write(b'x' * (1 << 20)); sys.stderr.flush()\n"
               "time.sleep(60)\n")

        async def сценарий():
            from typhon_heavy.host_default import DefaultHost
            io_ = DefaultHost()
            h = await io_.spawn([sys.executable, "-c", код], dict(os.environ))
            # Дать процессу забить трубу: он встанет на записи.
            await asyncio.sleep(0.5)
            # Ни одного чтения stderr — как у прогона без on_output до исправления.
            начало = time.monotonic()
            await io_.kill(h)
            return time.monotonic() - начало

        try:
            прошло = _прогнать(сценарий(), 30)
        except asyncio.TimeoutError:
            self.fail("kill двери завис на процессе с непрочитанным stderr")
        self.assertLess(прошло, 10)


# ───────────────────── 2. печать не теряется ─────────────────────

class _ПечатающаяПодделка(FakeProcessIO):
    """Воркер-подделка: на задачу кладёт в stderr много кадров печати (с диагностикой
    вперемешку) и СРАЗУ ЖЕ — результат в stdout. Так проверяется последний глоток: ни один
    кусок не должен потеряться на том, что результат пришёл раньше печати."""

    def __init__(self, кусков):
        FakeProcessIO.__init__(self)
        self.кусков = кусков

    async def spawn(self, command, env):
        h = await FakeProcessIO.spawn(self, command, env)
        self.push_stdout(h, _готовность())
        return h

    async def write(self, handle, data):
        await FakeProcessIO.write(self, handle, data)
        поток = bytearray()
        for н in range(self.кусков):
            поток += оформить_кадр(("%05d" % н + "y" * 95 + "\n").encode())
            if н % 500 == 0:
                поток += b"warning: noise\n"
        self.push_stderr(handle, bytes(поток))
        amount = _HEADER.unpack(data[:8])[0]
        s = Serotonin(max(1, amount - 100))
        тело = message.pack_result(s, True, 1, None, None)
        self.push_stdout(handle, _кадр(s.remaining, тело))


class ПечатьНеТеряется(unittest.TestCase):

    def test_все_куски_доходят_в_порядке_подделка(self):
        async def сценарий():
            io_ = _ПечатающаяПодделка(ПЕЧАТЕЙ)
            w = await AsyncWorkerProcess.start(io=io_)
            куски = []
            r = await w.run_task("1", ЗАПАС, on_output=куски.append)
            return r, куски, w

        r, куски, w = _прогнать(сценарий(), 30)
        self.assertTrue(r.ok)
        ожидаемо = [("%05d" % н + "y" * 95 + "\n").encode() for н in range(ПЕЧАТЕЙ)]
        self.assertEqual(len(куски), ПЕЧАТЕЙ, "дошло %d из %d" % (len(куски), ПЕЧАТЕЙ))
        self.assertEqual(куски, ожидаемо)
        # Диагностика отделена от печати и сохранена.
        self.assertIn(b"warning: noise", w.last_diagnostics)

    def test_кадр_разрезанный_между_чтениями_не_теряется(self):
        # Подделка отдаёт stderr кусками по 7 байт: каждый кадр приходит частями.
        class Рваная(_ПечатающаяПодделка):
            async def read_stderr(self, handle, size):
                return await FakeProcessIO.read_stderr(self, handle, min(size, 7))

        async def сценарий():
            io_ = Рваная(200)
            w = await AsyncWorkerProcess.start(io=io_)
            куски = []
            r = await w.run_task("1", ЗАПАС, on_output=куски.append)
            return r, куски

        r, куски = _прогнать(сценарий(), 30)
        self.assertTrue(r.ok)
        self.assertEqual(куски, [("%05d" % н + "y" * 95 + "\n").encode() for н in range(200)])

    def test_разбор_хвоста_и_метки_конца(self):
        from typhon_heavy.pool.async_process import _разобрать_с_хвостом
        поток = (b"diag1 " + оформить_кадр(b"one") + оформить_кадр(b"two")
                 + process_io.КОНЕЦ_ЗАДАЧИ_STDERR + b"diag2")
        # Режем поток в каждой точке: печать, диагностика и метка не зависят от разреза.
        for разрез in range(len(поток) + 1):
            печать, диаг, хвост, конец = _разобрать_с_хвостом(поток[:разрез])
            п2, д2, хвост, к2 = _разобрать_с_хвостом(хвост + поток[разрез:])
            self.assertEqual(печать + п2, [b"one", b"two"], разрез)
            self.assertEqual(диаг + д2 + хвост, b"diag1 diag2", разрез)
            self.assertTrue(конец or к2, разрез)

    def test_диагностика_ограничена_последними_64_КБ(self):
        class Болтливая(_ПечатающаяПодделка):
            async def write(self, handle, data):
                self.push_stderr(handle, b"A" * (200 * 1024) + b"THE-END")
                await _ПечатающаяПодделка.write(self, handle, data)

        async def сценарий():
            io_ = Болтливая(10)
            w = await AsyncWorkerProcess.start(io=io_)
            await w.run_task("1", ЗАПАС)
            return w

        w = _прогнать(сценарий(), 30)
        self.assertLessEqual(len(w.last_diagnostics), 64 * 1024)
        self.assertIn(b"warning: noise", w.last_diagnostics)


class ПечатьСовпадаетНаВсехПутях(unittest.TestCase):

    def tearDown(self):
        api._shutdown()

    def test_3000_кусков_в_on_output_и_в_output_как_у_run(self):
        куски = []
        r = _асинхронно(СКРИПТ_ПЕЧАТИ, таймаут_задачи=30, на_вывод=куски.append, внешний=60)
        self.assertTrue(r.ok, r.error and r.error.message)
        поток = b"".join(куски).decode("utf-8")
        self.assertEqual(поток, "".join(r.output),
                         "в on_output дошло %d байт из %d" % (len(поток), len("".join(r.output))))
        синхронный = typhon_heavy.run(СКРИПТ_ПЕЧАТИ, ЗАПАС)
        в_текущем = typhon_heavy.run(СКРИПТ_ПЕЧАТИ, ЗАПАС, DANGER_run_in_current_process=True)
        self.assertEqual(r.output, синхронный.output)
        self.assertEqual(r.output, в_текущем.output)
        self.assertEqual(len(r.output), ПЕЧАТЕЙ)


# ───────────────────── 3. синхронный обработчик ядра ─────────────────────

class _СпрашивающаяПодделка(FakeProcessIO):
    """На задачу шлёт запрос ядра; на ответ — кадр результата. Ответы хозяина сохраняет."""

    def __init__(self):
        FakeProcessIO.__init__(self)
        self.ответы = []

    async def spawn(self, command, env):
        h = await FakeProcessIO.spawn(self, command, env)
        self.push_stdout(h, _готовность())
        return h

    async def write(self, handle, data):
        await FakeProcessIO.write(self, handle, data)
        метка, размер = _HEADER.unpack(data[:8])
        if метка == frame.CORE_REPLY_MARK:
            self.ответы.append(data[8:8 + размер])
            s = Serotonin(1000)
            тело = message.pack_result(s, True, 7, None, None)
            self.push_stdout(handle, _кадр(s.remaining, тело))
        else:
            self.push_stdout(handle, _кадр(frame.CORE_REQUEST_MARK, b"GET /x"))


class СинхронныйОбработчикЯдра(unittest.TestCase):

    def _прогон(self, обработчик, предел):
        тики = []

        async def часы():
            while True:
                тики.append(time.monotonic())
                await asyncio.sleep(0.01)

        async def сценарий():
            io_ = _СпрашивающаяПодделка()
            w = await AsyncWorkerProcess.start(io=io_)
            w._core_timeout = предел
            ч = asyncio.ensure_future(часы())
            начало = time.monotonic()
            r = await w.run_task("1", ЗАПАС, on_core_request=обработчик)
            прошло = time.monotonic() - начало
            ч.cancel()
            return r, io_.ответы, прошло

        r, ответы, прошло = _прогнать(сценарий(), 30)
        return r, ответы, прошло, тики

    def test_медленный_синхронный_не_блокирует_цикл_и_снимается(self):
        def медленный(запрос):
            time.sleep(1.5)
            return b"late"

        r, ответы, прошло, тики = self._прогон(медленный, 0.3)
        self.assertTrue(r.ok)
        self.assertEqual(len(ответы), 1)
        self.assertEqual(ответы[0][:1], b"\x00", "предел ожидания не сработал: %r" % ответы[0])
        self.assertLess(прошло, 1.2, "ждали обработчик %.2f с при пределе 0.3" % прошло)
        # Цикл жил, пока обработчик спал: часы тикали всё время ожидания.
        self.assertGreater(len(тики), 10, "цикл событий стоял: тиков %d" % len(тики))

    def test_быстрый_синхронный_отвечает(self):
        r, ответы, _, _ = self._прогон(lambda запрос: b"OK:" + запрос, 5.0)
        self.assertTrue(r.ok)
        self.assertEqual(ответы, [b"\x01OK:GET /x"])

    def test_асинхронный_снимается_по_пределу(self):
        async def медленный(запрос):
            await asyncio.sleep(5)
            return b"late"

        r, ответы, прошло, _ = self._прогон(медленный, 0.3)
        self.assertTrue(r.ok)
        self.assertEqual(ответы[0][:1], b"\x00")
        self.assertLess(прошло, 2)


# ───────────────────── 4. воркер без поля facade_module ─────────────────────

class ЗадачаБезПоляФасадов(unittest.TestCase):
    """Хост, не приславший `facade_module`, получает ту же видимость, что и с пустым списком:
    фасады предыдущей задачи того же воркера не видны."""

    def test_задача_без_поля_не_видит_фасадов_прошлой(self):
        typhon_heavy.allow_facade_directory(_ФАСАДЫ)

        async def сценарий():
            w = await AsyncWorkerProcess.start()
            try:
                первая = await w.run_task(
                    "img.имя()", 5_000_000, creates=self._creates(),
                    options={"facade_module": [_МОДУЛЬ_ФАСАДОВ]}, timeout=60)
                вторая = await w.run_task("img.имя()", 5_000_000, creates=self._creates(),
                                          options={}, timeout=60)
                return первая, вторая
            finally:
                await w.kill()

        первая, вторая = _прогнать(сценарий(), 90)
        self.assertTrue(первая.ok, первая.error and первая.error.message)
        self.assertFalse(вторая.ok, "задача без поля facade_module увидела тип прошлой задачи")
        self.assertEqual(вторая.error.kind, ErrorKind.NAME)

    @staticmethod
    def _creates():
        # Инструкции создания собираются тем же кодом, что у run().
        _, создания = api._разобрать_значения([typhon_heavy.create("Картинка", as_="img")],
                                              None)
        return создания


# ───────────────────── 5. цена обмена одна на всех путях ─────────────────────

class ЦенаОбменаОдна(unittest.TestCase):
    """Канал воркера и канал текущего процесса списывают за обмен одно и то же."""

    def _канал_воркера(self, ответы):
        from typhon_heavy.pool.worker import WorkerChannel
        вход = io.BytesIO(b"".join(_кадр(frame.CORE_REPLY_MARK, b"\x01" + о) for о in ответы))
        return WorkerChannel(вход, io.BytesIO())

    def test_одинаково_на_одних_и_тех_же_байтах(self):
        from typhon_heavy.core_channel import DirectChannel
        запрос = b"GET /w/photo.png"
        ответ = bytes(range(256)) * 40
        N = 300                    # за пределом первых 128: работает и надбавка за упорство
        сер_в = Serotonin(10 ** 12)
        в_воркере = self._канал_воркера([ответ] * N).bind(сер_в)
        сер_т = Serotonin(10 ** 12)
        в_текущем = DirectChannel(lambda з: ответ, timeout=None).bind(сер_т)
        for н in range(N):
            до_в, до_т = сер_в.remaining, сер_т.remaining
            self.assertEqual(в_воркере.ask(запрос), ответ)
            self.assertEqual(в_текущем.ask(запрос), ответ)
            self.assertEqual(до_в - сер_в.remaining, до_т - сер_т.remaining,
                             "обмен №%d стоит по-разному" % (н + 1))

    def test_скрипт_с_обменами_стоит_одинаково_в_воркере_и_в_текущем(self):
        from tests.correctness.test_channel_level4 import Хозяин, параметры, настроить
        настроить()

        def скрипт(k):
            return ("n = 0\nfor i in range(%d):\n"
                    "    n = n + len(f.read_bytes(\"/w/photo.png\"))\n"
                    # Результат постоянный: размер упакованного значения не должен зависеть
                    # от числа обменов, иначе в разность попала бы цена его перевозки.
                    "1" % k)

        def расход(k, в_текущем):
            п = параметры(скрипт(k), Хозяин()).replace(run_in_current_process=в_текущем)
            r = typhon_heavy.run(п)
            self.assertTrue(r.ok, r.error and r.error.message)
            return r.serotonin_remaining

        try:
            # Прогрев: первая задача свежего воркера загружает модуль фасадов, следующие
            # берут его из кэша — и это стоит на единицу иначе. Сравниваем задачи на
            # прогретом воркере.
            расход(0, False)
            # Разность двух скриптов одной длины: цена перевозки задачи и результата на пути
            # воркера одинакова у обоих и сокращается, остаются только обмены по каналу.
            в_воркере = расход(1, False) - расход(9, False)
            в_текущем = расход(1, True) - расход(9, True)
        finally:
            api._shutdown()
        self.assertEqual(в_воркере, в_текущем)


if __name__ == "__main__":
    unittest.main(verbosity=2)
