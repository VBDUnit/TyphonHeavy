# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""ТЕСТОВЫЙ фасад новой формы: импортирует ТОЛЬКО facade_kit и отказывает скрипту с текстом."""
from facade_kit import Facade, FacadeRefusal, typhon_type, typhon_visible


@typhon_type
class Звук:
    TYPHON_DESCRIPTION = "A sound generator used for checking refusals."

    def __init__(self, milieu):
        self.milieu = milieu
        self._typhon_handle = None

    @typhon_visible("Make a waveform of the given kind: Sine is allowed, WhiteNoise is not.")
    def волна(self, вид: str) -> int:
        self.milieu.organism.stress(1)
        if вид == "WhiteNoise":
            raise FacadeRefusal("value", "WhiteNoise is blocked here; use Sine instead")
        if вид == "type":
            raise FacadeRefusal("type", "expected a waveform name as text")
        if вид == "сырое":
            raise ValueError("unexplained failure inside the adapter")
        return 1


ФАСАД = Facade(name="RefusalTest", description="RefusalTest: a facade that refuses with text.",
               objects=[Звук])
