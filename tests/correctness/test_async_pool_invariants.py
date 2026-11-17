# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Инварианты пула — на асинхронном пуле, единственном после ухода пула на потоках.

Прежний `test_pool.py` проверял их на синхронном `WorkerPool`. Его больше нет: синхронный путь
исполняет ту же работу через дверь хоста (`run_blocking`) на `AsyncWorkerPool`. Часть
инвариантов уже проверяет `test_async_pool` (переиспользование, потолок, замена мёртвого,
освобождение места при крахе, предохранитель); здесь — остальные четыре: ожидание при малом
потолке, усушка простаивающих, сверка умершего в простое, отказ после закрытия.

На поддельных исполнителях: быстро и детерминированно провоцируем то, по чему будет бить атака.
"""

import asyncio
import unittest

from typhon_heavy.errors import ErrorKind, worker_crashed
from typhon_heavy.evaluator import RunResult
from typhon_heavy.pool.async_pool import AsyncWorkerPool

ЗАПАС = 1_000_000


def _прогнать(корутина, предел=30.0):
    цикл = asyncio.new_event_loop()
    try:
        return цикл.run_until_complete(asyncio.wait_for(корутина, предел))
    finally:
        цикл.close()


async def _дождаться(условие, предел=5.0):
    for _ in range(int(предел / 0.01)):
        if await условие():
            return True
        await asyncio.sleep(0.01)
    return await условие()


class _Исполнитель(object):
    """Поддельный исполнитель: сигнатура `run_task` повторяет настоящую."""

    def __init__(self, работа=None):
        self.alive = True
        self._работа = работа

    async def run_task(self, source, serotonin, inputs=None, timeout=None, mode="run",
                       creates=None, options=None, on_core_request=None, on_output=None):
        if self._работа is not None:
            return await self._работа(self, source)
        return RunResult(True, source, serotonin, None)

    def is_alive(self):
        return self.alive

    async def close(self):
        self.alive = False

    async def kill(self):
        self.alive = False


class _Фабрика(object):
    def __init__(self, работа=None):
        self._работа = работа
        self.вызовов = 0
        self.созданные = []

    async def __call__(self):
        self.вызовов += 1
        w = _Исполнитель(self._работа)
        self.созданные.append(w)
        return w


class ИнвариантыПула(unittest.TestCase):

    def test_все_задачи_доходят_при_малом_потолке(self):
        async def работа(w, source):
            await asyncio.sleep(0.02)
            return RunResult(True, source, ЗАПАС, None)

        async def сценарий():
            ф = _Фабрика(работа)
            пул = AsyncWorkerPool(worker_factory=ф, max_workers=2, reaper_interval=100)
            итоги = await asyncio.gather(*[пул.submit(i, ЗАПАС) for i in range(6)])
            await пул.close()
            return ф, итоги
        ф, итоги = _прогнать(сценарий())
        self.assertEqual(len(итоги), 6)
        self.assertTrue(all(r.ok for r in итоги))
        self.assertEqual(sorted(r.value for r in итоги), list(range(6)))
        self.assertLessEqual(ф.вызовов, 2)

    def test_простаивающие_стягиваются_к_норме(self):
        async def сценарий():
            ворота = asyncio.Event()

            async def работа(w, source):
                await ворота.wait()
                return RunResult(True, None, ЗАПАС, None)

            ф = _Фабрика(работа)
            пул = AsyncWorkerPool(worker_factory=ф, max_workers=8, idle_keep=1,
                                  idle_period=0.15, reaper_interval=0.03)
            задачи = [asyncio.ensure_future(пул.submit("x", ЗАПАС)) for _ in range(5)]

            async def пятеро():
                return (await пул.stats())["total"] == 5
            self.assertTrue(await _дождаться(пятеро))         # пятеро заняты одновременно
            ворота.set()
            await asyncio.gather(*задачи)

            async def усушено():
                return (await пул.stats())["total"] <= 1
            итог = await _дождаться(усушено)
            await пул.close()
            return итог
        self.assertTrue(_прогнать(сценарий()), "простаивающие не стянулись к норме")

    def test_умерший_в_простое_сверяется(self):
        async def сценарий():
            ф = _Фабрика()
            пул = AsyncWorkerPool(worker_factory=ф, reaper_interval=0.03)
            await пул.submit("x", ЗАПАС)                    # один исполнитель ушёл в простой

            async def простаивает():
                return (await пул.stats())["free"] == 1
            self.assertTrue(await _дождаться(простаивает))
            ф.созданные[0].alive = False                    # втихую умер, пока простаивал

            async def выброшен():
                return (await пул.stats())["total"] == 0
            итог = await _дождаться(выброшен)
            await пул.close()
            return итог
        self.assertTrue(_прогнать(сценарий()), "уборка не сверила умершего")

    def test_после_закрытия_отказ(self):
        async def сценарий():
            ф = _Фабрика()
            пул = AsyncWorkerPool(worker_factory=ф, reaper_interval=100)
            await пул.submit("x", ЗАПАС)
            await пул.close()
            закрыт_простаивающий = ф.созданные[0].alive is False
            r = await пул.submit("x", ЗАПАС)
            return закрыт_простаивающий, r
        закрыт, r = _прогнать(сценарий())
        self.assertTrue(закрыт)
        self.assertFalse(r.ok)
        self.assertEqual(r.error.kind, ErrorKind.WORKER_CRASHED)


if __name__ == "__main__":
    unittest.main()
