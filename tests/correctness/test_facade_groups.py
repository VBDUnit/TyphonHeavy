# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Фасад как объект, группы, сборка промпта по частям.

⚠ **Суть захода — не «промпт стал короче», а «хост может выбрать, сколько платить
токенами».** Фасад обязан раскрывать ВЕСЬ функционал библиотеки, а не пересечение с
образцом; но 175 членов с описаниями — тысячи токенов, и часть пользователей гоняет модели
локально, где под контекст остаются считанные тысячи вообще.

Отсюда три ступени: обязательное — по бюджету — по запросу.
"""

import unittest

import typhon_heavy
from typhon_heavy import typhon_type, Facade, Group, TyphonCustomType, typhon_visible
from typhon_heavy.errors import ErrorKind, TyphonError
from typhon_heavy.facade_kit import FacadeError
from typhon_heavy.values.DANGER_facade import TypeRegistry
from typhon_heavy.values.DANGER_facade_object import разобрать_описание


def тип(имя="Штука", члены=()):
    """Собрать кастомный тип на лету: (имя_члена, описание_с_меткой)."""
    тело = {"TYPHON_DESCRIPTION": "A type built for testing groups."}
    for имя_члена, описание in члены:
        # ⚠ Замыкание через `exec`, а не параметр-заглушку: параметр попал бы в СИГНАТУРУ и
        # промпт показал бы `open(_н) -> int`. Тест на подпись после этого проверял бы
        # устройство фабрики, а не поведение промпта.
        пространство = {}
        exec("def %s(self) -> int:\n    return 1" % имя_члена, {}, пространство)
        тело[имя_члена] = typhon_visible(описание)(пространство[имя_члена])
    return typhon_type(type(имя, (TyphonCustomType,), тело))


ОБЫЧНЫЕ = (("open", "Open something and return a handle."),
           ("close_it", "Close it again and free resources."))


class ФасадЭтоОбъект(unittest.TestCase):
    """Пункт 1 приёмки."""

    def test_создаётся_и_регистрируется(self):
        ф = Facade(name="lib", description="Lib: a library for testing.",
                   objects=[тип(члены=ОБЫЧНЫЕ)])
        р = TypeRegistry()
        self.assertEqual(р.register_facade(ф), ["lib/Штука"])          # ключ «фасад/класс»
        self.assertEqual(р.libraries(), ["lib"])

    def test_снимается_по_имени_и_объектом(self):
        # Модули агентной системы снимают фасады динамически: пользователь удалил
        # библиотеку 3D — модуль снял фасад.
        for как in ("по имени", "объектом"):
            with self.subTest(как=как):
                ф = Facade(name="lib", description="Lib: a library for testing.",
                           objects=[тип(члены=ОБЫЧНЫЕ)])
                р = TypeRegistry()
                р.register_facade(ф)
                р.unregister_facade("lib" if как == "по имени" else ф)
                self.assertEqual(р.libraries(), [])
                self.assertEqual(р.type_names(), [])

    def test_снятие_убирает_описание_из_промпта(self):
        # Иначе в промпте осталось бы описание библиотеки, которой уже нет.
        р = TypeRegistry()
        р.register_facade(Facade(name="lib", description="LibOne: the first library.",
                                 objects=[тип("Первый", ОБЫЧНЫЕ)]))
        р.register_facade(Facade(name="two", description="LibTwo: the second library.",
                                 objects=[тип("Второй", ОБЫЧНЫЕ)]))
        р.unregister_facade("lib")
        промпт = р.get_facades_prompt()
        self.assertNotIn("LibOne", промпт)
        self.assertIn("LibTwo", промпт)

    def test_снятие_незарегистрированного_ошибка(self):
        р = TypeRegistry()
        with self.assertRaises(TyphonError) as поймано:
            р.unregister_facade("нетТакого")
        self.assertIn("не зарегистрирован", поймано.exception.message)

    def test_старый_вызов_удалён(self):
        # Обратная совместимость не нужна: в продакшн не поступало.
        self.assertFalse(hasattr(typhon_heavy, "register_custom_objects"))
        self.assertFalse(hasattr(TypeRegistry, "register_custom_objects"))


class КонструкторОтвергает(unittest.TestCase):
    """Пункт 2 приёмки: КАЖДЫЙ случай проверяется отдельно.
    ⚠ Вид исключения — `FacadeError`, а не `TyphonError`.

    `Facade` и `Group` переехали в пакет разметки: их конструирует сам файл фасада, который в
    обычном Python про Typhon не знает. Значит и бросать `TyphonError` не может.

    ⚠ **Проверки при этом остались те же.** Автор фасада должен получать одинаковую ошибку
    при опечатке, где бы ни тестировал, — и общий код обеспечивает это сам.

    Проверки живут в конструкторе, а не в регистрации: объект, который создался,
    зарегистрируется без сюрпризов.
    """

    def test_пустое_имя(self):
        for имя in ("", "   ", None, 42):
            with self.subTest(имя=имя):
                with self.assertRaises(FacadeError):
                    Facade(name=имя, description="Lib: a library for testing.",
                           objects=[тип(члены=ОБЫЧНЫЕ)])

    def test_группа_без_единого_члена(self):
        # Агент увидит её в анонсе, развернёт и получит пустоту.
        with self.assertRaises(FacadeError) as поймано:
            Facade(name="lib", description="Lib: a library for testing.",
                   objects=[тип(члены=ОБЫЧНЫЕ)],
                   groups=[Group("vector", "Vector rendering: SVG and WMF")])
        self.assertIn("ни один член на неё не ссылается", поймано.exception.message)

    def test_член_в_необъявленной_группе(self):
        # ⚠ Такой член ИСЧЕЗ БЫ из промпта: в основной блок не попадёт (метка есть), а
        # раздела для него нет.
        with self.assertRaises(FacadeError) as поймано:
            Facade(name="lib", description="Lib: a library for testing.",
                   objects=[тип(члены=ОБЫЧНЫЕ + (("render", "vector::Render a document."),))])
        сообщение = поймано.exception.message
        self.assertIn("не объявлена", сообщение)
        self.assertIn("исчезнет из промпта", сообщение)

    def test_группа_из_одного_члена(self):
        # Разворачивать нечего: одна строка не стоит отдельного шага агента.
        with self.assertRaises(FacadeError) as поймано:
            Facade(name="lib", description="Lib: a library for testing.",
                   objects=[тип(члены=ОБЫЧНЫЕ + (("render", "vector::Render a document."),))],
                   groups=[Group("vector", "Vector rendering: SVG and WMF")])
        self.assertIn("всего 1 член", поймано.exception.message)

    def test_группа_из_двух_членов_проходит(self):
        Facade(name="lib", description="Lib: a library for testing.",
               objects=[тип(члены=ОБЫЧНЫЕ + (("render", "vector::Render a document."),
                                              ("convert", "vector::Convert a metafile.")))],
               groups=[Group("vector", "Vector rendering: SVG and WMF")])

    def test_фасад_без_типов(self):
        with self.assertRaises(FacadeError):
            Facade(name="lib", description="Lib: a library for testing.", objects=[])

    def test_две_группы_с_одним_именем(self):
        with self.assertRaises(FacadeError):
            Facade(name="lib", description="Lib: a library for testing.",
                   objects=[тип(члены=ОБЫЧНЫЕ)],
                   groups=[Group("v", "First area of the library"),
                           Group("v", "Second area of the library")])

    def test_разделитель_в_имени_группы(self):
        # Иначе метка `"a,b::текст"` не разберётся однозначно.
        for имя in ("a,b", "a::b"):
            with self.subTest(имя=имя):
                with self.assertRaises(FacadeError):
                    Group(имя, "Some area of the library")

    def test_описание_группы_проверяется(self):
        for плохое in ("", "vector", "Векторная графика"):
            with self.subTest(плохое=плохое):
                with self.assertRaises(FacadeError):
                    Group("vector", плохое)


class МеткиГрупп(unittest.TestCase):
    """Пункты 4 и 5 приёмки."""

    def test_разбор_описания(self):
        self.assertEqual(разобрать_описание("Open a file."), ((), "Open a file.", None))
        self.assertEqual(разобрать_описание("vector::Render it."),
                         (("vector",), "Render it.", None))
        self.assertEqual(разобрать_описание("vector,text::Measure it."),
                         (("vector", "text"), "Measure it.", None))
        self.assertEqual(разобрать_описание("Draw.~~Unlike PIL, rounded."),
                         ((), "Draw.", "Unlike PIL, rounded."))
        self.assertEqual(разобрать_описание("vector::Render.~~PIL has no SVG."),
                         (("vector",), "Render.", "PIL has no SVG."))

    def test_одинарное_двоеточие_НЕ_метка(self):
        # ⚠ Иначе первое же «Note: ...» уехало бы в несуществующую группу.
        группы, текст, _ = разобрать_описание("Note: this returns none when empty.")
        self.assertEqual(группы, ())
        self.assertEqual(текст, "Note: this returns none when empty.")

    def реестр_с_группами(self):
        Т = тип(члены=ОБЫЧНЫЕ + (
            ("render", "vector::Render an SVG document."),
            ("convert", "vector::Convert a metafile to SVG."),
            ("measure", "vector,text::Measure a text path."),
            ("draw_text", "text::Draw text on the image."),
        ))
        ф = Facade(name="lib", description="Lib: a library for testing groups.",
                   objects=[Т],
                   groups=[Group("vector", "Vector rendering: SVG, WMF and EMF"),
                           Group("text", "Text layout and measurement")])
        р = TypeRegistry()
        р.register_facade(ф)
        return р

    def test_член_без_метки_в_основном_блоке(self):
        # ⚠ Не «неразмеченный остаток», а осмысленное состояние: то, без чего нельзя начать.
        промпт = self.реестр_с_группами().get_facades_prompt()
        self.assertIn("open()", промпт)
        self.assertIn("close_it()", промпт)

    def test_член_с_меткой_НЕ_в_основном_блоке(self):
        промпт = self.реестр_с_группами().get_facades_prompt()
        основной = промпт[:промпт.index("## MORE, ON REQUEST")]
        self.assertNotIn("render()", основной)
        self.assertNotIn("draw_text()", основной)

    def test_член_в_ДВУХ_группах(self):
        р = self.реестр_с_группами()
        self.assertEqual(set(р.member("Штука", "measure")["группы"]), {"vector", "text"})
        # И разворачивается любой из них.
        self.assertIn("measure", р.get_group_prompt("vector"))
        self.assertIn("measure", р.get_group_prompt("text"))

    def test_анонс_групп_на_месте(self):
        промпт = self.реестр_с_группами().get_facades_prompt()
        self.assertIn("MORE, ON REQUEST", промпт)
        self.assertIn("Vector rendering", промпт)
        self.assertIn("Text layout", промпт)

    def test_развёрнутая_группа_уходит_из_анонса(self):
        промпт = self.реестр_с_группами().get_facades_prompt(groups=["vector"])
        self.assertIn("render()", промпт)
        # Анонс остался, но vector в нём больше не предлагается.
        хвост = промпт[промпт.index("MORE, ON REQUEST"):] if "MORE, ON REQUEST" in промпт else ""
        self.assertNotIn("Vector rendering", хвост)
        self.assertEqual(промпт.count("Vector rendering: SVG, WMF and EMF"), 1)
        self.assertIn("Text layout and measurement", хвост)


class СборкаПоЧастям(unittest.TestCase):
    """Пункты 6 и 7 приёмки — суть захода."""

    def большой_реестр(self, членов_в_группе=25):
        тело = {"TYPHON_DESCRIPTION": "A large facade for measuring prompt cost."}

        def сделать(имя, метка, номер):
            def м(self) -> int:
                return номер
            м.__name__ = имя
            return typhon_visible("%sDo operation number %d and return an integer."
                                  % (метка, номер))(м)

        for i in range(10):
            тело["main%d" % i] = сделать("main%d" % i, "", i)
        for i in range(членов_в_группе):
            тело["vec%d" % i] = сделать("vec%d" % i, "vector::", i)
            тело["ani%d" % i] = сделать("ani%d" % i, "animation::", i)
        Большой = typhon_type(type("Большой", (TyphonCustomType,), тело))

        р = TypeRegistry()
        р.register_facade(Facade(
            name="biglib", description="BigLib: a large library for cost measurement.",
            objects=[Большой],
            groups=[Group("vector", "Vector rendering: SVG, WMF and EMF"),
                    Group("animation", "Animated images: GIF and APNG")]))
        return р

    def test_ступени_растут_по_объёму(self):
        р = self.большой_реестр()
        обязательное = len(р.get_facades_prompt())
        с_именами = len(р.get_facades_prompt(budget=10000))
        с_группами = len(р.get_facades_prompt(groups=["vector", "animation"]))
        self.assertLess(обязательное, с_именами)
        self.assertLess(с_именами, с_группами)

    def test_список_имён_ДЕШЕВЛЕ_описаний_на_порядок(self):
        # Пункт 7: подтвердить замером, а не рассуждением.
        р = self.большой_реестр()
        баз = len(р.get_facades_prompt())
        именами = len(р.get_facades_prompt(budget=10000)) - баз
        описаниями = len(р.get_facades_prompt(groups=["vector", "animation"])) - баз
        self.assertGreater(описаниями, именами * 5,
                           "список имён не даёт заметной экономии")

    def test_бюджет_соблюдается(self):
        # Не влезло — не добавляем. Иначе «бюджет» был бы пожеланием.
        р = self.большой_реестр()
        баз = р.get_facades_prompt()
        скупой = р.get_facades_prompt(budget=10)
        self.assertEqual(len(скупой), len(баз))
        self.assertNotIn("ALL MEMBER NAMES", скупой)

    def test_без_бюджета_имён_нет(self):
        р = self.большой_реестр()
        self.assertNotIn("ALL MEMBER NAMES", р.get_facades_prompt())

    def test_список_имён_содержит_ВСЕ_члены(self):
        р = self.большой_реестр()
        промпт = р.get_facades_prompt(budget=10000)
        for имя in ("main0", "vec0", "vec24", "ani0", "ani24"):
            with self.subTest(член=имя):
                self.assertIn(имя, промпт)

    def test_группа_целиком_по_запросу(self):
        р = self.большой_реестр()
        текст = р.get_group_prompt("vector")
        self.assertTrue(текст.startswith("Vector rendering: SVG, WMF and EMF"))
        self.assertIn("vec0", текст)
        self.assertIn("Do operation number 0", текст)
        self.assertNotIn("ani0", текст)

    def test_точечный_запрос_членов(self):
        р = self.большой_реестр()
        текст = р.get_members_prompt(["vec3", "ani7"])
        self.assertIn("vec3", текст)
        self.assertIn("ani7", текст)
        self.assertNotIn("vec4", текст)

    def test_несуществующая_группа_ошибка(self):
        р = self.большой_реестр()
        with self.assertRaises(TyphonError) as поймано:
            р.get_group_prompt("нетТакой")
        self.assertIn("Доступные", поймано.exception.message)


class СравненияСОбразцом(unittest.TestCase):
    """Пункт 9 приёмки.

    Замер: сравнения занимали 1243 токена из 2314 — больше половины промпта. И живой прогон
    показал, что читатель приучается пролистывать такие абзацы и пролистывает вместе с ними
    рабочие сведения.
    """

    def реестр(self):
        Т = тип(члены=(("line", "Draw a line between two points."
                                "~~Unlike PIL, joints are rounded."),
                       ("open", "Open something and return a handle.")))
        р = TypeRegistry()
        р.register_facade(Facade(name="lib", description="Lib: a library for testing.",
                                 objects=[Т]))
        return р

    def test_по_умолчанию_сравнений_НЕТ(self):
        промпт = self.реестр().get_facades_prompt()
        self.assertIn("Draw a line between two points.", промпт)
        self.assertNotIn("Unlike PIL", промпт)

    def test_НЕ_включаются_и_по_запросу(self):
        # 0.11.0: сравнения с образцом выдают подмену — в промпт не идут никогда.
        промпт = self.реестр().get_facades_prompt(comparisons=True)
        self.assertNotIn("Unlike PIL", промпт)
        self.assertIn("Draw a line between two points.", промпт)

    def test_рабочее_описание_не_теряется(self):
        # Оно не должно уехать в сравнение вместе с ним.
        р = self.реестр()
        self.assertEqual(р.member("Штука", "line")["описание"],
                         "Draw a line between two points.")

    def test_точечный_запрос_БЕЗ_сравнения(self):
        # 0.11.0: и точечный запрос не говорит «в отличие от оригинала».
        промпт = self.реестр().get_members_prompt(["line"])
        self.assertNotIn("Unlike PIL", промпт)
        self.assertIn("Draw a line between two points.", промпт)


class ОдноимённыеГруппыИзРазныхФасадов(unittest.TestCase):
    """Пункт 8: фасады независимы и друг про друга не знают."""

    def два_фасада(self):
        Картинки = тип("Картинка", (("render", "vector::Render an SVG document."),
                                    ("convert", "vector::Convert a metafile to SVG.")))
        Матан = тип("Вектор", (("dot", "vector::Dot product of two vectors."),
                               ("cross", "vector::Cross product of two vectors.")))
        р = TypeRegistry()
        р.register_facade(Facade(name="microimg",
                                 description="MicroImg: raster images.",
                                 objects=[Картинки],
                                 groups=[Group("vector",
                                               "SVG, WMF and EMF: rendering and conversion")]))
        р.register_facade(Facade(name="math3d", description="Math3d: 3D mathematics.",
                                 objects=[Матан],
                                 groups=[Group("vector",
                                               "Vector math: dot, cross and normalize")]))
        return р

    def test_описания_НЕ_сливаются(self):
        # Слитое описание соврало бы про обе группы.
        промпт = self.два_фасада().get_facades_prompt()
        self.assertIn("SVG, WMF and EMF", промпт)
        self.assertIn("Vector math", промпт)

    def test_при_коллизии_адрес_с_именем_фасада(self):
        промпт = self.два_фасада().get_facades_prompt()
        self.assertIn("vector из microimg", промпт)
        self.assertIn("vector из math3d", промпт)

    def test_запрос_адресуем(self):
        р = self.два_фасада()
        картинки = р.get_group_prompt("vector из microimg")
        self.assertIn("render", картинки)
        self.assertNotIn("dot", картинки)
        матан = р.get_group_prompt("vector из math3d")
        self.assertIn("dot", матан)
        self.assertNotIn("render", матан)
        self.assertTrue(матан.startswith("Vector math"))
        self.assertTrue(картинки.startswith("SVG, WMF"))
        обзор = р.get_facades_prompt(groups=["vector из microimg"])
        self.assertIn("vector из math3d", обзор.split("## MORE, ON REQUEST")[1])

    def test_без_коллизии_адрес_короткий(self):
        Т = тип(члены=(("a", "vector::First vector operation."),
                       ("b", "vector::Second vector operation.")))
        р = TypeRegistry()
        р.register_facade(Facade(name="lib", description="Lib: a library for testing.",
                                 objects=[Т],
                                 groups=[Group("vector", "Vector rendering: SVG and WMF")]))
        промпт = р.get_facades_prompt()
        self.assertIn("vector ", промпт)
        self.assertNotIn(" из ", промпт)


class ХвостОдинНаВсе(unittest.TestCase):
    """Пункт 10: при десяти фасадах не десять копий одного текста."""

    def test_хвост_один(self):
        р = TypeRegistry()
        for н in range(3):
            р.register_facade(Facade(
                name="lib%d" % н, description="Lib%d: a library for testing." % н,
                objects=[тип("Тип%d" % н, ОБЫЧНЫЕ)]))
        промпт = р.get_facades_prompt()
        self.assertEqual(промпт.count("EVERYTHING NOT LISTED IS FORBIDDEN"), 1)
        # 0.11.1: «do not import anything» противоречило «Import works» в том же промпте.
        self.assertNotIn("do not import", промпт.lower())
        self.assertEqual(промпт.count("READ THIS BEFORE WRITING CODE"), 1)


class ХвостНеОтрицаетГруппы(unittest.TestCase):
    """⚠ Хвост отрицал существование того, что промпт сам же объявил живым.

    «Anything not listed does not exist and calling it WILL FAIL» — а члены групп вызываются
    и работают, не будучи перечисленными в основном блоке.

    Формулировка была ОНТОЛОГИЧЕСКАЯ («не существует»), тогда как истина ДИСТРИБУТИВНАЯ («не
    показано в этом блоке»). И подкреплена прямым запретом проверять:

        послушный агент   верит хвосту, в области не идёт, решает, что задача нерешаема
        непослушный       пробует и обнаруживает, что работает

    **Послушный работал строго хуже непослушного** — а весь промпт построен на том, чтобы ему
    верили. Стоимость не в прогоне, а в несделанной задаче: кольцевую диаграмму испытатель
    сделал бы из линий вместо `arc`.
    """

    def промпт(self, с_группами):
        """Промпт фасада — с группами или без. Свой реестр, как в остальных тестах модуля."""
        р = TypeRegistry()
        if с_группами:
            # Группа с членом, которого нет в основном блоке: ровно тот случай, где хвост
            # врал.
            # ⚠ Член попадает в группу ПРЕФИКСОМ в описании (`paths::`), а не списком у
            # группы: ссылка идёт от члена, и группа без ссылающихся членов отвергается.
            р.register_facade(Facade(
                name="lib", description="Lib: a library for testing.",
                # Двух членов, а не одного: группа из одного отвергается — разворачивать
                # нечего, а запрос стоит агенту лишнего шага.
                objects=[тип(члены=ОБЫЧНЫЕ + (("arc", "paths::Draw an arc."),
                                              ("polygon", "paths::Draw a polygon.")))],
                groups=[Group("paths", "Arcs and paths: arc, polygon")]))
        else:
            р.register_facade(Facade(name="lib", description="Lib: a library for testing.",
                                     objects=[тип(члены=ОБЫЧНЫЕ)]))
        return р.get_facades_prompt()

    def test_С_ГРУППАМИ_хвост_НЕ_отрицает_их(self):
        текст = self.промпт(с_группами=True)
        self.assertIn("MORE, ON REQUEST", текст, "у фасада должны быть группы")
        self.assertIn("NOT EVERYTHING", текст)
        self.assertIn("are real and their members are callable", текст)
        # ⚠ Старая формулировка при этом ИСЧЕЗЛА, а не осталась рядом: два утверждения об
        # одном, одно из которых ложно, хуже одного.
        self.assertNotIn("LIST ABOVE IS COMPLETE", текст)

    def test_С_ГРУППАМИ_пятый_блок_шлёт_В_ОБЛАСТИ(self):
        """Прежний посылал решать задачу перечисленным, тогда как правильный ход — запросить
        область. Читатель, дошедший до него, окончательно уверялся, что областями пользоваться
        не надо."""
        текст = self.промпт(с_группами=True)
        self.assertIn("first check the areas under MORE, ON REQUEST", текст)
        self.assertNotIn("SOLVE THE TASK WITH WHAT IS LISTED.** Combine", текст)

    def test_БЕЗ_ГРУПП_старая_формулировка_ЦЕЛА(self):
        """⚠ То, что легко упустить: правка не должна ослаблять хвост там, где он ВЕРЕН.

        Если групп нет, блок `MORE, ON REQUEST` не печатается — и «список полон» становится
        правдой. Ослабить верное утверждение ради единообразия значило бы потерять его силу
        для простых фасадов.
        """
        текст = self.промпт(с_группами=False)
        self.assertNotIn("MORE, ON REQUEST", текст, "у этого фасада не должно быть групп")
        self.assertIn("LIST ABOVE IS COMPLETE", текст)
        self.assertNotIn("NOT EVERYTHING", текст)
        self.assertNotIn("first check the areas", текст)

    def test_фраза_про_ПАМЯТЬ_не_читается_как_запрет_областей(self):
        """Блок «память»: помнить можно больше, чем разрешено здесь.

        ⚠ Но «Do not try one to see if it works» после третьего блока читалась как запрет
        пользоваться областями. Уточнено: она про имя ИЗ ПАМЯТИ, и это не то же самое, что
        запросить названную область.
        """
        текст = self.промпт(с_группами=True)
        self.assertIn("YOU MAY REMEMBER MORE THAN IS ALLOWED HERE", текст)
        self.assertIn("not the same as asking for a listed area by name", текст)

    def test_первый_блок_ПРАВИЛО_СРЕДЫ_без_слов_подмены(self):
        # 0.11.0: «доступно ровно это» — в обоих случаях; «не настоящая библиотека» и
        # «результаты могут отличаться» сняты: из видимого нельзя вывести подмену.
        for с_группами in (True, False):
            with self.subTest(группы=с_группами):
                текст = self.промпт(с_группами)
                self.assertIn("EVERYTHING NOT LISTED IS FORBIDDEN HERE", текст)
                # 0.11.1: не противоречить «Import works» в том же промпте.
                self.assertNotIn("do not import", текст.lower())
                for слово in ("real library", "imitates", "not the real", "RESULTS MAY DIFFER"):
                    self.assertNotIn(слово.lower(), текст.lower())


class ПромптНеКэшируется(unittest.TestCase):
    """П. 10 ТЗ: собирается НА МОМЕНТ ВЫДАЧИ."""

    def test_после_снятия_фасада_его_нет(self):
        # Закэшированный промпт описывал бы то, чего уже нет.
        р = TypeRegistry()
        р.register_facade(Facade(name="lib", description="Lib: a library for testing.",
                                 objects=[тип(члены=ОБЫЧНЫЕ)]))
        self.assertIn("Штука", р.get_facades_prompt())
        р.unregister_facade("lib")
        self.assertNotIn("Штука", р.get_facades_prompt())

    def test_после_регистрации_он_появляется(self):
        р = TypeRegistry()
        первый = р.get_facades_prompt()
        р.register_facade(Facade(name="lib", description="Lib: a library for testing.",
                                 objects=[тип(члены=ОБЫЧНЫЕ)]))
        self.assertNotEqual(первый, р.get_facades_prompt())


class РучкиНаружу(unittest.TestCase):

    def test_экспортированы(self):
        for имя in ("register_facade", "unregister_facade", "help_group", "help_members",
                    "Facade", "Group"):
            with self.subTest(имя=имя):
                self.assertIn(имя, typhon_heavy.__all__)

    def test_недоступны_из_языка(self):
        for код in ("register_facade", "help_group", "Facade", "Group",
                    "unregister_facade"):
            with self.subTest(код=код):
                r = typhon_heavy.run(код, 100000, DANGER_run_in_current_process=True)
                self.assertFalse(r.ok)
                self.assertNotEqual(r.error.kind, ErrorKind.INTERNAL)


class SnapshotHints(unittest.TestCase):
    hint = ("`print(obj)` for a local preview or "
            "`publish_result(obj)` to send a snapshot to the caller.")

    def setUp(self):
        self.registry = TypeRegistry()

    def register(self, package, exporter):
        image = тип("Image", (("crop", "edit::Crop the image."),
                              ("flip", "edit::Flip the image.")))
        image.TYPHON_RETURNABLE = exporter
        self.registry.register_facade(Facade(
            name=package, description="A package for testing snapshots.", objects=[image],
            groups=[Group("edit", "Editing image contents.")]))
        return image

    def test_one_hint_per_visible_type_in_all_views(self):
        def export(obj, serotonin):
            raise AssertionError("Help must not make a snapshot")

        reg = self.registry
        image = self.register("Pictures", staticmethod(export))
        self.register("Charts", None)
        self.assertNotIn(self.hint, reg.get_facades_prompt(only="Pictures"))
        self.assertNotIn(self.hint, reg.get_group_prompt("edit из Charts"))
        self.assertIn(image.TYPHON_DESCRIPTION, reg.get_facades_prompt(only="Pictures/Image"))
        for view in (reg.get_facades_prompt(only="Pictures/Image"),
                     reg.get_facades_prompt(groups=["edit"]),
                     reg.get_group_prompt("edit из Pictures"), reg.get_group_prompt("edit"),
                     reg.get_members_prompt(["crop", "flip"])):
            self.assertEqual(view.count(self.hint), 1, view)
            self.assertNotIn("TYPHON_RETURNABLE", view)
        reg.unregister_facade("Pictures")
        self.register("Pictures", None)
        self.assertNotIn(self.hint, reg.get_members_prompt("crop"))

    def test_registration_and_help_do_not_invoke_descriptors(self):
        class Trap:
            def __get__(self, obj, owner):
                raise AssertionError("Help must not invoke a descriptor")

        self.register("Pictures", Trap())
        self.assertNotIn(self.hint, self.registry.get_group_prompt("edit"))


if __name__ == "__main__":
    unittest.main()


class ПустыеТипыНеЗанимаютМесто(unittest.TestCase):
    """Тип, не показывающий ни одного члена в ТЕКУЩЕЙ выдаче, не печатается.

    Нашлось на первом полном фасаде: восемь типов из тринадцати не показывали в обязательном
    блоке ни одного члена — все ушли в группы, — но заголовок с описанием печатался всё
    равно. Тысяча символов из семи на заголовки, за которыми ничего нет.

    Агент при этом ничего не теряет: он узнает о типе, раскрыв группу, и там будет и
    заголовок, и члены. А в прежнем виде он видел имя типа и описание, но **ни одного способа
    им воспользоваться**.
    """

    def реестр(self):
        Основной = тип("Основной", (("open", "Open something and return a handle."),))
        Групповой = тип("Групповой", (("render", "vector::Render an SVG document."),
                                      ("convert", "vector::Convert a metafile to SVG.")))
        Опаковый = тип("Опаковый", ())
        р = TypeRegistry()
        р.register_facade(Facade(
            name="lib", description="Lib: a library for testing empty types.",
            objects=[Основной, Групповой, Опаковый],
            groups=[Group("vector", "Vector rendering: SVG, WMF and EMF")]))
        return р

    def test_тип_все_члены_которого_в_группах_НЕ_печатается(self):
        промпт = self.реестр().get_facades_prompt()
        self.assertNotIn("## Групповой", промпт)
        self.assertNotIn("all members are in groups", промпт)

    def test_explicit_grouped_type_has_its_description_and_section(self):
        registry = self.реестр()
        for selector in ("Групповой", "lib/Групповой", ["lib", "Групповой"]):
            with self.subTest(selector=selector):
                prompt = registry.get_facades_prompt(only=selector)
                self.assertIn("## Групповой\nA type built for testing groups.", prompt)
                self.assertIn("Vector rendering: SVG, WMF and EMF", prompt)
                self.assertNotIn("render()", prompt)

    def test_тип_с_показанными_членами_печатается(self):
        промпт = self.реестр().get_facades_prompt()
        self.assertIn("## Основной", промпт)

    def test_при_раскрытии_группы_тип_ПОЯВЛЯЕТСЯ(self):
        # ⚠ Существенный случай: легко сделать так, что тип пропадёт и здесь — тогда агент
        # получит члены без указания, к какому типу они относятся.
        промпт = self.реестр().get_facades_prompt(groups=["vector"])
        self.assertIn("## Групповой", промпт)
        self.assertIn("render()", промпт)

    def test_тип_БЕЗ_ЧЛЕНОВ_ВОВСЕ_печатается_всегда(self):
        # Он не появится ни в одной группе — членов нет. Убрав его, мы убрали бы его совсем,
        # а сигнатуры на него ссылаются: `filter(f: Опаковый) -> Image`.
        промпт = self.реестр().get_facades_prompt()
        self.assertIn("## Опаковый", промпт)

    def test_печатаются_ТОЛЬКО_показывающие_типы(self):
        # ⚠ Мерить экономию сравнением с раскрытой группой НЕЛЬЗЯ: при раскрытии исчезает
        # анонс этой группы, и разница уходит в другую сторону. Считаем прямо — сколько
        # заголовков напечатано.
        промпт = self.реестр().get_facades_prompt()
        заголовки = [с for с in промпт.splitlines()
                     if с.startswith("## ") and "MORE" not in с]
        self.assertEqual(sorted(заголовки), ["## Опаковый", "## Основной"])

    def test_экономия_растёт_с_числом_пустых_типов(self):
        # Настоящий замер: два реестра одинаковой полезной части, но с разным числом типов,
        # ушедших в группы целиком.
        def собрать(сколько_групповых):
            типы = [тип("Основной", (("open", "Open something and return a handle."),))]
            группы = []
            for н in range(сколько_групповых):
                типы.append(тип("Групповой%d" % н,
                                (("a%d" % н, "g%d::First operation here." % н),
                                 ("b%d" % н, "g%d::Second operation here." % н))))
                группы.append(Group("g%d" % н, "Area number %d of this library" % н))
            р = TypeRegistry()
            р.register_facade(Facade(name="lib",
                                     description="Lib: a library for testing empty types.",
                                     objects=типы, groups=группы))
            return len(р.get_facades_prompt())

        # Прирост даёт только анонс групп; заголовки типов больше не печатаются.
        прирост_на_группу = (собрать(8) - собрать(1)) / 7
        self.assertLess(прирост_на_группу, 80,
                        "пустые типы всё ещё занимают место сверх анонса")

    def test_анонс_группы_остаётся(self):
        # Тип молчит, но группа обязана быть предложена — иначе о ней никто не узнает.
        промпт = self.реестр().get_facades_prompt()
        self.assertIn("Vector rendering", промпт)
