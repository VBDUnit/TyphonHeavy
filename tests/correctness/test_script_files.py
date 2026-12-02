# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Файлы скрипта (0.9.0, флаг `script_files`): `open`, объект файла, `os`, ошибки, учёт, два мира.

ТЗ «файлы, with, import», разделы 1, 3 и 6. Группы:

  1. Флаг: проверка параметра на всех входах; без флага — тексты отказов как в 0.8.1.
  2. Язык: режимы, кодировки, чтение строками и порциями, запись, закрытый файл, `os`.
  3. Ошибки: вид `file`, текст Python, путь КАК НАПИСАЛ СКРИПТ (раскладки диска в тексте нет).
  4. Обход правил: `..`, симлинк в середине пути, жёсткая ссылка, скрытая папка — из скрипта.
  5. Два мира: прогоны, различающиеся только скрытым, дают побайтно один результат и одну цену.
  6. Учёт: чтение платит по байту ДО чтения; большой файл выгорает по серотонину; предел
     открытых; снос закрывает незакрытое (дескрипторы процесса возвращаются).
"""

import os
import shutil
import tempfile
import unittest

import typhon_heavy
from typhon_heavy import api
from typhon_heavy import TyphonHeavyRunParameters as Параметры
from typhon_heavy.errors import ErrorKind, TyphonError
from typhon_heavy.pool import message

КОРЕНЬ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ЯДРА = os.path.join(КОРЕНЬ, "facades")
ЯДРО = os.path.join(ЯДРА, "realcore.py")
ЗАПАС = 10 ** 7


class _Мир:
    """Временная рабочая папка: `w` (rw) и в ней `secret` (hide_and_deny)."""

    def __init__(self, корень, со_скрытым=True):
        self.w = os.path.join(корень, "w")
        os.makedirs(self.w)
        with open(os.path.join(self.w, "data.csv"), "w", newline="") as f:
            f.write("a,b\r\n1,2\n3,4\r")
        with open(os.path.join(self.w, "bin.dat"), "wb") as f:
            f.write(bytes(range(256)))
        os.makedirs(os.path.join(self.w, "ro"))
        with open(os.path.join(self.w, "ro", "r.txt"), "w") as f:
            f.write("read only")
        os.makedirs(os.path.join(self.w, "secret"))
        if со_скрытым:
            with open(os.path.join(self.w, "secret", "s.txt"), "w") as f:
                f.write("top secret")
            os.makedirs(os.path.join(self.w, "secret", "inner"))
        self.правила = [[self.w, "rw"], [os.path.join(self.w, "ro"), "ro"],
                        [os.path.join(self.w, "secret"), "hide_and_deny"]]

    def прогон(self, код, запас=ЗАПАС, в_процессе=True, **ещё):
        return typhon_heavy.run(код, запас, core_module=ЯДРО, fs_base=self.w,
                                fs_rules=self.правила, script_files=True,
                                DANGER_run_in_current_process=в_процессе, **ещё)


class _База(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        typhon_heavy.allow_core_directory(ЯДРА)

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.мир = _Мир(self.tmp)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def ок(self, код, **ещё):
        r = self.мир.прогон(код, **ещё)
        self.assertTrue(r.ok, r.error and r.error.message)
        return r.value

    def ошибка(self, код, вид=ErrorKind.FILE, **ещё):
        r = self.мир.прогон(код, **ещё)
        self.assertFalse(r.ok, "ожидалась ошибка: %r" % код)
        self.assertEqual(r.error.kind, вид, r.error.message)
        return r.error.message


# ════════════════════════════════ 1. ФЛАГ ════════════════════════════════

class Флаг(_База):

    def test_без_файловой_системы_отказ_хосту(self):
        for вход in (lambda: typhon_heavy.run("1", ЗАПАС, script_files=True),
                     lambda: Параметры(source="1", serotonin=ЗАПАС, script_files=True)):
            with self.assertRaises(ValueError) as cm:
                вход()
            self.assertIn("script_files", str(cm.exception))

    def test_флаг_только_bool(self):
        for плохое in (1, "yes", None, 0):
            with self.subTest(плохое=плохое):
                with self.assertRaises(ValueError):
                    typhon_heavy.run("1", ЗАПАС, core_module=ЯДРО, fs_base=self.мир.w,
                                     fs_rules=self.мир.правила, script_files=плохое)

    def test_кадр_проверяет_тип_флага(self):
        # Приёмник за границей процесса: флаг не bool — нарушение протокола.
        self.assertIn("script_files", message._ИЗВЕСТНЫЕ_ПАРАМЕТРЫ)
        message._проверить_параметры({"script_files": True})
        for плохое in (1, "1", None):
            with self.subTest(плохое=плохое):
                with self.assertRaises(TyphonError) as cm:
                    message._проверить_параметры({"script_files": плохое})
                self.assertEqual(cm.exception.kind, ErrorKind.PROTOCOL_VIOLATION)

    def test_без_флага_прежние_тексты(self):
        """ТЗ 6.6: флаг выключен — отказы побайтно как в 0.8.1."""
        прежние = {
            "open('data.csv')": ("python_mismatch", "line 1: `open` is blocked here."),
            "os": ("name", "line 1: name 'os' is not defined"),
        }
        for код, (вид, начало) in прежние.items():
            with self.subTest(код=код):
                r = typhon_heavy.run(код, ЗАПАС, core_module=ЯДРО, fs_base=self.мир.w,
                                     fs_rules=self.мир.правила,
                                     DANGER_run_in_current_process=True)
                self.assertFalse(r.ok)
                self.assertEqual(r.error.kind, вид)
                self.assertTrue(r.error.message.startswith(начало), r.error.message)

    def test_с_флагом_через_исполнитель(self):
        r = self.мир.прогон("f = open('data.csv')\nx = f.read()\nf.close()\nx",
                            в_процессе=False)
        self.assertTrue(r.ok, r.error and r.error.message)
        self.assertEqual(r.value, "a,b\n1,2\n3,4\n")

    @classmethod
    def tearDownClass(cls):
        api._shutdown()


# ════════════════════════════════ 2. ЯЗЫК ════════════════════════════════

class Язык(_База):

    def test_чтение_текста_универсальные_переводы_строк(self):
        self.assertEqual(self.ок("f = open('data.csv')\nx = f.read()\nf.close()\nx"),
                         "a,b\n1,2\n3,4\n")
        self.assertEqual(self.ок("f = open('data.csv')\n[f.readline(), f.readline(), "
                                 "f.read(2), f.read()]"),
                         ["a,b\n", "1,2\n", "3,", "4\n"])
        self.assertEqual(self.ок("f = open('data.csv')\nf.readlines()"),
                         ["a,b\n", "1,2\n", "3,4\n"])
        self.assertEqual(self.ок("out = []\nfor line in open('data.csv'):\n"
                                 "    out.append(line.strip())\nout"),
                         ["a,b", "1,2", "3,4"])
        self.assertEqual(self.ок("list(open('data.csv'))"), ["a,b\n", "1,2\n", "3,4\n"])

    def test_двоичное_чтение(self):
        self.assertEqual(self.ок("f = open('bin.dat', 'rb')\nb = f.read()\n[len(b), b[:3]]"),
                         [256, b"\x00\x01\x02"])
        self.assertEqual(self.ок("f = open('bin.dat', 'br')\nf.read(5)"), b"\x00\x01\x02\x03\x04")

    def test_запись_дозапись_создание(self):
        self.assertEqual(self.ок(
            "f = open('o.txt', 'w')\nn = f.write('привет\\n')\nf.writelines(['a', 'b'])\n"
            "f.close()\ng = open('o.txt', 'a')\ng.write('!')\ng.close()\n"
            "[n, open('o.txt').read(), open('o.txt', 'rb').read()]"),
            [7, "привет\nab!", "привет\nab!".encode("utf-8")])
        сообщение = self.ошибка("open('data.csv', 'x')")
        self.assertEqual(сообщение,
                         "line 1: FileExistsError: [Errno 17] File exists: 'data.csv'")
        self.assertEqual(self.ок("f = open('new.bin', 'xb')\nf.write(b'\\x00\\xff')"), 2)

    def test_utf8_sig_снимает_метку(self):
        with open(os.path.join(self.мир.w, "excel.csv"), "wb") as f:
            f.write(b"\xef\xbb\xbfx;y\n")
        self.assertEqual(self.ок("open('excel.csv', encoding='utf-8-sig').read()"), "x;y\n")
        self.assertEqual(self.ок("open('excel.csv').read()"), "\ufeffx;y\n")

    def test_режимы_и_кодировки_отказы(self):
        r = self.мир.прогон("open('data.csv', 'r+')")
        self.assertEqual((r.error.kind, r.error.mismatch), ("python_mismatch", "file-mode"))
        self.assertIn("r, w, a, x, rb, wb, ab, xb", r.error.message)
        self.assertIn("invalid mode: 'q'", self.ошибка("open('data.csv', 'q')", ErrorKind.VALUE))
        self.assertIn("unknown encoding: 'cp1251'",
                      self.ошибка("open('data.csv', encoding='cp1251')", ErrorKind.VALUE))
        self.assertIn("binary mode doesn't take an encoding argument",
                      self.ошибка("open('bin.dat', 'rb', encoding='utf-8')", ErrorKind.VALUE))
        self.assertIn("UnicodeDecodeError",
                      self.ошибка("open('bin.dat').read()", ErrorKind.VALUE))

    def test_закрытый_файл_и_свойства(self):
        self.assertEqual(self.ок("f = open('data.csv')\nf.close()\nf.close()\n"
                                 "[f.closed, f.name, f.mode, str(f)]"),
                         [True, "data.csv", "r", "<_io.TextIOWrapper name='data.csv' "
                                                  "mode='r' encoding='utf-8'>"])
        self.assertEqual(self.ошибка("f = open('data.csv')\nf.close()\nf.read()",
                                     ErrorKind.VALUE),
                         "line 3: I/O operation on closed file.")
        self.assertIn("not readable", self.ошибка("open('z.txt', 'w').read()"))
        self.assertIn("not writable", self.ошибка("open('data.csv').write('x')"))

    def test_тип_файла_как_в_python(self):
        self.assertEqual(self.ок("[str(type(open('data.csv'))), str(type(open('bin.dat', 'rb'))),"
                                 " str(type(open('q.bin', 'wb'))), str(type(os))]"),
                         ["<class 'TextIOWrapper'>", "<class 'BufferedReader'>",
                          "<class 'BufferedWriter'>", "<class 'module'>"])
        # Имена типов файлов НЕ становятся именами языка: без `import io` их нет и в Python.
        r = self.мир.прогон("TextIOWrapper")
        self.assertEqual(r.error.kind, ErrorKind.NAME)

    def test_нет_seek_и_print_file(self):
        for код, признак in (("open('data.csv').seek(0)", "file-op"),
                             ("print(1, file=open('p.txt', 'w'))", "print-file"),
                             ("os.system('true')", "file-op"),
                             ("os.path.expanduser('~')", "file-op")):
            with self.subTest(код=код):
                r = self.мир.прогон(код)
                self.assertEqual((r.error.kind, r.error.mismatch),
                                 ("python_mismatch", признак), r.error.message)

    def test_run_directory_and_open_handle(self):
        value = self.ок("""with open("log.txt", "w") as stream:
    os.chdir("ro")
    stream.write("root")
