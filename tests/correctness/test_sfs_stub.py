# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""sfs=None → заглушка с понятным отказом, а не AttributeError.

⚠ Записка сессии фасадов: при незаданном файловом доступе фасад падал на
`AttributeError: 'NoneType'`, скрипт видел «failed inside the package». Ни фасад, ни автор
скрипта не понимали, что дело в НАСТРОЙКЕ прогона.
"""

import unittest

from typhon_heavy.errors import TyphonError
from typhon_heavy.milieu import Milieu
from typhon_heavy.serotonin import Serotonin


def милье_без_фс():
    return Milieu(Serotonin(10 ** 6))


class ЗаглушкаFС(unittest.TestCase):

    def test_sfs_НЕ_None(self):
        # Фасаду не нужно проверять None перед чтением.
        self.assertIsNotNone(милье_без_фс().sfs)

    def test_любой_вызов_даёт_ПОНЯТНЫЙ_отказ(self):
        for метод, арг in (("read_bytes", ("/x",)), ("write_bytes", ("/x", b"d")),
                           ("listdir", ("/",)), ("mkdir", ("/d",))):
            with self.subTest(метод=метод):
                with self.assertRaises(TyphonError) as поймано:
                    getattr(милье_без_фс().sfs, метод)(*арг)
                self.assertEqual(поймано.exception.message, "file access is restricted here")

    def test_причина_в_DEBUG_не_агенту(self):
        with self.assertRaises(TyphonError) as поймано:
            милье_без_фс().sfs.read_bytes("/x")
        # ⚠ Агент про настройку прогона не знает — она в debug.
        self.assertNotIn("core_module", поймано.exception.message)
        self.assertIn("core_module", поймано.exception.debug)

    def test_настоящий_sfs_проходит(self):
        class Настоящий:
            def read_bytes(self, p):
                return b"data"
        м = Milieu(Serotonin(10 ** 6), sfs=Настоящий())
        self.assertEqual(м.sfs.read_bytes("/x"), b"data")


if __name__ == "__main__":
    unittest.main()
