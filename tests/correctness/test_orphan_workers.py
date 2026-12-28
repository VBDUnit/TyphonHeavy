# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Воркеры, брошенные вместе с закрытым циклом событий, снимаются при смене цикла.

⚠ Было: `api._kill_orphans` звал `worker.kill_sync()`, которого у асинхронного воркера нет.
Ошибка глоталась, и процессы оставались жить: снять их асинхронно уже нельзя — цикла, в котором
они жили, больше нет. Теперь, как у TyphonLight, зовётся необязательный синхронный метод
`kill_now(handle)` реализации запуска процессов; у реализации по умолчанию он есть.
"""

import asyncio
import os
import time
import unittest
from types import SimpleNamespace

import typhon_heavy
from typhon_heavy import api


def _жив(pid):
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    # зомби (процесс завершён, но не прибран) — для нас уже не жив
    try:
        with open("/proc/%d/stat" % pid) as ф:
            return ф.read().split()[2] != "Z"
    except OSError:
        return True


class БрошенныеВоркеры(unittest.TestCase):

    def test_dead_loop_still_uses_original_process_door(self):
        killed = []
        worker = SimpleNamespace(handle=42, _io=SimpleNamespace(kill_now=killed.append))
        slot = api._Слот()
        slot.loop = asyncio.new_event_loop()
        slot.loop.close()
        slot.pool = SimpleNamespace(_free=[worker])

        async def change_loop():
            await slot.получить().close()

        asyncio.run(change_loop())
        self.assertEqual(killed, [42])

    def test_idle_process_reaped_before_asyncio_run_closes_loop(self):
        async def run_once():
            result = await typhon_heavy.run_async("6 * 7", 10 ** 6)
            self.assertEqual(result.value, 42)
            worker, = api._асинхронный.pool._free
            return worker._io._procs[worker.handle]

        process = asyncio.run(run_once())
        self.assertIsNotNone(process.returncode)
        self.assertTrue(process.stdin.is_closing())
        self.assertTrue(process.stdout.at_eof())
        self.assertTrue(process.stderr.at_eof())

    def test_снимаются_при_смене_цикла(self):
        async def без_закрытия():
            r = await typhon_heavy.run_async("1 + 1", 10 ** 6)
            pool = api._асинхронный.pool
            pids = [w._io._procs[w.handle].pid for w in pool._free
                    if hasattr(w._io, "_procs") and w.handle in w._io._procs]
            return r, pids
        r, pids = asyncio.run(без_закрытия())          # цикл закрыт, aclose не звали
        self.assertTrue(r.ok)
        self.assertTrue(pids, "в пуле не осталось свободного воркера — тест ничего не проверит")

        async def новый_цикл():
            try:
                return await typhon_heavy.run_async("2 + 2", 10 ** 6)
            finally:
                await typhon_heavy.aclose()
        self.assertEqual(asyncio.run(новый_цикл()).value, 4)

        срок = time.monotonic() + 5
        while time.monotonic() < срок and any(_жив(p) for p in pids):
            time.sleep(0.05)
        self.assertFalse([p for p in pids if _жив(p)], "брошенные воркеры остались жить")


if __name__ == "__main__":
    unittest.main()
