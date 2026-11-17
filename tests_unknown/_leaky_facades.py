# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Фасады с утечкой ИМЕННО В МЕТОДЕ. ТОЛЬКО ДЛЯ ТЕСТОВ.

⚠ Воспроизводят дефект, найденный фасадописателем: детектор утечки строил объекты пустым
конструктором и потому не трогал путь, на котором память ЗАРЯЖАЕТСЯ. На настоящем фасаде
заряд происходит в методах (`new`, `resize`), и детектор показывал «0 байт, чисто» — зелёный
вердикт, который ничего не значил.

Нужны, чтобы проверять детектор ВОЗВРАТОМ ДЕФЕКТА: не «инструмент отработал», а «инструмент
краснеет на заведомой утечке и молчит на честном типе».
"""
import typhon_heavy
from typhon_heavy import typhon_type
from typhon_heavy import TyphonCustomType, typhon_visible, typhon_release

МИБ = 1024 * 1024


@typhon_type
class ТечётВМетоде(TyphonCustomType):
    """Конструктор чист, заряжает МЕТОД, освобождения нет вовсе.
    Ровно случай PillowLimitedSubset: заряд в new/resize, детектор молчал."""
    TYPHON_DESCRIPTION = "Leaks in a method, declares no release at all."

    @typhon_visible("Allocate a buffer of the given size in megabytes.")
    def new(self, размер: int) -> int:
        self.milieu.organism.stress(1)
        self.milieu.organism.charge(МИБ)
        return размер


@typhon_type
class ТечётЧастично(TyphonCustomType):
    """Заряжает в методе 2 МиБ, освобождает 1 — разница копится."""
    TYPHON_DESCRIPTION = "Charges two megabytes in a method but releases only one."

    def __init__(self, milieu):
        super().__init__(milieu)
        self._занято = 0

    @typhon_visible("Allocate a buffer of the given size in megabytes.")
    def new(self, размер: int) -> int:
        self.milieu.organism.stress(1)
        self.milieu.organism.charge(2 * МИБ)
        self._занято += 2 * МИБ
        return размер

    @typhon_visible("Release the buffer.")
    @typhon_release
    def close(self) -> None:
        self.milieu.organism.stress(1)
        if self._занято:
            self.milieu.organism.release(МИБ)      # отдаёт половину
            self._занято = 0


@typhon_type
class ЧестныйВМетоде(TyphonCustomType):
    """Заряжает в методе и честно освобождает — краснеть НЕ должен."""
    TYPHON_DESCRIPTION = "Charges in a method and releases everything properly."

    def __init__(self, milieu):
        super().__init__(milieu)
        self._занято = 0

    @typhon_visible("Allocate a buffer of the given size in megabytes.")
    def new(self, размер: int) -> int:
        self.milieu.organism.stress(1)
        self.milieu.organism.charge(МИБ)
        self._занято += МИБ
        return размер

    @typhon_visible("Release the buffer.")
    @typhon_release
    def close(self) -> None:
        self.milieu.organism.stress(1)
        if self._занято:
            self.milieu.organism.release(self._занято)
            self._занято = 0


typhon_heavy.register_facade(typhon_heavy.Facade(
    name="LeakTest",
    description="LeakTest: facades that charge cortisol inside methods, not constructors.",
    objects=[ТечётВМетоде, ТечётЧастично, ЧестныйВМетоде],
))
