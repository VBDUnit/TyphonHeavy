# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Файл скрипта как аргумент метода пакета (0.10.0): жетон `facade_kit.ScriptFileToken`.

ТЗ раздел 5. Проверяется:

  * чтение и запись идут через сам файл скрипта: та же позиция, те же тексты ошибок;
  * только двоичный и открытый; чужой режим — тексты скрипта;
  * жетон живёт ровно вызов: удержанный и использованный позже — отказ;
  * серотонин прогона за байты до чтения; кортизол фасада заряжен ДО чтения (потолок
    памяти — выгорание до чтения), лишнее отпущено;
  * функции `facade_kit` в обычном Python принимают обычный двоичный файл;
  * функции жетона на голодном запасе выгорают.
"""

import io
import os
import shutil
import tempfile
import unittest

import typhon_heavy
from typhon_heavy import api
from typhon_heavy import facade_kit as kit
from typhon_heavy.errors import ErrorKind

КОРЕНЬ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ФАСАДЫ = os.path.join(КОРЕНЬ, "tests_unknown")
ФАСАД = os.path.join(ФАСАДЫ, "_file_token_facade.py")
ЯДРА = os.path.join(КОРЕНЬ, "facades")
ЯДРО = os.path.join(ЯДРА, "realcore.py")
ЗАПАС = 10 ** 7


class Жетон(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        typhon_heavy.allow_facade_directory(ФАСАДЫ)
        typhon_heavy.allow_core_directory(ЯДРА)

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        with open(os.path.join(self.tmp, "a.bin"), "wb") as f:
            f.write(bytes(range(256)) * 40)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def прогон(self, код, запас=ЗАПАС, cortisol_cap=None, в_процессе=True):
        return typhon_heavy.run(код, запас, values=[typhon_heavy.create("Читатель", as_="reader")],
                                facade_module=ФАСАД, core_module=ЯДРО, fs_base=self.tmp,
                                fs_rules=[[self.tmp, "rw"]], script_files=True,
                                cortisol_cap=cortisol_cap,
                                DANGER_run_in_current_process=в_процессе)

    def значение(self, код, **к):
        r = self.прогон(код, **к)
        self.assertTrue(r.ok, r.error and (r.error.message, r.error.debug))
        return r.value

    def test_чтение_той_же_позицией(self):
        for в_процессе in (True, False):
            with self.subTest(в_процессе=в_процессе):
                self.assertEqual(self.значение(
                    "f = open('a.bin', 'rb')\nf.read(10)\n[len(reader.load(f)), f.read()]",
                    в_процессе=в_процессе), [10230, b""])

    def test_запись_через_файл_скрипта(self):
        self.assertEqual(self.значение(
            "f = open('o.bin', 'wb')\nf.write(b'<')\nn = reader.save(f, b'mid')\nf.write(b'>')\n"
            "f.close()\n[n, open('o.bin', 'rb').read()]"), [3, b"<mid>"])

    def test_имя_как_написал_скрипт(self):
        self.assertEqual(self.значение("reader.name(open('a.bin', 'rb'))"), "a.bin")

    def test_отказы(self):
        for код, вид, текст in [
            ("reader.load(open('a.bin'))", ErrorKind.TYPE, "open it with 'rb' or 'wb'"),
            ("f = open('a.bin', 'rb')\nf.close()\nreader.load(f)", None,
             "I/O operation on closed file."),
            ("reader.save(open('a.bin', 'rb'), b'x')", ErrorKind.FILE, "not writable"),
            ("reader.load(open('o.bin', 'wb'))", ErrorKind.FILE, "not readable"),
            ("f = open('a.bin', 'rb')\nreader.keep(f)\nreader.use_kept()", ErrorKind.FACADE,
             "the file can be used only during the call"),
        ]:
            with self.subTest(код=код):
                r = self.прогон(код)
                self.assertFalse(r.ok)
                if вид is not None:
                    self.assertEqual(r.error.kind, вид, r.error.message)
                self.assertIn(текст, r.error.message)

    def test_серотонин_за_байты(self):
        def цена(код):
            r = self.прогон("f = open('a.bin', 'rb')\n" + код)
            return ЗАПАС - r.serotonin_remaining
        self.assertGreater(цена("reader.load(f)") - цена("1"), 10240)

    def test_кортизол_до_чтения(self):
        r = self.прогон("f = open('a.bin', 'rb')\nreader.hold(f, 5000)", cortisol_cap=1000)
        self.assertFalse(r.ok)
        self.assertEqual(r.error.kind, ErrorKind.BURNOUT)
        # Прочитано меньше запрошенного — лишнее отпущено: тот же запрос на коротком файле
        # проходит с потолком в его размер.
        with open(os.path.join(self.tmp, "s.bin"), "wb") as f:
            f.write(b"abc")
        self.assertEqual(self.значение("reader.hold(open('s.bin', 'rb'), 100)\n"
                                       "reader.hold(open('s.bin', 'rb'), 100)",
                                       cortisol_cap=10 ** 6), 3)

    def test_голодный_запас(self):
        for код in ("reader.load(f)", "reader.save(g, b'x')", "reader.name(f)"):
            with self.subTest(код=код):
                подготовка = "f = open('a.bin', 'rb')\ng = open('o.bin', 'wb')\n"
                r0 = self.прогон(подготовка + "1")
                база = ЗАПАС - r0.serotonin_remaining
                r = self.прогон(подготовка + код, запас=база + 30)
                self.assertFalse(r.ok)
                self.assertEqual(r.error.kind, ErrorKind.BURNOUT)

    @classmethod
    def tearDownClass(cls):
        api._shutdown()


class ОбычныйPython(unittest.TestCase):
    """Копия `facade_kit` рядом с фасадом: те же функции над обычным двоичным файлом."""

    def test_функции_над_двоичным_файлом(self):
        f = io.BytesIO(b"hello")
        self.assertTrue(kit.is_script_file(f))
        self.assertEqual(kit.script_file_read(f, 3), b"hel")
        g = io.BytesIO()
        self.assertEqual(kit.script_file_write(g, b"xy"), 2)
        self.assertEqual(g.getvalue(), b"xy")
        self.assertFalse(kit.is_script_file(io.StringIO("x")))
        self.assertFalse(kit.is_script_file(b"bytes"))
        with self.assertRaises(ValueError):
            kit.script_file_read(f, -1)
        with self.assertRaises(TypeError):
            kit.script_file_write(g, "text")

    def test_жетон_непрозрачен(self):
        ж = kit.ScriptFileToken(None)
        with self.assertRaises(AttributeError):
            ж.x = 1
        self.assertEqual(repr(ж), "<script file>")


if __name__ == "__main__":
    unittest.main()