result = [os.getcwd(), os.path.abspath("r.txt"), open("r.txt").read()]
try:
    os.chdir("r.txt")
except NotADirectoryError:
    pass
result + [os.getcwd(), os.path.normpath("x/../y"), os.path.isabs(os.getcwd())]""")
        ro = self.мир.w.replace("\\", "/") + "/ro"
        self.assertEqual(value, [ro, ro + "/r.txt", "read only", ro, "y", True])
        self.assertEqual(self.ок("open('log.txt').read()"), "root")

    def test_walk_prunes_and_keeps_starting_directory(self):
        self.assertEqual(self.ок("""os.mkdir("skip")
rows = []
for place, dirs, names in os.walk("."):
    rows.append((place, sorted(names)))
    if place == ".":
        dirs.remove("skip")
        dirs.append("secret")
        os.chdir("ro")
rows"""), [(".", ["bin.dat", "data.csv"]), (os.path.join(".", "ro"), ["r.txt"])])
        self.assertIn("topdown", self.ошибка("list(os.walk('.', followlinks=True))", ErrorKind.VALUE))

    def test_walk_break_and_budget(self):
        for i in range(60):
            os.mkdir(os.path.join(self.мир.w, "dir" + str(i)))
        short = self.мир.прогон("for root, dirs, names in os.walk('.'):\n    break\n1")
        self.assertTrue(short.ok)
        result = self.мир.прогон("list(os.walk('.'))", запас=ЗАПАС - short.serotonin_remaining + 20)
        self.assertEqual(result.error.kind, ErrorKind.BURNOUT)

    def test_enter_write_only_directory(self):
        path = os.path.join(self.мир.w, "out")
        os.mkdir(path)
        self.мир.правила.append([path, "wo"])
        self.assertEqual(self.ок("""os.chdir("out")
