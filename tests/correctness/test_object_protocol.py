# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Протокол объекта фасада (0.10.0). ТЗ разделы 3 и 6.

  * семантика как в Python — и «два мира»: тот же фасад в обычном Python (настоящие дандеры)
    и под TyphonHeavy (пометки) даёт одно и то же;
  * регистрация: наследование, решения по дандерам — ПЕРЕБОРОМ таблицы `facade_kit.ПРОТОКОЛ`;
  * растяжка: ни одна строка Typhon не дёргает дандер неявно;
  * учёт: каждый путь протокола платит границу и свой пол, на голодном запасе выгорает —
    образцы ПО КЛЮЧАМ ТАБЛИЦЫ, новая пометка без образца — красный тест;
  * освобождённый объект, чужой фасад, недостижимость STOP/NOT_MINE, кривой возврат.
"""

import os
import unittest

import typhon_heavy
from typhon_heavy import api
from typhon_heavy import facade_kit as kit
from typhon_heavy.errors import ErrorKind, TyphonError
from typhon_heavy.values import DANGER_facade as F
from typhon_heavy.values import DANGER_calls as calls
from typhon_heavy.values import DANGER_protocol as protocol

КОРЕНЬ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ФАСАДЫ = os.path.join(КОРЕНЬ, "tests_unknown")
ПРОТОКОЛ = os.path.join(ФАСАДЫ, "_protocol_facade.py")
РАСТЯЖКА = os.path.join(ФАСАДЫ, "_tripwire_facade.py")
ЭХО = os.path.join(ФАСАДЫ, "_echo_facade.py")
ЗАПАС = 10 ** 7


def setUpModule():
    typhon_heavy.allow_facade_directory(ФАСАДЫ)


def прогон(код, запас=ЗАПАС, модули=(ПРОТОКОЛ,), ещё=()):
    значения = [typhon_heavy.create("Отрезок", as_="seg"), typhon_heavy.create("Лента", as_="tape"),
                typhon_heavy.create("Немой", as_="mute")] + list(ещё)
    return typhon_heavy.run(код, запас, values=значения, facade_module=list(модули),
                            DANGER_run_in_current_process=True)


def значение(код):
    r = прогон(код)
    if not r.ok:
        raise AssertionError("%s: %s (%s)" % (код, r.error.message, r.error.debug))
    return r.value


class Семантика(unittest.TestCase):

    def test_индекс_срез_кортеж_срезов(self):
        self.assertEqual(значение("s = seg.make([1, 2, 3])\n[s[0], s[-1], str(s[1:]), s[0:2, 1]]"),
                         [1, 3, "Segment(2)", "slice(0,2,None);1"])

    def test_запись_и_удаление(self):
        self.assertEqual(значение("s = seg.make([1, 2, 3])\ns[0] = 9\ns[1:3] = [7]\ndel s[0]\n"
                                  "repr(s)"), "<Segment [7]>")

    def test_del_атрибута_через_пометку(self):
        self.assertIsNone(значение("s = seg.make([])\ns.set_tag('a', 1)\ndel s.a\ns.tag('a')"))

    def test_длина_членство_перебор(self):
        self.assertEqual(значение("s = seg.make([4, 5])\n[len(s), 5 in s, 6 in s, list(s), "
                                  "[x * 2 for x in s], sum(s)]"),
                         [2, True, False, [4, 5], [8, 10], 9])

    def test_операторы_и_отражённые_и_sum(self):
        self.assertEqual(значение("a = seg.make([1]); b = seg.make([2, 3])\n"
                                  "[repr(a + b), repr(a + 5), repr(5 + a), repr(sum([a, b])), "
                                  "repr(a * 2), repr(-b), repr(abs(-b))]"),
                         ["<Segment [1, 2, 3]>", "<Segment [6]>", "<Segment [6]>",
                          "<Segment [1, 2, 3]>", "<Segment [1, 1]>", "<Segment [-2, -3]>",
                          "<Segment [2, 3]>"])

    def test_составное_присваивание(self):
        self.assertEqual(значение("a = seg.make([1])\na += seg.make([2])\na[0] += 10\nrepr(a)"),
                         "<Segment [11, 2]>")

    def test_augmented_facade_precedence(self):
        self.assertEqual(значение("n = 2\nn += seg.make([3])\nn *= 2\nrepr(n)"),
                         "<Segment [5, 5]>")
        # A segment is iterable. List += must still consult the reflected operator,
        # while dictionary |= explicitly accepts a source of key/value pairs.
        for op in ('+', '*'):
            with self.subTest(op=op):
                result = прогон(f"items = []\nitems {op}= seg.make([1, 2])")
                self.assertEqual(result.error.kind, ErrorKind.TYPE)
                self.assertIn(f"unsupported operand type(s) for {op}", result.error.message)
        self.assertEqual(значение("d = {}\nd |= seg.make([(1, 2)])\nd"), {1: 2})

    def test_augmented_index_uses_original_value_and_receiver(self):
        self.assertEqual(значение("""a = seg.make([2])
