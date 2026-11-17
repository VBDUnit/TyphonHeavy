# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Документный фасад со СВОИМ `Font` (0.11.0). ТОЛЬКО ДЛЯ ТЕСТОВ.

Рядом с `_names_pil_facade` в одном прогоне: два `Font` — два разных типа. Модуль
`openpyxl.styles` отдаёт `Font` экспортом: `from openpyxl.styles import Font`."""

import typhon_heavy
from typhon_heavy import TyphonCustomType, typhon_type, typhon_visible, typhon_constructor


@typhon_type
class Font(TyphonCustomType):
    TYPHON_DESCRIPTION = "A cell font: bold or not."

    def __init__(self, milieu):
        TyphonCustomType.__init__(self, milieu)
        self._жирный = False

    @typhon_constructor
    def setup(self, bold: bool = False) -> None:
        self.milieu.organism.stress(1)
        self._жирный = bool(bold)

    @typhon_visible("Whether the font is bold.")
    @property
    def bold(self) -> bool:
        self.milieu.organism.stress(1)
        return self._жирный

    @typhon_visible("Takes a font of this package; returns whether it is bold.")
    def same_bold(self, other: "Font") -> bool:
        self.milieu.organism.stress(1)
        return other._жирный == self._жирный


@typhon_type
class Cell(TyphonCustomType):
    TYPHON_DESCRIPTION = "A cell of a sheet. Created ready-made; it has no constructor."

    def __init__(self, milieu):
        TyphonCustomType.__init__(self, milieu)

    @typhon_visible("Apply a font of this package; returns 1.")
    def set_font(self, font: "Font") -> int:
        self.milieu.organism.stress(1)
        return 1


@typhon_type
class ZqStylesModuleMarkerInternal(TyphonCustomType):
    TYPHON_DESCRIPTION = "Cell styles."
    TYPHON_MODULE = "openpyxl.styles"
    TYPHON_EXPORTS = {"Font": Font, "Cell": Cell}

    def __init__(self, milieu):
        TyphonCustomType.__init__(self, milieu)

    @typhon_visible("A cell to style.")
    def cell(self) -> "Cell":
        self.milieu.organism.stress(1)
        return Cell(self.milieu)


typhon_heavy.register_facade(typhon_heavy.Facade(
    name="docnames",
    description="docnames: cell styles.",
    objects=[ZqStylesModuleMarkerInternal, Font, Cell],
    entries={"styles": ZqStylesModuleMarkerInternal},
    python_modules={"openpyxl.styles": "styles"},
))
