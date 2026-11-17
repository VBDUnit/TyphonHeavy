# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Имя, которого нет в языке: встроенное Python — «blocked», иное — опечатка.

⚠ Решение архитектора: на встроенное имя Python ответ — «запрещено», а не «у нас этого нет» и
не «не поддерживается».
"""

import unittest

import typhon_heavy


def прогон(код):
    return typhon_heavy.run(код, 10 ** 7, DANGER_run_in_current_process=True)


class ВстроенноеPython_ЗАПРЕЩЕНО(unittest.TestCase):

    def test_вызов_и_значение(self):
        for код, имя in (("next([1, 2])", "next"), ("getattr(1, 'x')", "getattr"),
                         ("x = open", "open"), ("ExceptionGroup", "ExceptionGroup")):
            with self.subTest(код=код):
                r = прогон(код)
                self.assertEqual(r.error.kind, "python_mismatch")
                self.assertIn("`%s` is blocked here" % имя, r.error.message)
                self.assertNotIn("not defined", r.error.message)
                self.assertNotIn("not supported", r.error.message)

    def test_список_из_САМОГО_python(self):
        # Не список руками: любое встроенное имя Python узнаётся без правки кода.
        import builtins
        from typhon_heavy import evaluator
        self.assertTrue(set(и for и in dir(builtins) if not и.startswith("_"))
                        <= evaluator._ВСТРОЕННЫЕ_PYTHON)


class Опечатка_КАК_В_PYTHON(unittest.TestCase):

    def test_неизвестное_имя(self):
        for код in ("нетТакогоИмени", "foo(1)"):
            with self.subTest(код=код):
                r = прогон(код)
                self.assertEqual(r.error.kind, "name")
                self.assertIn("is not defined", r.error.message)
                self.assertNotIn("blocked", r.error.message)


if __name__ == "__main__":
    unittest.main()