with open("new.txt", "w") as f:
    f.write("saved")
try:
    os.listdir(".")
except PermissionError:
    blocked = True
blocked"""), True)
        with open(os.path.join(path, "new.txt")) as stream:
            self.assertEqual(stream.read(), "saved")

    def test_функция_не_значение(self):
        for код, полное in (("x = open", "`open`"), ("x = os.listdir", "`os.listdir`"),
                            ("x = os.path.join", "`os.path.join`")):
            with self.subTest(код=код):
                r = self.мир.прогон(код)
                self.assertEqual(r.error.mismatch, "func-as-value")
                self.assertIn(полное, r.error.message)

    def test_модуль_os(self):
        self.assertEqual(self.ок(
            "os.mkdir('d')\nos.makedirs('d/e/f')\nos.makedirs('d/e', exist_ok=True)\n"
            "open('d/e/f/x.txt', 'w').write('12345')\n"
            "os.rename('d/e/f/x.txt', 'd/y.txt')\n"
            "r = [os.listdir('d'), os.path.getsize('d/y.txt'), os.path.isfile('d/y.txt'),"
            " os.path.isdir('d/e'), os.path.exists('nope')]\n"
            "os.remove('d/y.txt')\n"
            "r + [os.path.exists('d/y.txt'), os.listdir()]"),
            [["e", "y.txt"], 5, True, True, False, False,
             ["bin.dat", "d", "data.csv", "ro"]])
        self.assertEqual(self.ок("os.getcwd()"), self.мир.w)
        self.assertEqual(self.ок("[os.path.join('a', 'b', 'c.txt'), os.path.basename('a/b.txt'),"
                                 " os.path.dirname('a/b.txt'), os.path.splitext('a/b.tar.gz')]"),
                         ["a/b/c.txt", "b.txt", "a", ("a/b.tar", ".gz")])
        self.assertEqual(self.ок("from os.path import join\nimport os.path as p\n"
                                 "[join('a', 'b'), p.basename('x/y')]"), ["a/b", "y"])

    def test_листинг_отсортирован(self):
        for имя in ("я.txt", "b.txt", "A.txt"):
            open(os.path.join(self.мир.w, "ro", имя), "w").close()
        self.assertEqual(self.ок("os.listdir('ro')"),
                         sorted(["я.txt", "b.txt", "A.txt", "r.txt"]))

    @classmethod
    def tearDownClass(cls):
        api._shutdown()


# ════════════════════════════════ 3. ОШИБКИ ════════════════════════════════

class Ошибки(_База):

    def test_тексты_python_и_путь_как_написан(self):
        случаи = {
            "open('nope.txt')":
                "FileNotFoundError: [Errno 2] No such file or directory: 'nope.txt'",
            "open('./x/../nope.txt')":
                "FileNotFoundError: [Errno 2] No such file or directory: './x/../nope.txt'",
            "open('ro/r.txt', 'w')":
                "PermissionError: [Errno 13] Permission denied: read-only: 'ro/r.txt'",
            "open('ro')": "IsADirectoryError: [Errno 21] Is a directory: 'ro'",
            "os.mkdir('ro/new')":
                "PermissionError: [Errno 13] Permission denied: read-only: 'ro/new'",
            # `ro` под правилом «только чтение»: правило решает раньше диска.
            "os.mkdir('ro')": "PermissionError: [Errno 13] Permission denied: read-only: 'ro'",
            "os.mkdir('data.csv')": "FileExistsError: [Errno 17] File exists: 'data.csv'",
            "os.listdir('data.csv')": "NotADirectoryError: [Errno 20] Not a directory: 'data.csv'",
            "os.rename('nope', 'other')":
                "FileNotFoundError: [Errno 2] No such file or directory: 'nope' -> 'other'",
            "open('')": "FileNotFoundError: [Errno 2] No such file or directory: ''",
        }
        for код, текст in случаи.items():
            with self.subTest(код=код):
                сообщение = self.ошибка(код)
                self.assertEqual(сообщение, "line 1: " + текст)
                # Настоящая раскладка диска хоста в текст не попадает.
                self.assertNotIn(self.tmp, сообщение)

    def test_путь_длиной_в_мегабайт_не_уезжает_в_текст(self):
        сообщение = self.ошибка("open('x' * 1000000)")
        self.assertLess(len(сообщение), 600)

    def test_неверные_аргументы(self):
        self.assertIn("embedded null", self.ошибка("open('a\\x00b')", ErrorKind.VALUE))
        self.assertIn("expected str", self.ошибка("open(5)", ErrorKind.TYPE))
        self.assertIn("exist_ok", self.ошибка("os.makedirs('q', exist_ok=1)", ErrorKind.TYPE))

    def test_debug_не_едет_через_границу(self):
        r = self.мир.прогон("open('nope.txt')", в_процессе=False)
        self.assertEqual(r.error.kind, ErrorKind.FILE)
        self.assertNotIn(self.tmp, r.error.debug or "")

    @classmethod
    def tearDownClass(cls):
        api._shutdown()


# ════════════════════════════════ 4. ОБХОД ПРАВИЛ ════════════════════════════════

class ОбходПравил(_База):
    """ТЗ 6.1: всё, что пробовали на фасадах, — теперь из скрипта через `open` и `os`."""

    def test_точки_вверх(self):
        снаружи = os.path.join(self.tmp, "outside.txt")
        with open(снаружи, "w") as f:
            f.write("outside")
        for код in ("open('../outside.txt').read()", "open('" + снаружи + "').read()",
                    "os.listdir('..')", "os.path.exists('../outside.txt')",
                    "open('../made.txt', 'w')", "open('secret/../../outside.txt').read()"):
            with self.subTest(код=код):
                r = self.мир.прогон(код)
                self.assertTrue(not r.ok or r.value is False, r.value)
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "made.txt")))

    def test_симлинк_в_середине_пути(self):
        снаружи = os.path.join(self.tmp, "ext")
        os.makedirs(снаружи)
        with open(os.path.join(снаружи, "x.txt"), "w") as f:
            f.write("чужое")
        os.symlink(снаружи, os.path.join(self.мир.w, "мостик"))
        for код in ("open('мостик/x.txt').read()", "open('мостик/new.txt', 'w')",
                    "os.listdir('мостик')"):
            with self.subTest(код=код):
                сообщение = self.ошибка(код)
                self.assertIn("PermissionError", сообщение)
        self.assertFalse(os.path.exists(os.path.join(снаружи, "new.txt")))

    def test_жёсткая_ссылка(self):
        снаружи = os.path.join(self.tmp, "hard.txt")
        with open(снаружи, "w") as f:
            f.write("чужое")
        os.link(снаружи, os.path.join(self.мир.w, "h.txt"))
        сообщение = self.ошибка("open('h.txt').read()")
        self.assertIn("hard link", сообщение)

    def test_скрытое_недостижимо_никак(self):
        for код in ("open('secret/s.txt').read()", "open('secret/s.txt', 'w')",
                    "os.listdir('secret')", "os.path.getsize('secret/s.txt')",
                    "os.rename('data.csv', 'secret/x.csv')", "os.rename('secret/s.txt', 'y')",
                    "os.remove('secret/s.txt')", "os.makedirs('secret/a/b')",
                    "os.mkdir('secret/inner2')"):
            with self.subTest(код=код):
                сообщение = self.ошибка(код)
                self.assertNotIn("top secret", сообщение)
        self.assertEqual(self.ок("[os.path.exists('secret'), os.path.isdir('secret'),"
                                 " os.path.isfile('secret/s.txt'), 'secret' in os.listdir()]"),
                         [False, False, False, False])
        with open(os.path.join(self.мир.w, "secret", "s.txt")) as f:
            self.assertEqual(f.read(), "top secret")
        self.assertTrue(os.path.exists(os.path.join(self.мир.w, "data.csv")))

    @classmethod
    def tearDownClass(cls):
        api._shutdown()


# ════════════════════════════════ 5. ДВА МИРА ════════════════════════════════

class ДваМира(unittest.TestCase):
    """ТЗ 3.4 / 6.2: ответ агенту не зависит от скрытого. Два прогона одного скрипта,
    различающиеся ТОЛЬКО содержимым скрытой папки, — побайтно один результат и одна цена."""

    СКРИПТЫ = (
        "open('secret/s.txt').read()",
        "open('secret/s.txt', 'w')",
        "open('secret/new.txt', 'w')",
        "open('secret/inner/x.txt', 'w')",
        "[os.path.exists('secret/s.txt'), os.path.exists('secret/inner'), "
        "os.path.isdir('secret/inner'), os.path.isfile('secret/s.txt')]",
        "os.path.getsize('secret/s.txt')",
        "os.listdir()",
        "os.listdir('secret')",
        "os.rename('data.csv', 'secret/s.txt')",
        "os.rename('secret/s.txt', 'q.txt')",
        "os.makedirs('secret/inner/deeper')",
        "os.makedirs('secret/inner', exist_ok=True)",
        "os.remove('secret/s.txt')",
        "with open('secret/s.txt') as f:\n    1",
    )

    @classmethod
    def setUpClass(cls):
        typhon_heavy.allow_core_directory(ЯДРА)

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        # Одинаковая длина путей у обоих миров: цена не должна зависеть и от неё.
        self.а = _Мир(os.path.join(self.tmp, "A"), со_скрытым=True)
        self.б = _Мир(os.path.join(self.tmp, "B"), со_скрытым=False)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _слепок(self, r):
        return (r.ok, repr(r.value), r.error and (r.error.kind, r.error.message),
                tuple(r.output), r.serotonin_remaining)

    def test_одинаково_в_обоих_мирах(self):
        for код in self.СКРИПТЫ:
            with self.subTest(код=код):
                ра, рб = self.а.прогон(код), self.б.прогон(код)
                self.assertEqual(self._слепок(ра), self._слепок(рб))


# ════════════════════════════════ 6. УЧЁТ ════════════════════════════════

class Учёт(_База):

    def test_чтение_платит_по_байту(self):
        мб = os.path.join(self.мир.w, "mb.bin")
        with open(мб, "wb") as f:
            f.write(b"x" * (1024 * 1024))
        пусто = self.мир.прогон("f = open('bin.dat', 'rb')\nf.close()")
        полно = self.мир.прогон("f = open('mb.bin', 'rb')\nb = f.read()\nf.close()")
        self.assertTrue(пусто.ok and полно.ok)
        потрачено = пусто.serotonin_remaining - полно.serotonin_remaining
        self.assertGreaterEqual(потрачено, 1024 * 1024)

    def test_большой_файл_выгорает_по_серотонину(self):
        большой = os.path.join(self.мир.w, "big.bin")
        with open(большой, "wb") as f:
            f.seek(64 * 1024 * 1024 - 1)
            f.write(b"\0")
        r = self.мир.прогон("open('big.bin', 'rb').read()", запас=8 * 10 ** 6)
        self.assertEqual(r.error.kind, ErrorKind.BURNOUT)
        r = self.мир.прогон("n = 0\nfor line in open('big.bin'):\n    n += 1", запас=8 * 10 ** 6)
        self.assertEqual(r.error.kind, ErrorKind.BURNOUT)

    def test_предел_открытых(self):
        код = "fs = []\nfor i in range(%d):\n    fs.append(open('data.csv'))\nlen(fs)"
        self.assertEqual(self.ок(код % 64), 64)
        self.assertEqual(self.ошибка(код % 65),
                         "line 3: OSError: [Errno 24] Too many open files: 'data.csv'")
        # Закрытые не считаются.
        self.assertEqual(self.ок("for i in range(200):\n    f = open('data.csv')\n"
                                 "    f.close()\n1"), 1)

    def test_снос_закрывает_незакрытое(self):
        def дескрипторы():
            return len(os.listdir("/proc/self/fd"))
        if not os.path.isdir("/proc/self/fd"):
            self.skipTest("нет /proc")
        до = дескрипторы()
        self.мир.прогон("fs = [open('data.csv') for i in range(10)]\n1")
        self.мир.прогон("fs = [open('data.csv') for i in range(10)]\n1 / 0")
        self.мир.прогон("fs = [open('data.csv') for i in range(10)]\nopen('bin.dat').read()",
                        запас=2 * 10 ** 5)
        self.assertEqual(дескрипторы(), до)

    def test_запись_буферизована_и_согласована(self):
        # Сто тысяч строк по одной — честный CSV. Без буфера цена порции оболочки
        # эскалировала бы квадратично, и такой файл не записался бы на обычном запасе.
        r = self.мир.прогон("f = open('big.csv', 'w')\nfor i in range(100000):\n"
                            "    f.write('строка\\n')\nf.close()\nos.path.getsize('big.csv')",
                            запас=5 * 10 ** 7)
        self.assertTrue(r.ok, r.error and r.error.message)
        self.assertEqual(r.value, 100000 * len("строка\n".encode("utf-8")))
        # Незакрытый файл: всё записанное видно при следующем взгляде на ФС.
        self.assertEqual(self.ок("open('n.txt', 'w').write('abc')\n"
                                 "[os.path.getsize('n.txt'), open('n.txt').read()]"),
                         [3, "abc"])
        # Ошибка после записи: снос выливает буфер, как Python на выходе.
        self.мир.прогон("f = open('e.txt', 'w')\nf.write('до ошибки')\n1 / 0")
        with open(os.path.join(self.мир.w, "e.txt"), encoding="utf-8") as f:
            self.assertEqual(f.read(), "до ошибки")

    def test_путь_оплачен_до_нормализации(self):
        r = self.мир.прогон("os.path.exists('a' * 50000000)", запас=10 ** 7)
        self.assertEqual(r.error.kind, ErrorKind.BURNOUT)

    @classmethod
    def tearDownClass(cls):
        api._shutdown()


if __name__ == "__main__":
    unittest.main()
