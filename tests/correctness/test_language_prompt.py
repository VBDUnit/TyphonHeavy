# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Промпт языка: что агент может вызвать, собранное из белых списков.

⚠ **Главный класс — `ПромптНеМожетОтстать`.** Он проверяет не то, что текст красивый, а то,
что промпт **не может разойтись с кодом**: имена берутся из тех же словарей, по которым
интерпретатор решает, что существует.

Зачем это вообще: живой прогон показал, как модель написала весь пейзаж без тригонометрии,
потому что про `math` ей никто не сказал. Промпт фасада — про библиотеку, про язык там ни
слова, и единственный способ узнать проходил через нарушение запрета (`import math` и чтение
отказа). Промах тихий: скрипт работает, просто вчетверо длиннее.
"""

import unittest

import typhon_heavy
from typhon_heavy import builtins as встроенные
from typhon_heavy import language_prompt as язык
from typhon_heavy.values import DANGER_math as матем
from typhon_heavy.values import DANGER_regex as регекс


class SectionTests(unittest.TestCase):
    def test_chapters_match_full_help_and_respect_run_options(self):
        chapters = ("syntax", "builtins", "imports", "with", "files", "limits",
                    "calls", "types", "result", "speed", "errors")
        for files in (False, True):
            for delete in (False, True):
                with self.subTest(files=files, delete=delete):
                    params = {"script_files": files, "allow_del": delete}
                    full = typhon_heavy.get_language_prompt(params)
                    sections = {key: язык.section(key, params) for key in chapters}
                    self.assertEqual("del xs[i]" in sections["syntax"], delete)
                    self.assertEqual("no open()" in sections["limits"], not files)
                    self.assertEqual("files from `open`" in sections["with"], files)
                    self.assertEqual(bool(sections["files"]), files)
                    self.assertIn('id_tail="Report"', sections["result"])
                    position = 0
                    for key, part in sections.items():
                        if key == "files" and not files:
                            continue
                        self.assertTrue(part, key)
                        position = full.index(part, position) + len(part)
                    self.assertEqual(position, len(full))
        with self.assertRaises(KeyError):
            язык.section("unknown")


class ПромптНеМожетОтстать(unittest.TestCase):
    """⚠ ГЛАВНЫЙ КЛАСС. Способ проверки: подсунуть фиктивное имя в белый список и убедиться,
    что оно попало в промпт БЕЗ правки текста промпта.

    Именно это свойство и есть задача. Список, написанный руками, уже однажды оторвался от
    кода — так и потерялся `math`.
    """

    def test_новый_модуль_попадает_сам(self):
        было = dict(встроенные._MODULES)
        try:
            встроенные._MODULES["фиктивныймодуль"] = object()
            промпт = язык.build()
            self.assertIn("фиктивныймодуль", промпт)
        finally:
            встроенные._MODULES.clear()
            встроенные._MODULES.update(было)
        self.assertNotIn("фиктивныймодуль", язык.build())

    def test_новая_встроенная_функция_попадает_сама(self):
        было = dict(встроенные._REGISTRY)
        try:
            встроенные._REGISTRY["фиктивнаяВстройка"] = lambda *а, **к: None
            self.assertIn("фиктивнаяВстройка", язык.build())
        finally:
            встроенные._REGISTRY.clear()
            встроенные._REGISTRY.update(было)
        self.assertNotIn("фиктивнаяВстройка", язык.build())

    def test_новая_функция_модуля_попадает_сама(self):
        было = dict(матем._DISPATCH)
        try:
            матем._DISPATCH["фиктивнаяМатФункция"] = lambda *а, **к: None
            self.assertIn("math.фиктивнаяМатФункция", язык.build())
        finally:
            матем._DISPATCH.clear()
            матем._DISPATCH.update(было)
        self.assertNotIn("фиктивнаяМатФункция", язык.build())

    def test_убранное_имя_исчезает_само(self):
        # Обратная сторона: промпт не может обещать то, чего уже нет.
        было = dict(встроенные._REGISTRY)
        self.assertIn("hash", язык.build())
        try:
            del встроенные._REGISTRY["hash"]
            промпт = язык.build()
            строки = промпт[:промпт.index("## MODULES")]
            self.assertNotIn(" hash", строки)
        finally:
            встроенные._REGISTRY.clear()
            встроенные._REGISTRY.update(было)

    def test_все_встроенные_из_реестра_перечислены(self):
        промпт = язык.build()
        for имя in встроенные._REGISTRY:
            with self.subTest(имя=имя):
                self.assertIn(имя, промпт)

    def test_все_функции_math_перечислены(self):
        промпт = язык.build()
        for имя in матем._DISPATCH:
            with self.subTest(имя=имя):
                self.assertIn("math." + имя, промпт)

    def test_константы_math_перечислены(self):
        # Читаются не через диспетчер, а отдельным словарём — легко забыть.
        промпт = язык.build()
        for имя in матем._CONSTS:
            with self.subTest(имя=имя):
                self.assertIn("math." + имя, промпт)

    def test_все_члены_re_перечислены(self):
        промпт = язык.build()
        for имя in регекс._RE_DISPATCH:
            with self.subTest(имя=имя):
                self.assertIn("re." + имя, промпт)

    def test_перечисленное_действительно_вызывается(self):
        # Двусторонняя гарантия: не только «всё из реестра в промпте», но и «всё из промпта
        # работает». Проверяется выборочно — полный прогон стоил бы минуты.
        for код, ожидание in (("math.sqrt(16)", 4.0),
                              ("math.floor(2.7)", 2),
                              ("abs(-3)", 3),
                              ("len([1,2,3])", 3),
                              ("hash(5)", 5)):
            with self.subTest(код=код):
                r = typhon_heavy.run(код, 200000, DANGER_run_in_current_process=True)
                self.assertTrue(r.ok, r.error.message if r.error else "")
                self.assertEqual(r.value, ожидание)

    def test_math_pi_читается(self):
        r = typhon_heavy.run("int(math.pi * 100)", 200000,
                             DANGER_run_in_current_process=True)
        self.assertEqual(r.value, 314)


class СодержаниеПромптаЯзыка(unittest.TestCase):

    def setUp(self):
        self.промпт = язык.build()

    def test_module_import_guidance(self):
        self.assertIn("MODULES", self.промпт)
        self.assertIn("Use `math` directly and `import re`", self.промпт)
        self.assertIn("`tre` remains available", self.промпт)
        self.assertLess(self.промпт.index("Use `math` directly"),
                        self.промпт.index("WHAT IS FORBIDDEN HERE"))

    def test_синусный_хеш_а_не_hash(self):
        # ⚠ Проверенная замером тонкость: hash() в этом языке сохраняет соседство, и как
        # источник шума даёт ровные ряды. Первый отчёт советовал hash() — это была ошибка.
        self.assertIn("sine", self.промпт)
        self.assertIn("will NOT do", self.промпт)
        self.assertIn("12.9898", self.промпт)

    def test_подпрограммы_НАЗВАНЫ_и_названы_их_границы(self):
        """⚠ Прежний тест требовал, чтобы промпт объяснял ОТСУТСТВИЕ `def`. Подпрограммы
        появились — теперь он обязан объяснять, что они есть и чего у них нет.

        Иначе модель либо не узнает о них вовсе, либо решит, что они питоновские, и напишет
        вложенный `def` или замыкание.
        """
        self.assertIn("Subroutines", self.промпт)
        # Рамка ожиданий — правилом среды, без сравнения с чужими языками («VB6» снято).
        self.assertIn("Functions here are plain procedures", self.промпт)
        self.assertNotIn("VB6", self.промпт)
        for граница in ("nested def", "Default expressions", "def name(a, *rest)", "**options", "closures"):
            with self.subTest(граница=граница):
                self.assertIn(граница, self.промпт)

    def test_рекурсия_НАЗВАНА_ОПАСНОЙ(self):
        # ⚠ Предел рекурсии не настраивается, а вытекает из экспоненты по глубине. Модель
        # обязана узнать об этом ДО того, как напишет обход дерева рекурсией.
        self.assertIn("DEEP RECURSION DOES NOT WORK HERE", self.промпт)
        # ⚠ Проверяется ПРИЧИНА, а не только число: каждый уровень тяжелее предыдущего, и с
        # тяжёлым телом упрёшься раньше. 0.11.1: без слов о цене — «heavier», не «doubles
        # the cost».
        self.assertIn("Each further level is heavier than the one before", self.промпт)
        self.assertIn("fewer if the body is heavy", self.промпт)
        self.assertIn("even for a linear", self.промпт)   # иначе решат, что дело в ветвлении
        self.assertIn("around twenty levels", self.промпт)
        self.assertIn("Reduce the depth", self.промпт)    # отказ говорит про объём — а надо глубину
        self.assertIn("while stack", self.промпт)         # и чем заменить

    def test_ТИПЫ_названы_целиком(self):
        """⚠ Каждое утверждение здесь проверяется отдельно, потому что каждое кто-то упустил.

        Перечень имён — потому что собранный по памяти список выходит неполным (у соседей
        двенадцать вместо девятнадцати, у меня пятнадцать вместо девятнадцати).

        Предупреждение про `none`/`decimal` — потому что на нём споткнулся живой человек,
        знающий язык изнутри.

        Формат перевозки — потому что иначе хост спутает тип со строкой `"int"`, которую
        скрипт мог вернуть намеренно.
        """
        self.assertIn("TYPES ARE VALUES", self.промпт)
        for форма in ("type(x) == int", "isinstance(x, int)", "isinstance(x, (int, str))",
                      'str(int)', 'int("5")'):
            with self.subTest(форма=форма):
                self.assertIn(форма, self.промпт)

    def test_перечень_имён_типов_ПОЛОН(self):
        # Сверяется с живым списком, а не с переписанным сюда: разойдутся — тест покраснеет.
        from typhon_heavy.builtins import имена_типов
        for имя in имена_типов():
            if имя in ("tre", "math"):
                # ⚠ Не названы намеренно: имена заняты модулями-пространствами, и тип с тем
                # же именем через имя недостижим. Проверить их тип можно только сравнением
                # двух типов — случай, который в скриптах не встречается.
                continue
            with self.subTest(имя=имя):
                self.assertIn(имя, self.промпт)

    def test_предупреждение_про_none_и_decimal(self):
        self.assertIn("not what you might reach for", self.промпт)
        self.assertIn("`None` (capital N)", self.промпт)
        self.assertIn('`Decimal("1.5")` (capital D)', self.промпт)

    def test_формат_перевозки_НЕ_назван(self):
        # ⚠ Формат передачи типа хосту (`typhon_int`) — дело хоста. Модель из него узнавала
        # имя системы и то, что результат кто-то забирает.
        self.assertNotIn("typhon", self.промпт.lower())
        # Объекты пакетов тоже имеют типы — из модулей.
        self.assertIn("Package types come from their modules", self.промпт)

    def test_печать_названа_и_с_оговоркой(self):
        self.assertIn("PRINT SPARINGLY", self.промпт)
        self.assertIn("sep", self.промпт)

    def test_названо_отсутствие_return(self):
        self.assertIn("LAST EXPRESSION", self.промпт)

    def test_сказано_что_обычная_работа_ПРОХОДИТ(self):
        """⚠ Без этой оговорки мера даёт обратный эффект.

        Модель, прочитавшая «работа ограничена» без неё, начнёт микрооптимизировать обычный
        код: сокращать циклы, лепить всё в одно выражение, избегать промежуточных переменных.

        Получится худший код и БОЛЬШАЯ вложенность — то есть ровно то, что дорого.
        """
        self.assertIn("Ordinary scripts finish with plenty of room to spare", self.промпт)
        self.assertIn("micro-optimise", self.промпт)

    def test_сказано_что_ошибка_не_возвращает_потраченного(self):
        # Иначе модель будет «пробовать метод, вдруг есть» — и терять прогон.
        # ⚠ Слово `budget` убрано, смысл сохранён.
        self.assertIn("the work done before it is lost", self.промпт)

    def test_промпт_на_английском(self):
        import re
        # Кириллица допустима только в примерах-идентификаторах, которых сейчас нет.
        self.assertIsNone(re.search(r"[А-Яа-яЁё]", self.промпт))

    def test_размер_разумный(self):
        # Промпт едет в контекст на каждом прогоне рядом с промптом фасада.
        #
        # ⚠ Потолок поднимался трижды: 9000 → 12000 → 13000. Последний раз — из-за раздела
        # «TYPES ARE VALUES» (1655 символов).
        #
        # Сокращать его нечего: там перечень всех девятнадцати имён, предупреждение про
        # `none`/`decimal` и формат перевозки — каждое проверяется отдельным тестом, потому
        # что каждое кто-то уже упустил. Убрать перечень значило бы вернуть модель к
        # угадыванию, ради которого весь заход и делался.
        #
        # Потолок при этом нужен: без него промпт разрастётся до размера, который сам съедает
        # контекст, и модель начнёт его пролистывать.
        # ⚠ Потолок 14000: раздел про стоимость вырос — добавились «размер» и «упорство»
        # как отдельные следствия плюс оговорка про обычную работу. Каждое проверяется
        # тестом, сокращать нечего.
        # ⚠ Потолок 14500 (0.10.0): строка `del` в «WHAT IS THERE» (по умолчанию `del` есть)
        # с оговоркой, что объект пакета `del` не освобождает, — без неё агент сочтёт
        # `del img` закрытием и будет копить живые объекты.
        self.assertLess(len(self.промпт), 16500)  # добавлены виртуальные исключения и правила обработки


class ТриФункцииПромпта(unittest.TestCase):

    def test_язык_и_фасады_отдаются_порознь_и_вместе(self):
        язычный = typhon_heavy.get_language_prompt()
        фасадный = typhon_heavy.get_facades_prompt()
        вместе = typhon_heavy.get_language_and_facades_prompt()
        self.assertIn("PYTHON IN THIS ENVIRONMENT", язычный)
        self.assertIn("AVAILABLE LIBRARY", фасадный)
        self.assertIn("PYTHON IN THIS ENVIRONMENT", вместе)
        self.assertIn("AVAILABLE LIBRARY", вместе)

    def test_язык_идёт_ПЕРВЫМ(self):
        # Обратный порядок повторил бы исходную ошибку: читатель составляет представление о
        # языке по описанию библиотеки прежде, чем доберётся до правды.
        вместе = typhon_heavy.get_language_and_facades_prompt()
        self.assertLess(вместе.index("PYTHON IN THIS ENVIRONMENT"),
                        вместе.index("AVAILABLE LIBRARY"))

    def test_старого_имени_get_prompt_в_коде_нет(self):
        # Отчёты о разработке — история, они не в счёт.
        import os
        import re
        корень = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        шаблон = re.compile(r"\bget_prompt\b")
        найдено = []
        for папка, папки, файлы in os.walk(корень):
            папки[:] = [п for п in папки if п != "__pycache__"]
            if os.path.relpath(папка, корень).startswith(os.path.join("doc", "reports")):
                continue
            for имя in файлы:
                if not имя.endswith((".py", ".md", ".txt")):
                    continue
                путь = os.path.join(папка, имя)
                try:
                    with open(путь, encoding="utf-8") as f:
                        текст = f.read()
                except (OSError, UnicodeDecodeError):
                    continue
                if шаблон.search(текст):
                    найдено.append(os.path.relpath(путь, корень))
        self.assertEqual(найдено, [])


if __name__ == "__main__":
    unittest.main()


class ДетекторУтечкиТрогаетПутьЗаряда(unittest.TestCase):
    """⚠ Проверка ВОЗВРАТОМ ДЕФЕКТА: детектор обязан краснеть на утечке в МЕТОДЕ.

    Дефект, найденный фасадописателем: детектор строил объекты пустым конструктором и до
    заряда не доходил. На настоящем фасаде (`PillowLimitedSubset`, `Image`) он показывал
    «нет / 0 байт / НЕТ / —» — зелёный вердикт, который ничего не значил, потому что заряд
    там в `new` и `resize`.

    Ложное «чисто» хуже отсутствия инструмента: оно даёт уверенность без оснований.
    """

    def детектор(self):
        import importlib.util
        import os
        корень = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        путь = os.path.join(корень, "tools", "cortisol_leak.py")
        спец = importlib.util.spec_from_file_location("cortisol_leak", путь)
        модуль = importlib.util.module_from_spec(спец)
        спец.loader.exec_module(модуль)
        return модуль, корень

    def результаты(self):
        import os
        модуль, корень = self.детектор()
        путь = os.path.join(корень, "tests_unknown", "_leaky_facades.py")
        return {р["тип"]: р for р in модуль.проверить_модуль(путь)}

    def test_краснеет_на_утечке_в_методе(self):
        # Заряжает в методе, освобождения не объявляет вовсе.
        р = self.результаты()["ТечётВМетоде"]
        self.assertGreater(р["в_работе"], 0, "путь заряда не пройден — методы не позваны")
        self.assertFalse(р["объявлен_release"])

    def test_краснеет_на_частичном_освобождении(self):
        # Заряжает 2 МиБ, отдаёт 1: разница копится с каждым объектом.
        р = self.результаты()["ТечётЧастично"]
        self.assertGreater(р["утечка"], 0)

    def test_НЕ_краснеет_на_честном(self):
        # Ложная тревога тоже обесценивает инструмент.
        р = self.результаты()["ЧестныйВМетоде"]
        self.assertGreater(р["в_работе"], 0, "путь заряда не пройден")
        self.assertEqual(р["утечка"], 0)

    def test_методы_действительно_зовутся(self):
        for имя, р in self.результаты().items():
            with self.subTest(тип=имя):
                self.assertGreater(р["позвали_методов"], 0)

    def test_непроверенное_называется(self):
        # ⚠ Исходный дефект был не в том, что инструмент чего-то не умел, а в том, что он об
        # этом МОЛЧАЛ. «Чисто» имеет цену только вместе с ответом «а что ты проверил».
        модуль, корень = self.детектор()
        import os
        путь = os.path.join(корень, "facades", "tablefacade.py")
        результаты = {р["тип"]: р for р in модуль.проверить_модуль(путь)}
        # У Таблицы есть методы, аргументы к которым не подобрать по аннотациям
        # (`добавить_колонку` ждёт живую Колонку) — они обязаны быть названы.
        self.assertTrue(результаты["Таблица"]["непроверенные"])


class ЗаходПервый(unittest.TestCase):
    """Дефолт, tre как PCRE, eval/exec/exit, ограничение Decimal."""

    def setUp(self):
        self.промпт = язык.build()

    def test_дефолт_поднят(self):
        from typhon_heavy.config import DEFAULT_SEROTONIN, SEROTONIN_CAP
        # Дефолт — точка АБСУРДА, а не бюджет.
        self.assertEqual(DEFAULT_SEROTONIN, 200_000_000)
        self.assertLessEqual(DEFAULT_SEROTONIN, SEROTONIN_CAP)

    @staticmethod
    def _без_текста(исходник):
        """Исходник без докстрингов и комментариев: остаётся только исполняемое."""
        import ast
        try:
            дерево = ast.parse(исходник)
        except SyntaxError:
            return исходник
        строки = исходник.splitlines()
        под_запрет = set()
        for узел in ast.walk(дерево):
            if isinstance(узел, ast.Constant) and isinstance(узел.value, str):
                # Строковый литерал: докстринг или текст. Его содержимое — не логика.
                начало = getattr(узел, "lineno", 0)
                конец = getattr(узел, "end_lineno", начало)
                for н in range(начало, конец + 1):
                    под_запрет.add(н)
        куски = []
        for н, строка in enumerate(строки, 1):
            if н in под_запрет:
                continue
            куски.append(строка.split("#", 1)[0])
        return "\n".join(куски)

    def test_дефолт_нигде_не_зашит_числом(self):
        # Иначе правка константы не подействует, а поймать это будет нечем.
        import os
        import re
        корень = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        пакет = os.path.join(корень, "typhon_heavy")
        шаблон = re.compile(r"\b200_000_000\b|\b200000000\b")
        найдено = []
        for папка, папки, файлы in os.walk(пакет):
            папки[:] = [п for п in папки if п != "__pycache__"]
            for имя in файлы:
                if not имя.endswith(".py") or имя == "config.py":
                    continue
                путь = os.path.join(папка, имя)
                with open(путь, encoding="utf-8") as f:
                    исходник = f.read()
                # ⚠ Ищем в КОДЕ, а не в докстрингах и комментариях. Число, стоящее в примере
                # использования («serotonin=200_000_000»), — это документация, и запрещать
                # его значило бы требовать писать примеры с абстрактными величинами.
                #
                # Опасность в другом: число, ЗАШИТОЕ в логику мимо конфига, не поменяется
                # при правке константы, и поймать это будет нечем. Поэтому проверяются
                # только исполняемые строки.
                if шаблон.search(self._без_текста(исходник)):
                    найдено.append(имя)
        self.assertEqual(найдено, [])

    # ── tre: каждая конструкция проверяется ЗАПУСКОМ, а не только наличием в тексте ──

    КОНСТРУКЦИИ = [
        ("атомарная группа", '(?>a+)b', "aaab", "(?>...)"),
        ("притяжательный *", 'a*+b', "aaab", "a*+"),
        ("притяжательный +", 'a++b', "aaab", "a++"),
        ("притяжательный ?", 'a?+b', "ab", "a?+"),
        ("притяжательный {}", 'a{1,3}+b', "aaab", "a{1,3}+"),
        ("условная группа", '(a)?(?(1)b|c)', "ab", "(?(1)yes|no)"),
        ("рекурсия", r'\((?:[^()]|(?R))*\)', "(a(b)c)", "(?R)"),
        ("вызов по номеру", '(a+)b(?1)', "aabaa", "(?1)"),
        ("вызов по имени", '(?P<x>a+)b(?&x)', "aabaa", "(?&name)"),
        ("вызов P>", '(?P<x>a+)b(?P>x)', "aabaa", "(?P>name)"),
        ("DEFINE", '(?(DEFINE)(?P<n>[0-9]+))(?&n)', "42", "(?(DEFINE)...)"),
        ("сброс начала", r'a\Kb', "ab", r"\K"),
        ("флаги в группе", '(?i:ABC)', "abc", "(?i:...)"),
        ("выключение флага", '(?i)(?-i:ABC)', "ABC", "(?-i:...)"),
    ]

    def test_каждая_конструкция_tre_РАБОТАЕТ(self):
        # ⚠ Обещать в промпте то, чего нет, хуже, чем промолчать: первое даёт потерянный
        # прогон, второе — просто менее эффективный код.
        for имя, шаблон, текст, _метка in self.КОНСТРУКЦИИ:
            with self.subTest(конструкция=имя):
                код = "tre.search(%r, %r) != None" % (шаблон, текст)
                r = typhon_heavy.run(код, 5 * 10 ** 6, DANGER_run_in_current_process=True)
                self.assertTrue(r.ok, r.error.message if r.error else "")
                self.assertIs(r.value, True, "%s не работает" % имя)

    def test_каждая_рабочая_конструкция_НАЗВАНА_в_промпте(self):
        for имя, _шаблон, _текст, в_промпте in self.КОНСТРУКЦИИ:
            with self.subTest(конструкция=имя):
                self.assertIn(в_промпте, self.промпт)

    def test_описание_регулярок_использует_re(self):
        self.assertIn("Use `math` directly and `import re`", self.промпт)
        self.assertIn("`tre` remains available for existing scripts", self.промпт)

    def test_совет_по_регуляркам_не_раскрывает_защиту(self):
        self.assertIn("prevent excessive backtracking", self.промпт)
        self.assertNotIn("each further step", self.промпт)
        self.assertNotIn("STOPS THE WHOLE RUN", self.промпт)

    # ── eval / exec / exit ──

    def test_eval_исполняет_ЭТОТ_язык(self):
        r = typhon_heavy.run("eval('2 + 2')", 10 ** 6, DANGER_run_in_current_process=True)
        self.assertEqual(r.value, 4)
        # Правилом среды, а не «другим языком»: «IN THIS LANGUAGE, not Python» снято.
        self.assertIn("under the same rules as the script", self.промпт)

    def test_eval_не_даёт_выхода_из_песочницы(self):
        # ⚠ `exec('def f(): pass')` убран: `def` появился, и вложенный код вправе объявлять
        # функции — они кладутся в общую таблицу прогона. Запрет остаётся на том, что языку
        # чуждо: импорт и файловые операции.
        for код in ("eval('import os')", "eval(\"open('/etc/passwd')\")"):
            with self.subTest(код=код):
                r = typhon_heavy.run(код, 10 ** 6, DANGER_run_in_current_process=True)
                self.assertFalse(r.ok)
        self.assertIn("NOT an escape hatch", self.промпт)

    def test_exec_меняет_те_же_переменные(self):
        r = typhon_heavy.run("x = 1\nexec('x = 5')\nx", 10 ** 6,
                             DANGER_run_in_current_process=True)
        self.assertEqual(r.value, 5)

    def test_exit_задаёт_значение_прогона(self):
        # ⚠ Модель не догадается: в Python exit() завершает процесс. Здесь это ближайшее к
        # отсутствующему return.
        self.assertEqual(typhon_heavy.run("exit(7)", 10 ** 6,
                                          DANGER_run_in_current_process=True).value, 7)
        self.assertEqual(typhon_heavy.run("exit(7)\n99", 10 ** 6,
                                          DANGER_run_in_current_process=True).value, 7)
        self.assertEqual(typhon_heavy.run("for i in range(10):\n    if i == 3:\n"
                                          "        exit(i)\n99", 10 ** 6,
                                          DANGER_run_in_current_process=True).value, 3)
        # ⚠ Было: «closest thing to `return`». Но `return` есть, а `exit` заканчивает весь
        # скрипт — промпт теперь называет разницу (см. ПромптГоворитПравду).
        self.assertIn("ends the WHOLE script", self.промпт)

    def test_quit_то_же_что_exit(self):
        self.assertEqual(typhon_heavy.run("quit(3)", 10 ** 6,
                                          DANGER_run_in_current_process=True).value, 3)

    # ── Decimal ──

    def test_ограничение_Decimal_названо(self):
        from typhon_heavy.config import DECIMAL_MAX_DIGITS
        self.assertIn("%d significant digits" % DECIMAL_MAX_DIGITS, self.промпт)

    def test_число_берётся_из_конфига(self):
        # Вписанное руками разошлось бы с кодом при первой правке конфига — ровно та ошибка,
        # от которой сборка из белых списков и защищает.
        import re
        from typhon_heavy.config import DECIMAL_MAX_DIGITS
        with open(язык.__file__, encoding="utf-8") as f:
            исходник = f.read()
        self.assertIn("DECIMAL_MAX_DIGITS", исходник)
        self.assertNotIn(" %d significant" % DECIMAL_MAX_DIGITS, исходник)

    def test_ограничение_соответствует_поведению(self):
        r = typhon_heavy.run("len(str(Decimal(1) / Decimal(3)))", 10 ** 7,
                             DANGER_run_in_current_process=True)
        from typhon_heavy.config import DECIMAL_MAX_DIGITS
        # «0.» плюс значащие цифры.
        self.assertEqual(r.value, DECIMAL_MAX_DIGITS + 2)


def _прогнать(код, запас=10 ** 7):
    return typhon_heavy.run(код, запас, DANGER_run_in_current_process=True)


class ПромптГоворитПравду(unittest.TestCase):
    """Каждое прямое утверждение промпта, которое правилось, сверено с поведением прогоном.

    История: промпт уверял, что `exec("def f(): pass")` — ошибка (функции объявляются и
    внутри `exec`), что `exit` — «ближайшее к `return`» (а `return` есть), что `Decimal`
    обрезается (а он округляется к чётному), что печать в цикле стоит «на треть больше» (а
    стоит больше чем вдвое), что глубокая рекурсия падает с сообщением про исчерпание запаса
    (а сообщение называет глубину). И называл механизмы своими внутренними именами. Сверено с
    образцом — промптом TyphonLight.
    """

    ЗАПРЕТНЫЕ = ("sandbox", "serotonin", "cortisol", "budget", "host", "caller", "typhon")

    def setUp(self):
        self.промпт = язык.build()

    # ── внутренние названия механизмов ──

    def test_нет_внутренних_названий(self):
        # Исключение для `"typhon_int"` снято: формат передачи типа хосту модели не нужен.
        for слово in self.ЗАПРЕТНЫЕ:
            with self.subTest(слово=слово):
                self.assertNotIn(слово, self.промпт.lower())

    # ── подача: это Python, здесь разрешено только перечисленное ──

    ПОДМЕНА = ("small language", "subset of python", "this language", "the language",
               "typhon", "vb6", "c#", "as in python", "unlike python", "not python",
               "python spells", "python's", "language prompt", "language description")

    def _все_варианты(self):
        """Описание языка при всех флагах и склейка с фасадами — всё, что видит модель."""
        import os
        from typhon_heavy.values import DANGER_loader as loader
        каталог = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
            os.path.abspath(__file__)))), "tests_unknown")
        typhon_heavy.allow_facade_directory(каталог)
        loader.load_facade_module(os.path.join(каталог, "_names_pil_facade.py"))
        варианты = []
        for файлы in (False, True):
            for del_ in (False, True):
                п = {"script_files": файлы, "allow_del": del_}
                варианты.append(("язык %r" % п, язык.build(п)))
                # Только наш фикстурный фасад: в процессе бывают зарегистрированы чужие
                # тестовые фасады, и их описания — тексты их авторов, не наши.
                варианты.append(("вместе %r" % п, typhon_heavy.get_language_and_facades_prompt(
                    params=п, only=["pilnames"])))
        return варианты

    # 0.11.1: о счётчике — ни слова. Сказать можно только «время и память ограничены, как у
    # любого размещённого запуска». Слова целиком (\b), иначе `pay` ловил бы `display`.
    СЧЁТЧИК = ("cost", "costs", "price", "pay", "pays", "charged", "limit", "limits",
               "limited by", "ceiling", "budget", "quota", "cheap", "cheaper", "expensive",
               "spent")

    def test_нет_слов_о_счётчике(self):
        import re
        for имя, текст in self._все_варианты():
            for слово in self.СЧЁТЧИК:
                with self.subTest(вариант=имя, слово=слово):
                    self.assertIsNone(re.search(r"\b%s\b" % re.escape(слово), текст.lower()))

    def test_предел_назван_как_у_любого_запуска(self):
        self.assertIn("As on any shared server, a run here has limited time and memory",
                      self.промпт)
        # Рецепты на месте.
        for рецепт in ("explicit stack", "xs.pop(0)", "PRINT SPARINGLY", "Do not micro-optimise"):
            with self.subTest(рецепт=рецепт):
                self.assertIn(рецепт, self.промпт)

    def test_общий_текст_без_примеров_конкретного_пакета(self):
        # В общем тексте языка пакета может не быть: пример `PIL` там — чужое имя.
        self.assertNotIn("PIL", self.промпт)

    def test_нет_слов_о_другом_языке(self):
        for имя, текст in self._все_варианты():
            for слово in self.ПОДМЕНА:
                with self.subTest(вариант=имя, слово=слово):
                    self.assertNotIn(слово, текст.lower())

    def test_подано_как_Python_с_правилом_среды(self):
        self.assertTrue(self.промпт.startswith("# PYTHON IN THIS ENVIRONMENT"))
        self.assertIn("You are writing a Python script. In this environment everything is "
                      "forbidden except what is\nlisted below.", self.промпт)

    def test_нет_песочницы_и_её_цены(self):
        for фраза in ("small sandboxed language", "the same sandbox",
                      "same sandbox, same restrictions", "SEROTONIN COST", "out of"):
            with self.subTest(фраза=фраза):
                self.assertNotIn(фраза, self.промпт)

    # ── exec объявляет функции ──

    def test_exec_с_def_НЕ_названа_ошибкой(self):
        self.assertNotIn("`def` does not exist inside exec", self.промпт)
        self.assertNotIn('exec("def f(): pass")    -> ERROR', self.промпт)

    def test_exec_объявляет_функцию_как_сказано(self):
        self.assertIn('exec("def f(): return 7")', self.промпт)
        r = _прогнать('exec("def f(): return 7")\nf()')
        self.assertTrue(r.ok, r.error.message if r.error else "")
        self.assertEqual(r.value, 7)

    # ── exit и return ──

    def test_exit_не_выдаётся_за_замену_return(self):
        self.assertNotIn("closest thing to `return`", self.промпт)
        self.assertIn("`return` leaves only the current call", self.промпт)
        self.assertIn("ends the WHOLE script", self.промпт)

    def test_exit_и_return_ведут_себя_как_сказано(self):
        # return выходит из вызова, скрипт идёт дальше.
        self.assertEqual(_прогнать("def g():\n    return 1\n    2\ng()\n99").value, 99)
        # exit из функции заканчивает ВЕСЬ скрипт.
        self.assertEqual(_прогнать("def g():\n    exit(5)\ng()\n99").value, 5)
        # exit() без аргумента — значение None, а не тип `none`.
        r = _прогнать("exit()\n99")
        self.assertTrue(r.ok)
        self.assertIsNone(r.value)
        self.assertNotIn("value none", self.промпт)

    # ── lambda вместо def в разделе про ошибки ──

    def test_ошибки_подсказывают_про_lambda_а_не_про_def(self):
        self.assertNotIn("what to write instead of `def`", self.промпт)
        self.assertIn("what to write instead of `lambda`", self.промпт)
        r = _прогнать("lambda x: x")
        self.assertFalse(r.ok)
        self.assertIn("Call it by name", r.error.message)

    # ── Decimal округляется ──

    def test_Decimal_не_названо_обрезанием(self):
        self.assertNotIn("truncated", self.промпт)
        self.assertIn("rounded half to even", self.промпт)

    def test_Decimal_округляется_к_чётному(self):
        r = _прогнать('[str(Decimal(2) / Decimal(3))[-1:],\n'
                      ' str(Decimal("1" + "0" * 255 + "5") + Decimal(0)),\n'
                      ' str(Decimal("1" + "0" * 254 + "15") + Decimal(0))]')
        self.assertTrue(r.ok, r.error.message if r.error else "")
        последняя, к_нулю, к_двойке = r.value
        self.assertEqual(последняя, "7")           # 0.666…6|6 → …7: не обрезано
        self.assertTrue(к_нулю.startswith("1.000") and к_нулю.endswith("0E+256"), к_нулю)
        self.assertTrue(к_двойке.endswith("2E+256"), к_двойке)

    # ── работающее, о чём молчали ──

    РАБОТАЮЩЕЕ = [
        # (что в промпте, код, ожидание)
        ("break, continue, pass", "if True:\n    pass\n2", 2),
        ("bitwise:  & | ^ ~ << >>", "[5 & 3, 5 | 3, 5 ^ 3, ~5, 1 << 4, 256 >> 2]",
         [1, 7, 6, -6, 16, 64]),
        ("walrus:  if (n := len(xs)) > 3:",
         "xs = [1, 2, 3, 4]\nr = 0\nif (n := len(xs)) > 3:\n    r = n\nr", 4),
        ("dict/set forms, nested", "[[j for j in range(i)] for i in range(3)]",
         [[], [0], [0, 1]]),
        ('f"{x:05d}"', 'x = 42\nf"{x:05d}"', "00042"),
        ('f"{x:,}"', 'x = 1234567\nf"{x:,}"', "1,234,567"),
    ]

    def test_работающее_названо_и_работает(self):
        for в_промпте, код, ожидание in self.РАБОТАЮЩЕЕ:
            with self.subTest(в_промпте=в_промпте):
                self.assertIn(в_промпте, self.промпт)
                r = _прогнать(код)
                self.assertTrue(r.ok, r.error.message if r.error else "")
                self.assertEqual(r.value, ожидание)

    def test_статики_типов_перечислены_машинно(self):
        for тип, методы in встроенные._STATICS.items():
            for метод in методы:
                with self.subTest(статик="%s.%s" % (тип, метод)):
                    self.assertIn("%s.%s" % (тип, метод), self.промпт)
        было = {т: dict(м) for т, м in встроенные._STATICS.items()}
        try:
            встроенные._STATICS["str"]["фиктивныйстатик"] = lambda *а: None
            self.assertIn("str.фиктивныйстатик", язык.build())
        finally:
            встроенные._STATICS.clear()
            встроенные._STATICS.update(было)

    def test_статики_работают(self):
        r = _прогнать('[float.fromhex("0x1p1"), dict.fromkeys([1]), str.maketrans("a", "b")]')
        self.assertTrue(r.ok, r.error.message if r.error else "")
        self.assertEqual(r.value, [2.0, {1: None}, {97: 98}])

    # ── заблокированное, о чём молчали ──

    def test_try_и_именованные_аргументы_разрешены(self):
        self.assertIn("try / except", self.промпт)
        self.assertIn("f(2, b=3)", self.промпт)
        self.assertTrue(_прогнать("try:\n    1\nexcept:\n    2").ok)
        result = _прогнать("def f(a):\n    return a\nf(a=1)")
        self.assertTrue(result.ok)
        self.assertEqual(result.value, 1)

    # ── числа и сообщения, которые промпт называет ──

    def test_рекурсия_около_двадцати_и_сообщение_про_глубину(self):
        from typhon_heavy.config import DEFAULT_SEROTONIN
        шаблон = ("def f(n):\n    if n == 0:\n        return 0\n    return f(n - 1) + 1\n"
                  "f(%d)")
        self.assertIn("20 levels with a plain body", self.промпт)
        self.assertTrue(_прогнать(шаблон % 20, DEFAULT_SEROTONIN).ok)
        r = _прогнать(шаблон % 21, DEFAULT_SEROTONIN)
        self.assertFalse(r.ok)
        # Промпт говорит: сообщение называет глубину — и велит уменьшать её.
        self.assertIn("message names the nesting depth", self.промпт)
        self.assertIn("nesting depth", r.error.message)
        self.assertIn("reduce the depth", r.error.message)

    def test_печать_в_цикле_дороже_вдвое_как_сказано(self):
        from typhon_heavy.config import DEFAULT_SEROTONIN
        self.assertIn("more than twice as heavy", self.промпт)
        self.assertNotIn("about a third more", self.промпт)

        def цена(код):
            r = _прогнать(код, DEFAULT_SEROTONIN)
            self.assertTrue(r.ok, r.error.message if r.error else "")
            return DEFAULT_SEROTONIN - r.serotonin_remaining

        без = цена("s = 0\nfor i in range(20000):\n    s = s + i\ns")
        с = цена("s = 0\nfor i in range(20000):\n    s = s + i\n    print(\"step\", i)\ns")
        self.assertGreater(с, 2 * без)

    def test_печать_идёт_вживую_и_принимает_только_sep_end(self):
        r = _прогнать('print("a", "b", sep="-", end="")\n0')
        self.assertEqual(r.output, ["a-b"])
        self.assertFalse(_прогнать('print("a", file=None)').ok)
        self.assertNotIn("not supported", self.промпт)
