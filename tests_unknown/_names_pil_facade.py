# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Pillow-подобный фасад для имён типов как в Python (0.11.0). ТОЛЬКО ДЛЯ ТЕСТОВ.

Модуль `PIL.Image` (тип-модуль, внутреннее имя класса — маркер), тип `PIL.Image.Image`
(полное имя), тип `Font` с конструктором. Внутреннее имя класса-модуля не должно появиться
ни в одном тексте, видимом скрипту, — его ищет тест перебором путей ошибок."""

import typhon_heavy
from typhon_heavy import (TyphonCustomType, typhon_type, typhon_visible, typhon_release,
                          typhon_constructor, typhon_len)


@typhon_type
class Font(TyphonCustomType):
    TYPHON_DESCRIPTION = "A font: a name and a size."

    def __init__(self, milieu):
        TyphonCustomType.__init__(self, milieu)
        self._имя = "default"
        self._размер = 10

    @typhon_constructor
    def setup(self, name: str = "default", size: int = 10) -> None:
        self.milieu.organism.stress(1)
        if type(size) is not int or size <= 0:
            raise typhon_heavy.facade_kit.FacadeRefusal("value", "size must be a positive int")
        self._имя = name
        self._размер = size

    @typhon_visible("The size of the font in points.")
    @property
    def size(self) -> int:
        self.milieu.organism.stress(1)
        return self._размер


@typhon_type
class Image(TyphonCustomType):
    TYPHON_DESCRIPTION = "A picture: width, height and the font used for text."
    TYPHON_QUALNAME = "PIL.Image.Image"

    def __init__(self, milieu):
        TyphonCustomType.__init__(self, milieu)
        self._ш = 0
        self._в = 0
        self._шрифт = None

    @typhon_visible("Width in pixels.")
    @property
    def width(self) -> int:
        self.milieu.organism.stress(1)
        return self._ш

    @typhon_visible("Use a font for text; returns its size.")
    def use_font(self, font: "Font") -> int:
        self.milieu.organism.stress(1)
        self._шрифт = font
        return font._размер

    @typhon_visible("+::Render the picture as SVG text (an extra of this environment).")
    def to_svg(self) -> str:
        self.milieu.organism.stress(1)
        return "<svg width='%d'/>" % self._ш

    @typhon_visible("A copy of the picture.")
    def copy(self) -> "Image":
        self.milieu.organism.stress(1)
        к = Image(self.milieu)
        к._ш, к._в = self._ш, self._в
        return к

    @typhon_len
    def __len__(self):
        self.milieu.organism.stress(1)
        return self._ш

    @typhon_visible("Close the picture.")
    @typhon_release
    def close(self) -> None:
        self.milieu.organism.stress(1)


@typhon_type
class ZqPilModuleMarkerInternal(TyphonCustomType):
    TYPHON_DESCRIPTION = "Pictures: create them and fonts for them."
    TYPHON_MODULE = "PIL.Image"
    TYPHON_EXPORTS = {"Image": Image, "Font": Font}

    def __init__(self, milieu):
        TyphonCustomType.__init__(self, milieu)

    @typhon_visible("Create a picture of the given size.")
    def new(self, width: int, height: int) -> "Image":
        self.milieu.organism.stress(1)
        к = Image(self.milieu)
        к._ш, к._в = width, height
        return к

    @typhon_visible("This module itself (for `PIL.Image` style access).")
    @property
    def itself(self) -> "ZqPilModuleMarkerInternal":
        self.milieu.organism.stress(1)
        return self


typhon_heavy.register_facade(typhon_heavy.Facade(
    name="pilnames",
    description="pilnames: pictures and fonts.",
    objects=[ZqPilModuleMarkerInternal, Image, Font],
    entries={"Image": ZqPilModuleMarkerInternal},
    python_modules={"PIL.Image": "Image"},
))
