# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Самодостаточность фасада, узкий набор операций и потолки объёма.

⚠ **Главная проверка здесь — `ФасадБезTyphon`.** Она единственная ловит, что фасад
действительно стал самодостаточным, а не выглядит таким: под Typhon он работает в любом
случае, потому что там есть всё, чего ему не хватает.
"""

import ast
import io
import os
import subprocess
import sys
import unittest

import typhon_heavy

_КОРЕНЬ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_ФАСАДЫ = os.path.join(_КОРЕНЬ, "facades")
ТАБЛИЦЫ = os.path.join(_ФАСАДЫ, "tablefacade.py")


class ФасадБезTyphon(unittest.TestCase):
    """⚠ Пункт 1 приёмки, и он главный: всё остальное имеет смысл, только если он выполнен."""

    def test_НЕ_ИМПОРТИРУЕТ_typhon(self):
        """Разбором дерева, а не запуском: точнее и не зависит от того, что установлено.

        ⚠ Смотрит, что фасад ИМПОРТИРУЕТ, а не что он работает. Работать под Typhon он будет
        в любом случае — там есть всё, чего ему не хватает.
        """
        with io.open(ТАБЛИЦЫ, encoding="utf-8") as file:
            дерево = ast.parse(file.read())
        модули = set()
        for узел in ast.walk(дерево):
            if isinstance(узел, ast.Import):
                for имя in узел.names:
                    модули.add(имя.name.split(".")[0])
            elif isinstance(узел, ast.ImportFrom) and узел.module:
                модули.add(узел.module.split(".")[0])
        self.assertNotIn("typhon_heavy", модули,
                         "фасад тянет Typhon — в обычном Python он не заработает")
        self.assertIn("facade_kit", модули, "фасад должен брать разметку из пакета")

    def test_импортируется_в_ЧИСТОМ_python(self):
        """⚠ Прогон в ОТДЕЛЬНОМ процессе, где Typhon не на пути.

        В текущем процессе он уже импортирован, и проверка ничего бы не показала.
        """
        import shutil
        import tempfile
        каталог = tempfile.mkdtemp(prefix="typhon_чистый_")
        try:
            for файл, откуда in (
                    ("tablefacade.py", ТАБЛИЦЫ),
                    # ⚠ ОДИН файл разметки: Facade и Group переехали в facade_kit.
                    ("facade_kit.py", os.path.join(_КОРЕНЬ, "typhon_heavy", "facade_kit.py")),):
                shutil.copy(откуда, os.path.join(каталог, файл))
            код = ("import sys\n"
                   "sys.path = [p for p in sys.path if 'TyphonHeavy' not in p]\n"
                   "import tablefacade\n"
                   "print(tablefacade.ФАСАД.name, len(tablefacade.ФАСАД.objects))\n")
            р = subprocess.run([sys.executable, "-c", код], capture_output=True, text=True,
                               cwd=каталог, timeout=60, encoding="utf-8", errors="replace")
            self.assertEqual(р.returncode, 0,
                             "фасад не импортировался без Typhon:\n%s" % р.stderr[-400:])
            self.assertIn("TableFacade 2", р.stdout)
        finally:
            shutil.rmtree(каталог, ignore_errors=True)

    def test_импорт_НИЧЕГО_НЕ_РЕГИСТРИРУЕТ(self):
        """⚠ Файл ОБЪЯВЛЯЕТ, подключает вызывающий.

        Раньше фасад заканчивался `register_facade(...)` — регистрировал себя. Импортировать
        такой файл вне Typhon значило дёрнуть регистрацию там, где регистрировать негде.
        """
        with io.open(ТАБЛИЦЫ, encoding="utf-8") as file:
            исходник = file.read()
        # В исполняемом коде вызова быть не должно; в комментариях он упоминается — там
        # объясняется, почему его убрали.
        строки = [с for с in исходник.splitlines()
                  if not с.lstrip().startswith("#") and "register_facade" in с]
        self.assertEqual(строки, [], "фасад регистрирует себя сам: %s" % строки)
        self.assertIn("ФАСАД = Facade(", исходник, "фасад должен объявлять себя объектом")

    def test_ПОД_TYPHON_работает_как_раньше(self):
        """⚠ Страховочная проверка: легко унести из фасада лишнее вместе с зависимостью."""
        typhon_heavy.allow_facade_directory(_ФАСАДЫ)
        r = typhon_heavy.run(
            'к = т.создать_колонку("a", [1, 2, 3])\n[к.сумма(), к.среднее()]',
            5 * 10 ** 6, values=[typhon_heavy.create("Таблица", as_="т")],
            facade_module=[ТАБЛИЦЫ], DANGER_run_in_current_process=True)
        self.assertTrue(r.ok, r.error.message if r.error else "")
        self.assertEqual(r.value, [6.0, 2.0])

    def test_типы_опознаются_МЕТКОЙ(self):
        from typhon_heavy import facade_kit
        with io.open(ТАБЛИЦЫ, encoding="utf-8") as file:
            исходник = file.read()
        self.assertIn("@typhon_type", исходник)
        self.assertNotIn("(TyphonCustomType)", исходник,
                         "наследование осталось — фасад тянет Typhon ради двух полей")
        # Метка действительно работает.
        self.assertTrue(hasattr(facade_kit, "это_тип_фасада"))

    def test_пакет_разметки_БЕЗ_ЗАВИСИМОСТЕЙ(self):
        """⚠ Импортируй пакет что-нибудь из Typhon — вся затея рассыпалась бы: фасад тянул бы
        Typhon через него, только не напрямую, а через шаг."""
        путь = os.path.join(_КОРЕНЬ, "typhon_heavy", "facade_kit.py")
        with io.open(путь, encoding="utf-8") as file:
            дерево = ast.parse(file.read())
        for узел in ast.walk(дерево):
            модуль = None
            if isinstance(узел, ast.ImportFrom) and узел.module:
                модуль = узел.module
            if модуль and модуль.startswith("typhon_heavy"):
                self.fail("пакет разметки тянет Typhon: %s" % модуль)


class УзкийНаборОпераций(unittest.TestCase):
    """⚠ Договор с автором фасада, и он должен быть проверяемым."""

    def настроить(self):
        sys.path.insert(0, _ФАСАДЫ)
        import milieu_fs
        return milieu_fs

    def test_набор_зафиксирован_и_ПОЛОН(self):
        """Сторож структурой: список — договор, и разошедшийся с кодом договор хуже
        отсутствующего.

        ⚠ Этот сторож уже поймал ошибку при написании: `close`, `read`, `write` были вписаны
        в набор оболочки, а живут они на объекте файла.
        """
        m = self.настроить()
        self.assertTrue(m.проверить_набор())
        self.assertGreater(len(m.НАБОР_ДЛЯ_ФАСАДА), 10)
        self.assertIn("read_bytes", m.НАБОР_ДЛЯ_ФАСАДА)
        self.assertIn("write_bytes", m.НАБОР_ДЛЯ_ФАСАДА)

    def test_набор_УЖЕ_полного_покрытия(self):
        # Смысл ограничения: потребитель повторяет тринадцать операций, а не семьдесят две.
        m = self.настроить()
        всего = len([и for и in dir(m.SafeFileSystem) if not и.startswith("_")])
        self.assertGreater(всего, len(m.НАБОР_ДЛЯ_ФАСАДА) * 2,
                           "набор перестал быть узким — проверьте, не разросся ли он")

    def test_методы_объекта_файла_отдельно(self):
        # ⚠ Они живут не на оболочке, и это отдельная часть договора.
        m = self.настроить()
        for имя in m.НАБОР_ОБЪЕКТА_ФАЙЛА:
            with self.subTest(метод=имя):
                self.assertTrue(hasattr(m.FileObject, имя))


class ТранспортПодставляется(unittest.TestCase):
    """Пункт 8 приёмки: ядро не знает, куда отправлять."""

    def test_ядро_заглушка_БЕЗ_TYPHON(self):
        m = self.настроить()

        class МоёЯдро:
            """Транспорт, не зависящий от Typhon."""
            def __init__(self):
                self.данные, self.позиции = {}, {}

            def normalize(self, p): return p
            def split(self, p): return ("/", p.strip("/"))
            def join(self, a, b): return (a.rstrip("/") + "/" + b).replace("//", "/")
            def stat(self, p): return {"size": len(self.данные.get(p, b"")),
                                       "is_dir": False, "mtime": 0, "mode": 0o644}
            def lstat(self, p): return self.stat(p)
            def open(self, p, f):
                self.данные.setdefault(p, b""); self.позиции[p] = 0; return p
            def close(self, h): self.позиции.pop(h, None)
            def seek(self, h, off, whence=0): self.позиции[h] = off; return off
            def readinto(self, h, buf, off=None):
                поз = self.позиции.get(h, 0) if off is None else off
                d = self.данные.get(h, b"")[поз:поз + len(buf)]
                buf[:len(d)] = d; self.позиции[h] = поз + len(d); return len(d)
            def write(self, h, data, off=None):
                поз = self.позиции.get(h, 0) if off is None else off
                cur = self.данные.get(h, b"")
                self.данные[h] = cur[:поз] + bytes(data)
                self.позиции[h] = поз + len(data); return len(data)
            def truncate(self, h, n): self.данные[h] = self.данные.get(h, b"")[:n]
            def flush(self, h): pass
            def listdir(self, p): return list(self.данные)
            def mkdir(self, p): pass
            def rmdir(self, p): pass
            def unlink(self, p): self.данные.pop(p, None)
            def rename(self, a, b): self.данные[b] = self.данные.pop(a, b"")

        фс = m.Milieu(core=МоёЯдро()).sfs
        фс.write_bytes("/проба.txt", b"hello")
        self.assertEqual(фс.read_bytes("/проба.txt"), b"hello")

    def test_неполное_ядро_отвергается_ПОИМЁННО(self):
        # ⚠ Отказ называет недостающий примитив: иначе автор транспорта ищет вслепую.
        m = self.настроить()

        class Огрызок:
            def normalize(self, p): return p

        with self.assertRaises(m.NotSupportedError) as поймано:
            m.Milieu(core=Огрызок())
        self.assertIn("не реализует", str(поймано.exception))

    настроить = УзкийНаборОпераций.настроить


class ПотолкиОбъёма(unittest.TestCase):
    """⚠ Пункт 3 ТЗ. Это НЕ защита от скрипта — питоновский скрипт обойдёт ядро обычными
    средствами. Это защита ВЫЗЫВАЮЩЕГО от объёма."""

    настроить = УзкийНаборОпераций.настроить

    def фс(self, **пределы):
        """Файловая система с минимальным ядром и заданными пределами."""
        m = self.настроить()

        class Ядро:
            def __init__(self): self.d, self.p = {}, {}
            def normalize(self, x): return x
            def split(self, x): return ("/", x.strip("/"))
            def join(self, a, b): return (a.rstrip("/") + "/" + b).replace("//", "/")
            def stat(self, x): return {"size": len(self.d.get(x, b"")), "is_dir": False,
                                       "mtime": 0, "mode": 0o644}
            def lstat(self, x): return self.stat(x)
            def open(self, x, f): self.d.setdefault(x, b""); self.p[x] = 0; return x
            def close(self, h): self.p.pop(h, None)
            def seek(self, h, o, w=0): self.p[h] = o; return o
            def readinto(self, h, b, o=None):
                поз = self.p.get(h, 0) if o is None else o
                d = self.d.get(h, b"")[поз:поз + len(b)]
                b[:len(d)] = d; return len(d)
            def write(self, h, data, o=None):
                поз = self.p.get(h, 0) if o is None else o
                self.d[h] = self.d.get(h, b"")[:поз] + bytes(data)
                self.p[h] = поз + len(data); return len(data)
            def truncate(self, h, n): pass
            def flush(self, h): pass
            def listdir(self, x): return list(self.d)
            def mkdir(self, x): pass
            def rmdir(self, x): pass
            def unlink(self, x): self.d.pop(x, None)
            def rename(self, a, b): self.d[b] = self.d.pop(a, b"")
        return m, m.Milieu(core=Ядро(), **пределы).sfs

    def test_по_умолчанию_ВЫКЛЮЧЕНЫ(self):
        """⚠ Умолчание выбрано так, чтобы поведение под Typhon не изменилось ни на единицу:
        там объём душит вегетативка, и второй ограничитель сдвинул бы цены, закреплённые
        эталоном."""
        m, фс = self.фс()
        for i in range(20):
            фс.write_bytes("/f%d" % i, b"x" * 1000)
        self.assertEqual(m.БЕЗ_ПРЕДЕЛА, -1)

    def test_предел_ЧИСЛА_ЗАПИСЕЙ(self):
        m, фс = self.фс(предел_записей=2)
        фс.write_bytes("/a", b"x")
        фс.write_bytes("/b", b"x")
        with self.assertRaises(m.ПределПревышен) as поймано:
            фс.write_bytes("/c", b"x")
        self.assertIn("числа записей", str(поймано.exception))

    def test_предел_ОБЪЁМА(self):
        m, фс = self.фс(предел_байт=100)
        фс.write_bytes("/a", b"x" * 60)
        with self.assertRaises(m.ПределПревышен):
            фс.write_bytes("/b", b"x" * 60)

    def test_предел_ОДНОЙ_ОПЕРАЦИИ(self):
        m, фс = self.фс(предел_операции=10)
        фс.write_bytes("/a", b"x" * 10)
        with self.assertRaises(m.ПределПревышен) as поймано:
            фс.write_bytes("/b", b"x" * 11)
        self.assertIn("предел операции", str(поймано.exception))

    def test_отвергнутая_запись_НЕ_СЪЕДАЕТ_лимит(self):
        """⚠ Счётчики двигаются ПОСЛЕ проверок.

        Иначе скрипт, упёршийся в предел операции, терял бы ещё и объём — и второй отказ
        назвал бы уже другую причину, уводя от настоящей.
        """
        m, фс = self.фс(предел_операции=10, предел_байт=100)
        with self.assertRaises(m.ПределПревышен):
            фс.write_bytes("/big", b"x" * 50)
        # Объём не тронут: маленькие записи проходят.
        for i in range(9):
            фс.write_bytes("/s%d" % i, b"x" * 10)

    def test_отказ_НЕ_ВЫГОРАНИЕ(self):
        """⚠ Своё исключение, а не `Burnout`.

        «Кончился запас организма» и «вызывающий не разрешил столько» — разные вещи с разной
        реакцией: первое чинят, уменьшая работу; второе — договариваясь с вызывающим.
        """
        m, фс = self.фс(предел_записей=1)
        фс.write_bytes("/a", b"x")
        with self.assertRaises(m.ПределПревышен):
            фс.write_bytes("/b", b"x")
        self.assertFalse(issubclass(m.ПределПревышен, m.Burnout))


class ПотолокВывода(unittest.TestCase):
    """Пункт 12 приёмки: тем же способом, что в ядре ФС."""

    def test_по_умолчанию_ВЫКЛЮЧЕН(self):
        from typhon_heavy import output_stream
        self.assertEqual(output_stream.БЕЗ_ПРЕДЕЛА, -1)
        r = typhon_heavy.run('print("тест")\n1', 10 ** 7,
                             DANGER_run_in_current_process=True)
        self.assertTrue(r.ok)
        self.assertEqual(r.output, ["тест\n"])

    def test_включается_и_СРАБАТЫВАЕТ(self):
        from typhon_heavy import evaluator
        from typhon_heavy.serotonin import Serotonin
        # ⚠ Предел в БАЙТАХ, а не в символах: «короткое» — это 16 байт в utf-8, и первая
        # версия теста упиралась уже на нём. Считаю руками, а не на глаз.
        сер = Serotonin(10 ** 7)
        ев = evaluator.Evaluator(сер)
        ев.предел_вывода = 20
        ев.emit_output("abc")                    # 3 байта
        with self.assertRaises(Exception) as поймано:
            ев.emit_output("x" * 30)             # 30 байт — не влезет
        # ⚠ агенту — без слова о пределе; предел и числа — в debug.
        self.assertIn("printed too much output", str(поймано.exception))
        self.assertIn("предел", поймано.exception.debug)


if __name__ == "__main__":
    unittest.main()
