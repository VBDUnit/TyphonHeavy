# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Инструкция `del` (0.10.0, флаг запуска `allow_del`, по умолчанию включён).

ТЗ раздел 2. Проверяется:

  * поведение — КАК В PYTHON: каждый пример гоняется и здесь, и настоящим Python, и
    результаты сравниваются (агент ждёт питоновского поведения, и эталон — сам Python);
  * ошибки — виды и тексты Python;
  * цена: пол `ЦЕНА_DEL` за каждую цель, сдвиг хвоста растёт с хвостом, удаление с конца —
    нет; разбор списка с начала по одному кончается ВЫГОРАНИЕМ, а не долгой работой;
  * флаг выключен — прежний отказ побайтно (текст берётся из словаря разбора, а не
    переписан сюда), и промпт без строки `del`;
  * флаг едет через исполнитель (не только в текущем процессе);
  * анализ имён: `del x` — и чтение, и (в функции) локальная.
"""

import unittest

import typhon_heavy
from typhon_heavy import api
from typhon_heavy.errors import ErrorKind
from typhon_heavy.lang import parser as _разбор
from typhon_heavy.values import DANGER_ops as ops

ЗАПАС = 10 ** 7


def прогон(код, **ещё):
    return typhon_heavy.run(код, ЗАПАС, DANGER_run_in_current_process=True, **ещё)


def питоном(код):
    """Значение последнего выражения кода — настоящим Python."""
    строки = код.split("\n")
    пространство = {}
    exec("\n".join(строки[:-1]), пространство)
    return eval(строки[-1], пространство)


# Код — значение последней строки. Одинаково исполнимо и здесь, и в Python.
_КАК_В_PYTHON = [
    "a = [1, 2, 3, 4]\ndel a[1]\na",
    "a = [1, 2, 3, 4]\ndel a[-1]\na",
    "a = [1, 2, 3, 4, 5, 6]\ndel a[1:4]\na",
    "a = [1, 2, 3, 4, 5, 6]\ndel a[1:5:2]\na",
    "a = [1, 2, 3, 4, 5, 6]\ndel a[::-2]\na",
    "a = [1, 2, 3, 4, 5, 6]\ndel a[:]\na",
    "a = [1, 2, 3]\ndel a[10:20]\na",
    "a = [1, 2, 3]\ndel a[-100:1]\na",
    "d = {'x': 1, 'y': 2, 'z': 3}\ndel d['y']\nlist(d.items())",
    "d = {(1, 2): 'a', 3: 'b'}\ndel d[(1, 2)]\nd",
    "x = 1\ny = 2\ndel x, y\n'x' in dir() or 1",
    "a = [[1, 2], [3, 4]]\ndel a[0][1]\na",
    "d = {'k': [1, 2, 3]}\ndel d['k'][0]\nd",
    "a = [1, 2, 3]\nb = a\ndel a\nb",
    "a = [1, 2, 3, 4]\ndel a[0], a[0]\na",
    "x = 1\ny = [5, 6]\ndel (x, y[0])\ny",
    "x = 1\ny = [5, 6]\ndel [x, y[0]]\ny",
    "def f(xs):\n    del xs[0]\n    return xs\nf([1, 2, 3])",
    "def f():\n    v = 5\n    del v\n    return 1\nf()",
    "x = 1\ndef f():\n    global x\n    del x\n    return 0\nf()",
    "a = [1, 2, 3]\ndel a[1],\na",
    "a = [1, 2, 3]\nfor i in range(2):\n    del a[0]\na",
    "d = {i: i for i in range(5)}\nfor k in [0, 2, 4]:\n    del d[k]\nd",
]


class КакВPython(unittest.TestCase):

    def test_значения_совпадают(self):
        for код in _КАК_В_PYTHON:
            with self.subTest(код=код):
                if "dir()" in код:
                    # `dir` у языка нет — проверяем по-другому ниже.
                    continue
                r = прогон(код)
                self.assertTrue(r.ok, r.error and r.error.message)
                self.assertEqual(r.value, питоном(код))

    def test_удалённое_имя_не_определено(self):
        r = прогон("x = 1\ny = 2\ndel x, y\nx")
        self.assertEqual(r.error.kind, ErrorKind.NAME)
        self.assertIn("name 'x' is not defined", r.error.message)

    def test_составное_присваивание_в_функции_пишет_в_кадр(self):
        # Найдено попутно (0.10.0): `x += 1` в функции писал во внешнюю переменную.
        for код in ("x = 100\ndef f():\n    x = 1\n    x += 1\n    return x\n[f(), x]",
                    "x = 100\ndef f():\n    global x\n    x += 1\n    return x\n[f(), x]",
                    "x = 100\ndef f(x):\n    x *= 3\n    return x\n[f(2), x]"):
            with self.subTest(код=код):
                self.assertEqual(прогон(код).value, питоном(код))

    def test_имя_после_del_можно_присвоить_снова(self):
        r = прогон("x = 1\ndel x\nx = 2\nx")
        self.assertEqual(r.value, 2)

    def test_слева_направо_ошибка_оставляет_первые_удалёнными(self):
        # Как в Python: `del a, b` при отсутствующем `b` удалит `a` и упадёт на `b`.
        r = прогон("a = [1]\nc = a\ndel a, b")
        self.assertEqual(r.error.kind, ErrorKind.NAME)
        self.assertIn("'b'", r.error.message)
        питон = {}
        exec("a = [1]", питон)
        with self.assertRaises(NameError):
            exec("del a, b", питон)
        self.assertNotIn("a", питон)

    def test_del_в_exec(self):
        r = прогон("a = [1, 2]\nexec('del a[0]')\na")
        self.assertEqual(r.value, [2])


class Ошибки(unittest.TestCase):

    def ошибка(self, код):
        r = прогон(код)
        self.assertFalse(r.ok, код)
        return r.error

    def test_тексты_python(self):
        for код, вид, текст in [
            ("t = (1, 2)\ndel t[0]", ErrorKind.TYPE, "'tuple' object doesn't support item deletion"),
            ("s = 'ab'\ndel s[0]", ErrorKind.TYPE, "'str' object doesn't support item deletion"),
            ("b = b'ab'\ndel b[0]", ErrorKind.TYPE, "'bytes' object doesn't support item deletion"),
            ("s = {1}\ndel s[0]", ErrorKind.TYPE, "'set' object doesn't support item deletion"),
            ("t = (1, 2)\ndel t[0:1]", ErrorKind.TYPE, "'tuple' object doesn't support item deletion"),
            ("x = 5\ndel x[0]", ErrorKind.TYPE, "'int' object doesn't support item deletion"),
            ("a = [1]\ndel a[5]", ErrorKind.INDEX, "index out of range"),
            ("a = []\ndel a[0]", ErrorKind.INDEX, "index out of range"),
            ("a = [1]\ndel a['x']", ErrorKind.TYPE, "indices must be integers or slices, not str"),
            ("a = [1, 2]\ndel a[1.5:]", ErrorKind.TYPE, "slice indices must be integers or None"),
            ("a = [1, 2]\ndel a[::0]", ErrorKind.VALUE, "slice step cannot be zero"),
            ("d = {}\ndel d['x']", ErrorKind.KEY, "key not found"),
            ("d = {}\ndel d[[1]]", ErrorKind.TYPE, "unhashable type: 'list'"),
            ("del nope", ErrorKind.NAME, "name 'nope' is not defined"),
            ("del 'ab'.upper", ErrorKind.TYPE, "'str' object attribute 'upper' is read-only"),
            ("x = [1]\ndel x._y", ErrorKind.VALUE, "access to private attributes is restricted"),
        ]:
            with self.subTest(код=код):
                e = self.ошибка(код)
                self.assertEqual(e.kind, вид, e.message)
                self.assertIn(текст, e.message)

    def test_локальная_в_функции_как_в_python(self):
        # `del x` в функции делает x ЛОКАЛЬНОЙ, даже если снаружи есть x.
        e = self.ошибка("x = 1\ndef f():\n    del x\nf()")
        self.assertEqual(e.kind, ErrorKind.NAME)
        self.assertIn("referenced before assignment", e.message)
        self.assertIn("global x", e.message)
        with self.assertRaises(UnboundLocalError):
            питоном("x = 1\ndef f():\n    del x\nf()")

    def test_чтение_после_del_в_функции_не_берёт_внешнюю(self):
        код = "x = 1\ndef f():\n    x = 2\n    del x\n    return x\nf()"
        e = self.ошибка(код)
        self.assertEqual(e.kind, ErrorKind.NAME)
        with self.assertRaises(UnboundLocalError):
            питоном(код)

    def test_удалённый_параметр_не_читает_внешнюю(self):
        # Имя только удаляется (не присваивается) в теле: локальным его делает именно `del`.
        код = "x = 1\ndef f(x):\n    del x\n    return x\nf(5)"
        e = self.ошибка(код)
        self.assertEqual(e.kind, ErrorKind.NAME)
        self.assertIn("referenced before assignment", e.message)
        with self.assertRaises(UnboundLocalError):
            питоном(код)

    def test_формы_разбора(self):
        for код, текст in [
            ("del 1", "cannot delete literal"),
            ("del 'a'", "cannot delete literal"),
            ("del f()", "cannot delete function call"),
            ("del a + b", "cannot delete expression"),
            ("del *a", "cannot delete starred"),
            ("del (a, 1)", "cannot delete literal"),
            ("del", "`del` needs a target"),
            ("x = del y", "`del` is a statement"),
        ]:
            with self.subTest(код=код):
                e = self.ошибка(код)
                self.assertEqual(e.kind, ErrorKind.SYNTAX)
                self.assertIn(текст, e.message)

    def test_ошибка_разбора_до_исполнения(self):
        # Отказ формы — до первой инструкции: печать перед ним не случается.
        r = прогон("print('a')\ndel 1")
        self.assertEqual(r.output, [])


class Цена(unittest.TestCase):

    def потрачено(self, код):
        r = прогон(код)
        self.assertTrue(r.ok, r.error and r.error.message)
        return ЗАПАС - r.serotonin_remaining

    def test_пол_за_каждую_цель(self):
        база = self.потрачено("x = 1\ny = 2\nz = 3")
        одна = self.потрачено("x = 1\ny = 2\nz = 3\ndel x")
        две = self.потрачено("x = 1\ny = 2\nz = 3\ndel x, y")
        self.assertGreaterEqual(одна - база, ops.ЦЕНА_DEL)
        self.assertGreaterEqual(две - одна, ops.ЦЕНА_DEL)

    def test_дороже_присваивания(self):
        присв = self.потрачено("x = 1\nx = 2")
        удал = self.потрачено("x = 1\ndel x")
        self.assertGreater(удал - присв, ops.ЦЕНА_DEL // 2)

    def test_сдвиг_хвоста_растёт_с_хвостом(self):
        def цена(n, где):
            построение = self.потрачено("a = [0] * %d" % n)
            return self.потрачено("a = [0] * %d\ndel a[%s]" % (n, где)) - построение
        self.assertGreater(цена(100000, "0") - цена(1000, "0"), 90000)
        # С конца хвоста нет — цена от длины не зависит.
        self.assertEqual(цена(100000, "-1"), цена(1000, "-1"))

    def test_срез_платит_вырезаемое_и_хвост(self):
        def цена(код):
            return self.потрачено("a = [0] * 10000\n" + код) - self.потрачено("a = [0] * 10000")
        хвост = цена("del a[9990:]")
        середина = цена("del a[10:20]")
        self.assertGreater(середина - хвост, 9000)

    def test_разбор_с_начала_умирает_выгоранием(self):
        # ×10 от тяжёлого-честного: квадратичная по работе вещь и по стрессу квадратична.
        # ТЗ 2.3: миллион элементов, наибольший запас, какой везёт транспорт.
        r = typhon_heavy.run("a = [0] * 1000000\nwhile a:\n    del a[0]", 2 ** 32 - 1,
                             DANGER_run_in_current_process=True)
        self.assertFalse(r.ok)
        self.assertEqual(r.error.kind, ErrorKind.BURNOUT)

    def test_pop_insert_remove_платят_тот_же_хвост(self):
        # 0.10.0: сдвиг хвоста платят все пути, а не только `del` (решение пользователя).
        def цена(n, код):
            построение = self.потрачено("a = [0] * %d\na[-1] = 1" % n)
            return self.потрачено("a = [0] * %d\na[-1] = 1\n%s" % (n, код)) - построение
        for код in ("a.pop(0)", "a.insert(0, 5)", "a.remove(0)", "a.insert(-10**6, 5)"):
            with self.subTest(код=код):
                self.assertGreater(цена(100000, код) - цена(1000, код), 90000)
        # С конца хвоста нет: `pop()` от длины не зависит.
        self.assertEqual(цена(100000, "a.pop()"), цена(1000, "a.pop()"))
        self.assertEqual(цена(100000, "a.insert(10**6, 5)"), цена(1000, "a.insert(10**6, 5)"))

    def test_очередь_с_начала_выгорает(self):
        # ⚠ Размер и запас подобраны так, что и ИСПОРЧЕННЫЙ учёт (сдвиг бесплатен) отвечает за
        # секунды: линейная цена 200 тысяч шагов в запас 10⁸ влезает, и тест краснеет сразу,
        # а не висит квадратичной работой до таймаута стенда.
        for код in ("while a:\n    a.pop(0)", "for i in range(200000):\n    a.insert(0, i)"):
            with self.subTest(код=код):
                r = typhon_heavy.run("a = [0] * 200000\n" + код, 10 ** 8,
                                     DANGER_run_in_current_process=True)
                self.assertEqual(r.error.kind, ErrorKind.BURNOUT)

    def test_удаление_имени_не_освобождает_объект(self):
        # Привязка снимается, объект жив: на него смотрит другое имя.
        r = прогон("a = [1, 2]\nb = a\ndel a\nb.append(3)\nb")
        self.assertEqual(r.value, [1, 2, 3])


class Флаг(unittest.TestCase):

    def test_выключен_прежний_отказ_побайтно(self):
        текст, ключ = _разбор._ABSENT_CONSTRUCTS["del"]
        r = прогон("x = 1\ndel x", allow_del=False)
        self.assertEqual(r.error.kind, ErrorKind.PYTHON_MISMATCH)
        self.assertEqual(r.error.mismatch, ключ)
        self.assertEqual(r.error.message, "line 2: " + текст)

    def test_выключен_и_в_exec(self):
        r = прогон("exec('x = 1\\ndel x')", allow_del=False)
        self.assertEqual(r.error.mismatch, "del")

    def test_выключен_слово_del_остаётся_именем(self):
        # Как в 0.9.x: `del = 5` — присваивание, а не отказ.
        r = прогон("del = 5\ndel + 1", allow_del=False)
        self.assertEqual(r.value, 6)

    def test_по_умолчанию_включён(self):
        self.assertTrue(прогон("x = 1\ndel x\n1").ok)

    def test_через_исполнитель(self):
        for флаг, ок in ((True, True), (False, False)):
            with self.subTest(флаг=флаг):
                r = typhon_heavy.run("a = [1, 2]\ndel a[0]\na", ЗАПАС, allow_del=флаг)
                self.assertEqual(r.ok, ок, r.error and r.error.message)
                if ок:
                    self.assertEqual(r.value, [2])

    def test_объект_параметров(self):
        п = typhon_heavy.TyphonHeavyRunParameters(source="x = 1\ndel x", serotonin=ЗАПАС,
                                                    allow_del=False,
                                                    run_in_current_process=True)
        self.assertEqual(typhon_heavy.run(п).error.mismatch, "del")
        self.assertTrue(typhon_heavy.run(п.replace(allow_del=True)).ok)

    def test_не_bool_отвергается(self):
        with self.assertRaises(ValueError):
            прогон("1", allow_del=1)
        with self.assertRaises(ValueError):
            typhon_heavy.TyphonHeavyRunParameters(source="1", serotonin=1, allow_del="yes")

    def test_промпт_по_флагу(self):
        с = typhon_heavy.get_language_prompt()
        без = typhon_heavy.get_language_prompt({"allow_del": False})
        self.assertIn("del xs[i]", с)
        self.assertNotIn("del xs[i]", без)
        self.assertNotIn("{DEL}", с + без)
        п = typhon_heavy.TyphonHeavyRunParameters(serotonin=1, allow_del=False)
        self.assertEqual(typhon_heavy.get_language_prompt(п), без)

    @classmethod
    def tearDownClass(cls):
        api._shutdown()


class Анализ(unittest.TestCase):

    def test_del_имени_читает_и_пишет(self):
        # Как `x += 1`: и чтение, и запись (во `free` не попадает — та же конвенция).
        a = typhon_heavy.analyze("del x", ЗАПАС, DANGER_run_in_current_process=True)
        self.assertIn("x", a.reads)
        self.assertIn("x", a.assigns)

    def test_del_в_функции_локальная(self):
        a = typhon_heavy.analyze("def f():\n    del x\n    return 1\nf()", ЗАПАС,
                                 DANGER_run_in_current_process=True)
        self.assertNotIn("x", a.free)

    def test_del_индекса_читает_контейнер(self):
        a = typhon_heavy.analyze("del d[k]", ЗАПАС, DANGER_run_in_current_process=True)
        self.assertIn("d", a.free)
        self.assertIn("k", a.free)


if __name__ == "__main__":
    unittest.main()
