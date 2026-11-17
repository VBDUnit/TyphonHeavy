# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Имена типов фасадов — как в Python (0.11.0).

Ключ типа в реестре — «фасад/класс»: два фасада с `Font` встают рядом. Модуль Python —
`TYPHON_MODULE` (печать `<module 'PIL.Image'>`, ошибки текстом модуля, имя класса внутреннее).
Полное имя типа — `TYPHON_QUALNAME`. Тип берётся из модуля (`TYPHON_EXPORTS`): `Image.Image`,
`from openpyxl.styles import Font`; голого имени типа нет. Тип с `@typhon_constructor`
вызывается как класс. Промпт — «доступно ровно это», без слов о подмене.
"""

import os
import unittest

import typhon_heavy
from typhon_heavy import api, facade_kit as kit
from typhon_heavy.errors import ErrorKind, TyphonError
from typhon_heavy.values.DANGER_facade import TypeRegistry

КОРЕНЬ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ФАСАДЫ = os.path.join(КОРЕНЬ, "tests_unknown")
ПИЛ = os.path.join(ФАСАДЫ, "_names_pil_facade.py")
ДОК = os.path.join(ФАСАДЫ, "_names_doc_facade.py")
ЗАПАС = 10 ** 8

# Внутренние имена, которые скрипт не должен увидеть нигде: имена классов-модулей и ключи.
ВНУТРЕННИЕ = ("ZqPilModuleMarkerInternal", "ZqStylesModuleMarkerInternal", "Zq",
              "pilnames/", "docnames/")


def модуль_пил():
    return typhon_heavy.create("ZqPilModuleMarkerInternal", as_="Image")


def модуль_док():
    return typhon_heavy.create("ZqStylesModuleMarkerInternal", as_="styles")


class _Прогон(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        typhon_heavy.allow_facade_directory(ФАСАДЫ)

    def прогон(self, код, оба=False, values=None, запас=ЗАПАС):
        if values is None:
            values = [модуль_пил()] + ([модуль_док()] if оба else [])
        return typhon_heavy.run(код, запас, values=values,
                                facade_module=[ПИЛ, ДОК] if оба else [ПИЛ],
                                DANGER_run_in_current_process=True)

    def значение(self, код, **к):
        r = self.прогон(код, **к)
        self.assertTrue(r.ok, r.error and (r.error.message, r.error.debug))
        return r.value

    def отказ(self, код, **к):
        r = self.прогон(код, **к)
        self.assertFalse(r.ok, "прошло: %r" % (r.value,))
        return r.error


class Модуль(_Прогон):

    def test_печать_как_у_модуля_Python(self):
        self.assertEqual(self.значение("str(Image)"), "<module 'PIL.Image'>")
        self.assertEqual(self.значение("repr(Image)"), "<module 'PIL.Image'>")

    def test_type_модуля_module(self):
        self.assertEqual(self.значение("str(type(Image))"), "<class 'module'>")

    def test_разные_модули_разные_типы(self):
        # Расхождение с Python принято: типы модулей — разные сущности.
        self.assertIs(self.значение("type(Image) == type(styles)", оба=True), False)

    def test_нет_атрибута_текст_модуля(self):
        e = self.отказ("Image.nothing")
        self.assertIn("module 'PIL.Image' has no attribute 'nothing'", e.message)
        e = self.отказ("Image.nothing()")
        self.assertIn("module 'PIL.Image' has no attribute 'nothing'", e.message)

    def test_протокол_модуля_тексты_module(self):
        e = self.отказ("Image[0]")
        self.assertIn("'module' object is not subscriptable", e.message)
        e = self.отказ("len(Image)")
        self.assertIn("object of type 'module' has no len()", e.message)


class ПутьКТипу(_Прогон):

    def test_экспорт_это_значение_тип(self):
        self.assertEqual(self.значение("str(Image.Image)"), "<class 'PIL.Image.Image'>")

    def test_isinstance_и_равенство_через_модуль(self):
        self.assertEqual(self.значение(
            "im = Image.new(2, 3)\n"
            "[isinstance(im, Image.Image), type(im) == Image.Image, isinstance(5, Image.Image),"
            " isinstance(im, Image.Font)]"), [True, True, False, False])

    def test_from_import_типа(self):
        self.assertIs(self.значение(
            "from PIL.Image import Image as PilImage\n"
            "im = Image.new(1, 1)\n"
            "type(im) == PilImage"), True)

    def test_type_объекта_полным_именем(self):
        self.assertEqual(self.значение("str(type(Image.new(1, 1)))"),
                         "<class 'PIL.Image.Image'>")
        self.assertEqual(self.значение("str(Image.new(1, 1))"), "<PIL.Image.Image>")

    def test_тип_без_полного_имени_именем_класса(self):
        self.assertEqual(self.значение("str(type(Image.Font('a')))"), "<class 'Font'>")

    def test_голого_имени_типа_НЕТ(self):
        for имя in ("Font", "Cell", "ZqPilModuleMarkerInternal"):
            with self.subTest(имя=имя):
                e = self.отказ(имя, оба=True)
                self.assertIn("name '%s' is not defined" % имя, e.message)
        e = self.отказ("Font(bold=True)", оба=True)
        self.assertIn("name 'Font' is not defined", e.message)

    def test_ошибка_текстом_класса(self):
        e = self.отказ("Image.new(1, 1).nothing")
        self.assertIn("'Image' object has no attribute 'nothing'", e.message)

    def test_тип_уезжает_хозяину_печатным_именем(self):
        self.assertEqual(self.значение("Image.Image"), "typhon_PIL.Image.Image")


class ЛишнийИменованныйАргумент(_Прогон):
    """0.11.1: текст Python ДО вызова фасада, а не «the package has a bug»."""

    def test_тексты_Python(self):
        for код, текст in (
                ("Image.new(1, 1, bad=2)", "new() got an unexpected keyword argument 'bad'"),
                ("Image.new(1, 1).use_font(font=Image.Font(), x=1)",
                 "Image.use_font() got an unexpected keyword argument 'x'"),
                ("Image.Font(nm='a')", "Font.__init__() got an unexpected keyword argument 'nm'")):
            with self.subTest(код=код):
                e = self.отказ(код)
                self.assertIn(текст, e.message)
                self.assertNotIn("bug", e.message)

    def test_верные_имена_проходят(self):
        self.assertEqual(self.значение("Image.new(width=2, height=3).width"), 2)


class Конструктор(_Прогон):

    def test_вызов_типа_из_модуля(self):
        self.assertEqual(self.значение("f = Image.Font('x', size=12)\nf.size"), 12)

    def test_вызов_типа_по_имени_из_import(self):
        self.assertEqual(self.значение(
            "from openpyxl.styles import Font\nf = Font(bold=True)\n[f.bold, Font().bold]",
            оба=True), [True, False])

    def test_вызов_типа_из_переменной_и_в_функции(self):
        self.assertEqual(self.значение(
            "T = Image.Font\n"
            "def f(t):\n"
            "    return t(size=3).size\n"
            "[T(size=2).size, f(T)]"), [2, 3])

    def test_без_конструктора_отказ_текстом_Python(self):
        e = self.отказ("Image.Image()")
        self.assertIn("cannot create 'Image' instances", e.message)
        e = self.отказ("from openpyxl.styles import Cell\nCell()", оба=True)
        self.assertIn("cannot create 'Cell' instances", e.message)

    def test_модуль_и_прочие_значения_не_вызываются(self):
        e = self.отказ("Image()")
        self.assertIn("'module' object is not callable", e.message)
        e = self.отказ("type(Image)()")
        self.assertIn("cannot create 'module' instances", e.message)
        e = self.отказ("x = 5\nx()")
        self.assertIn("'int' object is not callable", e.message)

    def test_отказ_конструктора_доходит_текстом(self):
        r = self.прогон("Image.Font('x', size=-1)")
        self.assertFalse(r.ok)
        self.assertIn("size must be a positive int", r.error.message)

    def test_конструктор_платит_цену_нового_объекта(self):
        # N-й объект прогона стоит N — эскалация реестра: двести созданий дороже двух раз по
        # сто на сумму 101..200 − 1..100 = 10 000. Без цены нового номера разница была бы ~0.
        def цена(сколько):
            r = self.прогон("for i in range(%d):\n    Image.Font('x')\n1" % сколько)
            self.assertTrue(r.ok, r.error and r.error.message)
            return ЗАПАС - r.serotonin_remaining
        сто, двести = цена(100), цена(200)
        self.assertGreater(двести - 2 * сто, 5000)

    def test_конструктор_выгорает_до_вызова_фасада(self):
        r = self.прогон("while True:\n    Image.Font('x')", запас=10 ** 6)
        self.assertFalse(r.ok)
        self.assertEqual(r.error.kind, ErrorKind.BURNOUT)


class ДваФасадаСFont(_Прогон):

    def test_в_одном_прогоне_разные_типы(self):
        self.assertEqual(self.значение(
            "from openpyxl.styles import Font\n"
            "a = Font()\nb = Image.Font('x')\n"
            "[str(type(a)), str(type(b)), type(a) == type(b), isinstance(b, Font)]",
            оба=True), ["<class 'Font'>", "<class 'Font'>", False, False])

    def test_объект_одного_не_проходит_в_метод_другого(self):
        e = self.отказ(
            "from openpyxl.styles import Font\n"
            "Image.new(1, 1).use_font(Font())", оба=True)
        self.assertIn("belongs to another package", e.message)
        e = self.отказ("styles.cell().set_font(Image.Font('x'))", оба=True)
        self.assertIn("belongs to another package", e.message)

    def test_свой_проходит(self):
        self.assertEqual(self.значение("Image.new(1, 1).use_font(Image.Font('x', 7))"), 7)

    def test_create_голым_именем_двух_фасадов_ошибка_хоста(self):
        r = typhon_heavy.run("1", ЗАПАС, values=[typhon_heavy.create("Font", as_="f")],
                             facade_module=[ПИЛ, ДОК], DANGER_run_in_current_process=True)
        self.assertFalse(r.ok)
        self.assertEqual(r.error.kind, ErrorKind.HOST_SETUP)

    def test_create_с_фасадом(self):
        r = typhon_heavy.run("[f.size, str(type(f))]", ЗАПАС,
                             values=[typhon_heavy.create("Font", as_="f", facade="pilnames")],
                             facade_module=[ПИЛ, ДОК], DANGER_run_in_current_process=True)
        self.assertTrue(r.ok, r.error and r.error.message)
        self.assertEqual(r.value, [10, "<class 'Font'>"])

    def test_create_проверяет_аргументы(self):
        for плохое in ({"facade": ""}, {"facade": "a/b"}, {"facade": 5}):
            with self.subTest(плохое=плохое):
                with self.assertRaises(ValueError):
                    typhon_heavy.create("Font", as_="f", **плохое)
        with self.assertRaises(ValueError):
            typhon_heavy.create("a/Font", as_="f")

    def test_каталог_именами_классов(self):
        к = typhon_heavy.catalog([ПИЛ, ДОК])
        self.assertEqual(к[ПИЛ]["entries"], {"Image": "ZqPilModuleMarkerInternal"})
        self.assertEqual(sorted(к[ДОК]["types"]), ["Cell", "Font", "ZqStylesModuleMarkerInternal"])


class ВнутреннееИмяНеВидно(_Прогон):
    """Имя класса-модуля и ключ реестра не появляются ни в одном тексте, видимом скрипту.
    Перебор путей ошибок — как растяжка: каждый путь, где в текст идёт имя типа."""

    СКРИПТЫ = (
        "Image.nothing", "Image.nothing()", "Image.nothing = 1", "del Image.x", "Image[0]",
        "Image[0] = 1", "del Image[0]", "len(Image)", "for x in Image:\n    pass",
        "1 in Image", "Image + 1", "1 + Image", "-Image", "abs(Image)", "Image < Image",
        "int(Image)", "float(Image)", "Image()", "Image.new", "Image.itself.nothing",
        "Image.new(1)", "Image.new('a', 'b').nothing", "Image.Image()", "Image.Font(size='x')",
        "Image.Font(bad=1)", "from PIL.Image import nothing", "from PIL.Image import *",
        "import nothing", "type(Image)()", "str(type(Image))", "str(Image)", "repr(Image)",
        "[Image]", "Image.width", "Image.new(1, 1).new", "with Image:\n    pass",
        "hash(Image)", "{Image: 1}", "sorted([Image, Image])", "Image.new(1,1).use_font(5)",
        "Image.new(1,1).use_font(Image)", "Font", "Image.Image", "[Image.itself]",
        "styles.cell().set_font(Image.Font('x'))", "Image.new(1,1).use_font(styles)",
        "f'{Image}'", "'%s' % Image", "Image.itself", "type(Image.itself)",
    )

    def test_ни_в_одном_тексте(self):
        for код in self.СКРИПТЫ:
            with self.subTest(код=код):
                r = self.прогон(код, оба=True)
                текст = r.error.message if r.error else repr(r.value)
                for внутреннее in ВНУТРЕННИЕ:
                    self.assertNotIn(внутреннее, текст)

    def test_промпт_без_внутренних_имён_и_слов_подмены(self):
        from typhon_heavy.values import DANGER_loader as loader
        loader.load_facade_module(ПИЛ)
        loader.load_facade_module(ДОК)
        промпт = typhon_heavy.get_facades_prompt(only=["pilnames", "docnames"])
        # Каталог несёт тот же промпт; и в группах, и точечно — то же правило.
        промпт += "\n" + api._TYPE_REGISTRY.get_members_prompt(["new", "to_svg", "cell"])
        for внутреннее in ВНУТРЕННИЕ:
            self.assertNotIn(внутреннее, промпт)
        for слово in ("real library", "imitates", "not the real", "unlike pil"):
            self.assertNotIn(слово, промпт.lower())
        self.assertIn("`Image` is ready in the script: the module `PIL.Image`", промпт)
        self.assertIn("new(width: int, height: int) -> PIL.Image.Image", промпт)
        self.assertIn("Types in this module: `Image.Image`, `Image.Font`.", промпт)
        self.assertIn("Create one by calling the type: `Image.Font(name: str, size: int)`",
                      промпт)
        self.assertIn("Additionally available:\n  to_svg() -> str", промпт)
        # Член с меткой `+::` не стоит среди обычных.
        обычные = промпт.split("Additionally available:")[0]
        self.assertNotIn("to_svg", обычные)


ОПИСАНИЕ = "T: types built for registration checks."


def _класс(имя, **тело):
    """Тип фасада на лету — для проверок регистрации."""
    тело.setdefault("TYPHON_DESCRIPTION", "A type built for registration checks.")
    тело.setdefault("__init__", lambda self, milieu: None)
    тело.setdefault("__module__", __name__)
    return kit.typhon_type(type(имя, (), тело))


class Регистрация(unittest.TestCase):

    def отказ(self, *классы, текст=None):
        with self.assertRaises(TyphonError) as поймано:
            TypeRegistry().register(list(классы), name="t", description=ОПИСАНИЕ)
        if текст is not None:
            self.assertIn(текст, поймано.exception.message)

    def test_экспорт_чужого_класса(self):
        Чужой = _класс("Чужой")
        М = _класс("М", TYPHON_MODULE="m", TYPHON_EXPORTS={"X": Чужой})
        self.отказ(М, текст="не тип этого фасада")

    def test_экспорт_не_у_модуля(self):
        А = _класс("А")
        Б = _класс("Б", TYPHON_EXPORTS={"А": А})
        self.отказ(А, Б, текст="не модуль")

    def test_экспорт_и_видимый_член_одного_имени(self):
        А = _класс("А")

        @kit.typhon_visible("Clash with an export.")
        def А_член(self) -> int:
            return 1
        М = _класс("М", TYPHON_MODULE="m", TYPHON_EXPORTS={"А": А}, А=А_член)
        self.отказ(А, М, текст="Одно имя — одно значение")

    def test_экспорт_именем_с_подчёркиванием(self):
        А = _класс("А")
        М = _класс("М", TYPHON_MODULE="m", TYPHON_EXPORTS={"_А": А})
        self.отказ(А, М, текст="по правилам имён членов")

    def test_экспорт_модуля(self):
        П = _класс("П", TYPHON_MODULE="m.sub")
        М = _класс("М", TYPHON_MODULE="m", TYPHON_EXPORTS={"sub": П})
        self.отказ(П, М, текст="модуль, а экспортируются типы")

    def test_полное_имя_с_чужим_хвостом(self):
        self.отказ(_класс("А", TYPHON_QUALNAME="x.Б"), текст="последнее звено")

    def test_модуль_и_полное_имя_разом(self):
        self.отказ(_класс("А", TYPHON_MODULE="m", TYPHON_QUALNAME="m.А"), текст="Оставьте одно")

    def test_кривое_имя_модуля(self):
        for плохое in ("", "a..b", "_m", "m_", "a.1b", 5):
            with self.subTest(плохое=плохое):
                self.отказ(_класс("А", TYPHON_MODULE=плохое))

    def test_два_конструктора(self):
        к1 = kit.typhon_constructor(lambda self: None)
        к2 = kit.typhon_constructor(lambda self: None)
        self.отказ(_класс("А", один=к1, два=к2), текст="несколько @typhon_constructor")

    def test_конструктор_видимый(self):
        def к(self) -> None:
            return None
        к = kit.typhon_visible("Visible constructor.")(kit.typhon_constructor(к))
        self.отказ(_класс("А", init=к), текст="и @typhon_visible")

    def test_конструктор_у_модуля(self):
        к = kit.typhon_constructor(lambda self: None)
        self.отказ(_класс("А", TYPHON_MODULE="m", setup=к), текст="модуль не вызывают")

    def test_группа_с_именем_метки_дополнительно(self):
        with self.assertRaises(kit.FacadeError):
            kit.Group("+", "Not allowed.")

    def test_метка_дополнительно_не_группа(self):
        self.assertEqual(kit.разобрать_описание("vector,+::Text."), (("vector",), "Text.", None))
        self.assertTrue(kit.дополнительный_ли("vector,+::Text."))
        self.assertFalse(kit.дополнительный_ли("vector::Text."))

    def test_одноимённые_классы_в_разных_фасадах(self):
        р = TypeRegistry()
        А1 = _класс("Font")
        А2 = _класс("Font")
        р.register([А1], name="one", description=ОПИСАНИЕ)
        р.register([А2], name="two", description=ОПИСАНИЕ)
        self.assertEqual(р.ключ_класса(А1), "one/Font")
        self.assertEqual(р.ключ_класса(А2), "two/Font")
        self.assertIs(р.class_of("two/Font"), А2)

    def test_модуль_не_затеняет_встроенное(self):
        # Имя класса-модуля внутреннее: класс может называться как угодно.
        TypeRegistry().register([_класс("len", TYPHON_MODULE="m")], name="t",
                                description=ОПИСАНИЕ)
        self.отказ(_класс("len"))


if __name__ == "__main__":
    unittest.main()
