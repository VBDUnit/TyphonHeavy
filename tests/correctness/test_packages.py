# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Пакеты на прогон: видимость типов и режим каталога.

⚠ **Главный класс — `ВидимостьНаПрогон`, и главный тест в нём — про ПЕРЕИСПОЛЬЗОВАННЫЙ
воркер.** Он отличает настоящую починку от видимости починки.

Причина: реестр типов НЕ сбрасывается между задачами, и это правильно — типы конфигурация
процесса, повторный импорт создал бы другие классы с теми же именами. Но следствие: фасад,
загруженный вчерашней задачей, для сегодняшней остаётся зарегистрированным. Без проверки
видимости воркер сходится к «видно всё, что когда-либо запрашивали», и объявление пакетов
перестаёт что-либо значить.

На СВЕЖЕМ воркере тест пройдёт и без правки — потому и нужен именно переиспользованный.
"""

import os
import unittest

import typhon_heavy

_КОРЕНЬ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_ФАСАДЫ = os.path.join(_КОРЕНЬ, "tests_unknown")
_ЯДРА = os.path.join(_КОРЕНЬ, "facades")

ПАКЕТ_A = os.path.join(_ЯДРА, "tablefacade.py")            # TableFacade: Таблица, Колонка
ПАКЕТ_B = os.path.join(_ФАСАДЫ, "_facades_sample.py")      # TestFacades: Картинка и др.
СЛОМАННЫЙ = os.path.join(_ФАСАДЫ, "_broken_facade.py")

БОЛЬШОЙ = 5 * 10 ** 6


def настроить():
    typhon_heavy.allow_facade_directory(_ФАСАДЫ)
    typhon_heavy.allow_facade_directory(_ЯДРА)


class ВидимостьНаПрогон(unittest.TestCase):
    """⚠ ГЛАВНЫЙ КЛАСС."""

    @classmethod
    def setUpClass(cls):
        настроить()

    @classmethod
    def tearDownClass(cls):
        typhon_heavy.api._shutdown()

    def test_объявленный_пакет_ВИДЕН(self):
        r = typhon_heavy.run("t.ширина", БОЛЬШОЙ,
                             values=[typhon_heavy.create("Таблица", as_="t")],
                             facade_module=[ПАКЕТ_A])
        self.assertTrue(r.ok, r.error.message if r.error else "")

    def test_НЕОБЪЯВЛЕННЫЙ_на_ПЕРЕИСПОЛЬЗОВАННОМ_воркере(self):
        """⚠ КЛЮЧЕВОЙ ТЕСТ. Отличает починку от видимости починки.

        Сначала гоняем задачу с пакетом B — воркер его загружает и запоминает навсегда.
        Потом на ТОМ ЖЕ воркере просим тип B, объявив только A.

        На свежем воркере это прошло бы и без правки: тип просто не был бы зарегистрирован.
        Здесь он зарегистрирован — и всё равно не должен быть виден.
        """
        первый = typhon_heavy.run("img.имя()", БОЛЬШОЙ,
                                  values=[typhon_heavy.create("Картинка", as_="img")],
                                  facade_module=[ПАКЕТ_B])
        self.assertTrue(первый.ok, "подготовка не удалась: %s"
                        % (первый.error.message if первый.error else ""))

        второй = typhon_heavy.run("img.имя()", БОЛЬШОЙ,
                                  values=[typhon_heavy.create("Картинка", as_="img")],
                                  facade_module=[ПАКЕТ_A])
        self.assertFalse(второй.ok, "необъявленный пакет доступен — объявление ничего не значит")
        self.assertIn("is not defined", второй.error.message)

    def test_текст_отказа_как_ПРИ_ОПЕЧАТКЕ(self):
        """Для скрипта необъявленный пакет должен выглядеть как опечатка.

        ⚠ Не «доступ запрещён»: разница между «нет» и «нельзя» — сведения, которых скрипту
        знать незачем. По ним он узнал бы, какие пакеты существуют, но недоступны.
        """
        r = typhon_heavy.run("t.ширина", БОЛЬШОЙ,
                             values=[typhon_heavy.create("Таблица", as_="t")],
                             facade_module=[ПАКЕТ_B])
        self.assertFalse(r.ok)
        сообщение = r.error.message
        self.assertIn("is not defined", сообщение)
        for запретное in ("запрещ", "не разреш", "доступ", "пакет"):
            self.assertNotIn(запретное, сообщение.lower(),
                             "отказ выдаёт, что тип существует, но недоступен: %r" % сообщение)

    def test_ПУСТОЙ_список_не_даёт_ничего(self):
        # ⚠ `[]` — законное значение и означает «объявлено ничего». `None` означает совсем
        # другое: «ограничения нет».
        r = typhon_heavy.run("t.ширина", БОЛЬШОЙ,
                             values=[typhon_heavy.create("Таблица", as_="t")],
                             facade_module=[])
        self.assertFalse(r.ok)
        self.assertIn("is not defined", r.error.message)

    def test_два_пакета_оба_видны(self):
        r = typhon_heavy.run("img.имя()", БОЛЬШОЙ,
                             values=[typhon_heavy.create("Картинка", as_="img")],
                             facade_module=[ПАКЕТ_A, ПАКЕТ_B])
        self.assertTrue(r.ok, r.error.message if r.error else "")

    def test_порядок_путей_сохраняется(self):
        # Порядок определяет порядок в промпте: модель читает сверху вниз и первой должна
        # видеть точку входа.
        from typhon_heavy import TyphonHeavyRunParameters as П
        п = П(source="1", serotonin=БОЛЬШОЙ, facade_module=[ПАКЕТ_B, ПАКЕТ_A])
        self.assertEqual(п.facade_module, [ПАКЕТ_B, ПАКЕТ_A])

    def test_ВЛОЖЕННАЯ_загрузка_связывает_имена_верно(self):
        """⚠ Дефект, найденный тестом второго пояса.

        Файл фасада может при импорте загрузить ДРУГОЙ фасад — так делает недисциплинированный
        фасад, отдающий чужие типы. Связка «путь → имя» велась одной переменной, и внутренняя
        загрузка перезаписывала её: `_facades_sample.py` получал имя `CrossPkg`.

        Плюс стек не снимался при выходе — течь, из-за которой имя следующего пакета
        связалось бы с файлом, который уже не грузится.
        """
        from typhon_heavy.values import DANGER_factory as factory
        from typhon_heavy.values import DANGER_loader as loader
        КРОСС = os.path.join(_ФАСАДЫ, "_crosspkg_facade.py")
        factory._ИМЕНА_ПАКЕТОВ.clear()
        loader.load_facade_module(КРОСС)
        self.assertEqual(factory.facade_name_of(КРОСС), "CrossPkg")
        self.assertEqual(factory.facade_name_of(ПАКЕТ_B), "TestFacades")
        self.assertEqual(factory._ЗАГРУЖАЕТСЯ_СЕЙЧАС, [], "стек загрузки течёт")

    def test_повторная_загрузка_НЕ_ТЕРЯЕТ_имя(self):
        """⚠ Дефект, найденный переносом видимости на реестр.

        Связка «путь → имя пакета» строилась сравнением «какие библиотеки появились после
        импорта». Работало ровно один раз: при повторной загрузке того же файла — а её делает
        КАЖДЫЙ прогон, объявивший пакет, — новых библиотек не появляется, и связка оставалась
        пустой. Прогон получал «имя не определено» на собственном объявленном пакете.

        Теперь имя запоминается в момент регистрации.
        """
        from typhon_heavy.values import DANGER_factory as factory
        from typhon_heavy.values import DANGER_loader as loader
        loader.load_facade_module(ПАКЕТ_A)
        первое = factory.facade_name_of(ПАКЕТ_A)
        factory._ИМЕНА_ПАКЕТОВ.clear()
        loader.load_facade_module(ПАКЕТ_A)
        self.assertEqual(factory.facade_name_of(ПАКЕТ_A), первое)
        self.assertTrue(первое)


class ВторойПояс(unittest.TestCase):
    """Метод объявленного пакета вернул объект типа из необъявленного.

    Архитектурно такой фасад невалиден: библиотеки автономны, написаны на голом stdlib и друг
    про друга не знают — принимать чужие типы им нечем. Но недисциплинированный фасад должен
    упереться в отказ, а не протащить объект в язык.
    """

    @classmethod
    def setUpClass(cls):
        настроить()

    def test_возврат_ЧУЖОГО_типа_отвергается(self):
        """⚠ Тест, без которого мутация «второй пояс снят» ВЫЖИВАЛА.

        Фасад `CrossPkg` объявляет метод, возвращающий `Картинка` — тип пакета `TestFacades`.
        Прогон объявляет только `CrossPkg`. Объект чужого пакета не должен попасть в язык.

        ⚠ Написать такой фасад оказалось непросто, и две первые попытки проверяли НЕ ТО:

            аннотация `-> object`   отказ приходил раньше, от проверки соответствия
                                    аннотации возврата
            импорт внутри метода    файл не загружался: реестр требует, чтобы обещанный
                                    тип возврата был известен УЖЕ при регистрации

        Работает третья: чужой пакет грузится при импорте файла, и фасад честно объявляет
        `-> "Картинка"`. Так и выглядит настоящий недисциплинированный фасад — он знает про
        чужой пакет и умеет отдавать его объекты.
        """
        КРОСС = os.path.join(_ФАСАДЫ, "_crosspkg_facade.py")
        r = typhon_heavy.run("p.чужой()", БОЛЬШОЙ,
                             values=[typhon_heavy.create("Проводник", as_="p")],
                             facade_module=[КРОСС])
        self.assertFalse(r.ok, "объект необъявленного пакета протащен в язык")
        # ⚠ Текст — «имя не определено», как при опечатке. Прежний советовал скрипту
        # `register_custom_objects`: совет, которого он не может исполнить, и сведения об
        # устройстве, которых ему знать незачем. Плюс он был неверен: тип КАК РАЗ
        # зарегистрирован, просто не объявлен на этот прогон.
        self.assertIn("Картинка", r.error.message)
        self.assertIn("is not defined", r.error.message)
        self.assertNotIn("register", r.error.message)
        typhon_heavy.api._shutdown()

    def test_видимость_живёт_на_реестре_экземпляров(self):
        """⚠ Носитель контекста — реестр экземпляров, а не отдельный параметр.

        Сначала я протащил `allowed_types` через шесть сигнатур, включая рекурсию
        `завернуть_возврат`. Архитектор заметил, что это странно: должно быть несколько мест
        проверки, а остальные к ним обращаются.

        Он был прав — реестр экземпляров уже передаётся во все точки границы и живёт ровно
        прогон. Проверяется здесь, чтобы следующий не завёл второй носитель.
        """
        from typhon_heavy.values.DANGER_registry import InstanceRegistry
        self.assertIn("allowed_types", InstanceRegistry.__slots__)

    def test_ops_не_знает_про_видимость(self):
        # Модуль операций не должен знать про пакеты вовсе: он про язык, а не про доступ.
        import inspect

        from typhon_heavy.values import DANGER_ops
        self.assertNotIn("allowed_types", inspect.getsource(DANGER_ops))


class ИменаКастомныхТиповВЯзыке(unittest.TestCase):
    """⚠ Главное для Heavy, и я это упустил при заходе «типы становятся значениями».

    Кастомные типы — смысл существования Heavy: Light отличается ровно тем, что здесь можно
    пробрасывать типы снаружи. И в языке, ради них созданном, при задаче «сделать тип
    значением» их пропустили.

    Причём готовое рассуждение у меня было — при разборе `tre` и `math`: «заводить второе имя
    ради случая, который в скриптах не встречается, значило бы плодить сущности». Разбор верный
    для модулей: их два, они служебные. Для кастомных вывод ОБРАТНЫЙ — их много, они приходят
    снаружи, и проверять их тип обычное дело. Тот же вопрос я себе не задал.

    Правило: **имя типа видно, если фасад, его объявивший, подключён на этот прогон.**
    """

    @classmethod
    def setUpClass(cls):
        настроить()

    def прогон(self, код, фасады=(ПАКЕТ_A,), тип="Таблица", имя="т"):
        return typhon_heavy.run(код, БОЛЬШОЙ,
                                values=[typhon_heavy.create(тип, as_=имя)],
                                facade_module=list(фасады),
                                DANGER_run_in_current_process=True)

    # ⚠ 0.11.0: ГОЛОГО ИМЕНИ ТИПА БОЛЬШЕ НЕТ (решение архитектора: «как в Python»). Тип
    # берётся у объекта (`type(т)`) или из модуля фасада (`Image.Image`, `from … import …` —
    # см. `test_type_names_python`). Здесь — то, что осталось от правила видимости.

    def test_isinstance_через_type(self):
        self.assertIs(self.прогон("isinstance(т, type(т))").value, True)

    def test_isinstance_ЧУЖОГО_значения(self):
        self.assertIs(self.прогон("isinstance(5, type(т))").value, False)

    def test_type_равен_себе(self):
        self.assertIs(self.прогон("type(т) == type(т)").value, True)

    def test_печать_типа(self):
        self.assertEqual(self.прогон("str(type(т))").value, "<class 'Таблица'>")

    def test_голое_имя_НЕ_ОПРЕДЕЛЕНО_и_с_фасадом(self):
        r = self.прогон("Таблица")
        self.assertFalse(r.ok)
        self.assertIn("name 'Таблица' is not defined", r.error.message)

    def test_имя_ИСЧЕЗАЕТ_без_фасада(self):
        """⚠ Вторая половина правила, и без неё видимость перестала бы быть видимостью.

        Имя должно появляться И ИСЧЕЗАТЬ вместе с фасадом. Проверяется двумя способами:
        совсем без фасадов и с ПОДКЛЮЧЁННЫМ ДРУГИМ — второе важнее, потому что тип при этом
        зарегистрирован в процессе и виден глобальному реестру.
        """
        r = typhon_heavy.run("Таблица", БОЛЬШОЙ, DANGER_run_in_current_process=True)
        self.assertFalse(r.ok)
        self.assertIn("is not defined", r.error.message)

        r2 = self.прогон("Таблица", фасады=(ПАКЕТ_B,), тип="Картинка", имя="i")
        self.assertFalse(r2.ok, "имя видно при подключённом ДРУГОМ фасаде")
        self.assertIn("is not defined", r2.error.message)

    def test_несколько_фасадов_типы_РАЗНЫЕ(self):
        r = typhon_heavy.run("[str(type(т)), str(type(i)), type(т) == type(i)]", БОЛЬШОЙ,
                             values=[typhon_heavy.create("Таблица", as_="т"),
                                     typhon_heavy.create("Картинка", as_="i")],
                             facade_module=[ПАКЕТ_A, ПАКЕТ_B],
                             DANGER_run_in_current_process=True)
        self.assertTrue(r.ok, r.error.message if r.error else "")
        self.assertEqual(r.value, ["<class 'Таблица'>", "<class 'Картинка'>", False])

    def test_тип_без_конструктора_НЕ_ВЫЗЫВАЕТСЯ(self):
        """Тип без `@typhon_constructor` — `cannot create 'Таблица' instances`, текст Python
        (как у `type(None)()`). Объект такого типа выдаётся готовым."""
        r = self.прогон("type(т)()")
        self.assertFalse(r.ok)
        self.assertEqual(r.error.message, "line 1: cannot create 'Таблица' instances")
        self.assertNotIn("host", r.error.message.lower())

    def test_в_промпте_НЕТ_ключей_реестра(self):
        """Ключ «фасад/класс» — внутренний: ни в промпте, ни в тексте скрипту."""
        from typhon_heavy.values import DANGER_loader as loader
        loader.load_facade_module(ПАКЕТ_A)
        промпт = typhon_heavy.get_facades_prompt(only="TableFacade")
        from typhon_heavy.api import _TYPE_REGISTRY
        for ключ in _TYPE_REGISTRY.types_of_libraries(["TableFacade"]):
            with self.subTest(ключ=ключ):
                self.assertNotIn(ключ, промпт)
                self.assertIn(ключ.rsplit("/", 1)[-1], промпт)


class СтолкновениеИмён(unittest.TestCase):
    """⚠ Фасад объявил тип с именем встроенного — ОТКАЗ ПРИ РЕГИСТРАЦИИ.

    Решение: отвергать, а не отдавать приоритет одному из двух.

    Приоритет встроенного означал бы, что фасад объявил тип, а он недоступен, — молча.
    Приоритет фасада означал бы, что скрипт написал `list(...)` и получил чужой тип. Оба
    варианта дают ошибку, которую не отладить: код выглядит правильным и делает не то.

    Отказ при регистрации ловит это в момент подключения фасада, у того, кто его писал.
    """

    def test_имя_встроенной_функции_отвергается(self):
        from typhon_heavy.errors import TyphonError
        from typhon_heavy.values.DANGER_facade import _проверить_имя_не_затеняет
        for имя in ("list", "int", "str", "len", "print"):
            with self.subTest(имя=имя):
                with self.assertRaises(TyphonError):
                    _проверить_имя_не_затеняет(имя)

    def test_имена_ТИПОВ_тоже_защищены(self):
        """⚠ Дыра, найденная этой проверкой.

        Четыре имени из девятнадцати НЕ были защищены: `none`, `decimal`, `Pattern`, `Match` —
        единственные, которые не являются встройками, и потому в реестре встроек их нет.

        Фасад мог объявить тип `none`, и скрипт, написавший `isinstance(x, none)`, получил бы
        чужой тип вместо встроенного.
        """
        from typhon_heavy.builtins import имена_типов
        from typhon_heavy.errors import TyphonError
        from typhon_heavy.values.DANGER_facade import _проверить_имя_не_затеняет
        for имя in имена_типов():
            with self.subTest(имя=имя):
                with self.assertRaises(TyphonError):
                    _проверить_имя_не_затеняет(имя)

    def test_обычное_имя_проходит(self):
        from typhon_heavy.values.DANGER_facade import _проверить_имя_не_затеняет
        for имя in ("Таблица", "Колонка", "МояКартинка", "Image"):
            with self.subTest(имя=имя):
                _проверить_имя_не_затеняет(имя)


class РежимКаталога(unittest.TestCase):
    """Узнать имена и описания пакетов, НЕ исполняя фасады у себя."""

    @classmethod
    def setUpClass(cls):
        настроить()

    @classmethod
    def tearDownClass(cls):
        typhon_heavy.api._shutdown()

    def test_имя_описание_типы_промпт(self):
        каталог = typhon_heavy.catalog([ПАКЕТ_A])
        запись = каталог[ПАКЕТ_A]
        self.assertEqual(запись["name"], "TableFacade")
        self.assertIn("TableFacade", запись["description"])
        self.assertIn("Таблица", запись["types"])
        self.assertIn("AVAILABLE LIBRARY", запись["prompt"])

    def test_несколько_путей(self):
        каталог = typhon_heavy.catalog([ПАКЕТ_A, ПАКЕТ_B])
        имена = {з.get("name") for з in каталог.values()}
        self.assertEqual(имена, {"TableFacade", "TestFacades"})

    def test_СЛОМАННЫЙ_не_роняет_остальные(self):
        # ⚠ Сломанный фасад одного модуля не должен лишать агента всех остальных пакетов.
        каталог = typhon_heavy.catalog([ПАКЕТ_A, СЛОМАННЫЙ, ПАКЕТ_B])
        self.assertEqual(каталог[ПАКЕТ_A]["name"], "TableFacade")
        self.assertEqual(каталог[ПАКЕТ_B]["name"], "TestFacades")
        self.assertIn("error", каталог[СЛОМАННЫЙ])
        self.assertNotIn("name", каталог[СЛОМАННЫЙ])

    def test_пустой_список(self):
        self.assertEqual(typhon_heavy.catalog([]), {})

    def test_catalog_async_ИЗ_КОРУТИНЫ(self):
        """⚠ Без асинхронной пары каталог из цикла событий недоступен вовсе.

        Синхронный `catalog` отбивается гвардом — и правильно, он заблокировал бы цикл. Но
        пары не было, и гвард отсылал к `catalog_async()`, которой не существовало.

        Правило, которое отсюда следует: **у каждого входа с гвардом обязана быть асинхронная
        пара**, иначе гвард запрещает единственный доступный путь. Тот же класс дефекта был у
        `run_async` с объектом параметров.
        """
        import asyncio

        async def сценарий():
            каталог = await typhon_heavy.catalog_async([ПАКЕТ_A, СЛОМАННЫЙ, ПАКЕТ_B])
            await typhon_heavy.aclose()
            return каталог

        каталог = asyncio.run(сценарий())
        имена = {з.get("name") for з in каталог.values() if "error" not in з}
        self.assertEqual(имена, {"TableFacade", "TestFacades"})
        self.assertIn("error", каталог[СЛОМАННЫЙ])

    def test_синхронный_catalog_ЗАПРЕЩЁН_в_цикле(self):
        # Гвард обязан отбить и назвать пару — иначе вызывающий не узнает, что делать.
        import asyncio

        async def сценарий():
            try:
                typhon_heavy.catalog([ПАКЕТ_A])
                return None
            except RuntimeError as e:
                return str(e)

        сообщение = asyncio.run(сценарий())
        self.assertIsNotNone(сообщение, "синхронный catalog прошёл внутри цикла событий")
        self.assertIn("catalog_async", сообщение)

    def test_путь_вне_белого_списка_отвергается(self):
        from typhon_heavy.errors import TyphonError
        with self.assertRaises((TyphonError, ValueError)):
            typhon_heavy.catalog(["/tmp/чужой_фасад.py"])


class ПределыПамятиСнаружи(unittest.TestCase):
    """Обе меры законны, потому что Typhon всегда в отдельном процессе."""

    def tearDown(self):
        typhon_heavy.set_memory_limits(cap_mb=2048, hard_headroom_mb=1024)

    def test_мягкий_и_жёсткий_задаются(self):
        from typhon_heavy import config
        typhon_heavy.set_memory_limits(cap_mb=4096, hard_headroom_mb=512)
        self.assertEqual(config.memory_cap_mb(), 4096)
        self.assertEqual(config.memory_hard_cap_mb(), 4608)

    def test_ноль_ВЫКЛЮЧАЕТ_потолок(self):
        # Ноль — законное значение: так уже устроен `memory_cap_mb()`, и менять эту семантику
        # ради единообразия с таймаутами нельзя — выключить потолок должно быть можно.
        from typhon_heavy import config
        typhon_heavy.set_memory_limits(cap_mb=0)
        self.assertIsNone(config.memory_cap_mb())
        self.assertIsNone(config.memory_hard_cap_mb())

    def test_отрицательное_отвергается(self):
        with self.assertRaises(ValueError):
            typhon_heavy.set_memory_limits(cap_mb=-1)

    def test_попадает_в_настройку(self):
        typhon_heavy.set_memory_limits(cap_mb=3072)
        self.assertEqual(typhon_heavy.get_configuration()["memory_cap_mb"], 3072)


if __name__ == "__main__":
    unittest.main()