events = []
def obj(): events.append('obj'); return a
def key(): events.append('key'); return 0
def rhs():
    events.append('rhs')
    a[0] = 100
    return 4
obj()[key()] *= rhs()
[a[0], events]"""), [8, ['obj', 'key', 'rhs']])

    def test_dictionary_update_iterates_a_declared_facade_pair(self):
        self.assertEqual(значение("d = {}\nd |= [seg.make([2, 5])]\nd[2]"), 5)

    def test_nested_protocol_key_pays_before_unwrapping(self):
        key = slice(None)
        for _ in range(25):
            key = (key,)
        with self.assertRaises(TyphonError) as stop:
            protocol._для_фасада(typhon_heavy.serotonin.Serotonin(65), None, None, key, None)
        self.assertEqual(stop.exception.kind, ErrorKind.BURNOUT)

    def test_matrix_operator_uses_facade_protocol(self):
        self.assertEqual(значение("a = seg.make([1, 2])\n[a @ 2 * 3, 3 @ a, a @ 2 @ a]"),
                         [66, (3, 2), (22, 2)])

    def test_facade_binding_checks_unpacked_arguments_before_call(self):
        result = прогон('a = seg.make([1])\n'
                        'try: a.set_tag("key", **{"имя": "other", "значение": 7})\n'
                        'except TypeError as error: print(error)\n'
                        '[a.tag("key"), a.tag("other")]')
        self.assertTrue(result.ok, result.error)
        self.assertEqual(result.value, [None, None])
        self.assertIn("multiple values", "".join(result.output))

    def test_сравнения(self):
        self.assertEqual(значение("a = seg.make([1]); b = seg.make([1]); c = seg.make([1, 2])\n"
                                  "[a == b, a != b, a == a, a < c, c > a, a == 1, a != 1, "
                                  "a in [c, b], [c, b].index(b)]"),
                         [True, False, True, True, True, False, True, True, 1])

    def test_sorted_и_min_через_меньше(self):
        self.assertEqual(значение("x = [seg.make([1, 2, 3]), seg.make([1]), seg.make([1, 2])]\n"
                                  "[[len(s) for s in sorted(x)], len(min(x)), len(max(x))]"),
                         [[1, 2, 3], 1, 3])

    def test_текст_и_числа_и_истинность(self):
        self.assertEqual(значение("a = seg.make([1, -3])\n[str(a), repr(a), f'{a}|{a!r}', "
                                  "str([a]), int(a), float(a), bool(a), bool(seg.make([]))]"),
                         ["Segment(2)", "<Segment [1, -3]>", "Segment(2)|<Segment [1, -3]>",
                          "[<Segment [1, -3]>]", -2, -1.0, True, False])

    def test_поток_и_вложенный_перебор(self):
        self.assertEqual(значение("t = tape.make(3)\n[[x for x in t] for y in t]"),
                         [[0, 1, 2]] * 3)
        self.assertEqual(значение("t = tape.make(5)\nr = []\nfor x in t:\n    if x == 2: break\n"
                                  "    r.append(x)\n[r, sum(t), bool(tape.make(0))]"),
                         [[0, 1], 10, False])

    def test_без_пометок_нынешние_отказы(self):
        for код, текст in [
            ("mute.make()[0]", "'Немой' object is not subscriptable"),
            ("m = mute.make()\nm[0] = 1", "'Немой' object does not support item assignment"),
            ("m = mute.make()\ndel m[0]", "'Немой' object doesn't support item deletion"),
            ("len(mute.make())", "object of type 'Немой' has no len()"),
            ("for x in mute.make(): 1", "'Немой' object is not iterable"),
            ("1 in mute.make()", "argument of type 'Немой' is not iterable"),
            ("mute.make() + 1", "unsupported operand type(s) for +: 'Немой' and 'int'"),
            ("-mute.make()", "bad operand type for unary -: 'Немой'"),
            ("m = mute.make()\nm < m", "'<' not supported between instances of 'Немой' and"),
            ("int(mute.make())", "int() argument must be"),
        ]:
            with self.subTest(код=код):
                r = прогон(код)
                self.assertEqual(r.error.kind, ErrorKind.TYPE, r.error.message)
                self.assertIn(текст, r.error.message)
        self.assertEqual(значение("m = mute.make()\n[bool(m), str(m), m == m, m == mute.make()]"),
                         [True, "<Немой>", True, False])

    def test_срез_у_значений_языка_как_было(self):
        for код, текст in [("a = (1,)\na[0:1] = [2]", "does not support item assignment"),
                           ("[1, 2][0:1, 1]", "list indices must be integers or slices, not tuple"),
                           ("{1: 2}[0:1, 1]", "unhashable type: 'slice'")]:
            with self.subTest(код=код):
                self.assertIn(текст, прогон(код).error.message)

    def test_STOP_и_NOT_MINE_недостижимы_из_языка(self):
        for имя in ("STOP", "NOT_MINE", "NotImplemented", "facade_kit"):
            with self.subTest(имя=имя):
                r = прогон(имя)
                self.assertFalse(r.ok)
                self.assertIn(r.error.kind, (ErrorKind.NAME, ErrorKind.PYTHON_MISMATCH))

    @classmethod
    def tearDownClass(cls):
        api._shutdown()


class ДваМира(unittest.TestCase):
    """Тот же класс фасада в обычном Python — через настоящие дандеры."""

    def test_одно_поведение(self):
        значение("1")                                       # фасад загружен
        Отрезок = api._TYPE_REGISTRY.class_of("Отрезок")

        class Среда(object):
            organism = kit.Organism()

        def seg(данные):
            s = Отрезок(Среда())
            s._д = list(данные)
            return s
        a, b = seg([1]), seg([2, 3])
        питон = [repr(a + b), repr(5 + a), repr(sum([a, b])), len(b), 3 in b, list(b),
                 a == seg([1]), a < b, str(a), int(b), repr(b[0:1])]
        язык = значение("a = seg.make([1]); b = seg.make([2, 3])\n"
                        "[repr(a + b), repr(5 + a), repr(sum([a, b])), len(b), 3 in b, list(b), "
                        "a == seg.make([1]), a < b, str(a), int(b), repr(b[0:1])]")
        self.assertEqual(язык, питон)


def _реестр():
    return F.TypeRegistry()


def _класс(члены, базы=(typhon_heavy.TyphonCustomType,), имя="Т"):
    члены = dict(члены)
    члены.setdefault("TYPHON_DESCRIPTION", "A test type for registration rules.")
    члены.setdefault("__module__", __name__)
    return typhon_heavy.typhon_type(type(имя, базы, члены))


def _ф(имя="m"):
    def ф(self, *a):
        self.milieu.organism.stress(1)
    ф.__name__ = имя
    return ф


def _регистрация(cls):
    _реестр().register([cls], description="Test: registration rules for the protocol.")


class Регистрация(unittest.TestCase):
    """Перебором таблицы, а не списком в тесте."""

    def отказ(self, cls, текст=None):
        with self.assertRaises(TyphonError) as к:
            _регистрация(cls)
        if текст:
            self.assertIn(текст, к.exception.message)

    def test_каждый_дандер_протокола_требует_решения(self):
        for дандер in sorted(kit.ДАНДЕРЫ_ПРОТОКОЛА):
            with self.subTest(дандер=дандер):
                self.отказ(_класс({дандер: _ф(дандер)}), дандер)

    def test_каждый_дандер_законен_с_пометкой_и_с_исключением(self):
        for п in kit.ПРОТОКОЛ:
            for дандер in п.дандеры:
                with self.subTest(дандер=дандер, пометка=п.ключ):
                    ф = _ф(дандер)
                    ф.__dict__[kit.PROTOCOL_ATTR] = (п.ключ,)
                    _регистрация(_класс({дандер: ф}))
                    _регистрация(_класс({дандер: kit.typhon_exclude(_ф(дандер))}))

    def test_with_дандеры_законны_при_освобождении(self):
        закрыть = typhon_heavy.typhon_visible("Release the object for this test.")(
            typhon_heavy.typhon_release(_ф("close")))
        закрыть.__annotations__ = {"return": None}
        _регистрация(_класс({"__enter__": _ф("__enter__"), "__exit__": _ф("__exit__"),
                             "close": закрыть}))
        self.отказ(_класс({"__exit__": _ф("__exit__")}), "__exit__")

    def test_обе_пометки_отказ(self):
        ф = kit.typhon_exclude(kit.typhon_len(_ф("__len__")))
        self.отказ(_класс({"__len__": ф}), "противоречие")

    def test_исключение_не_на_дандере_протокола_отказ(self):
        self.отказ(_класс({"helper": kit.typhon_exclude(_ф("helper"))}), "исключать нечего")
        self.отказ(_класс({"__imatmul__": kit.typhon_exclude(_ф("__imatmul__"))}),
                   "исключать нечего")

    def test_unmarked_matmul_requires_facade_author_decision(self):
        self.отказ(_класс({"__matmul__": _ф("__matmul__")}), "без пометки")

    def test_одна_пометка_на_двух_методах_отказ(self):
        self.отказ(_класс({"a": kit.typhon_len(_ф("a")), "b": kit.typhon_len(_ф("b"))}),
                   "на двух методах")

    def test_псевдоним_того_же_метода_законен(self):
        ф = kit.typhon_repr(_ф("__repr__"))
        _регистрация(_класс({"__repr__": ф, "__str__": ф}))

    def test_запрещённые_дандеры(self):
        for дандер in sorted(kit.ЗАПРЕЩЁННЫЕ_ДАНДЕРЫ):
            with self.subTest(дандер=дандер):
                self.отказ(_класс({дандер: _ф(дандер)}), дандер)
                # `__init_subclass__` у примеси сработал бы уже при создании класса — потому
                # он и запрещён; для проверки регистрации он ничего не делает.
                тело = (classmethod(lambda cls, **к: None) if дандер == "__init_subclass__"
                        else _ф(дандер))
                примесь = type("Примесь", (object,), {дандер: тело, "__module__": __name__})
                self.отказ(_класс({}, базы=(примесь, typhon_heavy.TyphonCustomType)), дандер)

    def test_наследование_от_чужого_и_встроенных_отказ(self):
        import fractions
        for база in (dict, list, str, fractions.Fraction):
            with self.subTest(база=база.__name__):
                with self.assertRaises((TyphonError, TypeError)):
                    _регистрация(_класс({}, базы=(база,)))
        чужая = type("Чужая", (object,), {"__module__": "some.library"})
        self.отказ(_класс({}, базы=(чужая, typhon_heavy.TyphonCustomType)), "ЗАПРЕЩЕНО")

    def test_примесь_из_того_же_модуля_законна(self):
        примесь = type("Своя", (object,), {"__module__": __name__,
                                           "__len__": kit.typhon_len(_ф("__len__"))})
        _регистрация(_класс({}, базы=(примесь, typhon_heavy.TyphonCustomType)))

    def test_метакласс_отказ(self):
        class Мета(type):
            pass
        cls = Мета("Т", (typhon_heavy.TyphonCustomType,),
                   {"TYPHON_DESCRIPTION": "A test type for registration rules.",
                    "__module__": __name__})
        self.отказ(typhon_heavy.typhon_type(cls), "метакласс")

    def test_пометки_только_на_функции(self):
        with self.assertRaises(kit.FacadeError):
            kit.typhon_len(staticmethod(lambda: 1))
        with self.assertRaises(kit.FacadeError):
            kit.typhon_operator("?")
        with self.assertRaises(kit.FacadeError):
            kit.typhon_compare("<>")

    def test_константы(self):
        self.assertIs(kit.NOT_MINE, NotImplemented)
        self.assertIs(type(kit.STOP)(), kit.STOP)


class Растяжка(unittest.TestCase):
    """Закалка: ни одна строка Typhon не зовёт дандер объекта фасада неявно."""

    ЖИЗНЬ = ("o = trip.other()\np = o.same()\nn = o.size\no.size = 5\n"
             "print(o, [o, p], {'k': o})\ns = str(o) + repr(o) + f'{o}{o!r}'\n"
             "e = [o == o, o == p, o != p, o is p, o in [p, o], [o, p].index(o), [o].count(o), "
             "bool(o), not o, o == 1]\nif o: pass\nd = {1: o}\nl = [o]; l.remove(o)\n"
             "x = o.take([o, o])\nwith o.other() as w:\n    w.size\ntype(o)\n"
             "isinstance(o, type(o))\nid(o)\nq = trip.other()\nq.close()\nstr(q)\nq == q\n"
             "[trip, o]")

    def прогон(self, код, тип="Растяжка", имя="trip"):
        r = typhon_heavy.run(код, ЗАПАС, values=[typhon_heavy.create(тип, as_=имя)],
                             facade_module=РАСТЯЖКА, DANGER_run_in_current_process=True)
        журнал = api._TYPE_REGISTRY.class_of(тип).ЖУРНАЛ
        вызваны = list(журнал)
        del журнал[:]
        return r, вызваны

    def test_жизненный_цикл_не_зовёт_ни_одного_дандера(self):
        r, вызваны = self.прогон(self.ЖИЗНЬ)
        self.assertTrue(r.ok, r.error and (r.error.message, r.error.debug))
        self.assertEqual(r.value, [{"size": 1}, {"size": 5}])
        self.assertEqual(вызваны, [])

    def test_отказы_и_ошибки_не_зовут_дандеров(self):
        for код in ("trip.fail()", "len(trip)", "trip[0]", "for x in trip: 1", "trip + 1",
                    "1 + trip", "-trip", "abs(trip)", "int(trip)", "float(trip)", "trip < trip",
                    "1 in trip", "hash(trip)", "sorted([trip, trip.other()])", "{trip}",
                    "del trip[0]", "del trip.size", "trip()", "~trip", "trip[0] = 1",
                    "trip.nope", "trip.size()", "trip.other"):
            with self.subTest(код=код):
                r, вызваны = self.прогон(код)
                self.assertFalse(r.ok)
                self.assertEqual(вызваны, [])

    def test_помеченные_зовутся_только_по_пометке(self):
        помеченные = set()
        for п in kit.ПРОТОКОЛ:
            помеченные.update(п.дандеры)
        r, вызваны = self.прогон(self.ЖИЗНЬ.replace("trip", "marked"), "Помеченная", "marked")
        self.assertTrue(set(вызваны) <= помеченные, вызваны)
        # `with` идёт через освобождение, а не через __enter__/__exit__.
        self.assertNotIn("__enter__", вызваны)
        self.assertNotIn("__exit__", вызваны)

    def test_with_не_спрашивает_истинность(self):
        # `with` проверяет живость у реестра, а не через `@typhon_bool` объекта.
        r, вызваны = self.прогон("with marked:\n    1", "Помеченная", "marked")
        self.assertTrue(r.ok, r.error and r.error.message)
        self.assertEqual(вызваны, [])

    @classmethod
    def tearDownClass(cls):
        api._shutdown()


# ─────────────── учёт: образец на КАЖДЫЙ ключ таблицы ───────────────
#
# Код над `marked` (тип «Помеченная», у которого помечен каждый дандер протокола). Новая
# пометка в таблице без образца здесь — красный тест (`test_образец_на_каждую_пометку`).

_ОБРАЗЦЫ = {
    ("getitem",): "marked[0]", ("setitem",): "marked[0] = 1", ("delitem",): "del marked[0]",
    ("iter",): "for x in marked: 1", ("len",): "len(marked)", ("contains",): "1 in marked",
    ("bool",): "bool(marked)", ("str",): "str(marked)", ("repr",): "repr(marked)",
    ("int",): "int(marked)", ("float",): "float(marked)",
}
_ВНЕ_РАСТЯЖКИ = {
    # Шаг потока и `del obj.name` у «Помеченной» не пометить дандером (у пометок нет своих
    # дандеров или их отдаёт перебор) — их образцы идут на фасаде протокола.
    ("next",): "for x in tape.make(1): 1",
    ("delattr",): "s = seg.make([])\ns.set_tag('a', 1)\ndel s.a",
}
for _п in kit.ПРОТОКОЛ:
    if _п.ключ[0] == "operator":
        _ОБРАЗЦЫ[_п.ключ] = ("marked %s 1" if not _п.ключ[2] else "1 %s marked") % _п.ключ[1]
    elif _п.ключ[0] == "unary":
        _ОБРАЗЦЫ[_п.ключ] = "abs(marked)" if _п.ключ[1] == "abs" else "%smarked" % _п.ключ[1]
    elif _п.ключ[0] == "compare":
        _ОБРАЗЦЫ[_п.ключ] = "marked %s marked.other()" % _п.ключ[1]


class Учёт(unittest.TestCase):

    def test_образец_на_каждую_пометку(self):
        for п in kit.ПРОТОКОЛ:
            with self.subTest(пометка=п.ключ):
                self.assertTrue(п.ключ in _ОБРАЗЦЫ or п.ключ in _ВНЕ_РАСТЯЖКИ)

    def потрачено(self, код, модуль, тип, имя, запас=ЗАПАС):
        r = typhon_heavy.run(код, запас, values=[typhon_heavy.create(тип, as_=имя),
                                                 typhon_heavy.create("Отрезок", as_="seg"),
                                                 typhon_heavy.create("Лента", as_="tape")],
                             facade_module=[модуль, ПРОТОКОЛ],
                             DANGER_run_in_current_process=True)
        return r, запас - r.serotonin_remaining

    def test_каждый_путь_платит_границу_и_пол_и_выгорает_на_голодном(self):
        образцы = dict(_ОБРАЗЦЫ)
        образцы.update(_ВНЕ_РАСТЯЖКИ)
        for ключ, код in sorted(образцы.items(), key=repr):
            with self.subTest(пометка=ключ):
                подготовка = "o = marked.other()\n"
                _, база = self.потрачено(подготовка + "1", РАСТЯЖКА, "Помеченная", "marked")
                r, всего = self.потрачено(подготовка + код, РАСТЯЖКА, "Помеченная", "marked")
                # Падение законно (кривой возврат растяжки у операторов: NOT_MINE с обеих
                # сторон — отказ); главное — путь заплатил до фасада.
                self.assertGreaterEqual(всего - база,
                                        calls.ЦЕНА_ГРАНИЦЫ + protocol.ЦЕНА_НЕЯВНОГО, код)
                голодный, _ = self.потрачено(подготовка + код, РАСТЯЖКА, "Помеченная",
                                             "marked", запас=база + protocol.ЦЕНА_НЕЯВНОГО)
                self.assertFalse(голодный.ok, код)
                self.assertEqual(голодный.error.kind, ErrorKind.BURNOUT, код)

    def test_неявный_дороже_явного_на_свой_пол(self):
        # ⚠ ЧИСЛО ЛИТЕРАЛОМ, а не из `protocol.ЦЕНА_НЕЯВНОГО`: иначе порча самой константы (или
        # снятие платы за границу) сдвигала бы и ожидание, и тест оставался бы зелёным.
        # Пол 140 выведен замером плотности (отчёт 0.10.0);
        # меняете цену — меняете и это число, осознанно.
        #
        # `len(s)` против явного `s.tag("a")` — оба метода фасада платят 1. Явный дороже на
        # поиск члена, аргумент, строку и сверку сигнатуры; неявный — на свой пол 140.
        # Подготовка и проверка аргумента метода теперь оплачены до сборки и связывания.
        def цена(код):
            r = прогон("s = seg.make([1])\n" + код)
            self.assertTrue(r.ok, r.error and r.error.message)
            # Исключаем отдельную предоплату нормализации исходника разной длины.
            return ЗАПАС - r.serotonin_remaining - len(код)
        база = цена("1")
        self.assertEqual((цена("len(s)") - база) - (цена("s.tag('a')") - база), 130)

    def test_неявные_множественные_платят_за_каждый(self):
        def цена(n):
            код = ("x = [marked.other() for i in range(%d)]\no = marked.other()\n" % n)
            _, база = self.потрачено(код + "1", РАСТЯЖКА, "Помеченная", "marked")
            _, всего = self.потрачено(код + "o in x", РАСТЯЖКА, "Помеченная", "marked")
            return всего - база
        self.assertGreater(цена(20) - цена(10),
                           10 * (calls.ЦЕНА_ГРАНИЦЫ + protocol.ЦЕНА_НЕЯВНОГО))

    @classmethod
    def tearDownClass(cls):
        api._shutdown()


class Границы(unittest.TestCase):

    def test_лишние_аргументы_не_закрывают_объект(self):
        self.assertEqual(значение('s = seg.make([1])\n'
                                  'try: s.close(**{"extra": 1})\n'
                                  'except TypeError: size = len(s)\n'
                                  's.close(*[], **{})\ns.close()\nsize'), 1)

    def test_освобождённый_stale_на_каждом_пути(self):
        for код in ("s[0]", "s[0] = 1", "del s[0]", "len(s)", "list(s)", "1 in s", "s + 1",
                    "1 + s", "-s", "abs(s)", "s < seg.make([1])", "s == seg.make([1])",
                    "int(s)", "float(s)", "bool(s)", "del s.a"):
            with self.subTest(код=код):
                r = прогон("s = seg.make([1])\ns.close()\n" + код)
                self.assertFalse(r.ok, код)
                self.assertIn("stale reference", r.error.message)
        # Печать мёртвого — капсула, без фасада; равенство с самим собой — без фасада.
        self.assertEqual(значение("s = seg.make([1])\ns.close()\n[str(s), repr(s), s == s]"),
                         ["<Отрезок>", "<Отрезок>", True])

    def test_чужой_фасад_отказ_до_вызова(self):
        эхо = [typhon_heavy.create("ЭхоГраницы", as_="echo")]
        for код in ("seg.make([1]) + echo", "echo + seg.make([1])", "seg.make([1]) == echo",
                    "s = seg.make([1])\ns[0] = echo", "echo in seg.make([1])",
                    "seg.make([1])[echo]"):
            with self.subTest(код=код):
                r = прогон(код, модули=(ПРОТОКОЛ, ЭХО), ещё=эхо)
                if r.ok:
                    # `==` с чужим: NOT_MINE не возвращается — объект до фасада не дошёл.
                    self.assertIs(r.value, False)
                    continue
                self.assertEqual(r.error.kind, ErrorKind.TYPE, r.error.message)
                self.assertIn("belongs to another package", r.error.message)

    def test_кривой_возврат_ошибка_фасада(self):
        # Растяжка у `bool` отвечает True — законно; а `len` с `-1`, STOP не из `next` —
        # проверяются на уровне диспетчера.
        пометка = kit.ПОМЕТКИ[("len",)]
        for плохое in (-1, True, "3", 1.0, kit.STOP, kit.NOT_MINE):
            with self.subTest(плохое=repr(плохое)):
                with self.assertRaises(TyphonError) as к:
                    protocol._принять(typhon_heavy.serotonin.Serotonin(10 ** 6), None, None,
                                      "Т", "__len__", пометка, плохое, None)
                self.assertEqual(к.exception.kind, ErrorKind.INTERNAL)

    def test_STOP_и_NOT_MINE_не_из_своих_пометок_ошибка_фасада(self):
        from typhon_heavy.serotonin import Serotonin
        for ключ, плохое in ((("getitem",), kit.STOP), (("str",), kit.STOP),
                             (("getitem",), kit.NOT_MINE), (("bool",), 1),
                             (("contains",), "yes"), (("compare", "=="), 0)):
            with self.subTest(ключ=ключ, плохое=repr(плохое)):
                with self.assertRaises(TyphonError) as к:
                    protocol._принять(Serotonin(10 ** 6), None, None, "Т", "m",
                                      kit.ПОМЕТКИ[ключ], плохое, None)
                self.assertEqual(к.exception.kind, ErrorKind.INTERNAL)

    def test_одноимённый_чужой_класс_не_проходит(self):
        # Фасад вернул объект класса с тем же ИМЕНЕМ, что его тип, но другим классом (копия
        # модуля, перезагрузка): белый список и пачка определялись бы по имени — отказ.
        from typhon_heavy.serotonin import Serotonin
        from typhon_heavy.values import DANGER_registry as R
        реестр = F.TypeRegistry()
        свой = _класс({}, имя="Двойник")
        реестр.register([свой], description="Test: a type and its look-alike.")
        чужой = _класс({}, имя="Двойник")

        class Среда(object):
            organism = kit.Organism()
        with self.assertRaises(TyphonError) as к:
            calls.завернуть_возврат(Serotonin(10 ** 6), R.InstanceRegistry(), реестр,
                                    чужой(Среда()))
        self.assertIn("belongs to another package", к.exception.message)
        # Свой — проходит.
        h = calls.завернуть_возврат(Serotonin(10 ** 6), R.InstanceRegistry(), реестр,
                                    свой(Среда()))
        self.assertEqual(h._type_name, "Двойник")

    @classmethod
    def tearDownClass(cls):
        api._shutdown()


if __name__ == "__main__":
    unittest.main()
