# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Настройки и входы публичного API действуют так, как обещают.

Каждый класс — один найденный недочёт: настройка, которая принималась и молча не
действовала, или два входа, проверявших одно и то же по-разному.
"""

import asyncio
import os
import threading
import time
import unittest

import typhon_heavy
from typhon_heavy import api
from typhon_heavy import TyphonHeavyRunParameters as Параметры
from typhon_heavy.errors import ErrorKind
from typhon_heavy.pool import process_io as _pio
from typhon_heavy.host_default import DefaultHost

_КОРЕНЬ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_ЯДРА = os.path.join(_КОРЕНЬ, "facades")
_ФАСАДЫ = os.path.join(_КОРЕНЬ, "tests_unknown")
_ЯДРО = os.path.join(_ЯДРА, "channelcore.py")
_ФАСАД_ФС = os.path.join(_ФАСАДЫ, "_fs_facade.py")

ЗАПАС = 10 ** 7


def _по_умолчанию():
    typhon_heavy.configure(max_workers=16, task_timeout=900.0, core_request_timeout=30.0)


def _асинхронно(корутина_фабрика):
    async def сценарий():
        try:
            return await корутина_фабрика()
        finally:
            await typhon_heavy.aclose()
    return asyncio.run(сценарий())


def _файловые(скрипт, обработчик, **ещё):
    """Прогон с ядром, которое спрашивает хозяина (как на уровне 4 канала)."""
    return dict(source=скрипт, serotonin=200 * 10 ** 6,
                values=[typhon_heavy.create("Files", as_="f")],
                facade_module=_ФАСАД_ФС, core_module=_ЯДРО, fs_base="/w",
                fs_rules=[["/w", "rw"]], on_core_request=обработчик, **ещё)


def _отвечающий(данные=b"hello"):
    запросы = []

    def обработчик(запрос):
        запросы.append(запрос)
        if запрос.startswith(b"GET "):
            return данные
        if запрос.startswith(b"STAT "):
            return b"F %d" % len(данные)
        return b""
    обработчик.запросы = запросы
    return обработчик


# ───────────────────────── 1. run_async(on_output=...) ─────────────────────────

class ПечатьПоХодуАсинхронно(unittest.TestCase):
    """Асинхронный пул печать по ходу умел, а публичный `run_async` параметра не принимал."""

    def test_куски_приходят_по_ходу(self):
        куски, моменты = [], []

        def на_вывод(данные):
            куски.append(данные)
            моменты.append(time.monotonic())

        код = 'print("first")\ni = 0\nwhile i < 300000:\n    i = i + 1\nprint("last")\ni'
        r = _асинхронно(lambda: typhon_heavy.run_async(код, 10 ** 9, on_output=на_вывод))
        конец = time.monotonic()
        self.assertTrue(r.ok, r.error.message if r.error else "")
        текст = b"".join(к if isinstance(к, bytes) else к.encode() for к in куски)
        self.assertIn(b"first", текст)
        self.assertIn(b"last", текст)
        # Первый кусок пришёл заметно раньше результата — то есть по ходу, а не в конце.
        self.assertLess(моменты[0], конец - 0.05)

    def test_печать_доходит_и_при_ошибке(self):
        куски = []
        код = 'print("before")\n1 / 0'
        r = _асинхронно(lambda: typhon_heavy.run_async(код, ЗАПАС, on_output=куски.append))
        self.assertFalse(r.ok)
        self.assertEqual(r.error.kind, ErrorKind.ZERO_DIVISION)
        текст = b"".join(к if isinstance(к, bytes) else к.encode() for к in куски)
        self.assertIn(b"before", текст)

    def test_с_объектом_параметров(self):
        куски = []
        п = Параметры(source='print("obj")\n1', serotonin=ЗАПАС)
        r = _асинхронно(lambda: typhon_heavy.run_async(п, on_output=куски.append))
        self.assertTrue(r.ok)
        self.assertTrue(куски)

    def test_не_вызываемый_отвергается(self):
        with self.assertRaises(ValueError):
            _асинхронно(lambda: typhon_heavy.run_async("1", ЗАПАС, on_output="нет"))


# ───────────────────────── 2. configure(max_workers) ─────────────────────────

class РазмерСинхронногоПула(unittest.TestCase):

    def tearDown(self):
        _по_умолчанию()

    def test_max_workers_ограничивает_синхронный_run(self):
        typhon_heavy.configure(max_workers=1)
        код = "i = 0\nwhile i < 200000:\n    i = i + 1\ni"
        итоги, наибольшее = [], [0]
        стоп = threading.Event()

        def наблюдать():
            while not стоп.is_set():
                # Пул синхронного пути живёт на цикле двери; число живых — поле учёта, его
                # чтение из другого потока безопасно (целое, пишется под условием пула).
                пул = api._синхронный.pool
                if пул is not None:
                    наибольшее[0] = max(наибольшее[0], пул._total)
                time.sleep(0.005)

        наблюдатель = threading.Thread(target=наблюдать, daemon=True)
        наблюдатель.start()
        потоки = [threading.Thread(target=lambda: итоги.append(typhon_heavy.run(код, 10 ** 9)))
                  for _ in range(3)]
        for п in потоки:
            п.start()
        for п in потоки:
            п.join(120)
        стоп.set()
        наблюдатель.join(5)
        self.assertEqual(len(итоги), 3)
        self.assertTrue(all(р.ok for р in итоги))
        self.assertEqual(наибольшее[0], 1,
                         "синхронный пул поднял %d исполнителей при max_workers=1"
                         % наибольшее[0])


# ───────────────────────── 3. set_process_io и синхронный путь ─────────────────────────

class СчитающийЗапуск(DefaultHost):
    """Запуск процессов по умолчанию (дверь хоста), считающий запуски."""

    def __init__(self):
        super().__init__()
        self.запусков = 0

    async def spawn(self, command, env):
        self.запусков += 1
        return await super().spawn(command, env)


class ОтказывающийЗапуск(DefaultHost):
    async def spawn(self, command, env):
        raise OSError("launch is refused by policy")


class ЗапускПроцессовСинхронно(unittest.TestCase):
    """Подставленная реализация запуска обязана действовать и на синхронный `run`."""

    def tearDown(self):
        typhon_heavy.set_process_io(None)
        api._shutdown()

    def test_синхронный_run_идёт_через_подставленный_запуск(self):
        запуск = СчитающийЗапуск()
        typhon_heavy.set_process_io(запуск)
        r = typhon_heavy.run("2 + 3", ЗАПАС)
        self.assertTrue(r.ok, r.error.message if r.error else "")
        self.assertEqual(r.value, 5)
        self.assertGreaterEqual(запуск.запусков, 1, "run запустил процесс мимо set_process_io")

    def test_отказ_запуска_виден_синхронному_run(self):
        typhon_heavy.set_process_io(ОтказывающийЗапуск())
        r = typhon_heavy.run("2 + 3", ЗАПАС)
        self.assertFalse(r.ok, "run отработал, хотя подставленный запуск отказывает")
        self.assertEqual(r.error.kind, ErrorKind.WORKER_CRASHED)

    def test_analyze_и_каталог_тоже(self):
        запуск = СчитающийЗапуск()
        typhon_heavy.set_process_io(запуск)
        a = typhon_heavy.analyze("x + 1", ЗАПАС)
        self.assertTrue(a.ok)
        self.assertEqual(set(a.free), {"x"})
        self.assertGreaterEqual(запуск.запусков, 1)

    def test_сброс_возвращает_прежний_путь(self):
        typhon_heavy.set_process_io(ОтказывающийЗапуск())
        typhon_heavy.set_process_io(None)
        r = typhon_heavy.run("2 + 3", ЗАПАС)
        self.assertTrue(r.ok, r.error.message if r.error else "")


# ───────────────────────── 4. core_request_timeout ─────────────────────────

class ТаймаутОбработчикаЯдра(unittest.TestCase):
    """`core_request_timeout` принимался и возвращался, но не действовал нигде."""

    @classmethod
    def setUpClass(cls):
        typhon_heavy.allow_core_directory(_ЯДРА)
        typhon_heavy.allow_facade_directory(_ФАСАДЫ)

    def tearDown(self):
        _по_умолчанию()
        api._shutdown()

    @staticmethod
    def медленный(задержка=3.0):
        вызовы = []

        def обработчик(запрос):
            вызовы.append(запрос)
            time.sleep(задержка)
            return b"late"
        обработчик.вызовы = вызовы
        return обработчик

    def засечь(self, прогон):
        начало = time.monotonic()
        r = прогон()
        return r, time.monotonic() - начало

    def test_синхронный_путь(self):
        typhon_heavy.configure(core_request_timeout=0.3)
        обработчик = self.медленный()
        r, прошло = self.засечь(lambda: typhon_heavy.run(
            Параметры(**_файловые('f.read_bytes("/w/a.txt")', обработчик))))
        self.assertTrue(обработчик.вызовы, "обработчик не позван — тест ничего не проверил")
        self.assertFalse(r.ok)
        self.assertLess(прошло, 2.5, "прогон ждал обработчик %.1f с при пределе 0.3 с" % прошло)

    def test_асинхронный_путь_корутина(self):
        typhon_heavy.configure(core_request_timeout=0.3)
        вызовы = []

        async def обработчик(запрос):
            вызовы.append(запрос)
            await asyncio.sleep(3.0)
            return b"late"
        r, прошло = self.засечь(lambda: _асинхронно(lambda: typhon_heavy.run_async(
            Параметры(**_файловые('f.read_bytes("/w/a.txt")', обработчик)))))
        self.assertTrue(вызовы)
        self.assertFalse(r.ok)
        self.assertLess(прошло, 2.5)

    def test_в_текущем_процессе(self):
        typhon_heavy.configure(core_request_timeout=0.3)
        обработчик = self.медленный()
        r, прошло = self.засечь(lambda: typhon_heavy.run(
            Параметры(**_файловые('f.read_bytes("/w/a.txt")', обработчик),
                      run_in_current_process=True)))
        self.assertTrue(обработчик.вызовы)
        self.assertFalse(r.ok)
        self.assertLess(прошло, 2.5)

    def test_быстрый_обработчик_отвечает(self):
        typhon_heavy.configure(core_request_timeout=5.0)
        r = typhon_heavy.run(Параметры(**_файловые('f.read_bytes("/w/a.txt")',
                                                   _отвечающий(b"hi"))))
        self.assertTrue(r.ok, r.error.message if r.error else "")
        self.assertEqual(r.value, b"hi")


# ───────────────────────── 6. multiplier и потолок ─────────────────────────

class МножительНеСрезаетЗапас(unittest.TestCase):
    """Потолок 10⁹ ограничивает ПОДЪЁМ множителем, а не запас, заданный вызывающим."""

    def остаток(self, запас, множитель):
        r = typhon_heavy.run("1", запас, multiplier=множитель,
                             DANGER_run_in_current_process=True)
        self.assertTrue(r.ok)
        return r.serotonin_remaining

    def test_множитель_один_не_меняет_запас(self):
        без = typhon_heavy.run("1", 2_000_000_000, DANGER_run_in_current_process=True)
        self.assertEqual(self.остаток(2_000_000_000, 1), без.serotonin_remaining)
        self.assertGreater(без.serotonin_remaining, 10 ** 9)

    def test_подъём_упирается_в_потолок(self):
        self.assertLessEqual(self.остаток(5 * 10 ** 8, 10), 10 ** 9)
        self.assertGreater(self.остаток(5 * 10 ** 8, 10), 10 ** 9 - 1000)

    def test_подъём_большого_запаса_не_срезает_его(self):
        без = typhon_heavy.run("1", 2_000_000_000, DANGER_run_in_current_process=True)
        self.assertEqual(self.остаток(2_000_000_000, 2), без.serotonin_remaining)

    def test_уменьшение_работает(self):
        self.assertLess(self.остаток(2_000_000_000, 0.25), 5 * 10 ** 8)


# ───────────────────────── 9. одна проверка на оба входа ─────────────────────────

class ОднаПроверка(unittest.TestCase):
    """`run` и `TyphonHeavyRunParameters` отвергают и принимают одно и то же."""

    ПРАВИЛА = [["/w", "rw"]]

    def оба_отвергают(self, **поля):
        with self.assertRaises(ValueError, msg="объект принял %r" % поля):
            Параметры(**поля)
        аргументы = dict(поля)
        в_текущем = аргументы.pop("run_in_current_process", False)
        with self.assertRaises(ValueError, msg="run принял %r" % поля):
            typhon_heavy.run(DANGER_run_in_current_process=в_текущем, **аргументы)

    def оба_принимают(self, **поля):
        Параметры(**поля)
        аргументы = dict(поля)
        в_текущем = аргументы.pop("run_in_current_process", True)
        return typhon_heavy.run(DANGER_run_in_current_process=в_текущем, **аргументы)

    def test_ноль_серотонина_законен(self):
        r = self.оба_принимают(source="1", serotonin=0)
        self.assertFalse(r.ok)
        self.assertEqual(r.error.kind, ErrorKind.BURNOUT)

    def test_нет_серотонина(self):
        self.оба_отвергают(source="1")

    def test_серотонин_не_целый_или_отрицательный(self):
        for плохой in (1.5, True, "1", -1, 1 << 32):
            with self.subTest(serotonin=плохой):
                self.оба_отвергают(source="1", serotonin=плохой)

    def test_исходник_не_строка(self):
        for плохой in (42, [1], b"1"):
            with self.subTest(source=плохой):
                self.оба_отвергают(source=плохой, serotonin=ЗАПАС)

    def test_пустой_исходник_законен(self):
        r = self.оба_принимают(source="", serotonin=ЗАПАС)
        self.assertTrue(r.ok)
        self.assertIsNone(r.value)

    def test_множитель(self):
        for плохой in (0, -1, 1001, True, "2"):
            with self.subTest(multiplier=плохой):
                self.оба_отвергают(source="1", serotonin=ЗАПАС, multiplier=плохой)
        self.assertTrue(self.оба_принимают(source="1", serotonin=ЗАПАС, multiplier=1000).ok)

    def test_потолок_кортизола(self):
        for плохой in (0, -1, 1.5, True):
            with self.subTest(cortisol_cap=плохой):
                self.оба_отвергают(source="1", serotonin=ЗАПАС, cortisol_cap=плохой)

    def test_таймаут(self):
        for плохой in (0, -1, True, "5"):
            with self.subTest(timeout=плохой):
                self.оба_отвергают(source="1", serotonin=ЗАПАС, timeout=плохой)

    def test_таймаут_в_текущем_процессе(self):
        self.оба_отвергают(source="1", serotonin=ЗАПАС, timeout=5,
                           run_in_current_process=True)

    def test_входы_не_словарь(self):
        self.оба_отвергают(source="1", serotonin=ЗАПАС, inputs=[("x", 1)])

    def test_значения_не_список(self):
        self.оба_отвергают(source="1", serotonin=ЗАПАС, values="x")

    def test_фасады(self):
        for плохой in (42, [42], [""], ["/a.py", None]):
            with self.subTest(facade_module=плохой):
                self.оба_отвергают(source="1", serotonin=ЗАПАС, facade_module=плохой)

    def test_правила_без_ядра(self):
        self.оба_отвергают(source="1", serotonin=ЗАПАС, fs_rules=self.ПРАВИЛА, fs_base="/w")

    def test_ядро_без_правил(self):
        self.оба_отвергают(source="1", serotonin=ЗАПАС, core_module="/c.py")

    def test_правила_без_рабочего_каталога(self):
        self.оба_отвергают(source="1", serotonin=ЗАПАС, core_module="/c.py",
                           fs_rules=self.ПРАВИЛА)

    def test_пустые_правила(self):
        self.оба_отвергают(source="1", serotonin=ЗАПАС, core_module="/c.py",
                           fs_rules=[], fs_base="/w")

    def test_обработчик_без_ядра(self):
        self.оба_отвергают(source="1", serotonin=ЗАПАС, on_core_request=lambda з: b"")

    def test_обработчик_не_вызываемый(self):
        self.оба_отвергают(source="1", serotonin=ЗАПАС, core_module="/c.py",
                           fs_rules=self.ПРАВИЛА, fs_base="/w", on_core_request="нет")

    def test_пути_не_строки(self):
        for имя in ("core_module", "fs_base"):
            with self.subTest(поле=имя):
                поля = dict(source="1", serotonin=ЗАПАС, core_module="/c.py",
                            fs_rules=self.ПРАВИЛА, fs_base="/w")
                поля[имя] = 42
                self.оба_отвергают(**поля)

    def test_асинхронный_вход_проверяет_так_же(self):
        with self.assertRaises(ValueError):
            _асинхронно(lambda: typhon_heavy.run_async("1", ЗАПАС, multiplier=0))
        with self.assertRaises(ValueError):
            _асинхронно(lambda: typhon_heavy.run_async("1", ЗАПАС, core_module="/c.py",
                                                       fs_rules=self.ПРАВИЛА))

    def test_объект_вместе_с_аргументами_отвергается(self):
        п = Параметры(source="1", serotonin=ЗАПАС, run_in_current_process=True)
        with self.assertRaises(TypeError):
            typhon_heavy.run(п, ЗАПАС)
        with self.assertRaises(TypeError):
            typhon_heavy.run(п, multiplier=2)
        with self.assertRaises(TypeError):
            _асинхронно(lambda: typhon_heavy.run_async(п, inputs={"x": 1}))


# ───────────────────────── 10. on_core_request в текущем процессе ─────────────────────────

class КаналВТекущемПроцессе(unittest.TestCase):
    """Обработчик при `DANGER_run_in_current_process=True` молча игнорировался."""

    @classmethod
    def setUpClass(cls):
        typhon_heavy.allow_core_directory(_ЯДРА)
        typhon_heavy.allow_facade_directory(_ФАСАДЫ)

    def test_ядро_спрашивает_хозяина(self):
        обработчик = _отвечающий(b"in-process bytes")
        r = typhon_heavy.run(Параметры(**_файловые('f.read_bytes("/w/a.txt")', обработчик),
                                       run_in_current_process=True))
        self.assertTrue(r.ok, r.error.message if r.error else "")
        self.assertEqual(r.value, b"in-process bytes")
        self.assertTrue(any(з.startswith(b"GET") for з in обработчик.запросы))

    def test_обмен_платит(self):
        """Канал привязан к запасу прогона: обмен стоит не меньше цены обмена."""
        from typhon_heavy.core_channel import EXCHANGE_COST
        один = typhon_heavy.run(Параметры(**_файловые(
            'f.read_bytes("/w/a.txt")', _отвечающий()), run_in_current_process=True))
        два = typhon_heavy.run(Параметры(**_файловые(
            'f.read_bytes("/w/a.txt")\nf.read_bytes("/w/a.txt")', _отвечающий()),
            run_in_current_process=True))
        self.assertTrue(один.ok and два.ok)
        self.assertGreaterEqual(один.serotonin_remaining - два.serotonin_remaining,
                                EXCHANGE_COST)

    def test_исключение_обработчика_не_роняет_хозяина(self):
        def падающий(запрос):
            raise RuntimeError("host side broke")
        r = typhon_heavy.run(Параметры(**_файловые('f.read_bytes("/w/a.txt")', падающий),
                                       run_in_current_process=True))
        self.assertFalse(r.ok)
        self.assertNotEqual(r.error.kind, ErrorKind.INTERNAL)


if __name__ == "__main__":
    unittest.main()
