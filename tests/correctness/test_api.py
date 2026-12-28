# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Тесты публичной поверхности (typhon_heavy.run / typhon_heavy.run_async).

Публичный вход по умолчанию гоняет код в ОТДЕЛЬНОМ процессе через пул-одиночку; флаг
DANGER_run_in_current_process=True — в текущем процессе. Раньше эти пути не были покрыты (тесты звали
внутреннее ядро напрямую), здесь закрываем: оба режима, входные данные, сохранение топологии ссылок через
процесс, распространение ошибок, выгорание, проверка влезания серотонина в 32 бита, асинхронный путь."""

import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

import typhon_heavy
from typhon_heavy import run, run_async, RunResult, ErrorKind
from typhon_heavy.api import _shutdown
from typhon_heavy.config import SEROTONIN_TRANSPORT_MAX

BIG = 10 ** 6


class _Base(unittest.TestCase):
    def tearDown(self):
        _shutdown()                       # закрыть пул-одиночку между тестами


class ПовторныеОпределения(unittest.TestCase):
    """⚠ В модуле не должно быть двух определений одного имени.

    Найдено потребителем: `def catalog` стоял в `api.py` дважды. Проверка на все дубли нашла
    ещё четыре — целый блок из пяти функций был вставлен повторно, и работала именно копия.

    Само по себе это безвредно, пока тела совпадают. Опасно другое: у `registered_libraries`
    тела уже РАЗОШЛИСЬ — значит одну копию правили, а вторую нет, и действовала
    неправленая. Так расходятся и поведение с документацией.

    Тот же след, что у дефекта с `run_async`: копия вставлена, оригинал не убран.
    """

    ФАЙЛЫ = ("api.py", "evaluator.py", "run_params.py", "core_channel.py",
             "milieu.py", "trace.py")

    def test_нет_повторных_определений(self):
        import collections
        import os
        import re
        корень = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
            os.path.abspath(__file__)))), "typhon_heavy")
        for имя_файла in self.ФАЙЛЫ:
            путь = os.path.join(корень, имя_файла)
            if not os.path.isfile(путь):
                continue
            with self.subTest(файл=имя_файла):
                with open(путь, encoding="utf-8") as f:
                    исходник = f.read()
                # Только верхнеуровневые: методы классов с одинаковыми именами в разных
                # классах — норма.
                имена = re.findall(r"^(?:async )?def (\w+)\(", исходник, re.M)
                дубли = {и: н for и, н in collections.Counter(имена).items() if н > 1}
                self.assertEqual(дубли, {},
                                 "повторные определения в %s: %s" % (имя_файла, дубли))


class TestPublicSurface(_Base):
    def test_exports(self):
        # Сторож публичной поверхности: список перечисляется ЯВНО, поэтому всякое
        # расширение видно в диффе и требует осознанного решения.
        #
        # Пять имён снизу — расширение Typhon++ (шаг 3). Все они операции ХОСТА, которые
        # зовут из питона до запуска скрипта; в самом языке их нет и быть не может — там
        # нет `import` и нет имени, по которому сюда можно обратиться. Это проверяется
        # отдельно, в test_facade.РегистрацияНедоступнаИзЯзыка.
        self.assertEqual(set(typhon_heavy.__all__),
                         {"run", "run_async", "RunResult", "analyze", "analyze_async", "AnalyzeResult",
                          "TyphonError", "ErrorKind", "Position", "tre",
                          # Заход 2: фасад стал объектом, register_custom_objects удалён —
                          # набор аргументов можно было собрать наполовину, объект либо
                          # создался, либо нет.
                          # Объект параметров запуска: тринадцать разнородных аргументов
                          # свелись в вещь, которую можно собрать, проверить и передать
                          # целиком — как Facade для описания библиотеки.
                          "TyphonHeavyRunParameters",
                          # Закрытие асинхронного пула и подстановка запуска процессов.
                          "aclose", "set_process_io",
                          # ⚠ Настройка пределов. Раньше размер пула (16), таймаут задачи
                          # (300 с) и таймаут обработчика (30 с) были зашиты намертво:
                          # хост со своей нагрузкой не мог сказать об этом вовсе.
                          "configure", "get_configuration",
                          "set_pool_limits", "set_timeouts",
                          # ⚠ Пределы памяти (жёсткая стена + мягкий монитор)
                          # были зашиты в config.py и снаружи не задавались.
                          "set_memory_limits",
                          # Каталог пакетов: имена и описания живут ВНУТРИ файлов фасадов, а
                          # исполнять их у себя вызывающий не может — за фасадом настоящая
                          # библиотека, бывает и бинарь.
                          "catalog", "catalog_async",
                          "register_facade", "unregister_facade",
                          "help_group", "help_members", "Facade", "Group",
                          "registered_types",
                          "TyphonCustomType",
                          # ⚠ Метка вместо наследования: фасад больше не тянет Typhon ради
                          # двух полей и потому импортируется в обычном Python.
                          "typhon_type", "typhon_visible", "typhon_release", "Milieu",
                          # Шаг 7: передача под псевдонимом и белый список каталогов.
                          # Обе — операции ХОЗЯИНА, из питона, до запуска скрипта; в языке
                          # их нет и быть не может.
                          "create", "allow_facade_directory",
                          # Слой правил ФС: белый список каталогов с ЯДРАМИ — отдельный от
                          # каталогов фасадов. Ядро ФС и фасад пишут разные люди, и смешав
                          # списки, дали бы одному право подсунуть другое.
                          "allow_core_directory",
                          # Настройки модулей-поставщиков.
                          "set_provider_settings", "get_provider_settings",
                          # Самоописывающийся фасад: промпт для языковой модели,
                          # собранный из белого списка зарегистрированных типов.
                          # Промпты: язык, фасады и оба вместе. Язык добавлен потому, что
                          # без него модель судит о нём по описанию библиотеки и делает
                          # вывод «модулей нет» — живой прогон показал, что так теряется
                          # весь math, и потеря тихая.
                          "get_facades_prompt", "get_language_prompt",
                          "get_language_and_facades_prompt", "registered_libraries",
                          # ТЗ №3: дверь хоста — всё, чем хостовая часть касается внешнего
                          # мира, идёт через неё. Контракт общий с TyphonLight 0.6.x.
                          "set_host", "get_host", "HostMethods", "describe_worker",
                          "ProcessIOMethods",
                          # 0.10.0: протокол объекта фасада — пометки, «не моё», конец потока.
                          # Разметка фасада, как typhon_visible: в языке их нет.
                          "typhon_getitem", "typhon_setitem", "typhon_delitem",
                          "typhon_delattr", "typhon_iter", "typhon_next", "typhon_len",
                          "typhon_contains", "typhon_bool", "typhon_str", "typhon_repr",
                          "typhon_int", "typhon_float", "typhon_operator", "typhon_unary",
                          "typhon_compare", "typhon_exclude", "NOT_MINE", "STOP",
                          # 0.11.0: вызов типа как класса (`Font(bold=True)`).
                          "typhon_constructor"})

    def test_returns_run_result(self):
        r = run("2 + 3", BIG)
        self.assertIsInstance(r, RunResult)


class TestProcessPath(_Base):
    def test_simple(self):
        r = run("2 + 3", BIG)
        self.assertTrue(r.ok)
        self.assertEqual(r.value, 5)

    def test_inputs(self):
        r = run("x * y", BIG, inputs={"x": 6, "y": 7})
        self.assertTrue(r.ok)
        self.assertEqual(r.value, 42)

    def test_topology_preserved_across_process(self):
        r = run("a = [1, 2]\n[a, a]", BIG)
        self.assertTrue(r.ok)
        self.assertEqual(r.value, [[1, 2], [1, 2]])
        self.assertIs(r.value[0], r.value[1])         # общая ссылка доехала 1 в 1

    def test_error_propagates(self):
        r = run("1 / 0", BIG)
        self.assertFalse(r.ok)
        self.assertEqual(r.error.kind, ErrorKind.ZERO_DIVISION)


class TestCurrentProcessPath(_Base):
    def test_simple(self):
        r = run("2 + 3", BIG, DANGER_run_in_current_process=True)
        self.assertTrue(r.ok)
        self.assertEqual(r.value, 5)

    def test_inputs(self):
        r = run("x * y", BIG, inputs={"x": 6, "y": 7}, DANGER_run_in_current_process=True)
        self.assertTrue(r.ok)
        self.assertEqual(r.value, 42)

    def test_name_error(self):
        r = run("undefined_name", BIG, DANGER_run_in_current_process=True)
        self.assertFalse(r.ok)
        self.assertEqual(r.error.kind, ErrorKind.NAME)

    def test_burnout(self):
        r = run("9 ** 99999", 1, DANGER_run_in_current_process=True)   # запас 1 — выгорит сразу
        self.assertFalse(r.ok)
        self.assertEqual(r.error.kind, ErrorKind.BURNOUT)


class TestSerotoninTransportCheck(_Base):
    def test_rejects_over_u32(self):
        with self.assertRaises(ValueError):
            run("1", SEROTONIN_TRANSPORT_MAX + 1)

    def test_rejects_over_u32_in_current_process(self):
        with self.assertRaises(ValueError):
            run("1", SEROTONIN_TRANSPORT_MAX + 1, DANGER_run_in_current_process=True)

    def test_accepts_max(self):
        r = run("1", SEROTONIN_TRANSPORT_MAX, DANGER_run_in_current_process=True)
        self.assertTrue(r.ok)


class TestAsyncPath(unittest.IsolatedAsyncioTestCase):
    async def asyncTearDown(self):
        await typhon_heavy.aclose()

    async def test_run_async(self):
        r = await run_async("7 * 6", BIG)
        self.assertTrue(r.ok)
        self.assertEqual(r.value, 42)

    async def test_run_async_inputs(self):
        r = await run_async("a + b", BIG, inputs={"a": 20, "b": 22})
        self.assertTrue(r.ok)
        self.assertEqual(r.value, 42)


class TestPoolSingleton(_Base):
    def test_pool_recreated_after_shutdown(self):
        r1 = run("1 + 1", BIG)
        self.assertEqual(r1.value, 2)
        _shutdown()                                   # закрыли одиночку
        r2 = run("2 + 2", BIG)                         # пул создаётся заново, лениво
        self.assertEqual(r2.value, 4)


if __name__ == "__main__":
    unittest.main()
