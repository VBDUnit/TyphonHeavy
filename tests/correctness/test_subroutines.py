# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Подпрограммы, печать и возврат объектов пакетов.

⚠ **Цель — процедурное программирование в стиле VB6, а не питоновские функции.** Возникает
вопрос «а делать ли X, ведь в Python оно есть» — сверяемся с VB6, и почти всегда ответ «нет».

Из этого следует всё остальное: нет декораторов, замыканий, значений по умолчанию,
вложенных объявлений, функций как значений.
"""

import os
import unittest

import typhon_heavy

_КОРЕНЬ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_ФАСАДЫ = os.path.join(_КОРЕНЬ, "tests_unknown")
ОБРАЗЕЦ = os.path.join(_ФАСАДЫ, "_facades_sample.py")

БОЛЬШОЙ = 10 ** 7
ДЕФОЛТ = 200 * 10 ** 6


def прогон(код, запас=БОЛЬШОЙ):
    return typhon_heavy.run(код, запас, DANGER_run_in_current_process=True)


class Подпрограммы(unittest.TestCase):
    """Пункты 1–9 приёмки."""

    def test_объявить_и_вызвать(self):
        self.assertEqual(прогон("def f(a, b):\n    return a + b\nf(2, 3)").value, 5)

    def test_без_return_последнее_выражение(self):
        # ⚠ Та же конвенция, что у скрипта целиком: значением становится последнее выражение.
        # `return` при этом тоже есть — модель напишет его инстинктивно.
        self.assertEqual(прогон("def f(a):\n    a * 10\nf(4)").value, 40)

    def test_return_без_значения(self):
        # Sub в терминах VB6: функция может ничего не возвращать.
        r = прогон("def f():\n    return\nf()")
        self.assertTrue(r.ok, r.error.message if r.error else "")
        self.assertIsNone(r.value)

    def test_вызов_функции_объявленной_НИЖЕ(self):
        # ⚠ Отложенное разрешение имён: таблица собирается ДО исполнения. Снимает класс
        # ошибок «объявил внизу, позвал вверху», а модели так писать естественно.
        код = "def a(n):\n    return b(n) + 1\ndef b(n):\n    return n * 2\na(5)"
        self.assertEqual(прогон(код).value, 11)

    def test_взаимная_рекурсия(self):
        код = ("def чёт(n):\n    if n <= 0:\n        return 1\n    return нечёт(n - 1)\n"
               "def нечёт(n):\n    if n <= 0:\n        return 0\n    return чёт(n - 1)\n"
               "чёт(6)")
        self.assertEqual(прогон(код).value, 1)

    def test_рекурсия_работает(self):
        код = "def факт(n):\n    if n <= 1:\n        return 1\n    return n * факт(n - 1)\nфакт(6)"
        self.assertEqual(прогон(код).value, 720)

    def test_локальная_НЕ_меняет_внешнюю(self):
        self.assertEqual(прогон("n = 0\ndef f():\n    n = 5\nf()\nn").value, 0)

    def test_global_меняет_внешнюю(self):
        self.assertEqual(прогон("n = 0\ndef f():\n    global n\n    n = 5\nf()\nn").value, 5)

    def test_чтение_внешней_БЕЗ_присваивания(self):
        self.assertEqual(прогон("м = 7\ndef f():\n    return м * 2\nf()").value, 14)

    def test_рецепт_при_чтении_до_присваивания(self):
        """⚠ Ошибка обязана давать РЕЦЕПТ, а не только диагноз.

        В Python это ловится через `print` за секунды, здесь — никак: консоли у автора нет.
        Поэтому текст называет и причину, и что делать.
        """
        r = прогон("n = 0\ndef f():\n    n = n + 1\n    return n\nf()")
        self.assertFalse(r.ok)
        self.assertIn("referenced before assignment", r.error.message)
        self.assertIn("global", r.error.message)

    def test_передача_списка_ПО_ССЫЛКЕ(self):
        # Как в Python: копирование сделало бы функции бесполезными для списков. Оговорка
        # «всё передаётся по значению» относится к границе с вызывающим, а не к вызовам
        # внутри скрипта.
        код = "def добавь(с):\n    с.append(9)\nl = [1]\nдобавь(l)\nl"
        self.assertEqual(прогон(код).value, [1, 9])

    def test_имя_функции_НЕ_значение(self):
        # ⚠ Отдельная ошибка, а не «имя не определено»: разные ошибки требуют разных действий.
        # Здесь автор понимает, что так нельзя; там — ищет опечатку.
        r = прогон("def f():\n    return 1\nf")
        self.assertFalse(r.ok)
        # ⚠ Текст стал английским: его читает модель в англоязычном контексте.
        self.assertIn("not a value", r.error.message)
        self.assertEqual(r.error.mismatch, "func-as-value")

    def test_функция_из_exec_видна(self):
        """⚠ Дефект, найденный проверкой непроверенного места.

        `_run_nested` исполнял операторы, но не собирал функции — а исполнение `def` пустышка,
        потому что таблица заполняется ДО прохода. Снаружи выглядело как «объявил и тут же не
        нашёл».
        """
        r = прогон('exec("def f(n):\\n    return n * 2")\nf(21)')
        self.assertTrue(r.ok, r.error.message if r.error else "")
        self.assertEqual(r.value, 42)


class ЧегоУПодпрограммНЕТ(unittest.TestCase):
    """Свод VB6: отказы обязаны быть внятными, а не «синтаксическая ошибка»."""

    def проверить(self, код, кусок):
        r = прогон(код)
        self.assertFalse(r.ok, "прошло: %r" % код)
        self.assertIn(кусок, r.error.message)

    def test_вложенный_def(self):
        self.проверить("def f():\n    def g():\n        return 1\n    return g()\nf()",
                       "inside a `def`")

    def test_return_вне_функции(self):
        # Текст даёт замену: exit(значение).
        self.проверить("return 5", "exit")

    def test_значения_по_умолчанию(self):
        self.assertEqual(прогон("def f(a=1):\n    return a\nf()").value, 1)

    def test_словарь_именованных_параметров_в_объявлении(self):
        self.проверить("def f(**a):\n    return 1\nf()", "Use named parameters or a final `*rest`")

    def test_повторный_параметр(self):
        self.проверить("def f(a, a):\n    return a\nf(1, 2)", "duplicate argument")

    def test_двойное_объявление(self):
        self.проверить("def f():\n    return 1\ndef f():\n    return 2\nf()", "defined twice")

    def test_неверное_число_аргументов(self):
        self.проверить("def f(a, b):\n    return a\nf(1)", "missing required argument")

    def test_именованные_аргументы(self):
        # ⚠ public английский; проверяем по нему.
        self.assertEqual(прогон("def f(a):\n    return a\nf(a=1)").value, 1)

    def test_global_на_верхнем_уровне(self):
        self.проверить("global x\nx = 1", "not allowed at module level")


class ПределРекурсии(unittest.TestCase):
    """⚠ Пункты 4 и 5 приёмки — ключевые.

    Пункт 4 пройдёт даже при неверной формуле; пункт 5 ловит произведение глубин.
    """

    def test_умирает_ВЫГОРАНИЕМ_плоское_тело(self):
        from typhon_heavy.errors import ErrorKind
        код = "def f(n):\n    if n <= 0:\n        return 0\n    return f(n - 1) + 1\nf(200)"
        r = прогон(код, ДЕФОЛТ)
        self.assertFalse(r.ok)
        self.assertEqual(r.error.kind, ErrorKind.BURNOUT,
                         "рекурсия дала не выгорание, а %s — значит сработал питоновский "
                         "стек, а не наш учёт" % r.error.kind)

    def test_умирает_ВЫГОРАНИЕМ_с_вложенностью_в_теле(self):
        # ⚠ Вот это ловит произведение глубин: вложенное выражение в теле считается в ТУ ЖЕ
        # глубину, что и рекурсия.
        from typhon_heavy.errors import ErrorKind
        тело = "f(n - 1) + ((((((n + 1) * 2) + 3) * 4) + 5) * 6)"
        код = "def f(n):\n    if n <= 0:\n        return 0\n    return %s\nf(200)" % тело
        r = прогон(код, ДЕФОЛТ)
        self.assertFalse(r.ok)
        self.assertEqual(r.error.kind, ErrorKind.BURNOUT)

    def test_питоновский_стек_НЕ_пробивается(self):
        # Даже при огромном запасе: учёт обязан сработать раньше стека.
        from typhon_heavy.errors import ErrorKind
        код = "def f(n):\n    if n <= 0:\n        return 0\n    return f(n - 1) + 1\nf(500)"
        r = прогон(код, 2 * 10 ** 9)
        self.assertFalse(r.ok)
        self.assertEqual(r.error.kind, ErrorKind.BURNOUT)

    def test_цена_растёт_ЭКСПОНЕНЦИАЛЬНО_по_уровням(self):
        """⚠ Тест написан после того, как мутация «рекурсия не платит за глубину» ВЫЖИЛА.

        Прежние проверки смотрели на ИСХОД (`burnout`) — а он остаётся тем же и без платы за
        глубину: рекурсия всё равно выгорает, только на других основаниях и гораздо глубже.
        Исход совпал, механизм отвалился, тесты промолчали.

        Здесь проверяется сам механизм: каждый уровень дороже предыдущего в разы. При
        линейной цене отношение было бы около единицы.
        """
        def цена(глубина):
            код = ("def f(n):\n    if n <= 0:\n        return 0\n"
                   "    return f(n - 1) + 1\nf(%d)" % глубина)
            r = прогон(код, 2 * 10 ** 9)
            self.assertTrue(r.ok, "глубина %d не прошла" % глубина)
            return 2 * 10 ** 9 - r.serotonin_remaining

        за_10 = цена(10)
        за_14 = цена(14)
        # ⚠ Четыре уровня экспоненты — рост в разы. Со снятой платой замерено 680 → 848,
        # то есть в 1.2 раза; с платой — 74 547 → 2 836 005, в 38 раз.
        self.assertGreater(за_14, за_10 * 8,
                           "цена растёт линейно (%d → %d): плата за глубину не работает"
                           % (за_10, за_14))

    def test_глубокая_рекурсия_умирает_НАШИМ_учётом(self):
        """⚠ Отличает выгорание от питоновского стека — а это разные вещи.

        Со снятой платой за глубину 200 уровней ВСЁ РАВНО дают отказ: срабатывает
        питоновский предел рекурсии. Исход похож, причина другая, и первая версия мутации
        именно поэтому выживала.

        Здесь проверяется, что запас израсходован НАШИМ учётом: остаток должен быть исчерпан,
        а не остаться нетронутым при отказе по стеку.
        """
        код = "def f(n):\n    if n <= 0:\n        return 0\n    return f(n - 1) + 1\nf(200)"
        r = прогон(код, ДЕФОЛТ)
        self.assertFalse(r.ok)
        # ⚠ Наш учёт съедает запас; питоновский стек оборвал бы прогон, оставив его почти
        # целым.
        потрачено = ДЕФОЛТ - r.serotonin_remaining
        self.assertGreater(потрачено, ДЕФОЛТ // 2,
                           "отказ пришёл, но запас почти цел (%d из %d): значит сработал "
                           "питоновский стек, а не наш учёт" % (потрачено, ДЕФОЛТ))

    def test_неглубокая_рекурсия_проходит(self):
        # ⚠ Глубина взята ВПЛОТНУЮ к замеренному порогу (20 при плоском теле), а не с
        # запасом: тест с запасом переживёт добавление кадров при рефакторинге и промолчит.
        код = "def f(n):\n    if n <= 0:\n        return 0\n    return f(n - 1) + 1\nf(18)"
        r = прогон(код, ДЕФОЛТ)
        self.assertTrue(r.ok, "18 уровней должны проходить: %s"
                        % (r.error.message if r.error else ""))
        self.assertEqual(r.value, 18)


class Печать(unittest.TestCase):
    """Пункт 10 приёмки и цена."""

    def test_печать_попадает_в_результат(self):
        r = прогон('print("шаг 1")\nprint("шаг 2")\n7')
        self.assertEqual(r.value, 7)
        self.assertEqual(r.output, ["шаг 1\n", "шаг 2\n"])

    def test_отдаётся_ПРИ_СБОЕ(self):
        # ⚠ Печать до точки падения показывает, ГДЕ сломалось, и именно тогда она нужнее
        # всего.
        r = прогон('print("до сбоя")\n1 / 0')
        self.assertFalse(r.ok)
        self.assertEqual(r.output, ["до сбоя\n"])

    def test_sep_и_end(self):
        r = прогон("print('a', 'b', sep='-', end='!')\n1")
        self.assertEqual(r.output, ["a-b!"])

    def test_несколько_значений(self):
        self.assertEqual(прогон("print(1, 'два', [3])\n1").output, ["1 два [3]\n"])

    def test_чужие_именованные_отвергаются(self):
        r = прогон("print('a', file=1)\n1")
        self.assertFalse(r.ok)
        self.assertIn("invalid keyword argument for print()", r.error.message)

    def test_печать_ПЛАТИТ(self):
        пустой = прогон("1", ДЕФОЛТ).serotonin_remaining
        с_печатью = прогон("print('x')\n1", ДЕФОЛТ).serotonin_remaining
        self.assertLess(с_печатью, пустой)

    def test_цена_НАКОПИТЕЛЬНАЯ(self):
        """⚠ Считается от ОБЩЕГО объёма за прогон, а не за вызов.

        Иначе миллион вызовов по одному символу обошёлся бы как один вызов на миллион, хотя
        первое — поток, а второе разовая операция.

        ⚠ **Мерить надо на БОЛЬШИХ объёмах, и это не придирка.** Две первые версии теста
        мутацию не ловили:

            100 против 200 коротких строк с допуском 10%   линейная цена укладывалась
            500 против 2000 коротких строк                 рост оказался ровно линейным

        Причина выяснилась замером: при коротких строках цена определяется ЧИСЛОМ ВЫЗОВОВ, а
        не объёмом — фиксированная часть (сам вызов, превращение в текст) перевешивает
        накопительную. Замерено: 500→1000→2000→4000 строк дают 10540→21058→42135→84436, то
        есть строго вдвое.

        Накопительность проявляется на сотнях килобайт: 100→200→400→800 КБ дают рост в 2.05,
        2.09, 2.17 раза. Сверхлинейно — значит механизм работает.
        """
        def цена(кусков):
            код = ("i = 0\nwhile i < %d:\n    print('x' * 10000)\n    i = i + 1\ni"
                   % кусков)
            r = прогон(код, 2 * 10 ** 9)
            self.assertTrue(r.ok, "прогон на %d кусков не прошёл" % кусков)
            return 2 * 10 ** 9 - r.serotonin_remaining

        за_20 = цена(20)          # 200 КБ
        за_80 = цена(80)          # 800 КБ, вчетверо больше
        # При линейной цене было бы ровно вчетверо. Накопительная даёт заметно больше.
        self.assertGreater(за_80, за_20 * 4.2,
                           "печать дорожает линейно (%d → %d при росте объёма вчетверо): "
                           "накопительная цена не работает" % (за_20, за_80))

    def test_один_кусок_ограничен(self):
        r = прогон("print('x' * 100000)\n1")
        self.assertFalse(r.ok)
        self.assertIn("too large", r.error.message)

    def test_печать_внутри_функции(self):
        r = прогон('def f():\n    print("из функции")\n    return 1\nf()')
        self.assertTrue(r.ok, r.error.message if r.error else "")
        self.assertEqual(r.output, ["из функции\n"])

    def test_печать_из_exec(self):
        # Непроверенное место у соседей: печать через вложенный код.
        r = прогон('exec("print(\'из exec\')")\n1')
        self.assertTrue(r.ok, r.error.message if r.error else "")
        self.assertEqual(r.output, ["из exec\n"])


class КадрыПотока(unittest.TestCase):
    """⚠ Рамки — условие, а не пожелание: stderr занят диагностикой воркера."""

    def test_длина_в_БАЙТАХ(self):
        # Кириллица в utf-8 занимает по два байта; отрезав по символам, разорвёшь кадр.
        from typhon_heavy.output_stream import оформить_кадр
        данные = "ЩЁ".encode("utf-8")
        кадр = оформить_кадр(данные)
        self.assertEqual(len(данные), 4)
        self.assertIn(b"00000004", кадр)

    def test_разбор_отделяет_печать_от_диагностики(self):
        from typhon_heavy.output_stream import оформить_кадр, разобрать_поток
        поток = (b"worker warning\n" + оформить_кадр(b"print one")
                 + b"more diagnostics" + оформить_кадр(b"print two"))
        печать, диагностика = разобрать_поток(поток)
        self.assertEqual(печать, [b"print one", b"print two"])
        self.assertIn(b"worker warning", диагностика)
        self.assertIn(b"more diagnostics", диагностика)

    def test_скрипт_напечатал_САМ_МАРКЕР(self):
        # ⚠ Читатель берёт ровно заявленное число байт и содержимое НЕ разбирает. Именно
        # поэтому длина, а не разделитель: разделитель подделывается, длина нет.
        from typhon_heavy.output_stream import оформить_кадр, разобрать_поток
        коварное = b"\x1eTYPO0000FFFF\x1efake"
        печать, _ = разобрать_поток(оформить_кадр(коварное))
        self.assertEqual(печать, [коварное])

    def test_обрезанный_кадр_уходит_в_диагностику(self):
        # Процесс убили посреди записи: гадать, что там было, — значит выдумывать вывод.
        from typhon_heavy.output_stream import оформить_кадр, разобрать_поток
        целый = оформить_кадр(b"x" * 100)
        печать, диагностика = разобрать_поток(целый[:30])
        self.assertEqual(печать, [])
        self.assertTrue(диагностика)


class ВозвратОбъектовПакетов(unittest.TestCase):
    """Пункт 3 ТЗ."""

    @classmethod
    def setUpClass(cls):
        typhon_heavy.allow_facade_directory(_ФАСАДЫ)

    def прогнать(self, код, тип="Картинка", имя="img"):
        return typhon_heavy.run(код, 5 * 10 ** 6,
                                values=[typhon_heavy.create(тип, as_=имя)],
                                facade_module=[ОБРАЗЕЦ],
                                DANGER_run_in_current_process=True)

    def test_объект_с_разрешением_выходит_СНИМКОМ(self):
        # ⚠ Наружу отдаются ДАННЫЕ, а не объект: сам объект живёт в воркере и умрёт вместе с
        # ним, оставив у хоста ссылку на пустоту.
        r = self.прогнать("img")
        self.assertTrue(r.ok, r.error.message if r.error else "")
        self.assertEqual(r.value, (b"PNGDATA", "image/png", "png"))

    def test_в_кортеже(self):
        r = self.прогнать('(img, "мета")')
        self.assertEqual(r.value, ((b"PNGDATA", "image/png", "png"), "мета"))

    def test_в_списке(self):
        r = self.прогнать("[img, img]")
        self.assertEqual(len(r.value), 2)
        self.assertEqual(r.value[0], (b"PNGDATA", "image/png", "png"))

    def test_БЕЗ_разрешения_отказ(self):
        # Умолчание закрытое: разрешение даёт ТИП, а не хост — только автор пакета знает,
        # переживёт ли объект границу процессов.
        r = self.прогнать("п", тип="Полоса", имя="п")
        self.assertFalse(r.ok)
        # ⚠ Совет про TYPHON_RETURNABLE адресован автору фасада → в debug, не агенту.
        self.assertIn("cannot be returned", r.error.message)
        self.assertIn("TYPHON_RETURNABLE", r.error.debug)

    def test_голые_байты_и_кортежи_как_раньше(self):
        # Проверка на регрессию: работало до правки, обязано работать после.
        self.assertEqual(прогон('b"abc"').value, b"abc")
        self.assertEqual(прогон('(b"abc", "png")').value, (b"abc", "png"))
        self.assertEqual(прогон('(b"abc", "image/png", "png")').value,
                         (b"abc", "image/png", "png"))
        self.assertEqual(прогон('[b"a", b"b"]').value, [b"a", b"b"])


if __name__ == "__main__":
    unittest.main()
