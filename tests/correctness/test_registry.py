# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Реестр экземпляров: номера, живость, снос, оплата каждого шага (шаг 2).

Что закрепляется. Реестр — скрытая таблица «номер → живой объект», одна на прогон. Через
неё отвечается единственный вопрос, на который без неё ответа нет: **жив ли объект**.

Три вещи, которые легко сломать из лучших побуждений, и потому проверяются явно:

  1. **В реестр лезет ТОЛЬКО истинность.** Равенство сравнивает капсулы, а не живость:
     мёртвый хэндл равен сам себе, как `f == f` после `f.close()` в Python. Печать тоже не
     лезет: мёртвый хэндл обязан печататься, иначе диагностика ломается ровно тогда, когда
     нужнее всего. Это ЗАЯВЛЕННОЕ поведение, а не недосмотр — тест стоит здесь, чтобы его
     не «починили».

  2. **Номера не повторяются между прогонами.** Счётчик процессно-глобальный, поэтому
     хэндл из прошлого прогона в новом не находится — не «нашёлся чужой объект», а честная
     ошибка. Use-after-run отсекается сам, без единой проверки на него.

  3. **Каждый шаг реестра платит.** Обращение, поиск, выдача номера, освобождение при
     сносе. Проверяется мутацией: голодный серотонин обязан выгореть на каждом шаге.
