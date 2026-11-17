# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Тексты отказов и машинный признак расхождения с Python.

⚠ **Признак нужен потому, что текст читает модель, а разбирать его программе нельзя.** Он
длинный, английский и меняется. Хост копит по ключу личную памятку агента — «ты уже третий
раз пишешь `lambda`» — и для этого ключ обязан быть устойчивым.

**Ключи перенесены ТОЧНО из соседнего дерева.** Разные ключи для одного и того же означают,
что половина накопленного опыта потеряется.
"""

import unittest

import typhon_heavy
from typhon_heavy.errors import ErrorKind
from typhon_heavy.lang.parser import ПРИПИСКА

БОЛЬШОЙ = 10 ** 7


def прогон(код):
    # ⚠ 0.10.0: `del` есть по умолчанию, а его отказ-расхождение живёт при `allow_del=False`.
    # Образцы `del` проверяют именно отказ — гоняем их с выключенной ручкой.
    if код.startswith("del"):
        return typhon_heavy.run(код, БОЛЬШОЙ, DANGER_run_in_current_process=True,
                                allow_del=False)
    return typhon_heavy.run(код, БОЛЬШОЙ, DANGER_run_in_current_process=True)


def признак(код):
    """Ключ расхождения либо None."""
    r = прогон(код)
    return getattr(r.error, "mismatch", None) if r.error else None


class Приписка(unittest.TestCase):
    """⚠ Повторяется в КАЖДОМ отказе — длинную модель начнёт пролистывать."""

    def test_длина_под_потолком(self):
        self.assertLessEqual(len(ПРИПИСКА), 220,
                             "приписка разрослась: %d символов" % len(ПРИПИСКА))

    def test_задаёт_БЕЛЫЙ_СПИСОК_не_называя_природу(self):
        """⚠ Приписка переписана: «a separate language» убрано.

        Новая формулировка задаёт БЕЛЫЙ СПИСОК: разрешено то, что в промпте, остальное
        заблокировано. Питоновский синтаксис по-прежнему следует из «Python features you may
        remember».
        """
        self.assertIn("Only what is listed", ПРИПИСКА)
        self.assertIn("blocked in this environment", ПРИПИСКА)
        # Правило среды, без отсылки к «питоновским возможностям» как к чужому языку.
        self.assertNotIn("Python", ПРИПИСКА)
        # ⚠ Природа ограничения НЕ названа.
        self.assertNotIn("separate", ПРИПИСКА)
        self.assertNotIn("language:", ПРИПИСКА)

    def test_называет_куда_идти(self):
        # Куда идти за полным списком — «your instructions»; «language prompt» называл
        # устройство подачи и снят.
        self.assertIn("your instructions", ПРИПИСКА)
        self.assertNotIn("language prompt", ПРИПИСКА)

    def test_БЕЗ_перечисления_отсутствующего(self):
        # Перечисление раздуло бы приписку и утопило частность, ради которой отказ пришёл.
        for слово in ("lambda", "class", "import", "yield"):
            self.assertNotIn(слово, ПРИПИСКА)

    def test_приписка_есть_в_отказах(self):
        r = прогон("f = lambda x: x")
        self.assertIn("Only what is listed", r.error.message)


class ТекстыНаАнглийском(unittest.TestCase):
    """Их читает модель в англоязычном контексте: промпт на английском, код на английском."""

    ОБРАЗЦЫ = ("f = lambda x: x", "class A:\n    1", "import os", "try:\n    1",
               "yield 5", "del x", "assert 1", "raise E", "with a as b:\n    1",
               "nonlocal g", "async def f():\n    1", "@dec\ndef f():\n    1")

    def test_нет_кириллицы_в_текстах(self):
        for код in self.ОБРАЗЦЫ:
            with self.subTest(код=код.split("\n")[0]):
                r = прогон(код)
                кириллица = [с for с in r.error.message if "а" <= с.lower() <= "я"]
                self.assertEqual(кириллица, [],
                                 "русский текст в отказе: %r" % r.error.message[:60])

    def test_каждый_текст_даёт_ЗАМЕНУ(self):
        # Устройство: что отсутствует → почему → чем заменить ЗДЕСЬ → приписка. Без замены
        # модель узнает, что нельзя, и не узнает, что можно.
        # ⚠ `with` ИСКЛЮЧЁН из проверки, и это осознанное отступление.
        #
        # Эталонный текст соседей рецепта не содержит: «there is nothing to manage -- no
        # files, no connections, no external resources of any kind». Замены и правда нет —
        # управлять нечем, и предлагать нечего.
        #
        # Задание велело брать соседские тексты ЦЕЛИКОМ, не улучшая: кто-то должен быть
        # источником, иначе при каждой правке будем сводить заново. Дописать рецепт значило
        # бы снова развести деревья — ради одного текста, где рецепт и не нужен.
        for код in self.ОБРАЗЦЫ:
            if код.startswith("with "):
                continue
            with self.subTest(код=код.split("\n")[0]):
                текст = прогон(код).error.message
                # Замена — это указание к действию: глагол в повелительном наклонении.
                # ⚠ Замена — указание к действию, но глагол не обязан быть в начале:
                # «modules are available immediately» это тоже замена импорта, а
                # «build a list and return it» — замена генератора.
                есть_совет = any(с in текст.lower() for с in
                                 ("use ", "write ", "call ", "declare ", "build ", "check ",
                                  "move ", "drop ", "assign ", "list the ", "are released",
                                  "are available", "instead", "exit(value)"))
                self.assertTrue(есть_совет,
                                "текст не говорит, чем заменить: %r" % текст[:90])


class НетУстаревшихТекстов(unittest.TestCase):
    """⚠ Тексты писались ДО появления подпрограмм и утверждали «функций нет».

    Модель, объявившая `def` и получившая такой отказ, увидела бы прямое противоречие — после
    чего перестала бы доверять отказам вообще.
    """

    def test_ни_один_текст_не_отрицает_функции(self):
        коды = ("f = lambda x: x", "yield 5", "@dec\ndef f():\n    1", "nonlocal g",
                "class A:\n    1", "with a as b:\n    1")
        for код in коды:
            with self.subTest(код=код.split("\n")[0]):
                текст = прогон(код).error.message.lower()
                self.assertNotIn("there are no functions", текст)
                self.assertNotIn("functions do not exist", текст)
                # ⚠ `nonlocal` говорит «nested functions do not exist» — это про ВЛОЖЕННЫЕ,
                # и это правда: их нет. Проверка не должна ловить эту форму.
                self.assertNotIn("no functions at all", текст)

    def test_lambda_называет_ПРИЧИНУ_верно(self):
        # Функции ЕСТЬ, но они не значения — вот правильная формулировка.
        текст = прогон("f = lambda x: x").error.message
        self.assertIn("not a value", текст)
        self.assertIn("def", текст)


class ПризнакиРасхождения(unittest.TestCase):
    """Таблица: конструкция → признак. Ключи совпадают с соседскими."""

    ОЖИДАЕМЫЕ = (
        ("f = lambda x: x", "lambda"),
        ("class A:\n    1", "class"),
        ("import os", "import"),
        ("from os import path", "import"),
        ("try:\n    1", "try"),
        ("raise E", "raise"),
        # ⚠ `with` убран: с 0.9.0 он есть. `with` над незакрываемым — ошибка вида `type`.
        # Вместо него — новые признаки `import` (0.9.0):
        ("def f():\n    import math\n    1", "import-nested"),
        ("if 1:\n    import math", "import-nested"),
        ("from math import *", "import-star"),
        ("with 1 as 2:\n    1", "with-target"),
        ("yield 5", "yield"),
        ("async def f():\n    1", "async"),
        ("await x", "async"),
        ("nonlocal g", "nonlocal"),
        ("assert 1", "assert"),
        ("del x", "del"),
        ("@dec\ndef f():\n    1", "decorator"),
        ("x: int = 1", "annotation"),
        ("def f():\n    def g():\n        1\n    1", "nested-def"),
        ("def f(*a):\n    1", "star-args"),
        ("def f(a=1):\n    1", "default-args"),
        ("while 1:\n    break\nelse:\n    1", "loop-else"),
        # ⚠ `genexpr` убран: с 0.11.1 генераторное выражение есть (вычисляется как список).
        ("abs", "func-as-value"),
        # ⚠ `type-as-value` ИСЧЕЗ: имена типов стали законными значениями. Обратная ошибка —
        # строка там, где ждут тип — получила свой ключ.
        ("isinstance([1], 'list')", "type-as-string"),
        ("b'%d' % 5", "percent-format"),                 # 0.11.1: у строки `%` есть
    )

    def test_каждая_конструкция_даёт_свой_ключ(self):
        for код, ключ in self.ОЖИДАЕМЫЕ:
            with self.subTest(код=код.split("\n")[0]):
                self.assertEqual(признак(код), ключ)

    def test_вид_всегда_python_mismatch(self):
        for код, _ключ in self.ОЖИДАЕМЫЕ:
            with self.subTest(код=код.split("\n")[0]):
                self.assertEqual(прогон(код).error.kind, ErrorKind.PYTHON_MISMATCH)

    def test_ключи_ОБОБЩЕНЫ_а_не_по_имени(self):
        """⚠ `func-as-value` и `type-as-value` — не по имени конструкции.

        `abs`, `len`, `sorted` — одна и та же ошибка и один рецепт. Заведи мы
        `abs-as-value`, `len-as-value` — хост собрал бы три памятки про одно и то же и
        показал агенту три одинаковых напоминания.
        """
        for имя in ("abs", "len", "max"):
            with self.subTest(имя=имя):
                self.assertEqual(признак(имя), "func-as-value")
        # ⚠ Проверка ПЕРЕВЁРНУТА: раньше эти формы были ошибкой, теперь они законны.
        # Тест не удалён, а развёрнут — он следит, чтобы отказ не вернулся.
        for код in ("isinstance([1], list)", "type(5) == int", "isinstance(1, str)"):
            with self.subTest(код=код):
                self.assertIsNone(признак(код), "законная форма помечена как расхождение")

    def test_своя_функция_без_скобок_тот_же_ключ(self):
        # Своя и встроенная — одна ошибка: функция не значение.
        self.assertEqual(признак("def f():\n    1\nf"), "func-as-value")

    def test_import_и_from_один_ключ(self):
        self.assertEqual(признак("import os"), признак("from os import path"))

    def test_try_except_finally_один_ключ(self):
        self.assertEqual(признак("try:\n    1"), "try")
        self.assertEqual(признак("except E:\n    1"), "try")
        self.assertEqual(признак("finally:\n    1"), "try")


class ПустоеЗначениеИЛитералы(unittest.TestCase):
    """⚠ Тесты ПЕРЕВЁРНУТЫ, а не удалены: были отказы — стали значения.

    `none` и `decimal` были незаконны в позиции значения, и отказ объяснял путаницу: «`none` —
    имя типа, пустое значение зовётся `None`». Теперь они законные значения, отказывать не в
    чем — а **путаница осталась**: спутать по-прежнему легко.

    Объяснение переехало в промпт, отдельным предупреждением. Тесты следят, чтобы отказ не
    вернулся и чтобы предупреждение не исчезло при следующей правке промпта.
    """

    def test_None_существует(self):
        self.assertIsNone(прогон("None").value)
        self.assertIsNone(прогон("def f():\n    return\nf()").value)
        self.assertIs(прогон("type(None) == none").value, True)
        self.assertIs(прогон("isinstance(None, none)").value, True)

    def test_none_и_decimal_ЗАКОННЫЕ_значения(self):
        # Отказ на них исчез вместе с признаком `type-as-value`.
        self.assertIsNone(признак("x = none"))
        self.assertIsNone(признак("x = decimal"))
        self.assertEqual(прогон("x = none\nx").value, "typhon_none")
        self.assertEqual(прогон("x = decimal\nx").value, "typhon_decimal")

    def test_Decimal_работает(self):
        self.assertIs(прогон('type(Decimal("1.5")) == decimal').value, True)

    def test_предупреждение_ПЕРЕЕХАЛО_в_промпт(self):
        """⚠ Сторож: без него предупреждение тихо исчезло бы при следующей правке промпта.

        Путаница никуда не делась — исчез только отказ, который о ней говорил.
        """
        промпт = typhon_heavy.get_language_prompt()
        self.assertIn("not what you might reach for", промпт)
        self.assertIn("`None` (capital N)", промпт)
        self.assertIn('`Decimal("1.5")` (capital D)', промпт)

    def test_список_имён_типов_ИЗ_ЕДИНОГО_ИСТОЧНИКА(self):
        """⚠ Собран перебором ЗНАЧЕНИЙ, а не по литералам — урок соседского захода.

        Причём споткнулся я на нём дважды. Сначала собрал по литералам `return "имя"` из
        `_public_type` — и потерял четыре ленивых типа, которые возвращаются через
        `return v.kind`: имя вычисляется, в исходнике его не видно.

        Получилось пятнадцать имён вместо девятнадцати, и форма разъехалась ВНУТРИ ОДНОГО
        ЯЗЫКА: `type([1])` возвращал тип, а `range` в позиции значения давал отказ.
        """
        from typhon_heavy.builtins import имена_типов
        имена = имена_типов()
        # ⚠ Двадцать, а не девятнадцать: добавился `type` — тип типа. `type(int)` в Python
        # возвращает `<class 'type'>`, и скрипт вправе это написать; раньше он получал
        # внутреннюю ошибку.
        # ⚠ Двадцать одно: добавился `finditer` — пятый вид ленивых.
        #
        # Он существовал и работал, но в список не попадал: `ВИДЫ` был написан руками «рядом
        # с классом», а читал его только сборщик имён. Теперь список ЧИТАЕТСЯ ИЗ ДИСПЕТЧЕРА
        # `LazySeq.stream` — единственного места, мимо которого вид пройти не может.
        self.assertEqual(len(имена), 21, "имён должно быть 21: %s" % sorted(имена))
        self.assertIn("type", имена)
        self.assertIn("finditer", имена)
        for имя in ("none", "decimal", "range", "enumerate", "zip", "reversed",
                    "Pattern", "Match", "tre", "math"):
            self.assertIn(имя, имена)

    def test_ЧУЖИЕ_ЛИТЕРАЛЫ_тоже_ведут_к_причине(self):
        for имя, замена in (("true", "True"), ("false", "False"),
                            ("null", "None"), ("nil", "None"), ("undefined", "None")):
            with self.subTest(имя=имя):
                r = прогон(имя)
                self.assertIn("`%s`" % замена, r.error.message)
                self.assertEqual(r.error.mismatch, "literal-case")

    def test_обычная_опечатка_НЕ_задета(self):
        self.assertIsNone(признак("нетТакогоИмени"))
        self.assertIsNone(признак("truthy"))



class ОбычныеОшибкиНЕПомечаются(unittest.TestCase):
    """⚠ Граница видна только парами. Помеченная обычная ошибка забьёт памятку мусором."""

    ОБЫЧНЫЕ = ("1 // 0", "нетТакогоИмени", "[1][5]", "{1: 2}[9]", "'a' + 1",
               "len(1)", "int('abc')", "5 % 'a'", "return 5", "global g")

    def test_не_помечены(self):
        for код in self.ОБЫЧНЫЕ:
            with self.subTest(код=код):
                self.assertIsNone(признак(код), "обычная ошибка помечена: %r" % код)

    def test_опечатка_ОСТАЁТСЯ_опечаткой(self):
        """⚠ Не менее важно первых двух случаев.

        Если бы опечатка давала тот же ответ, что расхождение, автор пошёл бы искать «замену
        конструкции» вместо буквы.
        """
        r = прогон("нетТакогоИмени")
        self.assertEqual(r.error.kind, ErrorKind.NAME)
        self.assertIsNone(getattr(r.error, "mismatch", None))
        self.assertNotIn("Python", r.error.message)


class ЛожныеСрабатывания(unittest.TestCase):
    """⚠ Обратная сторона: помечается ли НАСТОЯЩАЯ ошибка вместо расхождения.

    Хуже, чем не пометить вовсе: автор читает «в этом языке такого нет», идёт искать замену
    конструкции — и не догадывается, что просто не дописал имя параметра.

    **Критерий — заработает ли код, если дописать пропущенное:**

        конструкции нет вообще         → пометка, даже если форма обрублена
        конструкция есть, форма кривая → обычная ошибка

    Проверка через `compile()` вторична: отделяет `def f(*a)` (форма верна, конструкции нет)
    от `def f(*)` (форма неверна).
    """

    ОБРУБКИ = (
        ("def f(*):\n    1", "функции ЕСТЬ — допиши имя параметра и заработает"),
        ("def f(a=):\n    1", "функции ЕСТЬ — допиши значение"),
        ("def f() ->:\n    1", "функции ЕСТЬ — убери стрелку"),
        ("x: = 1", "присваивание ЕСТЬ — убери двоеточие"),
        ("sum(x for)", "вызов ЕСТЬ — форма кривая"),
    )

    def test_обрубленные_формы_НЕ_помечаются(self):
        for код, почему in self.ОБРУБКИ:
            with self.subTest(код=код.split("\n")[0]):
                self.assertIsNone(признак(код),
                                  "обрубок помечен как расхождение (%s)" % почему)

    def test_обрубки_неверны_и_в_PYTHON(self):
        # Единственный способ отличить — прогнать через настоящий Python.
        for код, _почему in self.ОБРУБКИ:
            with self.subTest(код=код.split("\n")[0]):
                with self.assertRaises(SyntaxError):
                    compile(код, "<t>", "exec")

    def test_полные_формы_ПОМЕЧАЮТСЯ(self):
        # Обратная сторона: форма верна, конструкции нет — расхождение.
        self.assertEqual(признак("def f(*a):\n    1"), "star-args")
        self.assertEqual(признак("def f(a=1):\n    1"), "default-args")
        self.assertEqual(признак("x: int = 1"), "annotation")

    def test_конструкции_КОТОРЫХ_НЕТ_ВООБЩЕ_помечаются_обрубленными(self):
        # `class A` без двоеточия: допиши — не заработает, классов нет вовсе. Сказать
        # «допиши двоеточие» значит отправить дописывать бессмысленное.
        for код, ключ in (("class A", "class"), ("try:", "try")):
            with self.subTest(код=код):
                self.assertEqual(признак(код), ключ)

    def test_ПРИЗНАК_НЕ_ЗАРЕЗЕРВИРОВАННЫХ_СЛОВ(self):
        """⚠ РАСХОЖДЕНИЕ С СОСЕДЯМИ, найденное этой проверкой.

        В Python `class`, `lambda`, `del`, `import` — зарезервированные слова, и голое
        `lambda` там всегда обрубок конструкции.

        **У меня они НЕ зарезервированы:** `lambda = 5` работает как обычное присваивание.
        Значит голое `lambda` может быть чтением переменной, и пометить его как расхождение
        значило бы соврать в самом частом случае.

        Граница проходит по тому, что стоит ЗА словом: `lambda x:` — конструкция,
        `lambda` в одиночку — имя.
        """
        r = прогон("lambda = 5\nlambda + 1")
        self.assertTrue(r.ok, "слово как имя перестало работать")
        self.assertEqual(r.value, 6)
        self.assertIsNone(признак("lambda"))          # одинокое имя — не конструкция
        self.assertEqual(признак("lambda x: x"), "lambda")

    def test_percent_помечается_ТОЛЬКО_со_строкой_слева(self):
        """`5 % 'a'` неверно и в Python — это ошибка типов, а не расхождение."""
        # 0.11.1: у строки `%` работает; помечается только у байтов.
        self.assertTrue(прогон("'%d' % 5").ok)
        self.assertEqual(признак("b'%d' % 5"), "percent-format")
        self.assertIsNone(признак("5 % 'a'"))
        self.assertTrue(прогон("5 % 2").ok)


class ЧерезГраницуПроцессов(unittest.TestCase):
    """⚠ Проверять надо НАСТОЯЩИМ прогоном, а не в текущем процессе."""

    @classmethod
    def tearDownClass(cls):
        typhon_heavy.api._shutdown()

    def test_вид_и_признак_доезжают(self):
        for код, ключ in (("f = lambda x: x", "lambda"), ("abs", "func-as-value"),
                          ("b'%d' % 5", "percent-format")):
            with self.subTest(код=код):
                r = typhon_heavy.run(код, БОЛЬШОЙ)      # через воркер
                self.assertEqual(r.error.kind, ErrorKind.PYTHON_MISMATCH)
                self.assertEqual(r.error.mismatch, ключ)

    def test_обычная_ошибка_доезжает_БЕЗ_признака(self):
        r = typhon_heavy.run("1 // 0", БОЛЬШОЙ)
        self.assertEqual(r.error.kind, ErrorKind.ZERO_DIVISION)
        self.assertIsNone(r.error.mismatch)


class ОбъектПакетаНЕРасхождение(unittest.TestCase):
    """⚠ Пункт 7 приёмки: это НАША механика, а не расхождение с Python.

    Такой конструкции в Python нет вовсе — модель её не «помнит», и объяснять надо своим
    текстом, а не через сравнение с Python.
    """

    @classmethod
    def setUpClass(cls):
        import os
        cls.образец = os.path.join(
            os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
            "tests_unknown", "_facades_sample.py")
        typhon_heavy.allow_facade_directory(os.path.dirname(cls.образец))

    def test_возврат_без_разрешения_НЕ_помечен(self):
        r = typhon_heavy.run("п", 5 * 10 ** 6,
                             values=[typhon_heavy.create("Полоса", as_="п")],
                             facade_module=[self.образец],
                             DANGER_run_in_current_process=True)
        self.assertFalse(r.ok)
        self.assertIsNone(getattr(r.error, "mismatch", None),
                          "своя механика помечена как расхождение с Python")
        self.assertNotEqual(r.error.kind, ErrorKind.PYTHON_MISMATCH)


class ТрассаWarbler(unittest.TestCase):
    """0.11.1: `return a, b`, цель в скобках у генератора, `%` у
    строки. Значения и тексты ошибок — сверкой с настоящим Python."""

    # Перебор `%`: форма, флаги, ширина, точность, типы, словарь, `*`, ошибки.
    ПРОЦЕНТ = (
        "'%s' % 'a'", "'%s %d' % ('x', 5)", "'%5d|%-5d|%05d' % (42, 42, 42)", "'%-10s|' % 'ab'",
        "'%05.2f' % 3.14159", "'%.3f %e %E %g %G' % (1.5, 12345.678, 0.0001, 1e-5, 1e20)",
        "'%x %X %o %#x %#o %#X' % (255, 255, 8, 255, 8, 255)", "'%+d % d %+.1f' % (5, 5, -2.5)",
        "'%r' % 'a'", "'%r %s' % ([1, 'a'], (1, 2))", "'%s' % [1, 2]", "'%s' % ((1, 2),)",
        "'%%%d%%' % 50", "'%c%c' % (65, 'b')", "'%.2s|' % 'abcdef'", "'%10.3s|' % 'abcdef'",
        "'%d' % 3.99", "'%d' % -3.99", "'%i %u' % (7, 8)", "'%.3d' % 5", "'%8.3d|' % -5",
        "'%08.3f' % -3.14159", "'%(a)s-%(b)03d' % {'a': 'x', 'b': 7}", "'%*d|' % (6, 42)",
        "'%-*d|' % (6, 42)", "'%.*f' % (2, 3.14159)", "'%s' % None", "'%s' % True",
        "'%d' % True", "'%f' % 1", "'%s' % {'a': 1}", "'no args' % ()", "'%10.4e|' % 123.456",
        "'%#.3g' % 1.0", "'%-+8.2f|' % 3.14159", "'% 5d|' % 42", "'%ld %hd' % (1, 2)",
        "'%a' % 'п'", "'%5s|%-5s|' % ('ab', 'cd')", "'%3c|' % 'x'", "'%.0f' % 2.5",
        "'%g' % 100000.0", "'%g' % 1000000.0", "'%05s|' % 'a'", "'%-05d|' % 3",
        "'%#5x|' % 255", "'%#05x|' % 255", "'%e' % 0", "'%.3g' % 0.0001234",
    )
    ПРОЦЕНТ_ОШИБКИ = (
        "'%s %s' % ('a',)", "'%s' % ('a', 'b')", "'%q' % 1", "'%d' % 'x'", "'%x' % 1.5",
        "'%f' % 'x'", "'%c' % 'ab'", "'%c' % 1.5", "'%c' % 10**7", "'abc %' % ()",
        "'%(a)s' % ('x',)", "'%d' % float('nan')", "'%d' % float('inf')", "'%s %s' % [1, 2]",
    )

    def test_процент_как_в_Python(self):
        for код in self.ПРОЦЕНТ:
            with self.subTest(код=код):
                r = прогон(код)
                self.assertTrue(r.ok, r.error and r.error.message)
                self.assertEqual(r.value, eval(код))

    def test_процент_ошибки_текстом_Python(self):
        for код in self.ПРОЦЕНТ_ОШИБКИ:
            with self.subTest(код=код):
                try:
                    eval(код)
                except Exception as e:
                    ожидается = str(e)
                r = прогон(код)
                self.assertFalse(r.ok)
                self.assertIn(ожидается, r.error.message)

    def test_процент_у_Decimal(self):
        from decimal import Decimal
        for код in ("'%d' % Decimal('3.7')", "'%.2f' % Decimal('1.005')", "'%s' % Decimal('1.50')"):
            with self.subTest(код=код):
                self.assertEqual(прогон(код).value, eval(код))

    def test_процент_огромная_ширина_выгорает_ДО_набивки(self):
        # Ширина в 10⁹ — намерение, а не форматирование: платится до сборки строки.
        r = typhon_heavy.run("'%1000000000s' % 'a'", 10 ** 7, DANGER_run_in_current_process=True)
        self.assertFalse(r.ok)
        self.assertEqual(r.error.kind, ErrorKind.BURNOUT)
        # Длинный шаблон платит за каждый символ разбора.
        def цена(код):
            r = typhon_heavy.run(код, 10 ** 8, DANGER_run_in_current_process=True)
            self.assertTrue(r.ok, r.error and r.error.message)
            return 10 ** 8 - r.serotonin_remaining
        # Ширина платится ДО набивки (правило «плати до действия»), сборка — ещё раз за длину:
        # поле шириной 3 млн стоит не меньше двух раз по 3 млн.
        self.assertGreater(цена("x = '%3000000s' % 'a'\n1"), 2 * 3000000)
        self.assertGreater(цена("('x' * 100000 + '%d') % 1") - цена("('x' * 100000) + ('%d' % 1)"),
                           100000)

    def test_процент_у_байтов_по_прежнему_отказ(self):
        self.assertEqual(признак("b'%d' % 5"), "percent-format")

    def test_return_кортеж_без_скобок(self):
        for код, ожидается in (("def f():\n    return 1, 2\nf()", (1, 2)),
                               ("def f():\n    return 1,\nf()", (1,)),
                               ("def f(a):\n    return a, [a], a * 2\nf(3)", (3, [3], 6)),
                               ("def f():\n    g, p = 1, 2\n    return g, p\nx, y = f()\n[y, x]",
                                [2, 1])):
            with self.subTest(код=код):
                r = прогон(код)
                self.assertTrue(r.ok, r.error and r.error.message)
                self.assertEqual(r.value, ожидается)

    def test_генератор_с_целью_в_скобках(self):
        for код in ("sorted(set((r, c) for (r, c) in [(1, 2), (3, 4), (1, 2)]))",
                    "sum(a * b for [a, b] in [[1, 2], [3, 4]])",
                    "sorted(set((r0, c0) for (w, r0, c0, dr, dc) in [('a', 1, 2, 0, 1)]))"):
            with self.subTest(код=код):
                r = прогон(код)
                self.assertTrue(r.ok, r.error and r.error.message)
                self.assertEqual(r.value, eval(код))

    def test_остановка_по_глубине_не_только_про_рекурсию(self):
        # У агента рекурсии не было — были циклы в функциях, вызванных из циклов.
        код = "".join(
            "def %s(x):\n    s = 0\n    for i in range(3):\n        s = s + %s\n    return s\n"
            % (имя, тело) for имя, тело in (
                ("a", "(((x + i) * 2 + 1) * 3 + 1)"), ("b", "a(x + i)"), ("c", "b(x + i)"),
                ("d", "c(x + i)"))) + "d(1)"
        r = typhon_heavy.run(код, 10 ** 5, DANGER_run_in_current_process=True)
        self.assertFalse(r.ok)
        self.assertIn("nesting depth", r.error.message)
        self.assertIn("a loop inside a function called from a loop is already deep",
                      r.error.message)
        self.assertIn("flatten nested loops", r.error.message)


class ЗаписиМоделейПринимаются(unittest.TestCase):
    """0.11.1: то, что модели пишут постоянно, работает как в
    Python. Значения сверяются с настоящим Python."""

    def значение(self, код):
        r = прогон(код)
        self.assertTrue(r.ok, r.error and r.error.message)
        return r.value

    def test_генераторное_выражение_как_список(self):
        for код in ("sum(i * i for i in range(4))", "any(x > 2 for x in [1, 3])",
                    "all(x > 0 for x in [1, 3])", "''.join(str(x) for x in range(3))",
                    "max(x for x in [3, 1, 2])", "list((x for x in [1, 2] if x > 1))"):
            with self.subTest(код=код):
                self.assertEqual(self.значение(код), eval(код))

    def test_генератор_без_скобок_не_единственный_аргумент(self):
        r = прогон("sum(x for x in [1], 2)")
        self.assertFalse(r.ok)
        self.assertIn("Generator expression must be parenthesized", r.error.message)

    def test_enumerate_start(self):
        for код in ("list(enumerate('ab', start=1))",
                    "list(enumerate(start=5, iterable=[7]))"):
            with self.subTest(код=код):
                self.assertEqual(self.значение(код), eval(код))
        # Отказы — дословно CPython 3.11–3.13.
        for код, текст in (("enumerate(start=1)",
                            "'start' is an invalid keyword argument for enumerate()"),
                           ("enumerate([1], 2, start=1)",
                            "enumerate() takes at most 2 arguments (3 given)"),
                           ("enumerate([1], x=1)",
                            "'x' is an invalid keyword argument for enumerate()")):
            with self.subTest(код=код):
                r = прогон(код)
                self.assertFalse(r.ok)
                self.assertIn(текст, r.error.message)


if __name__ == "__main__":
    unittest.main()
