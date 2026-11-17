# SPDX-License-Identifier: Apache-2.0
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
