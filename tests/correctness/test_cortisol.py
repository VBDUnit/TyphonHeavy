# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Кортизол: парность, клэмп, потолок, освобождение (шаг 6).

**Главная опасность интеграции — время жизни** (п. 7.9 спеки). В отдельно работающей
библиотеке существо живёт ровно вызов: зарядил, забыл разрядить — не страшно, организм
умирает раньше, чем успеет накопиться. Здесь кортизол живёт весь прогон, и та же
небрежность превращается в утечку через все вызовы всех типов.

Отсюда три вещи, каждая закреплена тестом:

    единственный владелец освобождения    иначе двойной разряд
    проверяемая парность                  создал N, освободил N → РОВНО старт
    клэмп в ноль                          иначе отказ идёт в опасную сторону

Парность проверяется **точным равенством**, а не «примерно»: любой допуск здесь означал
бы, что утечка на единицу-две проходит незамеченной, а она копится.
"""

import unittest

from typhon_heavy import typhon_type, TyphonCustomType, typhon_visible, typhon_release, evaluator
from typhon_heavy.cortisol import Cortisol, Organism, DEFAULT_CORTISOL_CAP
from typhon_heavy.errors import TyphonError, ErrorKind
from typhon_heavy.lang.lexer import tokenize
from typhon_heavy.lang.parser import parse
from typhon_heavy.milieu import Milieu
from typhon_heavy.serotonin import Serotonin
from typhon_heavy.values import DANGER_registry as registry
from typhon_heavy.values.DANGER_facade import TypeRegistry
from typhon_heavy.values.DANGER_handles import CustomObjectHandler

БОЛЬШОЙ = 5 * 10 ** 6
МИБ = 1024 * 1024


@typhon_type
class Буфер(TyphonCustomType):
    """Объект, занимающий настоящую память: заряд до выделения, разряд после."""
    TYPHON_DESCRIPTION = "Test type Bufer used for checking the mechanics."

    def __init__(self, milieu, байт=МИБ):
        super().__init__(milieu)
        self.байт = байт
        self.milieu.organism.charge(байт)      # ПЕРЕД выделением
        self.данные = bytearray(байт)

    @typhon_visible("Test stub member close used for checking the mechanics.")
    @typhon_release
    def close(self) -> None:
        self.milieu.organism.stress(1)
        self.данные = None
        self.milieu.organism.release(self.байт)   # ПОСЛЕ освобождения

    @typhon_visible("Test stub member razmer used for checking the mechanics.")
    @property
    def размер(self) -> int:
        self.milieu.organism.stress(1)
        return self.байт


@typhon_type
class Фабрика(TyphonCustomType):
    TYPHON_DESCRIPTION = "Test type Fabrika used for checking the mechanics."

    @typhon_visible("Test stub member sozdat used for checking the mechanics.")
    def создать(self) -> "Буфер":
        self.milieu.organism.stress(1)
        return Буфер(self.milieu)

    @typhon_visible("Test stub member sozdat bolshoy used for checking the mechanics.")
    def создать_большой(self, множитель: int) -> "Буфер":
        self.milieu.organism.stress(1)
        return Буфер(self.milieu, множитель * МИБ)

    @typhon_visible("Test stub member upast used for checking the mechanics.")
    def упасть(self) -> int:
        self.milieu.organism.stress(1)
        raise ValueError("бум посреди работы")


@typhon_type
class ДругойФасад(TyphonCustomType):
    """Второй фасад — для проверки, что манометр ОДИН на всех."""
    TYPHON_DESCRIPTION = "Test type DrugoyFasad used for checking the mechanics."

    @typhon_visible("Test stub member sozdat used for checking the mechanics.")
    def создать(self) -> "Буфер":
        self.milieu.organism.stress(1)
        return Буфер(self.milieu, 2 * МИБ)


ТИПЫ = TypeRegistry()
ТИПЫ.register([Фабрика, ДругойФасад, Буфер], description="TestFacade: types used for checking the call mechanics.")


class Стенд:

    def __init__(self, запас=БОЛЬШОЙ, потолок=None, старт=0):
        self.серотонин = Serotonin(запас)
        self.milieu = Milieu(self.серотонин, cortisol_cap=потолок, cortisol_start=старт)
        self.реестр = registry.InstanceRegistry()
        self.имена = {}
        for имя, класс, имя_типа in (("f", Фабрика, "Фабрика"),
                                     ("g", ДругойФасад, "ДругойФасад")):
            объект = класс(self.milieu)
            номер = self.реестр.get_or_add(self.серотонин, объект, имя_типа)
            self.имена[имя] = CustomObjectHandler(номер, имя_типа, self.реестр.метка)

    @property
    def кортизол(self):
        return self.milieu.organism.cortisol.current

    def выполнить(self, код):
        дерево = parse(self.серотонин, tokenize(self.серотонин, код))
        ев = evaluator.Evaluator(self.серотонин, dict(self.имена),
                                 registry=self.реестр, type_registry=ТИПЫ,
                                 milieu=self.milieu)
        return ев.run(дерево)

    def снести(self):
        return self.реестр.teardown(self.серотонин, ТИПЫ.release_of)


class ГормонСамПоСебе(unittest.TestCase):

    def test_заряд_поднимает_разряд_опускает(self):
        к = Cortisol()
        self.assertEqual(к.current, 0)
        к.charge(100)
        self.assertEqual(к.current, 100)
        к.release(40)
        self.assertEqual(к.current, 60)

    def test_клэмп_в_ноль(self):
        # Без клэмпа двойной разряд уводит в минус, следующий заряд стартует с форой, и
        # то, что должно было упереться в потолок, проходит. Отказ в опасную сторону.
        к = Cortisol()
        к.charge(100)
        к.release(500)
        self.assertEqual(к.current, 0)
        self.assertGreaterEqual(к.current, 0)

    def test_отрицательный_кортизол_невозможен(self):
        к = Cortisol()
        for _ in range(10):
            к.release(1000)
            self.assertGreaterEqual(к.current, 0)

    def test_отрицательный_заряд_отвергается(self):
        # `charge(-n)` был бы разрядкой в обход release и мимо клэмпа.
        к = Cortisol()
        with self.assertRaises(ValueError):
            к.charge(-5)
        with self.assertRaises(ValueError):
            к.release(-5)

    def test_логическое_за_число_не_проходит(self):
        к = Cortisol()
        with self.assertRaises(ValueError):
            к.charge(True)

    def test_потолок_останавливает_ДО_выделения(self):
        к = Cortisol(cap=1000)
        к.charge(900)
        with self.assertRaises(TyphonError) as поймано:
            к.charge(200)
        self.assertIs(поймано.exception.kind, ErrorKind.BURNOUT)
        # Различимая паника: ошибка называет ГОРМОН.
        self.assertIn("not enough memory", поймано.exception.message)
        self.assertIn("кортизол", поймано.exception.debug)
        # И кортизол не сдвинулся: операция не прошла вовсе.
        self.assertEqual(к.current, 900)

    def test_пик_запоминается(self):
        к = Cortisol()
        к.charge(500)
        к.release(500)
        self.assertEqual(к.current, 0)
        self.assertEqual(к.peak, 500)

    def test_потолок_по_умолчанию_разумный(self):
        # Не «сколько в машине есть», а сколько зверь готов вытерпеть.
        self.assertEqual(DEFAULT_CORTISOL_CAP, 2 * 1024 * 1024 * 1024)


class ОдинМанометрНаВсех(unittest.TestCase):
    """Пункт 4 приёмки: проверять ДВУМЯ разными фасадами, а не одним."""

    def test_два_фасада_видят_один_кортизол(self):
        с = Стенд()
        с.выполнить("a = f.создать()\nb = g.создать()\n1")
        # Фабрика взяла 1 МиБ, ДругойФасад — 2 МиБ. Если бы манометров было два, каждый
        # видел бы своё, и общий предел перестал бы быть общим.
        self.assertEqual(с.кортизол, 3 * МИБ)

    def test_milieu_один_объект_для_всех(self):
        с = Стенд()
        объекты = [с.реестр.resolve(с.серотонин, х._value_id)[0]
                   for х in с.имена.values()]
        первый = объекты[0].milieu.organism
        for о in объекты[1:]:
            self.assertIs(о.milieu.organism, первый)

    def test_серотонин_в_organism_тот_же_объект(self):
        # Иначе замер «до и после вызова» мерил бы не тот счётчик, который тратит метод,
        # и вся проверка платежа стала бы бессмысленной.
        с = Стенд()
        self.assertIs(с.milieu.organism.serotonin, с.серотонин)


class Парность(unittest.TestCase):
    """Пункт 1 приёмки: создал N, освободил N → РОВНО старт. Не «примерно»."""

    def test_создал_и_закрыл_все(self):
        с = Стенд()
        старт = с.кортизол
        с.выполнить("x = []\n"
                    "for i in range(5):\n"
                    "    x = x + [f.создать()]\n"
                    "for b in x:\n"
                    "    b.close()\n"
                    "1")
        self.assertEqual(с.кортизол, старт)

    def test_не_закрыл_снос_доубирает(self):
        с = Стенд()
        старт = с.кортизол
        с.выполнить("x = []\n"
                    "for i in range(5):\n"
                    "    x = x + [f.создать()]\n"
                    "1")
        self.assertEqual(с.кортизол, старт + 5 * МИБ)   # висят
        с.снести()
        self.assertEqual(с.кортизол, старт)             # снос убрал ровно столько же

    def test_исключение_посреди_работы(self):
        # Пункт 2 приёмки: сбой не должен оставлять кортизол заряженным.
        с = Стенд()
        старт = с.кортизол
        with self.assertRaises(TyphonError):
            с.выполнить("b = f.создать()\nf.упасть()\n1")
        с.снести()
        self.assertEqual(с.кортизол, старт)

    def test_двойное_освобождение_не_разряжает_дважды(self):
        # Пункт 3 приёмки. Без идемпотентности кортизол ушёл бы в минус, а без клэмпа —
        # остался бы там, дав следующему заряду фору.
        с = Стенд()
        старт = с.кортизол
        с.выполнить("b = f.создать()\nb.close()\nb.close()\nb.close()\n1")
        self.assertEqual(с.кортизол, старт)

    def test_закрыл_и_снёс_не_разряжает_дважды(self):
        с = Стенд()
        старт = с.кортизол
        с.выполнить("b = f.создать()\nb.close()\n1")
        self.assertEqual(с.кортизол, старт)
        с.снести()
        self.assertEqual(с.кортизол, старт)

    def test_много_циклов_создал_закрыл(self):
        # Утечка на единицу за цикл проявилась бы только здесь.
        с = Стенд()
        старт = с.кортизол
        с.выполнить("for i in range(20):\n"
                    "    b = f.создать()\n"
                    "    b.close()\n"
                    "1")
        self.assertEqual(с.кортизол, старт)


class СносОсвобождает(unittest.TestCase):
    """Пункт 7 приёмки, и он же — доведение того, что шаг 2 оставил незакрытым."""

    def test_снос_зовёт_close_а_не_только_вычёркивает(self):
        # ⚠ Именно здесь ловится дефект, о котором предупреждает п. 7.9 спеки: если снос только
        # вычеркнёт объекты из таблицы, кортизол останется заряжен до конца процесса.
        с = Стенд()
        с.выполнить("a = f.создать()\nb = f.создать()\n1")
        self.assertEqual(с.кортизол, 2 * МИБ)
        с.снести()
        self.assertEqual(с.кортизол, 0)

    def test_снос_освобождает_всё_оставшееся(self):
        с = Стенд()
        с.выполнить("x = []\n"
                    "for i in range(4):\n"
                    "    x = x + [f.создать()]\n"
                    "x[0].close()\n"
                    "1")
        self.assertEqual(с.кортизол, 3 * МИБ)     # один закрыт, три висят
        # Закрытый буфер вычеркнут из реестра сразу (release), поэтому снос находит три
        # живых буфера плюс два фасада. Второй раз его никто не освободит.
        self.assertEqual(с.снести()[0], 5)
        self.assertEqual(с.кортизол, 0)

    def test_сбой_одного_close_не_отменяет_остальные(self):
        # Иначе первый же упавший close оставил бы весь хвост реестра неосвобождённым.
        @typhon_type
        class Плохой(TyphonCustomType):
            TYPHON_DESCRIPTION = "Test type Plohoy used for checking the mechanics."
            @typhon_visible("Test stub member close used for checking the mechanics.")
            def close(self) -> None:
                raise ValueError("close сломан")

        типы = TypeRegistry()
        типы.register([Плохой, Буфер], description="TestFacade: types used for checking the call mechanics.")
        сер = Serotonin(БОЛЬШОЙ)
        м = Milieu(сер)
        реестр = registry.InstanceRegistry()
        реестр.get_or_add(сер, Плохой(м), "Плохой")
        буфер = Буфер(м)
        реестр.get_or_add(сер, буфер, "Буфер")
        self.assertEqual(м.organism.cortisol.current, МИБ)
        реестр.teardown(сер, типы.release_of)
        self.assertEqual(м.organism.cortisol.current, 0)   # буфер всё равно освобождён

    def test_снос_в_finally_при_падении_прогона(self):
        # Воркер долгоживущий: объекты упавшего прогона не должны дожить до чужого кода.
        import typhon_heavy
        результат = typhon_heavy.run("1/0", 100000, DANGER_run_in_current_process=True)
        self.assertFalse(результат.ok)


class ПотолокВПрогоне(unittest.TestCase):
    """Пункт 6 приёмки: упёрлись — операция не проходит, ошибка внятная."""

    def test_потолок_останавливает_скрипт(self):
        с = Стенд(запас=50 * 10 ** 6, потолок=3 * МИБ)
        with self.assertRaises(TyphonError) as поймано:
            с.выполнить("x = []\n"
                        "for i in range(10):\n"
                        "    x = x + [f.создать()]\n"
                        "1")
        self.assertIn("not enough memory", поймано.exception.message)
        self.assertIn("кортизол", поймано.exception.debug)
        self.assertLessEqual(с.кортизол, 3 * МИБ)

    def test_один_огромный_буфер_не_проходит(self):
        с = Стенд(запас=50 * 10 ** 6, потолок=3 * МИБ)
        with self.assertRaises(TyphonError):
            с.выполнить("f.создать_большой(100)")
        self.assertEqual(с.кортизол, 0)          # не выделено вовсе

    def test_отказ_кортизола_отличим_от_выгорания_серотонина(self):
        # Различимая паника: хозяину нужно отличать memory-бомбу от зацикливания.
        с = Стенд(запас=50 * 10 ** 6, потолок=МИБ)
        with self.assertRaises(TyphonError) as поймано:
            с.выполнить("f.создать_большой(50)")
        self.assertIn("not enough memory", поймано.exception.message)
        self.assertIn("кортизол", поймано.exception.debug)
        self.assertNotIn("серотонин", поймано.exception.message)


class СеротонинНеТронут(unittest.TestCase):
    """ТЗ: `serotonin.py` не трогать сверх необходимого. Кортизол положен РЯДОМ."""

    def test_у_серотонина_нет_кортизола(self):
        сер = Serotonin(1000)
        self.assertFalse(hasattr(сер, "cortisol"))
        self.assertFalse(hasattr(сер, "charge"))
        self.assertFalse(hasattr(сер, "release"))

    def test_серотонин_по_прежнему_только_вниз(self):
        сер = Serotonin(1000)
        сер.stress(10)
        self.assertEqual(сер.remaining, 990)
        # Поверхность счётчика перечислена ЯВНО: всякое её расширение видно в диффе и
        # требует осознанного решения. Кортизол сюда не добавлялся — он лежит рядом.
        self.assertEqual(sorted(м for м in dir(сер) if not м.startswith("_")),
                         ["check_running", "mark_terminal", "remaining", "stress", "stress_magnitude"])

    def test_organism_складывает_оба_не_смешивая(self):
        сер = Serotonin(1000)
        орг = Organism(сер)
        орг.stress(10)
        орг.charge(500)
        self.assertEqual(сер.remaining, 990)
        self.assertEqual(орг.cortisol.current, 500)


if __name__ == "__main__":
    unittest.main()
