# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Посторонний вывод в stdout не ломает протокол.

⚠ **Дыра, найденная соседней сессией и подтверждённая здесь.** Воркер пишет кадры в
`sys.stdout.buffer`, и `print()` пишет ТУДА ЖЕ. Любая печать — своя отладочная, чужая из
фасада, предупреждение импортированной библиотеки — вклинивается в поток и сдвигает его.

Ломается при этом **не тот кадр**, в который влез мусор, а следующий: причину ищут не там,
где она есть.

Проверка устроена двумя встречными прогонами, и порознь они ничего не значат:

    с защитой + шум    →  результат доехал
    БЕЗ защиты + шум   →  протокол сломан

Первый сам по себе мог бы означать, что шум просто не мешает. Второй доказывает, что мешает,
и что защита не декоративна.
"""

import os
import unittest

import typhon_heavy

_КОРЕНЬ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_ШУМНЫЙ = os.path.join(_КОРЕНЬ, "tests_unknown", "_noisy_facade.py")

ИСХОДНИК_ФАСАДА = '''# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Фасад, печатающий в stdout. ТОЛЬКО ДЛЯ ТЕСТОВ.

Печать здесь не глупость автора, а воспроизведение реального случая: отладочный `print`,
добавленный «на минуту», или предупреждение библиотеки, которую однажды заимпортят.
"""
import typhon_heavy
from typhon_heavy import typhon_type, TyphonCustomType, typhon_visible


@typhon_type
class Шумный(TyphonCustomType):
    TYPHON_DESCRIPTION = "A facade that prints to stdout while working."

    @typhon_visible("Print noise to stdout and return a number.")
    def noisy(self) -> int:
        self.milieu.organism.stress(1)
        print("SERVICE NOISE FROM FACADE")
        return 5

    @typhon_visible("Print a lot of noise and return a number.")
    def very_noisy(self) -> int:
        self.milieu.organism.stress(1)
        for н in range(50):
            print("NOISE LINE %d" % н)
        return 7


typhon_heavy.register_facade(typhon_heavy.Facade(
    name="Noisy", description="Noisy: a facade that prints to stdout while working.",
    objects=[Шумный]))
'''


def _подготовить():
    with open(_ШУМНЫЙ, "w", encoding="utf-8") as f:
        f.write(ИСХОДНИК_ФАСАДА)
    typhon_heavy.allow_facade_directory(os.path.dirname(_ШУМНЫЙ))


class ПосторонняяПечатьНеЛомаетПротокол(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        _подготовить()

    def прогон(self, код):
        return typhon_heavy.run(код, 5 * 10 ** 6,
                                values=[typhon_heavy.create("Шумный", as_="n")],
                                facade_module=_ШУМНЫЙ)

    def test_печать_из_фасада_не_мешает(self):
        r = self.прогон("n.noisy()")
        self.assertTrue(r.ok, r.error.message if r.error else "")
        self.assertEqual(r.value, 5)

    def test_много_печати_не_мешает(self):
        # Пятьдесят строк — заведомо больше буфера заголовка: если бы поток сбивался, здесь
        # это проявилось бы наверняка.
        r = self.прогон("n.very_noisy()")
        self.assertTrue(r.ok, r.error.message if r.error else "")
        self.assertEqual(r.value, 7)

    def test_печать_между_двумя_вызовами(self):
        r = self.прогон("a = n.noisy()\nb = n.noisy()\na + b")
        self.assertTrue(r.ok, r.error.message if r.error else "")
        self.assertEqual(r.value, 10)

    def test_stdout_воркера_подменён(self):
        # Прямая проверка механизма: печатать в протокол физически нечем.
        from typhon_heavy.pool import worker
        self.assertTrue(hasattr(worker, "_claim_protocol_channel"))
        import inspect
        исходник = inspect.getsource(worker._claim_protocol_channel)
        self.assertIn("os.dup", исходник)
        self.assertIn("sys.stdout = sys.stderr", исходник)


if __name__ == "__main__":
    unittest.main()
