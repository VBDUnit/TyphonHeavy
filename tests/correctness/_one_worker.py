# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Один настоящий исполнитель, удерживаемый между задачами, — для тестов «подряд на одном воркере».

Главный риск переиспользуемого воркера — утечка состояния из задачи в задачу — проявляется
только на ОДНОМ процессе: пул сам по себе может дать разные. Прежде тесты брали воркер из
синхронного пула (`_checkout`); пула на потоках больше нет, и исполнитель держится здесь — на
цикле `run_blocking` двери хоста, тем же путём, каким синхронный путь библиотеки и работает.
"""

from typhon_heavy import host as _host
from typhon_heavy.pool.async_process import AsyncWorkerProcess


class ОдинВоркер(object):
    """Синхронная обёртка над `AsyncWorkerProcess`: `run_task` блокирует до результата."""

    def __init__(self):
        self._дверь = _host.get_host()
        self.worker = self._дверь.run_blocking(AsyncWorkerProcess.start(host=self._дверь))

    def run_task(self, *аргументы, **именованные):
        return self._дверь.run_blocking(self.worker.run_task(*аргументы, **именованные))

    def is_alive(self):
        return self.worker.is_alive()

    def закрыть(self):
        try:
            self._дверь.run_blocking(self.worker.close())
        except Exception:                                        # noqa: BLE001
            pass
