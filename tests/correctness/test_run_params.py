# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Объект параметров запуска: проверки при сборке, неизменяемость, порождение.

⚠ **Смысл в том, чтобы ошибка вылезла ПРИ СБОРКЕ, а не в середине прогона.** Как конструктор
`Facade` отвергает группу из одного члена: объект, который создался, отработает без сюрпризов.
"""

import os
import subprocess
import sys
import unittest

import typhon_heavy
from typhon_heavy import TyphonHeavyRunParameters as Параметры


ПРАВИЛА = [["/w", "rw"]]


class СборкаПроверяет(unittest.TestCase):

    def test_минимальный_набор_собирается(self):
        Параметры(source="1+1", serotonin=100000)

    def test_неверный_скрипт(self):
        for плохой in (42, [1], b"1"):
            with self.subTest(источник=плохой):
                with self.assertRaises(ValueError):
                    Параметры(source=плохой, serotonin=100000)

    def test_пустой_скрипт_законен(self):
        # Как в Python и как у `run`: пустой исходник исполняется, значение — None. Было:
        # объект его отвергал, а `run` принимал.
        for пустой in ("", "   "):
            with self.subTest(источник=пустой):
                Параметры(source=пустой, serotonin=100000)

    def test_ноль_запаса_законен(self):
        # Как у `run`: запас 0 законен, прогон сразу выгорает. Было: объект его отвергал.
        self.assertEqual(Параметры(source="1", serotonin=0).serotonin, 0)

    def test_запас_обязателен_и_целый(self):
        with self.assertRaises(ValueError):
            Параметры(source="1")
        for плохой in ("много", 1.5, True, -5, 1 << 32):
            with self.subTest(запас=плохой):
                with self.assertRaises(ValueError):
                    Параметры(source="1", serotonin=плохой)

    def test_множитель_отрицательный(self):
        # Множитель поднимает ОБА запаса, и отрицательный означал бы отрицательный запас.
        for плохой in (-1, 0, -0.5):
            with self.subTest(множитель=плохой):
                with self.assertRaises(ValueError):
                    Параметры(source="1", serotonin=100000, multiplier=плохой)

    def test_правила_без_ядра(self):
        # Правила есть, применять не к чему.
        with self.assertRaises(ValueError) as поймано:
            Параметры(source="1", serotonin=100000, fs_rules=ПРАВИЛА, fs_base="/w")
        self.assertIn("core_module", поймано.exception.args[0])

    def test_ядро_без_правил(self):
        # ⚠ Это доступ БЕЗ ОГРАНИЧЕНИЙ. Молча разрешить значило бы дать дыру по умолчанию.
        with self.assertRaises(ValueError) as поймано:
            Параметры(source="1", serotonin=100000, core_module="/c.py")
        self.assertIn("БЕЗ ОГРАНИЧЕНИЙ", поймано.exception.args[0])

    def test_обработчик_без_ядра(self):
        # Некому спрашивать. Молча проигнорировать — оставить хоста в уверенности, что канал
        # работает.
        with self.assertRaises(ValueError) as поймано:
            Параметры(source="1", serotonin=100000, on_core_request=lambda з: b"")
        self.assertIn("спрашивать некому", поймано.exception.args[0])

    def test_обработчик_не_вызываемый(self):
        with self.assertRaises(ValueError):
            Параметры(source="1", serotonin=100000, core_module="/c.py",
                      fs_rules=ПРАВИЛА, fs_base="/w", on_core_request="не функция")

    def test_правила_без_рабочего_каталога(self):
        with self.assertRaises(ValueError) as поймано:
            Параметры(source="1", serotonin=100000, core_module="/c.py", fs_rules=ПРАВИЛА)
        self.assertIn("fs_base", поймано.exception.args[0])

    def test_согласованный_полный_набор(self):
        Параметры(source="1", serotonin=100000, core_module="/c.py",
                  fs_rules=ПРАВИЛА, fs_base="/w", on_core_request=lambda з: b"")

    def test_пути_строками(self):
        # `facade_module` проверяется отдельно: он стал СПИСКОМ путей.
        for имя in ("core_module", "fs_base"):
            with self.subTest(поле=имя):
                with self.assertRaises(ValueError):
                    Параметры(source="1", serotonin=100000, **{имя: 42})

    def test_facade_module_список_или_строка(self):
        """⚠ Список путей: один скрипт законно работает с несколькими пакетами.

        Строка принимается как список из одного — ломать существующие вызовы ради формы
        незачем. А вот чужой тип внутри списка проглатывать нельзя.
        """
        П = Параметры
        self.assertEqual(П(source="1", serotonin=100000,
                           facade_module="/a.py").facade_module, ["/a.py"])
        self.assertEqual(П(source="1", serotonin=100000,
                           facade_module=["/a.py", "/b.py"]).facade_module,
                         ["/a.py", "/b.py"])
        for плохой in (42, [42], ["/a.py", None], [""]):
            with self.subTest(значение=плохой):
                with self.assertRaises((ValueError, TypeError)):
                    П(source="1", serotonin=100000, facade_module=плохой)

    def test_ПУСТОЙ_список_законен(self):
        # ⚠ `[]` означает «объявлено ничего — не видно ничего», и это законное состояние.
        # `None` означает совсем другое: «ограничения нет».
        п = Параметры(source="1", serotonin=100000, facade_module=[])
        self.assertEqual(п.facade_module, [])


class Неизменяемость(unittest.TestCase):
    """⚠ Иначе одна задача поправит параметры другой — а они идут через общий базовый набор."""

    def test_присвоение_отвергается(self):
        п = Параметры(source="1", serotonin=100000)
        for поле in ("source", "serotonin", "fs_rules"):
            with self.subTest(поле=поле):
                with self.assertRaises(AttributeError):
                    setattr(п, поле, "что-то")

    def test_удаление_отвергается(self):
        п = Параметры(source="1", serotonin=100000)
        with self.assertRaises(AttributeError):
            del п.source

    def test_with_source_НЕ_ПОРТИТ_исходный(self):
        база = Параметры(source="первый", serotonin=100000)
        новый = база.with_source("второй")
        self.assertEqual(база.source, "первый")
        self.assertEqual(новый.source, "второй")
        self.assertIsNot(база, новый)

    def test_replace_проверяет_заново(self):
        # Изменив одно поле, легко разрушить согласованность.
        база = Параметры(source="1", serotonin=100000, core_module="/c.py",
                         fs_rules=ПРАВИЛА, fs_base="/w", on_core_request=lambda з: b"")
        with self.assertRaises(ValueError):
            база.replace(core_module=None)

    def test_replace_отвергает_неизвестное_поле(self):
        п = Параметры(source="1", serotonin=100000)
        with self.assertRaises(ValueError) as поймано:
            п.replace(нетТакогоПоля=1)
        self.assertIn("неизвестные параметры", поймано.exception.args[0])

    def test_переиспользование_базы(self):
        база = Параметры(serotonin=100000, source="заглушка")
        for скрипт in ("1+1", "2+2", "3+3"):
            with self.subTest(скрипт=скрипт):
                self.assertEqual(база.with_source(скрипт).source, скрипт)
        self.assertEqual(база.source, "заглушка")


class RunПринимаетОбъект(unittest.TestCase):

    def test_прогон_через_объект(self):
        п = Параметры(source="2+3", serotonin=100000, run_in_current_process=True)
        self.assertEqual(typhon_heavy.run(п).value, 5)

    def test_старый_вызов_цел(self):
        self.assertEqual(
            typhon_heavy.run("2+3", 100000, DANGER_run_in_current_process=True).value, 5)

    def test_repr_не_показывает_скрипт_целиком(self):
        # Скрипт может быть длинным, а в отладочном выводе он лишний.
        п = Параметры(source="x" * 500, serotonin=100000)
        self.assertNotIn("xxxxx", repr(п))
        self.assertIn("500 символов", repr(п))

    def test_repr_не_показывает_обработчик(self):
        п = Параметры(source="1", serotonin=100000, core_module="/c.py",
                      fs_rules=ПРАВИЛА, fs_base="/w", on_core_request=lambda з: b"")
        self.assertIn("<задан>", repr(п))


if __name__ == "__main__":
    unittest.main()


class АсинхронныйПутьСОбъектом(unittest.TestCase):
    """⚠ Тест, о котором врал комментарий в `api.py`.

    Там было написано: «Поймано тестом, который я написал, признав этот путь непроверенным».
    **Этого теста не существовало.** В коде стояло утверждение о проверке, которой нет — ровно
    та болезнь, о которой сам же комментарий и предупреждал.

    А путь при этом был сломан: в `run_async` стояли ДВА блока разбора объекта, первый —
    синхронная копия из `run` с `return`. Она перехватывала объект, и `run_async(объект)`
    падал с «run() вызвана изнутри работающего цикла событий».

    Чтением это не ловится: оба блока по отдельности выглядят правильно. Ловится запуском.
    """

    def прогнать(self, п):
        import asyncio

        async def сценарий():
            r = await typhon_heavy.run_async(п)
            await typhon_heavy.aclose()
            return r
        return asyncio.run(сценарий())

    def test_run_async_принимает_ОБЪЕКТ(self):
        r = self.прогнать(Параметры(source="2+3", serotonin=10 ** 6))
        self.assertTrue(r.ok, r.error.message if r.error else "")
        self.assertEqual(r.value, 5)

    def test_объект_и_аргументы_дают_ОДНО_И_ТО_ЖЕ(self):
        import asyncio

        async def через_аргументы():
            r = await typhon_heavy.run_async("2+3", 10 ** 6)
            await typhon_heavy.aclose()
            return r
        объектом = self.прогнать(Параметры(source="2+3", serotonin=10 ** 6))
        аргументами = asyncio.run(через_аргументы())
        self.assertEqual(объектом.value, аргументами.value)

    def test_with_source_работает_и_асинхронно(self):
        база = Параметры(source="заглушка", serotonin=10 ** 6)
        r = self.прогнать(база.with_source("10 * 10"))
        self.assertEqual(r.value, 100)

    def test_синхронный_путь_не_сломан(self):
        # Оба входа обязаны принимать объект: асинхронный — не урезанный вариант синхронного.
        п = Параметры(source="2+3", serotonin=10 ** 6, run_in_current_process=True)
        self.assertEqual(typhon_heavy.run(п).value, 5)


class ТаймаутВПараметрах(unittest.TestCase):
    """⚠ Поля не было вовсе: таймаут задачи был зашит намертво — 300 секунд.

    Хост, которому нужен быстрый отказ (интерактивный запрос) или наоборот долгое ожидание
    (пачка файлов), не мог сказать этого вовсе.
    """

    def test_поле_есть(self):
        self.assertIn("timeout", Параметры.__slots__)

    def test_умолчание_None(self):
        # `None` — «взять умолчание пула», а не «ждать вечно»: иначе забывший поле хост
        # получил бы зависание вместо разумного предела.
        self.assertIsNone(Параметры(source="1", serotonin=100000).timeout)

    def test_принимает_число(self):
        self.assertEqual(Параметры(source="1", serotonin=100000, timeout=5).timeout, 5)
        self.assertEqual(Параметры(source="1", serotonin=100000, timeout=0.5).timeout, 0.5)

    def test_отвергает_неположительный(self):
        # Ноль означал бы «не ждать вовсе», и задача умирала бы, не начавшись.
        for плохой in (0, -1, -0.5):
            with self.subTest(таймаут=плохой):
                with self.assertRaises(ValueError):
                    Параметры(source="1", serotonin=100000, timeout=плохой)

    def test_отвергает_не_число(self):
        for плохой in ("5", [5], True):
            with self.subTest(таймаут=плохой):
                with self.assertRaises(ValueError):
                    Параметры(source="1", serotonin=100000, timeout=плохой)

    def test_срабатывает_НА_САМОМ_ДЕЛЕ(self):
        """⚠ Проверка запуском, а не наличием поля: поле можно завести и не пробросить —
        ровно так и было с `on_core_request` в асинхронном пути.

        ⚠ Первая версия теста мутацию НЕ ЛОВИЛА: задача упиралась в серотонин раньше
        таймаута, и `ok` был ложным по другой причине. Тест «падал правильно», проверяя не то.

        Теперь проверяется ВИД отказа и ВРЕМЯ: таймаут обязан прийти раньше выгорания, и
        прогон обязан уложиться в секунды, а не в пять минут зашитого умолчания.
        """
        import time
        from typhon_heavy.errors import ErrorKind
        п = Параметры(source="i = 0\nwhile i < 1000000000:\n    i = i + 1\ni",
                      serotonin=2 * 10 ** 9, timeout=1.0)
        начало = time.monotonic()
        r = typhon_heavy.run(п)
        прошло = time.monotonic() - начало
        typhon_heavy.api._shutdown()
        self.assertFalse(r.ok)
        self.assertEqual(r.error.kind, ErrorKind.TIMEOUT,
                         "отказ не по таймауту, а %s — тест проверяет не то" % r.error.kind)
        self.assertLess(прошло, 30,
                        "прогон занял %.1f с при таймауте 1 с — значит таймаут не доехал"
                        % прошло)


class НастройкаПределов(unittest.TestCase):
    """⚠ Три числа были зашиты намертво, дотянуться неоткуда."""

    def tearDown(self):
        typhon_heavy.configure(max_workers=16, task_timeout=900.0,
                               core_request_timeout=30.0)

    def test_умолчание_сторожа_15_минут(self):
        # 0.11.1: было 5 минут. Скрипт в среде идёт в сотни раз медленнее CPython: решатель,
        # которому в CPython нужно 0,2 с, здесь идёт минуту, и при пятикратном запасе
        # серотонина сторож снимал задачу раньше, чем запас кончался. Свежий процесс — потому
        # что другие тесты меняют настройку.
        код = ("import typhon_heavy\n"
               "from typhon_heavy.pool import async_process, async_pool\n"
               "import inspect\n"
               "print(typhon_heavy.get_configuration()['task_timeout'])\n"
               "print(async_process.DEFAULT_TIMEOUT_SECONDS)\n"
               "print(inspect.signature(async_pool.AsyncWorkerPool)"
               ".parameters['task_timeout'].default)\n")
        корень = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        вывод = subprocess.run([sys.executable, "-c", код], capture_output=True, text=True,
                               cwd=корень, timeout=60)
        self.assertEqual(вывод.returncode, 0, вывод.stderr)
        self.assertEqual(вывод.stdout.split(), ["900.0", "900", "900"])

    def test_configure_меняет_и_возвращает(self):
        итог = typhon_heavy.configure(max_workers=4, task_timeout=42.0)
        self.assertEqual(итог["max_workers"], 4)
        self.assertEqual(итог["task_timeout"], 42.0)
        self.assertEqual(typhon_heavy.get_configuration()["max_workers"], 4)

    def test_get_configuration_отдаёт_КОПИЮ(self):
        # Правка мимо `configure` не сбросила бы пулы, и настройка разъехалась бы с живыми
        # воркерами: часть задач шла бы по новым правилам, часть по старым.
        к = typhon_heavy.get_configuration()
        к["max_workers"] = 999
        self.assertNotEqual(typhon_heavy.get_configuration()["max_workers"], 999)

    def test_отдельные_ручки(self):
        typhon_heavy.set_pool_limits(8)
        self.assertEqual(typhon_heavy.get_configuration()["max_workers"], 8)
        typhon_heavy.set_timeouts(task_timeout=7.0, core_request_timeout=3.0)
        настройка = typhon_heavy.get_configuration()
        self.assertEqual(настройка["task_timeout"], 7.0)
        self.assertEqual(настройка["core_request_timeout"], 3.0)

    def test_отвергает_бессмыслицу(self):
        for правка in ({"max_workers": 0}, {"max_workers": -1}, {"max_workers": 1.5},
                       {"task_timeout": 0}, {"task_timeout": -5},
                       {"core_request_timeout": 0}):
            with self.subTest(правка=правка):
                with self.assertRaises(ValueError):
                    typhon_heavy.configure(**правка)

    def test_configure_СБРАСЫВАЕТ_пулы(self):
        """⚠ Мутация «настройка не сбрасывает пулы» выжила: тестов на это не было.

        Живые воркеры созданы со старыми пределами. Оставить их — получить дерево, где часть
        задач идёт по новым правилам, а часть по старым, причём непредсказуемо: смотря какой
        воркер свободен.
        """
        typhon_heavy.run("1+1", 10 ** 6)          # поднимаем воркера
        пул_до = typhon_heavy.api._синхронный.pool
        self.assertIsNotNone(пул_до, "воркер не поднялся, тест ничего не проверит")
        typhon_heavy.configure(max_workers=3)
        self.assertIsNot(typhon_heavy.api._синхронный.pool, пул_до,
                         "после configure остался прежний пул со старыми пределами")

    def test_настройка_ДЕЙСТВУЕТ_на_прогон(self):
        # Проверка запуском: настройка, которая не доходит до пула, бесполезна.
        typhon_heavy.configure(max_workers=2)
        r = typhon_heavy.run("2+3", 10 ** 6)
        self.assertTrue(r.ok, r.error.message if r.error else "")
        self.assertEqual(r.value, 5)
        typhon_heavy.api._shutdown()
