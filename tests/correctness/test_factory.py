# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Граница процессов: фабрика в воркере, снос между прогонами, множитель (шаги 7–8).

**Главный риск шага — переиспользование воркеров.** Пул возвращает процессы в оборот
(`async_pool.py::_checkin` кладёт живой воркер обратно в `_free`). Если снос неполон, объекты
прошлого прогона доживут до следующей задачи — и это худшая из возможных утечек, потому что
она не выглядит как ошибка.

⚠ **Проверять надо ДВУМЯ ПРОГОНАМИ ПОДРЯД НА ОДНОМ ВОРКЕРЕ.** Через `typhon_heavy.run` это не
воспроизводится: пул может выдать разные процессы, и тест будет зелёным, ничего не проверив.
Поэтому здесь воркер запускается явно и держится между задачами (`_one_worker.ОдинВоркер`).

Второе по важности — **живой объект через шлюз не проедет**. У воркера своя память, класс
там не существует, по каналу едут байты. Вместо объекта едет инструкция создать.
"""

import os
import time
import unittest

import typhon_heavy
from typhon_heavy.errors import TyphonError, ErrorKind
from typhon_heavy.serotonin import Serotonin
from typhon_heavy.values import DANGER_factory as factory
from typhon_heavy.values import DANGER_loader as loader
from tests.correctness._one_worker import ОдинВоркер

# Файл с фасадами: воркер загрузит его сам.
_ЗДЕСЬ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
КАТАЛОГ_ФАСАДОВ = os.path.join(_ЗДЕСЬ, "tests_unknown")
МОДУЛЬ_ФАСАДОВ = os.path.join(КАТАЛОГ_ФАСАДОВ, "_facades_sample.py")

БОЛЬШОЙ = 5 * 10 ** 6
МИБ = 1024 * 1024


def настроить():
    typhon_heavy.allow_facade_directory(КАТАЛОГ_ФАСАДОВ)


class ВоркерНаДвеЗадачи:
    """Один воркер, взятый из пула и удерживаемый между задачами.

    Именно так и только так воспроизводится главный риск: пул сам по себе может дать разные
    процессы, и утечка между задачами не проявится.
    """

    def __init__(self):
        настроить()
        self.worker = ОдинВоркер()

    def задача(self, код, creates=(), запас=БОЛЬШОЙ, **параметры):
        опции = {"facade_module": МОДУЛЬ_ФАСАДОВ}
        опции.update(параметры)
        return self.worker.run_task(код, запас, None, 60, "run", list(creates), опции)

    def жив(self):
        return self.worker.is_alive()

    def закрыть(self):
        self.worker.закрыть()


class ФабрикаСоздаётЭкземпляры(unittest.TestCase):

    def setUp(self):
        self.в = ВоркерНаДвеЗадачи()

    def tearDown(self):
        self.в.закрыть()

    def test_экземпляр_создан_ДО_запуска_кода(self):
        # Для интерпретатора объект просто ЕСТЬ, как есть число или строка: про создание он
        # не знает вовсе.
        r = self.в.задача("img.имя()", [("Картинка", "img")])
        self.assertTrue(r.ok, r.error.message if r.error else "")
        self.assertEqual(r.value, "картинка")

    def test_несколько_псевдонимов_на_один_тип(self):
        # `Image` и `PIL` над одной реализацией — норма, а не экзотика. Псевдоним задаётся
        # при передаче, а не в классе, иначе это невозможно.
        r = self.в.задача("img.имя() + pil.имя()",
                          [("Картинка", "img"), ("Картинка", "pil")])
        self.assertTrue(r.ok, r.error.message if r.error else "")
        self.assertEqual(r.value, "картинкакартинка")

    def test_это_РАЗНЫЕ_экземпляры(self):
        """⚠ Проверка переписана: раньше различие доказывалось ПЕЧАТЬЮ.

        `str(img) == str(pil)` давало False, потому что в печати стояли разные номера. Теперь
        печать одинакова НАМЕРЕННО — два объекта одного типа обязаны быть неразличимы, — и
        прежняя проверка доказывала бы обратное тому, что нужно.

        Различие проверяется по существу: равенство хэндлов сравнивает капсулы, и два разных
        объекта не равны.
        """
        r = self.в.задача("img == pil", [("Картинка", "img"), ("Картинка", "pil")])
        self.assertIs(r.value, False, "два create дали один и тот же объект")

    def test_незарегистрированный_тип_отказ_ДО_запуска(self):
        # Скрипт не должен стартовать с половиной обещанных возможностей: лучше не начать,
        # чем упасть на середине.
        r = self.в.задача("1", [("НетТакогоТипа", "x")])
        self.assertFalse(r.ok)
        # ⚠ Текст сменился намеренно: «имя не определено» вместо «не зарегистрирован».
        #
        # Для скрипта необъявленный или незарегистрированный тип должен выглядеть как
        # ОПЕЧАТКА, а не как запрет. Разница между «нет» и «нельзя» — сведения, которых ему
        # знать незачем: по ним он узнал бы, какие пакеты существуют, но недоступны.
        #
        # То же обоснование, что записано у `TypeRegistry.member`.
        self.assertIn("is not defined", r.error.message)

    def test_отказ_фабрики_внятен_а_не_замаскирован(self):
        # ⚠ Отдавать отказ фабрики как «серотонин исчерпан» значит терять настоящую причину:
        # хозяин будет искать утечку бюджета там, где опечатка в имени типа.
        r = self.в.задача("1", [("НетТакогоТипа", "x")])
        self.assertNotIn("серотонин", r.error.message)

    def test_повторный_псевдоним_отказ(self):
        r = self.в.задача("1", [("Картинка", "img"), ("Полоса", "img")])
        self.assertFalse(r.ok)
        # Ошибка настройки хоста: скрипту — нейтральный текст (подробность — в debug,
        # из воркера она не уезжает).
        self.assertEqual(r.error.message, factory.ПАКЕТ_НЕ_ЗАГРУЖЕН)

    def test_воркер_переживает_отказ_фабрики(self):
        self.в.задача("1", [("НетТакогоТипа", "x")])
        self.assertTrue(self.в.жив())
        r = self.в.задача("img.имя()", [("Картинка", "img")])
        self.assertTrue(r.ok)


class БелыйСписокПутей(unittest.TestCase):

    def setUp(self):
        self.в = ВоркерНаДвеЗадачи()

    def tearDown(self):
        self.в.закрыть()

    def test_модуль_вне_белого_списка_отказ(self):
        # Строка пути приходит ПО КАНАЛУ, а канал — периметр. Загружать произвольную строку
        # нельзя из принципа, даже если файл сам по себе безобиден.
        r = self.в.задача("1", [("Картинка", "img")], facade_module="/etc/passwd")
        self.assertFalse(r.ok)
        # Скрипту — нейтральный текст: путь хоста и устройство его настройки в нём не
        # появляются (подробность — в debug, границу процесса она не пересекает).
        self.assertEqual(r.error.message, factory.ПАКЕТ_НЕ_ЗАГРУЖЕН)
        self.assertNotIn("passwd", r.error.message)

    def test_несуществующий_модуль_отказ(self):
        путь = os.path.join(КАТАЛОГ_ФАСАДОВ, "нет_такого_файла.py")
        r = self.в.задача("1", [("Картинка", "img")], facade_module=путь)
        self.assertFalse(r.ok)

    def test_каталог_с_похожим_именем_не_проходит(self):
        # `/opt/facades` не должен разрешать `/opt/facades_чужой`: сравнение идёт по
        # нормализованному пути с разделителем, а не по началу строки.
        подделка = КАТАЛОГ_ФАСАДОВ + "_чужой"
        self.assertFalse(factory._путь_разрешён(os.path.join(подделка, "x.py")))

    def test_обход_через_две_точки_не_проходит(self):
        побег = os.path.join(КАТАЛОГ_ФАСАДОВ, "..", "typhon_heavy", "api.py")
        self.assertFalse(factory._путь_разрешён(os.path.realpath(побег)))

    # ⚠ Три теста ниже зовут НАСТОЯЩУЮ загрузку, а не решающую функцию напрямую.
    #
    # Мутационная проверка вскрыла разрыв: тесты выше проверяют, что `_путь_разрешён`
    # ПРАВИЛЬНО РЕШАЕТ, но не проверяют, что её РЕЗУЛЬТАТ ИСПОЛЬЗУЮТ. Мутация
    # `if not _путь_разрешён(...)` → `if False` оставляла функцию целой, и тесты
    # оставались зелёными при снятой защите.
    #
    # Это ровно тот разрыв, ради которого мутационный стенд и заводился: тест, остающийся
    # зелёным после порчи проверяемого кода, не проверяет ничего.

    def test_загрузка_из_неразрешённого_каталога_отказывает(self):
        with self.assertRaises(TyphonError) as поймано:
            loader.load_facade_module(os.path.join(os.sep, "etc", "passwd"))
        self.assertIn("вне разрешённых каталогов", поймано.exception.debug)

    def test_загрузка_по_пути_с_побегом_отказывает(self):
        побег = os.path.join(КАТАЛОГ_ФАСАДОВ, "..", "typhon_heavy", "api.py")
        with self.assertRaises(TyphonError) as поймано:
            loader.load_facade_module(побег)
        self.assertIn("вне разрешённых каталогов", поймано.exception.debug)

    def test_побег_ссылкой_ловит_загрузчик(self):
        # ⚠ Ранняя проверка у хозяина сравнивает строки путей (чистые функции, без диска), и
        # ссылку из разрешённого каталога наружу она не видит. Окончательная — в загрузчике,
        # по настоящему расположению файла: её ссылкой не обойти.
        import tempfile
        with tempfile.TemporaryDirectory() as корень:
            разрешённый = os.path.join(корень, "фасады")
            os.mkdir(разрешённый)
            ссылка = os.path.join(разрешённый, "чужой.py")
            os.symlink(os.path.join(_ЗДЕСЬ, "typhon_heavy", "api.py"), ссылка)
            typhon_heavy.allow_facade_directory(разрешённый)
            factory.ensure_path_allowed(ссылка)            # строка внутри — ранняя пропускает
            with self.assertRaises(TyphonError) as поймано:
                loader.load_facade_module(ссылка)
            self.assertIn("вне разрешённых каталогов", поймано.exception.debug)

    def test_относительный_путь_отказ_у_хозяина(self):
        # Текущий каталог — окружение процесса; достраивать от него мимо двери нельзя.
        with self.assertRaises(TyphonError):
            factory.ensure_path_allowed("tests_unknown/_facades_sample.py")

    def test_проверка_до_отправки_тоже_отказывает(self):
        # Второй слой перекрытия (каждый слой проверяет сам): хозяин проверяет путь до отправки задачи.
        with self.assertRaises(TyphonError):
            factory.ensure_path_allowed(os.path.join(os.sep, "etc", "passwd"))

    def test_отказ_приходит_СРАЗУ_а_не_после_круга(self):
        # ⚠ У двух слоёв РАЗНАЯ наблюдаемая форма отказа, и это не косметика.
        #
        # Хозяин отвергает путь ДО отправки — бросает исключение синхронно, задача не
        # уезжает никуда. Воркер отвергает его же при загрузке — но там отказ уже
        # завёрнут в RunResult, сделав круг через границу процессов.
        #
        # Проверка ловит исчезновение ИМЕННО ПЕРВОГО слоя: без него `run` вернул бы
        # RunResult(ok=False) вместо исключения, и перекрытие тихо выродилось бы в один
        # слой. Мутационный стенд без этого теста показывал мутацию «проверка пути у
        # хозяина не зовётся» как выжившую.
        настроить()
        with self.assertRaises(TyphonError):
            typhon_heavy.run("1", 100000, facade_module=os.path.join(os.sep, "etc", "passwd"),
                          DANGER_run_in_current_process=True)
        with self.assertRaises(TyphonError):
            typhon_heavy.run("1", 100000, facade_module=os.path.join(os.sep, "etc", "passwd"))

    def test_белый_список_недостижим_из_языка(self):
        for имя in ("allow_facade_directory", "facade_module", "create"):
            r = typhon_heavy.run(имя, 100000, DANGER_run_in_current_process=True)
            self.assertFalse(r.ok)


class СносМеждуПрогонами(unittest.TestCase):
    """⚠ ГЛАВНЫЙ РИСК ШАГА. Две задачи подряд на ОДНОМ воркере, иначе не воспроизведётся."""

    def setUp(self):
        self.в = ВоркерНаДвеЗадачи()

    def tearDown(self):
        self.в.закрыть()

    def test_две_задачи_подряд_обе_успешны(self):
        первая = self.в.задача("img.имя()", [("Картинка", "img")])
        вторая = self.в.задача("img.имя()", [("Картинка", "img")])
        self.assertTrue(первая.ok and вторая.ok)
        self.assertTrue(self.в.жив())

    def test_номера_хэндлов_не_повторяются_между_задачами(self):
        """Номера процессно-глобальны: хэндл из прошлой задачи в новой не найдётся.

        ⚠ Проверялось ПЕЧАТЬЮ — `str(img)` давал разные номера. Печать больше номера не
        содержит, и проверка через неё сравнивала бы две одинаковые строки и падала.

        Свойство проверяется там, где живёт, — на генераторе. Через язык оно не наблюдаемо, и
        это ровно то, чего мы добивались.
        """
        from typhon_heavy.values.DANGER_registry import IdGenerator
        генератор = IdGenerator()
        номера = {генератор.new_id() for _ in range(200)}
        self.assertEqual(len(номера), 200, "генератор повторил номер")

    def test_кортизол_обнуляется_на_КАЖДОЙ_задаче(self):
        # Каждая задача берёт 2 МиБ и НЕ освобождает; потолок 3 МиБ. Если бы кортизол
        # переживал задачу, вторая упёрлась бы в потолок.
        for н in range(4):
            r = self.в.задача("g.работать()", [("Жадный", "g")],
                              cortisol_cap=3 * МИБ)
            self.assertTrue(r.ok, "задача %d упала: %s"
                            % (н, r.error.message if r.error else ""))

    def test_имена_прошлой_задачи_не_видны_в_новой(self):
        self.в.задача("x = 42\nx", [("Картинка", "img")])
        r = self.в.задача("x", [("Картинка", "img")])
        self.assertFalse(r.ok)
        self.assertEqual(r.error.kind, ErrorKind.NAME)

    def test_объект_прошлой_задачи_недостижим(self):
        # Даже если бы имя сохранилось, объект за ним мёртв: реестр экземпляров умирает
        # вместе с прогоном.
        self.в.задача("img.имя()", [("Картинка", "img")])
        r = self.в.задача("img.имя()", [])          # псевдонима не давали
        self.assertFalse(r.ok)


class СносУпалВоркерУмирает(unittest.TestCase):
    """П. 6-бис приёмки: упал снос — воркер НЕ возвращается в пул."""

    def test_результат_доходит_а_воркер_умирает(self):
        в = ВоркерНаДвеЗадачи()
        try:
            r = в.задача("b.работать()", [("Ломучий", "b")])
            # Результат уже сформирован и обязан дойти: хозяин не виноват, что уборка
            # не удалась.
            self.assertTrue(r.ok)
            self.assertEqual(r.value, 1)
            time.sleep(0.4)
            # А вот в пул такой воркер возвращаться не имеет права: объект, который не
            # освободился, достался бы чужой задаче в том же процессе.
            self.assertFalse(в.жив(), "воркер с неудавшимся сносом остался жив")
        finally:
            в.закрыть()

    def test_здоровый_воркер_не_умирает(self):
        в = ВоркерНаДвеЗадачи()
        try:
            for _ in range(3):
                r = в.задача("img.имя()", [("Картинка", "img")])
                self.assertTrue(r.ok)
            self.assertTrue(в.жив())
        finally:
            в.закрыть()


class ХэндлНеПересекаетШлюзОбратно(unittest.TestCase):

    def setUp(self):
        self.в = ВоркерНаДвеЗадачи()

    def tearDown(self):
        self.в.закрыть()

    def test_вернуть_хэндл_из_run_отказ(self):
        """Уехав в кадр и вернувшись, хэндл стал бы ссылкой на объект мёртвого прогона.

        ⚠ Тест СУЖЕН, а не удалён. Правило «хэндл не пересекает шлюз» остаётся верным для
        типов, которые НЕ объявили `TYPHON_RETURNABLE`, — то есть по умолчанию. Изменилось
        другое: тип теперь может разрешить себе выход, отдав снимок вместо себя.

        Поэтому здесь `Полоса` — тип без разрешения. `Картинка` его получила, и на ней
        проверка проверяла бы уже не то.
        """
        r = self.в.задача("п", [("Полоса", "п")])
        self.assertFalse(r.ok)
        self.assertNotEqual(r.error.kind, ErrorKind.INTERNAL)

    def test_вернуть_список_с_хэндлом_отказ(self):
        r = self.в.задача("[п]", [("Полоса", "п")])
        self.assertFalse(r.ok)

    def test_тип_С_РАЗРЕШЕНИЕМ_выходит_снимком(self):
        # Обратная сторона: разрешивший тип отдаёт наружу ДАННЫЕ, а не себя. Хост получает
        # то, что живёт само по себе, — объект остался в воркере и умрёт вместе с ним.
        r = self.в.задача("img", [("Картинка", "img")])
        self.assertTrue(r.ok, r.error.message if r.error else "")
        self.assertEqual(r.value, (b"PNGDATA", "image/png", "png"))

    def test_печать_хэндла_проходит(self):
        # Текст — обычная строка, ей шлюз не помеха.
        #
        # ⚠ Проверяется имя типа БЕЗ номера: номер убран из печати как ключ реестра.
        r = self.в.задача("str(img)", [("Картинка", "img")])
        self.assertTrue(r.ok)
        self.assertEqual(r.value, "<Картинка>")
        self.assertNotIn("#", r.value)


class Множитель(unittest.TestCase):
    """Множитель поднимает ОБА гормона. Один без другого — ошибка."""

    def test_поднимает_запас_серотонина(self):
        from typhon_heavy.api import _умножить_запас
        self.assertEqual(_умножить_запас(1000, None), 1000)
        self.assertEqual(_умножить_запас(1000, 10), 10000)
        self.assertEqual(_умножить_запас(1000, 0.5), 500)

    def test_поднимает_потолок_кортизола(self):
        from typhon_heavy.evaluator import _потолок_кортизола
        from typhon_heavy.cortisol import DEFAULT_CORTISOL_CAP
        обычный = _потолок_кортизола(None, 1.0)
        десятикратный = _потолок_кортизола(None, 10)
        self.assertEqual(обычный, DEFAULT_CORTISOL_CAP)
        self.assertEqual(десятикратный, DEFAULT_CORTISOL_CAP * 10)

    def test_поднимает_ОБА_в_живом_прогоне(self):
        # Проверяется замером обоих: скрипт с удесятерённым запасом операций упрётся в
        # неизменившуюся стену памяти, если поднять только серотонин.
        в = ВоркерНаДвеЗадачи()
        try:
            код = "x = []\nfor i in range(3):\n    x = x + [g.работать()]\n1"
            без = в.задача(код, [("Жадный", "g")], cortisol_cap=МИБ)
            self.assertFalse(без.ok)                      # 2 МиБ не влезли в 1 МиБ
            # ⚠ через воркер debug не доезжает — только public.
            self.assertIn("not enough memory", без.error.message)
        finally:
            в.закрыть()

        # Тот же прогон с множителем: потолок вырос, работа прошла.
        typhon_heavy.allow_facade_directory(КАТАЛОГ_ФАСАДОВ)
        r = typhon_heavy.run("g.работать()", БОЛЬШОЙ,
                          values=[typhon_heavy.create("Жадный", as_="g")],
                          facade_module=МОДУЛЬ_ФАСАДОВ,
                          cortisol_cap=МИБ, multiplier=10)
        self.assertTrue(r.ok, r.error.message if r.error else "")

    def test_границы_множителя(self):
        # Множитель — дробь от 0 до 1000. Верхняя граница не формальность — множитель это
        # осознанная ответственность, а не способ снять защиту вовсе.
        with self.assertRaises(ValueError):
            typhon_heavy.run("1", 1000, multiplier=1001, DANGER_run_in_current_process=True)
        with self.assertRaises(ValueError):
            typhon_heavy.run("1", 1000, multiplier=-1, DANGER_run_in_current_process=True)
        with self.assertRaises(ValueError):
            typhon_heavy.run("1", 1000, multiplier=True, DANGER_run_in_current_process=True)


class ПередачаЗначенийИИнструкций(unittest.TestCase):

    def test_живой_объект_не_проходит(self):
        # Пункт 1 приёмки: объект ехать не должен. Класс живёт в памяти хозяина, у воркера
        # его нет, и по каналу едут байты.
        class Чужой:
            pass

        r = typhon_heavy.run("x", 100000, values=[("x", Чужой())])
        self.assertFalse(r.ok)
        self.assertNotEqual(r.error.kind, ErrorKind.INTERNAL)

    def test_простые_значения_и_create_в_одном_списке(self):
        настроить()
        r = typhon_heavy.run("str(n) + img.имя()", БОЛЬШОЙ,
                          values=[("n", 7), typhon_heavy.create("Картинка", as_="img")],
                          facade_module=МОДУЛЬ_ФАСАДОВ)
        self.assertTrue(r.ok, r.error.message if r.error else "")
        self.assertEqual(r.value, "7картинка")

    def test_псевдоним_совпал_с_именем_входа(self):
        # Молчаливая подмена: скрипт написал бы `img`, а получил число.
        with self.assertRaises(ValueError):
            typhon_heavy.run("1", 100000,
                          values=[("img", 1), typhon_heavy.create("Картинка", as_="img")])

    def test_create_без_псевдонима_берёт_имя_типа(self):
        c = typhon_heavy.create("Картинка")
        self.assertEqual(c.alias, "Картинка")

    def test_create_отвергает_мусор(self):
        for имя in (None, "", 7, [], {}):
            with self.subTest(имя=имя):
                with self.assertRaises(ValueError):
                    typhon_heavy.create(имя, as_="x")
        for псевдоним in (7, [], {}):
            with self.subTest(псевдоним=псевдоним):
                with self.assertRaises(ValueError):
                    typhon_heavy.create("Тип", as_=псевдоним)

    def test_пустой_псевдоним_означает_имя_типа(self):
        # `as_=""` и `as_=None` — одно и то же: «имени не назвали». Отвергать пустую строку
        # отдельно значило бы разделять два способа промолчать.
        self.assertEqual(typhon_heavy.create("Картинка", as_="").alias, "Картинка")


class ФабрикаПлатит(unittest.TestCase):
    """П. 4-бис приёмки: десять инструкций стоят дороже одной."""

    def цена(self, сколько):
        from typhon_heavy.values.DANGER_facade import TypeRegistry
        from typhon_heavy.values import DANGER_registry as registry
        from typhon_heavy.milieu import Milieu
        import importlib.util

        спец = importlib.util.spec_from_file_location("фасады_цена", МОДУЛЬ_ФАСАДОВ)
        модуль = importlib.util.module_from_spec(спец)
        спец.loader.exec_module(модуль)
        типы = TypeRegistry()
        типы.register([модуль.Полоса], description="TestFacade: types used for checking the call mechanics.")

        сер = Serotonin(БОЛЬШОЙ)
        м = Milieu(сер)
        реестр = registry.InstanceRegistry()
        до = сер.remaining
        factory.create_instances(
            сер, [("Полоса", "p%d" % и) for и in range(сколько)], типы, реестр, м)
        return до - сер.remaining

    def test_десять_дороже_одной(self):
        self.assertGreater(self.цена(10), self.цена(1))

    def test_рост_сверхлинейный(self):
        # Цена нового номера растёт: N-й объект прогона стоит N. Значит десять инструкций
        # дороже, чем десять раз по одной.
        одна = self.цена(1)
        десять = self.цена(10)
        self.assertGreater(десять, одна * 10)

    def test_за_инструкцию_платят_НЕСКОЛЬКО_слоёв(self):
        # Каждый шаг списывает сам. За одну инструкцию платят проверка имени,
        # создание экземпляра, выдача под псевдонимом и цена нового номера — четыре
        # независимых списания плюс само обращение.
        #
        # ⚠ Тест появился из мутационной проверки: удаление ОДНОГО из списаний тесты не
        # ловили, потому что рост цены давали остальные. Это не дыра — инструкция остаётся
        # оплаченной, — но перекрытие страховок надо проверять явно, иначе оно тихо
        # выродится в один слой, и следующая правка снимет последний.
        #
        # Порог, а не точная цена: точная была бы бухгалтерией, ломающейся от любой правки.
        self.assertGreaterEqual(self.цена(1), 8,
                                "за инструкцию платит меньше слоёв, чем должно")

    def test_голодный_запас_выгорает_на_фабрике(self):
        from typhon_heavy.values.DANGER_facade import TypeRegistry
        from typhon_heavy.values import DANGER_registry as registry
        from typhon_heavy.milieu import Milieu
        сер = Serotonin(2)
        with self.assertRaises(TyphonError):
            factory.create_instances(сер, [("Полоса", "p")], TypeRegistry(),
                                     registry.InstanceRegistry(), Milieu(сер))


class AnalyzeВидитФасады(unittest.TestCase):

    def анализ(self, код):
        return typhon_heavy.analyze(код, 500000, DANGER_run_in_current_process=True)

    def test_видит_методы(self):
        r = self.анализ("img.имя()\nimg.разделить()")
        self.assertEqual(sorted(r.member_calls["img"]), ["имя", "разделить"])

    def test_видит_свойства(self):
        # Для Typhon++ свойство — тот же член: политике хоста безразлично, читают свойство
        # или зовут метод, ей важно ЧТО трогают.
        r = self.анализ("w = img.ширина")
        self.assertIn("ширина", r.member_calls["img"])

    def test_разные_объекты_разделены(self):
        r = self.анализ("img.имя()\ndoc.save()")
        self.assertEqual(sorted(r.member_calls), ["doc", "img"])

    def test_список_совпадает_с_реально_вызванным(self):
        # Пункт 1 приёмки: декларация до = факт после.
        настроить()
        код = "img.имя()\nimg.разделить()\nimg.ширина"
        объявлено = set(self.анализ(код).member_calls["img"])
        r = typhon_heavy.run(код, БОЛЬШОЙ,
                          values=[typhon_heavy.create("Картинка", as_="img")],
                          facade_module=МОДУЛЬ_ФАСАДОВ)
        self.assertTrue(r.ok, r.error.message if r.error else "")
        self.assertEqual(объявлено, {"имя", "разделить", "ширина"})

    def test_динамическое_обращение_помечено(self):
        r = self.анализ("f()[0].метод()")
        self.assertTrue(r.dynamic_members)
        self.assertEqual(dict(r.member_calls), {})

    def test_eval_помечен_как_и_прежде(self):
        r = self.анализ("eval(x)")
        self.assertTrue(r.uses_dynamic)

    def test_код_без_фасадов_не_даёт_обращений(self):
        r = self.анализ("x = 1 + 2\ny = str(x)")
        self.assertEqual(dict(r.member_calls), {})
        self.assertFalse(r.dynamic_members)

    def test_analyze_НИЧЕГО_НЕ_СОЗДАЁТ(self):
        # Пункт 3 приёмки, и он важнее прочих: «проверка до запуска», которая что-то
        # исполняет, — это частичный запуск, то есть ровно то, от чего она защищает.
        import importlib.util
        спец = importlib.util.spec_from_file_location("фасады_анализ", МОДУЛЬ_ФАСАДОВ)
        модуль = importlib.util.module_from_spec(спец)
        спец.loader.exec_module(модуль)
        было = модуль.Следящий.создано
        self.анализ("s.сколько()\ns.что_угодно()")
        self.assertEqual(модуль.Следящий.создано, было,
                         "analyze создал экземпляр — это частичный запуск")

    def test_analyze_платит(self):
        # Пункт 4: новые обходы обязаны платить наравне со старыми.
        короткий = self.анализ("x")
        длинный = self.анализ("a.м1()\nb.м2()\nc.м3()\nd.м4()\ne.м5()")
        self.assertLess(длинный.serotonin_remaining, короткий.serotonin_remaining)

    def test_расход_на_коде_без_фасадов_не_изменился(self):
        # Пункт 5: правка не должна была подорожать анализ обычного кода. Эталон —
        # соседний модуль корпуса, который меряет то же самое; здесь проверяется лишь, что
        # анализ по-прежнему платит и не бесплатен.
        r = self.анализ("1+1")
        self.assertLess(r.serotonin_remaining, 500000)

    def test_через_воркер_тоже(self):
        r = typhon_heavy.analyze("img.имя()", 500000)
        self.assertTrue(r.ok)
        self.assertEqual(sorted(r.member_calls["img"]), ["имя"])


class SpawnОдинаковоВезде(unittest.TestCase):
    """П. 8 приёмки: spawn и fork ведут себя одинаково."""

    def test_пул_не_использует_multiprocessing(self):
        # Дверь по умолчанию запускает воркер новым интерпретатором (`create_subprocess_exec`
        # с `sys.executable`). Дочерний процесс ВСЕГДА стартует чистым и импортирует всё
        # заново — на Windows, Linux и macOS одинаково. Наследование памяти через fork тут
        # невозможно в принципе, поэтому расхождения платформ быть не может.
        import inspect
        from typhon_heavy import host_default
        исходник = inspect.getsource(host_default)
        self.assertIn("create_subprocess_exec", исходник)
        self.assertNotIn("multiprocessing", исходник)

    def test_воркер_получает_фасады_через_окружение(self):
        # Именно потому, что процесс стартует чистым, белый список каталогов обязан ехать
        # явно: у воркера свой процессно-глобальный список, и он пуст. Переменную кладёт в
        # описание запуска библиотека (`describe_worker()["env_lists"]`) СПИСКОМ — разделитель
        # путей знает дверь, а не библиотека; склеивает и кладёт в окружение дверь.
        from typhon_heavy import host
        настроить()
        запуск = host.describe_worker()
        список = запуск["env_lists"]["TYPHON_FACADE_DIRS"]
        self.assertIsInstance(список, list)
        self.assertIn(КАТАЛОГ_ФАСАДОВ, список)
        self.assertNotIn("TYPHON_FACADE_DIRS", запуск["env"])
        _команда, окружение = host.get_host().worker_launch(запуск)
        self.assertEqual(окружение["TYPHON_FACADE_DIRS"], os.pathsep.join(список))

    def test_описание_запуска_не_знает_разделителя_путей(self):
        # Пункт 3 ТЗ №4: склейка списка — дело двери. Дверь, у которой «своя ОС» (разделитель
        # `|`), получает в окружение склейку своим разделителем, и в описании `os.pathsep` нет.
        import inspect
        from typhon_heavy import host
        self.assertNotIn("pathsep", inspect.getsource(host.describe_worker))
        настроить()
        запуск = host.describe_worker()
        склейка = "|".join(запуск["env_lists"]["TYPHON_FACADE_DIRS"])
        self.assertIn(КАТАЛОГ_ФАСАДОВ, склейка.split("|"))
        for значение in запуск["env"].values():
            self.assertIsInstance(значение, str)


class РегистрацияВТекущемПроцессе(unittest.TestCase):
    """Незарегистрированный тип в текущем процессе — тот же отказ, что в воркере.

    ⚠ Добавлено после мутационной проверки: снятая проверка регистрации в фабрике
    оставалась незамеченной. В воркере незарегистрированный тип отсекает видимость на прогон
    (объявлено ничего — не видно ничего), а в текущем процессе видимость не ограничена, и
    держит только регистрация. Без неё фабрика звала конструктор несуществующего класса, и
    скрипт получал «ошибку в пакете» вместо «имя не определено».
    """

    def test_незарегистрированный_тип_имя_не_определено(self):
        r = typhon_heavy.run("1", БОЛЬШОЙ, DANGER_run_in_current_process=True,
                             values=[typhon_heavy.create("НетТакогоТипа", as_="x")])
        self.assertFalse(r.ok)
        self.assertEqual(r.error.kind, ErrorKind.NAME)
        self.assertIn("is not defined", r.error.message)


if __name__ == "__main__":
    unittest.main()