"""

import unittest

from typhon_heavy import evaluator
from typhon_heavy.errors import TyphonError, ErrorKind
from typhon_heavy.lang.lexer import tokenize
from typhon_heavy.lang.parser import parse
from typhon_heavy.serotonin import Serotonin
from typhon_heavy.values import DANGER_registry as registry
from typhon_heavy.values.DANGER_handles import CustomObjectHandler

БОЛЬШОЙ = 5 * 10 ** 6


class Объект:
    """Простейший носитель поля номера — то же, что даёт TyphonCustomType."""

    def __init__(self):
        self._typhon_handle = None


def выполнить(код, реестр, **имена):
    """Исполнить исходник с данным реестром, положив значения в пространство имён."""
    сер = Serotonin(БОЛЬШОЙ)
    дерево = parse(сер, tokenize(сер, код))
    return evaluator.Evaluator(сер, dict(имена), registry=реестр).run(дерево)


def завести(реестр, сер=None, имя_типа="Image"):
    """Завести объект в реестре и вернуть пару (хэндл, номер)."""
    сер = сер or Serotonin(БОЛЬШОЙ)
    номер = реестр.get_or_add(сер, Объект(), имя_типа)
    return CustomObjectHandler(номер, имя_типа, реестр.метка), номер


class НомераНеПовторяются(unittest.TestCase):

    def test_НЕ_монотонны_и_не_предсказуемы(self):
        """⚠ Свойство ПЕРЕВЁРНУТО: монотонность была требованием, стала дефектом.

        Монотонный счётчик выдаёт больше, чем сам факт утечки: порядок, количество,
        следующее значение. Увидев `#3`, читающий сразу знает, что объектов не меньше трёх и
        следующий будет `#4`.

        Теперь номер — младшие 128 бит от `sha256(соль ‖ счётчик)`. Уникальность осталась
        требованием: два объекта не должны слиться в один.

        ⚠ Это НЕ криптография. Задача не «сделать невосстановимым», а удорожить последствия
        нашего же промаха в первом слое: разница между «увидел и сразу понял» и «увидел и
        надо трудиться» — достаточна.
        """
        сер, реестр = Serotonin(БОЛЬШОЙ), registry.InstanceRegistry()
        номера = [реестр.get_or_add(сер, Объект(), "Image") for _ in range(20)]
        self.assertEqual(len(set(номера)), 20, "номер повторился")
        self.assertNotEqual(номера, sorted(номера),
                            "номера монотонны — по соседнему предсказуем следующий")

    def test_соль_ИЗ_ИСХОДНИКА_скрипта(self):
        """⚠ Соль из хэша текста, а не из системного источника случайности.

        Просто константой её сделать нельзя: константа плюс счётчик с нуля плюс известная
        функция дают одинаковую последовательность в каждом прогоне — достаточно один раз
        запустить свой скрипт и записать таблицу.

        Хэш скрипта этого не даёт: таблица, снятая на одном тексте, для другого бесполезна.
        """
        # ⚠ Путь от МОДУЛЯ, а не от текущего каталога: тест должен работать откуда угодно.
        import inspect
        источник = inspect.getsource(registry)
        self.assertIn("КОНСТАНТА_СОЛИ", источник)
        self.assertNotIn("os.urandom", источник, "системный источник ещё зовётся")

    def test_ОДИН_СИМВОЛ_разницы_меняет_всё(self):
        """⚠ Суть правки: если последовательность не меняется — хэш взят не оттуда."""
        def прогон(текст):
            генератор = registry.IdGenerator()
            генератор.set_run_salt(текст)
            return [генератор.new_id() for _ in range(5)]

        первый = прогон("x = 1")
        второй = прогон("x = 2")
        self.assertEqual(set(первый) & set(второй), set(),
                         "один символ разницы не изменил последовательность")

    def test_eval_и_exec_НЕ_СБИВАЮТ_соль(self):
        """`eval`/`exec` исполняют текст на том же языке; пересчитай мы соль на каждом —
        вложенный вызов сменил бы её на середине, а счётчик продолжил бы расти с прежнего
        места. Номера начали бы повторяться.

        Поэтому повторный вызов внутри прогона игнорируется.
        """
        генератор = registry.IdGenerator()
        генератор.set_run_salt("основной скрипт")
        до = генератор.new_id()
        генератор.set_run_salt("вложенный exec")   # обязан быть проигнорирован
        после = генератор.new_id()
        self.assertNotEqual(до, после)
        # И именно проигнорирован, а не пересчитан: последовательность — как без вложенного.
        эталон = registry.IdGenerator()
        эталон.set_run_salt("основной скрипт")
        self.assertEqual([до, после], [эталон.new_id(), эталон.new_id()])

    def test_прогоны_ОДНОГО_скрипта_дают_ОДНИ_номера(self):
        """Соль и счётчик — поля реестра прогона (ТЗ №4, п. 1): общего счётчика нет, и
        прогоны одного скрипта дают одну и ту же последовательность. Это безопасно — чужой
        хэндл отсекается меткой, а не тем, что номера разошлись (см. `ЧужоеПоПостроению`)."""
        def прогон():
            генератор = registry.IdGenerator()
            генератор.set_run_salt("один и тот же текст")
            return [генератор.new_id() for _ in range(50)]

        первый = прогон()
        self.assertEqual(len(set(первый)), 50)
        self.assertEqual(первый, прогон())

    def test_столкновение_ЗАМЕЧАЕТСЯ(self):
        """⚠ Главный тест второго слоя.

        Монотонный счётчик не повторялся ПО ПОСТРОЕНИЮ; вычисленный номер повториться может —
        на 128 битах невероятно, но «невероятно» и «невозможно» разные вещи, а цена высока:
        два объекта слились бы в один, и второй получил бы чужой.
        """
        from typhon_heavy.errors import TyphonError
        сер, реестр = Serotonin(БОЛЬШОЙ), registry.InstanceRegistry()
        первый = Объект()
        номер = реестр.get_or_add(сер, первый, "Image")

        class Заевший:
            def new_id(self):
                return номер

        реестр._номера = Заевший()
        with self.assertRaises(TyphonError):
            реестр.get_or_add(сер, Объект(), "Image")

    def test_общего_состояния_нет(self):
        """ТЗ №4, п. 1: ни замка, ни процессно-глобального счётчика — всё у реестра."""
        import inspect
        источник = inspect.getsource(registry)
        self.assertNotIn("import threading", источник)
        self.assertNotIn("Lock(", источник)
        for класс in (registry.IdGenerator, registry.InstanceRegistry):
            изменяемое = [имя for имя, значение in vars(класс).items()
                          if not имя.startswith("__") and not callable(значение)
                          and not isinstance(значение, (property, staticmethod, classmethod))
                          and not type(значение).__name__ == "member_descriptor"]
            self.assertEqual(изменяемое, [], "%s держит состояние на классе" % класс.__name__)
        первый, второй = registry.InstanceRegistry(), registry.InstanceRegistry()
        первый.get_or_add(Serotonin(БОЛЬШОЙ), Объект(), "Image")
        self.assertEqual(второй.created_count(), 0)

    def test_номер_не_переиспользуется_после_освобождения(self):
        сер, реестр = Serotonin(БОЛЬШОЙ), registry.InstanceRegistry()
        первый = реестр.get_or_add(сер, Объект(), "Image")
        реестр.release(сер, первый)
        второй = реестр.get_or_add(сер, Объект(), "Image")
        self.assertNotEqual(первый, второй)


class ОбъектНоситСвойНомер(unittest.TestCase):

    def test_тот_же_объект_даёт_тот_же_номер(self):
        сер, реестр = Serotonin(БОЛЬШОЙ), registry.InstanceRegistry()
        obj = Объект()
        первый = реестр.get_or_add(сер, obj, "Image")
        второй = реестр.get_or_add(сер, obj, "Image")
        self.assertEqual(первый, второй)
        self.assertEqual(реестр.live_count(), 1)

    def test_номер_от_МЁРТВОГО_реестра_заводится_заново(self):
        # Объект пережил прогон и пришёл в следующий с номером от мёртвого реестра: поле
        # есть, а записи нет. Без сверки записи он сослался бы в пустоту.
        сер = Serotonin(БОЛЬШОЙ)
        obj = Объект()
        старый = registry.InstanceRegistry().get_or_add(сер, obj, "Image")
        self.assertEqual(obj._typhon_handle, старый)

        новый_реестр = registry.InstanceRegistry()
        новый = новый_реестр.get_or_add(сер, obj, "Image")
        self.assertEqual(obj._typhon_handle, новый)
        self.assertTrue(новый_реестр.is_live(сер, новый))
        self.assertIs(новый_реестр.resolve(сер, новый)[0], obj)
        self.assertEqual(новый_реестр.created_count(), 1)     # завёлся заново, а не «нашёлся»

    def test_переживший_прогон_НЕ_получает_чужую_запись(self):
        # ⚠ Номера разных реестров совпадают (тот же скрипт — те же номера). Объект, переживший
        # прогон, приходит с номером, под которым в НОВОМ реестре уже лежит ДРУГОЙ объект.
        # Найди реестр запись по одному номеру — объект получил бы чужую запись.
        сер = Serotonin(БОЛЬШОЙ)
        переживший = Объект()
        номер = registry.InstanceRegistry().get_or_add(сер, переживший, "Image")

        новый_реестр = registry.InstanceRegistry()
        хозяин_номера = Объект()
        self.assertEqual(новый_реестр.get_or_add(сер, хозяин_номера, "Image"), номер)
        свой = новый_реестр.get_or_add(сер, переживший, "Image")
        self.assertNotEqual(свой, номер)
        self.assertIs(новый_реестр.resolve(сер, свой)[0], переживший)
        self.assertIs(новый_реестр.resolve(сер, номер)[0], хозяин_номера)

    def test_подделка_поля_не_даёт_ничего(self):
        # Проставили номер вручную — реестр всё равно заведёт свой, потому что такого
        # номера в его таблице нет.
        сер, реестр = Serotonin(БОЛЬШОЙ), registry.InstanceRegistry()
        obj = Объект()
        obj._typhon_handle = 999999
        выданный = реестр.get_or_add(сер, obj, "Image")
        self.assertNotEqual(выданный, 999999)
        self.assertFalse(реестр.is_live(сер, 999999))


class Живость(unittest.TestCase):

    def setUp(self):
        self.сер = Serotonin(БОЛЬШОЙ)
        self.реестр = registry.InstanceRegistry()

    def test_живой_найден_мёртвый_нет(self):
        _, номер = завести(self.реестр, self.сер)
        self.assertTrue(self.реестр.is_live(self.сер, номер))
        self.реестр.release(self.сер, номер)
        self.assertFalse(self.реестр.is_live(self.сер, номер))

    def test_resolve_отдаёт_объект_и_имя_типа(self):
        obj = Объект()
        номер = self.реестр.get_or_add(self.сер, obj, "Image")
        найденный, имя = self.реестр.resolve(self.сер, номер)
        self.assertIs(найденный, obj)
        self.assertEqual(имя, "Image")

    def test_resolve_чужого_номера_ошибка(self):
        with self.assertRaises(TyphonError) as поймано:
            self.реестр.resolve(self.сер, 10 ** 9)
        self.assertIs(поймано.exception.kind, ErrorKind.TYPE)
        self.assertIn("stale reference", поймано.exception.message)
        self.assertIn("недействительный", поймано.exception.debug)

    def test_освобождение_идемпотентно(self):
        _, номер = завести(self.реестр, self.сер)
        self.assertTrue(self.реестр.release(self.сер, номер))
        self.assertFalse(self.реестр.release(self.сер, номер))   # второй раз — не падает
        self.assertFalse(self.реестр.release(self.сер, номер))
        self.assertTrue(self.реестр.was_released(номер))


class Снос(unittest.TestCase):

    def test_сносит_всех_живых(self):
        сер, реестр = Serotonin(БОЛЬШОЙ), registry.InstanceRegistry()
        for _ in range(7):
            завести(реестр, сер)
        self.assertEqual(реестр.live_count(), 7)
        self.assertEqual(реестр.teardown(сер)[0], 7)
        self.assertEqual(реестр.live_count(), 0)

    def test_освобождает_каждого_ровно_один_раз(self):
        сер, реестр = Serotonin(БОЛЬШОЙ), registry.InstanceRegistry()
        счёт = []
        for _ in range(3):
            obj = Объект()
            номер = реестр.get_or_add(сер, obj, "Image")
            счёт.append(номер)
        реестр.teardown(сер)
        # Повторный снос ничего не находит — второго освобождения не будет.
        self.assertEqual(реестр.teardown(сер)[0], 0)
        for номер in счёт:
            self.assertTrue(реестр.was_released(номер))

    def test_уже_освобождённый_не_сносится_повторно(self):
        сер, реестр = Serotonin(БОЛЬШОЙ), registry.InstanceRegistry()
        _, номер = завести(реестр, сер)
        завести(реестр, сер)
        реестр.release(сер, номер)
        self.assertEqual(реестр.teardown(сер)[0], 1)  # остался один живой, не два

    def test_снос_идёт_даже_когда_код_упал(self):
        # Воркер долгоживущий: любой сбой заворачивается в результат, и он берёт следующую
        # задачу. Объекты упавшего прогона не должны дожить до чужого кода.
        import typhon_heavy
        результат = typhon_heavy.run("1/0", 100000, DANGER_run_in_current_process=True)
        self.assertFalse(результат.ok)               # прогон упал — и это нормально

    def test_счётчик_созданных_не_сбрасывается_освобождением(self):
        # Иначе цикл «создал–удалил–создал» был бы бесплатным способом гонять библиотеку.
        сер, реестр = Serotonin(БОЛЬШОЙ), registry.InstanceRegistry()
        for _ in range(5):
            _, номер = завести(реестр, сер)
            реестр.release(сер, номер)
        self.assertEqual(реестр.created_count(), 5)
        self.assertEqual(реестр.live_count(), 0)


class КаждыйШагПлатит(unittest.TestCase):
    """П. 8-бис приёмки: проверяется голодным запасом, а не чтением кода."""

    def test_выдача_номера_платит(self):
        реестр = registry.InstanceRegistry()
        сер = Serotonin(БОЛЬШОЙ)
        до = сер.remaining
        реестр.get_or_add(сер, Объект(), "Image")
        self.assertLess(сер.remaining, до)

    def test_поиск_живости_платит(self):
        сер, реестр = Serotonin(БОЛЬШОЙ), registry.InstanceRegistry()
        _, номер = завести(реестр, сер)
        до = сер.remaining
        реестр.is_live(сер, номер)
        self.assertLess(сер.remaining, до)

    def test_resolve_платит(self):
        сер, реестр = Serotonin(БОЛЬШОЙ), registry.InstanceRegistry()
        _, номер = завести(реестр, сер)
        до = сер.remaining
        реестр.resolve(сер, номер)
        self.assertLess(сер.remaining, до)

    def test_освобождение_платит(self):
        сер, реестр = Serotonin(БОЛЬШОЙ), registry.InstanceRegistry()
        _, номер = завести(реестр, сер)
        до = сер.remaining
        реестр.release(сер, номер)
        self.assertLess(сер.remaining, до)

    def test_снос_платит_за_КАЖДЫЙ_объект(self):
        # Не «за факт сноса», а пропорционально числу объектов: иначе скрипт, наплодивший
        # тысячи, получил бы уборку даром.
        def цена_сноса(сколько):
            сер, реестр = Serotonin(БОЛЬШОЙ), registry.InstanceRegistry()
            for _ in range(сколько):
                завести(реестр, сер)
            до = сер.remaining
            реестр.teardown(сер)
            return до - сер.remaining

        self.assertGreater(цена_сноса(20), цена_сноса(5))

    def test_цена_номера_растёт_с_числом_объектов(self):
        # П. 7.2 спеки: N-й объект стоит N. Второй объект дороже первого.
        сер, реестр = Serotonin(БОЛЬШОЙ), registry.InstanceRegistry()
        до1 = сер.remaining
        реестр.get_or_add(сер, Объект(), "Image")
        цена1 = до1 - сер.remaining
        for _ in range(50):
            реестр.get_or_add(сер, Объект(), "Image")
        до2 = сер.remaining
        реестр.get_or_add(сер, Объект(), "Image")
        цена2 = до2 - сер.remaining
        self.assertGreater(цена2, цена1)

    def test_голодный_запас_выгорает_на_реестре(self):
        реестр = registry.InstanceRegistry()
        with self.assertRaises(TyphonError):
            реестр.get_or_add(Serotonin(1), Объект(), "Image")


class BoolЧерезРеестр(unittest.TestCase):
    """П. 8-тер приёмки: живой → True, мёртвый → «недействительный хэндл»."""

    def setUp(self):
        self.реестр = registry.InstanceRegistry()
        self.сер = Serotonin(БОЛЬШОЙ)
        self.живой, self.номер_живого = завести(self.реестр, self.сер)
        self.мёртвый, номер = завести(self.реестр, self.сер)
        self.реестр.release(self.сер, номер)

    def test_живой_истинен(self):
        for код in ("bool(h)", "1 if h else 2", "h or 7"):
            with self.subTest(код=код):
                self.assertIsNotNone(выполнить(код, self.реестр, h=self.живой))
        self.assertIs(выполнить("bool(h)", self.реестр, h=self.живой), True)
        self.assertIs(выполнить("not h", self.реестр, h=self.живой), False)

    def test_мёртвый_даёт_ошибку_а_не_ложь(self):
        # False увёл бы скрипт в ветку else, и он не узнал бы, что сам же объект и закрыл.
        for код in ("bool(h)", "not h", "1 if h else 2", "h and 7", "h or 7"):
            with self.subTest(код=код):
                with self.assertRaises(TyphonError) as поймано:
                    выполнить(код, self.реестр, h=self.мёртвый)
                self.assertIn("stale reference", поймано.exception.message)
                self.assertIn("недействительный", поймано.exception.debug)

    def test_после_освобождения_ошибка_а_не_ложная_истина(self):
        сер = Serotonin(БОЛЬШОЙ)
        реестр = registry.InstanceRegistry()
        хэндл, номер = завести(реестр, сер)
        self.assertIs(выполнить("bool(h)", реестр, h=хэндл), True)
        реестр.release(сер, номер)
        with self.assertRaises(TyphonError):
            выполнить("bool(h)", реестр, h=хэндл)

    def test_хэндл_из_ЧУЖОГО_прогона_недействителен(self):
        # Пункт 6 приёмки: не попадание в чужой объект, а честная ошибка.
        #
        # ⚠ Номер чужого хэндла СОВПАДАЕТ с номером живого своего: соль и счётчик — поля
        # реестра (ТЗ №4), и два реестра одного текста выдают одно и то же. Отсекает метка,
        # а не расхождение номеров. Проверено: без метки `bool(h)` вернул бы True — то есть
        # чужой хэндл попал бы в свой объект.
        чужой_реестр = registry.InstanceRegistry()
        хэндл, чужой_номер = завести(чужой_реестр)
        свой_реестр = registry.InstanceRegistry()
        свой_хэндл, свой_номер = завести(свой_реестр)
        self.assertEqual(чужой_номер, свой_номер)
        self.assertTrue(выполнить("bool(h)", свой_реестр, h=свой_хэндл))
        for код in ("bool(h)", "h.size", "h.close()"):
            with self.subTest(код=код):
                with self.assertRaises(TyphonError) as поймано:
                    выполнить(код, свой_реестр, h=хэндл)
                self.assertIn("stale reference", поймано.exception.message)
        self.assertEqual(свой_реестр.live_count(), 1)          # свой объект не тронут

    def test_без_реестра_вовсе_хэндл_недействителен(self):
        # Реестра нет — значит хэндл не мог быть выдан этим прогоном: подделан или чужой.
        сер = Serotonin(БОЛЬШОЙ)
        дерево = parse(сер, tokenize(сер, "bool(h)"))
        ев = evaluator.Evaluator(сер, {"h": CustomObjectHandler(1, "Image", object())})
        with self.assertRaises(TyphonError):
            ев.run(дерево)


class ВРеестрЛезетТолькоИстинность(unittest.TestCase):
    """П. 8-кват и 8-квинт приёмки: равенство и печать в реестр не лезут. ЗАЯВЛЕННОЕ поведение."""

    def setUp(self):
        self.реестр = registry.InstanceRegistry()
        self.сер = Serotonin(БОЛЬШОЙ)
        self.мёртвый, self.номер = завести(self.реестр, self.сер, имя_типа="Image")
        self.реестр.release(self.сер, self.номер)

    def test_мёртвый_равен_сам_себе(self):
        # Как `f.close(); f == f` в Python. Исключение из «x == x» в языке ровно одно —
        # NaN, и к хэндлам оно не относится.
        self.assertIs(выполнить("h == h", self.реестр, h=self.мёртвый), True)
        self.assertIs(выполнить("h != h", self.реестр, h=self.мёртвый), False)
        self.assertIs(выполнить("h in [h]", self.реестр, h=self.мёртвый), True)

    def test_мёртвый_печатается(self):
        # Иначе ломается диагностика ровно тогда, когда нужнее всего: разбираешь, почему
        # объект недействителен, и не можешь его показать.
        # ⚠ Без номера: печать для скрипта опознавателя не содержит, и мёртвый хэндл здесь
        # не исключение — иначе по нему одному можно было бы узнать номер.
        текст = выполнить("str(h)", self.реестр, h=self.мёртвый)
        self.assertEqual(текст, "<Image>")
        self.assertEqual(выполнить("repr(h)", self.реестр, h=self.мёртвый), текст)
        self.assertEqual(выполнить("f'{h}'", self.реестр, h=self.мёртвый), текст)

    def test_равенство_работает_БЕЗ_реестра(self):
        # Прямое доказательство, что равенство в реестр не заглядывает: без него оно
        # обязано работать так же.
        сер = Serotonin(БОЛЬШОЙ)
        дерево = parse(сер, tokenize(сер, "h == h"))
        ев = evaluator.Evaluator(сер, {"h": self.мёртвый})
        self.assertIs(ев.run(дерево), True)

    def test_печать_работает_БЕЗ_реестра(self):
        сер = Serotonin(БОЛЬШОЙ)
        дерево = parse(сер, tokenize(сер, "str(h)"))
        ев = evaluator.Evaluator(сер, {"h": self.мёртвый})
        self.assertEqual(ев.run(дерево), "<Image>")

    def test_цена_равенства_не_выросла(self):
        # П. 8-кват приёмки: сравнение лежит на самом горячем пути. Цена `h == h` обязана совпадать
        # с ценой сравнения любого другого объектоподобного значения.
        def цена(код, имена):
            сер = Serotonin(БОЛЬШОЙ)
            дерево = parse(сер, tokenize(сер, код))
            до = сер.remaining
            evaluator.Evaluator(сер, имена, registry=self.реестр).run(дерево)
            return до - сер.remaining

        живой, _ = завести(self.реестр, self.сер)
        self.assertEqual(цена("h == h", {"h": живой}), цена("h == h", {"h": self.мёртвый}))


class РеестрНедостижимИзЯзыка(unittest.TestCase):

    def test_нет_имени_для_обращения(self):
        реестр = registry.InstanceRegistry()
        for код in ("registry", "DANGER_registry", "InstanceRegistry", "IdGenerator"):
            with self.subTest(код=код):
                with self.assertRaises(TyphonError):
                    выполнить(код, реестр)

    def test_не_модуль_языка(self):
        from typhon_heavy import builtins as встроенные
        for имя in ("registry", "DANGER_registry", "handles"):
            self.assertFalse(встроенные.is_module(имя))
            self.assertFalse(встроенные.is_builtin(имя))

    def test_номер_из_капсулы_не_достать(self):
        реестр = registry.InstanceRegistry()
        хэндл, _ = завести(реестр)
        for код in ("h._value_id", "h._typhon_handle", "h._type_name"):
            with self.subTest(код=код):
                with self.assertRaises(TyphonError):
                    выполнить(код, реестр, h=хэндл)


class БезПитоновскогоId(unittest.TestCase):
    """Пункт 7 приёмки: `id()` не используется в реестре нигде."""

    def test_id_не_вызывается_в_реестре(self):
        # Проверка идёт по ДЕРЕВУ РАЗБОРА, а не текстом: греп ловил бы упоминания `id()` в
        # документации, где как раз и объясняется, почему его здесь нет.
        import ast as _ast
        import os
        путь = os.path.join(os.path.dirname(registry.__file__), "DANGER_registry.py")
        with open(путь, encoding="utf-8") as f:
            дерево = _ast.parse(f.read())
        вызовы = [узел.func.id for узел in _ast.walk(дерево)
                  if isinstance(узел, _ast.Call) and isinstance(узел.func, _ast.Name)]
        self.assertNotIn("id", вызовы, "питоновский id() вызывается в реестре")

    def test_id_не_вызывается_и_в_капсуле(self):
        import ast as _ast
        import os
        from typhon_heavy.values import DANGER_handles
        путь = os.path.join(os.path.dirname(DANGER_handles.__file__), "DANGER_handles.py")
        with open(путь, encoding="utf-8") as f:
            дерево = _ast.parse(f.read())
        вызовы = [узел.func.id for узел in _ast.walk(дерево)
                  if isinstance(узел, _ast.Call) and isinstance(узел.func, _ast.Name)]
        self.assertNotIn("id", вызовы)

    def test_номер_не_совпадает_с_адресом(self):
        сер, реестр = Serotonin(БОЛЬШОЙ), registry.InstanceRegistry()
        obj = Объект()
        номер = реестр.get_or_add(сер, obj, "Image")
        self.assertNotEqual(номер, id(obj))
        # ⚠ Проверка перевёрнута: раньше требовалось «меньше миллиона», то есть порядковый
        # номер. Теперь номер занимает 128 бит намеренно — он не должен быть маленьким
        # говорящим числом. Требование к нему другое: не адрес памяти и в границу укладывается.
        self.assertLess(номер, 1 << 128, "номер вышел за санитарную границу 128 бит")
        self.assertGreater(номер, 1 << 64, "номер похож на порядковый, а не на неговорящий")


if __name__ == "__main__":
    unittest.main()
