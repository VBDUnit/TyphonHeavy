# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Ошибки обработчиков хоста видны, отмена не возвращает занятый воркер в пул (ТЗ №3, п. 5–6).

П. 5. Было: `_принять_stderr` глотал любое исключение `on_output`, сборщик stderr — любое
исключение чтения. Ошибка в обработчике хоста — баг хоста, его надо видеть. Теперь первая
такая ошибка поднимается из `run_async`, когда задача доведена до конца: печать доезжает в
`RunResult` как и раньше, исполнитель цел и пригоден.

П. 6. Было: отмена `run_async` посреди задачи (снятие инструмента по таймауту вызывающего или
удалению) возвращала исполнителя в пул как живого — с недочитанным результатом в трубе.
Следующая задача на нём прочитала бы чужой результат. Теперь прерванный исполнитель снимается.
"""

import asyncio
import unittest

import typhon_heavy
from tests.correctness._process_io_fake import FakeProcessIO

ЗАПАС = 10 ** 7


def _прогнать(корутина, предел=120):
    цикл = asyncio.new_event_loop()
    try:
        return цикл.run_until_complete(asyncio.wait_for(корутина, предел))
    finally:
        цикл.close()


class ОшибкаОбработчикаВывода(unittest.TestCase):

    def tearDown(self):
        typhon_heavy.api._shutdown()

    def test_исключение_on_output_поднимается(self):
        class БагХоста(Exception):
            pass

        увиденное = []

        def на_вывод(кусок):
            увиденное.append(кусок)
            raise БагХоста("обработчик хоста сломан")

        async def сценарий():
            try:
                with self.assertRaises(БагХоста):
                    await typhon_heavy.run_async("print('a')\nprint('b')\n42", ЗАПАС,
                                                 on_output=на_вывод)
                # исполнитель цел: следующая задача на том же пуле идёт штатно
                return await typhon_heavy.run_async("6 * 7", ЗАПАС)
            finally:
                await typhon_heavy.aclose()
        r = _прогнать(сценарий())
        self.assertTrue(r.ok)
        self.assertEqual(r.value, 42)
        self.assertEqual(len(увиденное), 1, "после первого падения обработчик звали снова")

    def test_исправный_обработчик_как_прежде(self):
        куски = []

        async def сценарий():
            try:
                return await typhon_heavy.run_async("print('a')\n1", ЗАПАС,
                                                    on_output=куски.append)
            finally:
                await typhon_heavy.aclose()
        r = _прогнать(сценарий())
        self.assertTrue(r.ok)
        self.assertEqual(b"".join(куски).decode("utf-8"), "a\n")


class ОшибкаЧтенияДвери(unittest.TestCase):
    """Исключение `read_stderr` у живого процесса — ошибка двери, то есть хоста: видна."""

    def tearDown(self):
        typhon_heavy.set_process_io(None)
        typhon_heavy.api._shutdown()

    def test_исключение_чтения_у_живого_поднимается(self):
        from typhon_heavy.host_default import DefaultHost

        class СломаннаяДверь(DefaultHost):
            async def read_stderr(self, handle, size):
                raise RuntimeError("дверь хоста сломана при чтении stderr")

        typhon_heavy.set_process_io(СломаннаяДверь())

        async def сценарий():
            try:
                with self.assertRaises(RuntimeError) as поймано:
                    await typhon_heavy.run_async("1 + 1", ЗАПАС)
                return str(поймано.exception)
            finally:
                await typhon_heavy.aclose()
        self.assertIn("сломана при чтении", _прогнать(сценарий()))


class ОтменаПосредиЗадачи(unittest.TestCase):

    def tearDown(self):
        typhon_heavy.api._shutdown()

    def test_отменённый_воркер_не_возвращается_в_пул(self):
        async def сценарий():
            try:
                задача = asyncio.ensure_future(typhon_heavy.run_async(
                    "i = 0\nwhile i < 10 ** 9:\n    i = i + 1\ni", 10 ** 9))
                await asyncio.sleep(1.0)                # исполнитель взят и работает
                пул = typhon_heavy.api._асинхронный.pool
                занятые = пул._total - len(пул._free)
                задача.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await задача
                свободные_после = list(пул._free)
                живых_после = пул._total
                # следующая задача получает СВОЙ результат
                r = await typhon_heavy.run_async("6 * 7", ЗАПАС)
                return занятые, свободные_после, живых_после, r
            finally:
                await typhon_heavy.aclose()
        занятые, свободные, живых, r = _прогнать(сценарий())
        self.assertEqual(занятые, 1, "исполнитель не был занят — тест ничего не проверил")
        self.assertEqual(свободные, [], "прерванный исполнитель вернулся в пул")
        self.assertEqual(живых, 0, "место прерванного исполнителя не освобождено")
        self.assertTrue(r.ok)
        self.assertEqual(r.value, 42)

    def test_отмена_на_подделке_снимает_процесс(self):
        """То же на подделке: процесс снят (`kill`), а не просто забыт."""
        from typhon_heavy.pool.async_pool import AsyncWorkerPool
        from tests.correctness.test_async_pool import _ОтвечающаяПодделка

        io = _ОтвечающаяПодделка()
        io.silent = True                                 # исполнитель «думает» вечно

        async def сценарий():
            пул = AsyncWorkerPool(io=io, reaper_interval=3600)
            задача = asyncio.ensure_future(пул.submit("1", ЗАПАС))
            await asyncio.sleep(0.2)
            задача.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await задача
            итог = (list(пул._free), пул._total)
            await пул.close()
            return итог
        свободные, живых = _прогнать(сценарий())
        self.assertEqual(свободные, [])
        self.assertEqual(живых, 0)
        self.assertGreaterEqual(io.calls["kill"], 1, "прерванный процесс не снят")


if __name__ == "__main__":
    unittest.main()
