# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Библиотеку можно вложить в чужой пакет под другим полным именем.

⚠ Было: исполнитель запускался строкой `-m typhon_heavy.pool.worker`, а `analyze` импортировал
`typhon_heavy.builtins` по абсолютному имени. Библиотека, положенная внутрь чужого пакета
(`modules.vendor.lib.th_engine`), в процессе хоста работала, а исполнитель не
поднимался. Теперь имя модуля исполнителя строится из имени каталога пакета, родитель каталога
идёт в PYTHONPATH, и исполнитель загружает только библиотеку — пакеты хозяина в нём не
импортируются. Тот же подход и тот же тест, что у TyphonLight (`ЧужоеИмяПакета`).
"""

import os
import subprocess
import sys
import tempfile
import shutil
import unittest

КОРЕНЬ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ПАКЕТ = os.path.join(КОРЕНЬ, "typhon_heavy")

_СКРИПТ = r'''
import asyncio, sys
sys.path.insert(0, sys.argv[1])
from modules.vendor.lib import th_engine as T
assert "typhon_heavy" not in sys.modules, "верхнеуровневый typhon_heavy в процессе хоста"
итог = [T.run("2 + 40", 10 ** 6).value, sorted(T.analyze("a + b", 10 ** 6).free),
        T.tre.search(r"\d+", "x12")["match"]]

async def асинхронно():
    r = await T.run_async("6 * 7", 10 ** 6)
    a = await T.analyze_async("q", 10 ** 6)
    await T.aclose()
    return [r.value, sorted(a.free)]
итог += asyncio.run(асинхронно())
print(итог, sorted(m for m in sys.modules if m.split(".")[0] in ("typhon_heavy", "th_engine")))
'''


class ЧужоеИмяПакета(unittest.TestCase):

    def test_вложенный_пакет_работает_и_в_исполнителе(self):
        with tempfile.TemporaryDirectory() as корень:
            # ⚠ Каталог назван ИНАЧЕ, чем пакет: строка `-m typhon_heavy.pool.worker` с
            # одноимённым каталогом попадала в цель случайно и дефект не показывала.
            lib = os.path.join(корень, "modules", "vendor", "lib")
            shutil.copytree(ПАКЕТ, os.path.join(lib, "th_engine"),
                            ignore=shutil.ignore_patterns("__pycache__"))
            # «мина»: пакет хозяина, загруженный в процессе-исполнителе, роняет его
            with open(os.path.join(корень, "modules", "__init__.py"), "w") as ф:
                ф.write("import os\nif os.environ.get('TYPHON_PARENT_PID'):\n"
                        "    raise SystemExit('пакет хозяина загружен в исполнителе')\n")
            for пустой in (os.path.join(корень, "modules", "vendor"), lib):
                open(os.path.join(пустой, "__init__.py"), "w").close()
            # ⚠ cwd — временный каталог. `python -m` кладёт текущий каталог в путь, и
            # исполнитель, запущенный из корня дерева, тихо брал ОРИГИНАЛЬНЫЙ typhon_heavy
            # оттуда: тест был зелёным при неработающем вложении.
            вывод = subprocess.run([sys.executable, "-I", "-c", _СКРИПТ, корень],
                                   capture_output=True, text=True, timeout=180, cwd=корень)
        self.assertEqual(вывод.returncode, 0, вывод.stderr[-2000:])
        self.assertEqual(вывод.stdout.strip(), "[42, ['a', 'b'], '12', 42, ['q']] []")


class ТекущийКаталогНеПодменяетБиблиотеку(unittest.TestCase):
    """⚠ `python -m …` ставит первым в путь текущий каталог. Хост, запущенный из каталога, где
    лежит другой `typhon_heavy`, получал исполнителя на ЧУЖОМ коде. Подделка здесь роняет
    исполнитель при импорте — прогон обязан пройти на настоящей библиотеке."""

    def test_подделка_в_текущем_каталоге_не_загружается(self):
        with tempfile.TemporaryDirectory() as корень:
            подделка = os.path.join(корень, "typhon_heavy")
            os.makedirs(os.path.join(подделка, "pool"))
            with open(os.path.join(подделка, "__init__.py"), "w") as ф:
                ф.write("raise SystemExit('загружена подделка из текущего каталога')\n")
            open(os.path.join(подделка, "pool", "__init__.py"), "w").close()
            скрипт = ("import sys; sys.path.insert(0, %r)\n"
                      "import typhon_heavy as T\n"
                      "print(T.run('2 + 40', 10 ** 6).value)\n" % КОРЕНЬ)
            вывод = subprocess.run([sys.executable, "-I", "-c", скрипт], capture_output=True,
                                   text=True, timeout=180, cwd=корень)
        self.assertEqual(вывод.returncode, 0, вывод.stderr[-2000:])
        self.assertEqual(вывод.stdout.strip(), "42")


if __name__ == "__main__":
    unittest.main()
