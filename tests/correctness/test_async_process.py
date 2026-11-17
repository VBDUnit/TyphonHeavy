# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Уровень 2: воркер поверх подставленного интерфейса. Процессов по-прежнему нет.

Здесь проверяется протокол и обработка сбоев — то, что лежит между интерфейсом и пулом.
Настоящих процессов нет намеренно: если протокол ломается, виноват протокол, а не запуск.
Уровень 1 (сама подделка) уже проверен, поэтому ему можно доверять.

Подделка отвечает **настоящими кадрами**: она собирает ответ тем же `frame`/`message`, что и
живой воркер. Иначе проверялся бы не протокол, а согласие двух самодельных форматов.
"""

import asyncio
import unittest

from tests.correctness._process_io_fake import FakeProcessIO
from typhon_heavy.errors import ErrorKind, TyphonError
from typhon_heavy.pool import frame, message
from typhon_heavy.pool.async_process import AsyncWorkerProcess
from typhon_heavy.serotonin import Serotonin

ЗАПАС = 1_000_000


ОЖИДАНИЕ = 10.0       # сторож на сценарий: подделка умеет ждать вечно, тест — не должен


def _прогнать(корутина, таймаут=ОЖИДАНИЕ):
    цикл = asyncio.new_event_loop()
    try:
        return цикл.run_until_complete(asyncio.wait_for(корутина, таймаут))
    finally:
        цикл.close()


def _кадр(serotonin_amount, body):
    from struct import Struct
    return Struct(">II").pack(serotonin_amount, len(body)) + body


def _готовность():
    from struct import Struct
    return Struct(">I").pack(frame.READY_MAGIC)


class _ОтвечающаяПодделка(FakeProcessIO):
    """Подделка, которая ведёт себя как настоящий воркер: подаёт сигнал готовности и
    отвечает на задачу настоящим кадром результата."""

    def __init__(self, значение=42, тратить=100):
        FakeProcessIO.__init__(self)
        self._значение = значение
        self._тратить = тратить
        self.полученные_задачи = []

    async def spawn(self, command, env):
        handle = await FakeProcessIO.spawn(self, command, env)
        self.push_stdout(handle, _готовность())          # воркер сразу сообщает о готовности
        return handle

    async def write(self, handle, data):
        await FakeProcessIO.write(self, handle, data)
        if self.silent or not self.is_alive(handle):
            return
        # разбираем полученную задачу тем же кодом, что и настоящий воркер
        amount, size = frame._HEADER.unpack(data[:8])
        тело = data[8:8 + size]
        self.полученные_задачи.append((amount, тело))
        остаток = max(1, amount - self._тратить)
        s = Serotonin(остаток)
        ответ = message.pack_result(s, True, self._значение, None, None)
        self.push_stdout(handle, _кадр(s.remaining, ответ))


class ШтатныйПуть(unittest.TestCase):

    def test_task_goes_and_result_comes_back(self):
        async def сценарий():
            io = _ОтвечающаяПодделка(значение=42)
            w = await AsyncWorkerProcess.start(io=io)
            r = await w.run_task("2 + 40", ЗАПАС)
            return io, r
        io, r = _прогнать(сценарий())
        self.assertTrue(r.ok, "штатная задача не прошла")
        self.assertEqual(r.value, 42)
        self.assertEqual(io.calls["spawn"], 1)
        self.assertGreaterEqual(io.calls["write"], 1)

    def test_interface_is_actually_used(self):
        """Пункт 3 приёмки: подделка считает вызовы. Если бы библиотека звала Popen мимо
        интерфейса, счётчики остались бы нулевыми."""
        async def сценарий():
            io = _ОтвечающаяПодделка()
            w = await AsyncWorkerProcess.start(io=io)
            await w.run_task("1", ЗАПАС)
            w.is_alive()
            await w.kill()
            return io
        io = _прогнать(сценарий())
        self.assertEqual(io.calls["spawn"], 1, "spawn не вызван — запуск идёт мимо интерфейса")
        self.assertEqual(io.calls["write"], 1, "задача не отправлена через интерфейс")
        self.assertGreater(io.calls["read_stdout"], 0, "чтение идёт мимо интерфейса")
        self.assertGreater(io.calls["is_alive"], 0)
        self.assertEqual(io.calls["kill"], 1, "убийство идёт мимо интерфейса")

    def test_worker_command_and_env_are_passed(self):
        async def сценарий():
            io = _ОтвечающаяПодделка()
            await AsyncWorkerProcess.start(io=io)
            return io
        io = _прогнать(сценарий())
        команда = io.spawned_commands[0]
        self.assertIn("typhon_heavy.pool.worker", " ".join(команда))
        self.assertIn("TYPHON_PARENT_PID", io.spawned_envs[0],
                      "воркер не узнает номер хозяина и не умрёт, осиротев")

    def test_sent_frame_is_wellformed(self):
        """Заголовок и тело едут ОДНОЙ записью: две дали бы окно, в которое может влезть
        посторонний вывод, и приёмник склеил бы заголовок одного кадра с телом другого."""
        async def сценарий():
            io = _ОтвечающаяПодделка()
            w = await AsyncWorkerProcess.start(io=io)
            await w.run_task("1", ЗАПАС)
            return io, w
        io, w = _прогнать(сценарий())
        записи = io.processes[w.handle]["written"]
        self.assertEqual(len(записи), 1, "кадр отправлен несколькими записями")
        amount, size = frame._HEADER.unpack(записи[0][:8])
        self.assertEqual(len(записи[0]), 8 + size, "длина в заголовке не сходится с телом")
        self.assertLessEqual(amount, ЗАПАС, "послан остаток больше исходного запаса")


class РваноеЧтение(unittest.TestCase):
    """Труба вправе вернуть меньше, чем просили, — читатель обязан добирать циклом.

    ⚠ Эту проверку пришлось добавить после проверки мутациями: мутация «короткое чтение
    принято за полное» не ловилась ничем. Причина была в подделке — она всегда отдавала
    весь кадр разом, и ситуация просто не возникала. Ошибка не в проверяемом коде, а в
    проверялке; ровно то, ради чего стенд и нужен."""

    def test_frame_is_read_in_pieces(self):
        async def сценарий():
            io = _ОтвечающаяПодделка(значение=42)
            io.max_chunk = 3                    # труба отдаёт по три байта за раз
            w = await AsyncWorkerProcess.start(io=io)
            return io, await w.run_task("2 + 40", ЗАПАС, timeout=5)
        io, r = _прогнать(сценарий())
        self.assertTrue(r.ok, "кадр, приходящий кусками, не собрался")
        self.assertEqual(r.value, 42)
        self.assertGreater(io.calls["read_stdout"], 4,
                           "чтение шло не кусками — проверка пустая")

    def test_single_byte_chunks(self):
        """Крайний случай: труба отдаёт по одному байту."""
        async def сценарий():
            io = _ОтвечающаяПодделка(значение=7)
            io.max_chunk = 1
            w = await AsyncWorkerProcess.start(io=io)
            return await w.run_task("1", ЗАПАС, timeout=10)
        r = _прогнать(сценарий(), таймаут=20)
        self.assertTrue(r.ok, "побайтовый приём не собрал кадр")
        self.assertEqual(r.value, 7)


class СбоиОбрабатываются(unittest.TestCase):
    """Каждый сбой — воспроизводимый, по команде подделке, а не случайность."""

    def test_spawn_failure_is_reported(self):
        async def сценарий():
            io = _ОтвечающаяПодделка()
            io.spawn_fails = True
            await AsyncWorkerProcess.start(io=io)
        with self.assertRaises(TyphonError) as cm:
            _прогнать(сценарий())
        self.assertEqual(cm.exception.kind, ErrorKind.WORKER_CRASHED)

    def test_no_ready_signal_times_out_with_clear_error(self):
        async def сценарий():
            io = FakeProcessIO()                      # молчит: сигнала готовности не будет
            await AsyncWorkerProcess.start(io=io, spawn_timeout=0.2)
        with self.assertRaises(TyphonError) as cm:
            _прогнать(сценарий())
        self.assertEqual(cm.exception.kind, ErrorKind.WORKER_CRASHED)
        # Сообщение обязано объяснять, ЧТО не так, а не просто «крах»: причина обычно в
        # сломанном импорте или нехватке памяти, и это надо сказать.
        # Объяснение — разработчику хоста, в debug: ошибку собирает сам хост, и debug у него
        # на руках. Скрипту — нейтральный текст, без устройства исполнения.
        текст = cm.exception.debug.lower()
        self.assertTrue("не запустился" in текст or "готовност" in текст,
                        "подробность не объясняет причину: %s" % cm.exception.debug)
        self.assertNotRegex(cm.exception.message, "[А-Яа-яЁё]")

    def test_silent_worker_times_out(self):
        """Пункт 7 приёмки: не отвечающий воркер снимается через интерфейс."""
        async def сценарий():
            io = _ОтвечающаяПодделка()
            w = await AsyncWorkerProcess.start(io=io)
            io.silent = True
            r = await w.run_task("1", ЗАПАС, timeout=0.2)
            return io, r
        io, r = _прогнать(сценарий())
        self.assertFalse(r.ok)
        self.assertEqual(r.error.kind, ErrorKind.TIMEOUT)
        self.assertEqual(io.calls["kill"], 1, "зависший воркер не снят через интерфейс")

    def test_channel_closed_is_a_crash_not_a_hang(self):
        async def сценарий():
            io = _ОтвечающаяПодделка()
            w = await AsyncWorkerProcess.start(io=io)
            io.cut_after = 4                          # после готовности канал закрыт
            return await w.run_task("1", ЗАПАС, timeout=2)
        r = _прогнать(сценарий())
        self.assertFalse(r.ok)
        self.assertEqual(r.error.kind, ErrorKind.WORKER_CRASHED)

    def test_garbage_instead_of_frame(self):
        async def сценарий():
            io = _ОтвечающаяПодделка()
            w = await AsyncWorkerProcess.start(io=io)
            io.garbage = True
            return await w.run_task("1", ЗАПАС, timeout=2)
        r = _прогнать(сценарий())
        self.assertFalse(r.ok)
        self.assertIn(r.error.kind, (ErrorKind.WORKER_CRASHED, ErrorKind.PROTOCOL_VIOLATION,
                                     ErrorKind.BURNOUT, ErrorKind.TIMEOUT))

    def test_half_frame_then_close_is_protocol_violation(self):
        async def сценарий():
            io = _ОтвечающаяПодделка()
            w = await AsyncWorkerProcess.start(io=io)
            io.half_then_close = True
            return await w.run_task("1", ЗАПАС, timeout=2)
        r = _прогнать(сценарий())
        self.assertFalse(r.ok, "оборванный кадр принят за результат")

    def test_grown_serotonin_is_rejected(self):
        """Ранний страж: остаток не может вырасти. Воркер, приславший больше, чем получил, —
        либо испорчен, либо враждебен."""
        class Растущая(_ОтвечающаяПодделка):
            async def write(self, handle, data):
                await FakeProcessIO.write(self, handle, data)
                s = Serotonin(ЗАПАС)
                тело = message.pack_result(s, True, 1, None, None)
                self.push_stdout(handle, _кадр(ЗАПАС * 2, тело))   # больше посланного

        async def сценарий():
            io = Растущая()
            w = await AsyncWorkerProcess.start(io=io)
            return io, await w.run_task("1", ЗАПАС, timeout=2)
        io, r = _прогнать(сценарий())
        self.assertFalse(r.ok)
        self.assertEqual(r.error.kind, ErrorKind.PROTOCOL_VIOLATION)
        self.assertEqual(io.calls["kill"], 1, "подозрительный воркер не снят")

    def test_dead_worker_is_reported_not_hung(self):
        async def сценарий():
            io = _ОтвечающаяПодделка()
            w = await AsyncWorkerProcess.start(io=io)
            io.die(w.handle)
            return await w.run_task("1", ЗАПАС, timeout=2)
        r = _прогнать(сценарий())
        self.assertFalse(r.ok)
        self.assertEqual(r.error.kind, ErrorKind.WORKER_CRASHED)


class ДиагностикаДоходит(unittest.TestCase):
    """Пункт 4 приёмки: stderr доходит до вызывающего, а не теряется."""

    def test_stderr_reaches_the_caller_on_crash(self):
        async def сценарий():
            io = _ОтвечающаяПодделка()
            w = await AsyncWorkerProcess.start(io=io)
            io.push_stderr(w.handle, b"MemoryError in worker")
            io.cut_after = 4                          # канал закрывается — крах
            return await w.run_task("1", ЗАПАС, timeout=2)
        r = _прогнать(сценарий())
        self.assertFalse(r.ok)
        self.assertIn("MemoryError in worker", r.error.debug,
                      "диагностика воркера потерялась — раньше она уходила в DEVNULL")

    def test_stderr_is_bounded(self):
        """Воркер в цикле падения может печатать бесконечно: неограниченное чтение
        превратило бы диагностику в новую беду."""
        async def сценарий():
            io = _ОтвечающаяПодделка()
            w = await AsyncWorkerProcess.start(io=io)
            io.push_stderr(w.handle, b"x" * (300 * 1024))
            from typhon_heavy.pool import async_frame
            return await async_frame.drain_stderr(io, w.handle)
        собрано = _прогнать(сценарий())
        self.assertLessEqual(len(собрано), 64 * 1024, "чтение диагностики не ограничено")


if __name__ == "__main__":
    unittest.main(verbosity=2)
