# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Фасад с точками входа и разделами — для тестов каталога и промпта. ТОЛЬКО ДЛЯ ТЕСТОВ.

Повторяет устройство настоящего фасада картинок в малом: класс с «служебным» именем
(`ImagingSubset`) скрипт видит под именем `Image`, рисовалка — под `ImageDraw`; часть членов
уходит в раздел `vector`. Хост, читающий каталог, о том, что внутри, не знает ничего: имена
берёт из `entries`.
"""

from typhon_heavy import typhon_type, typhon_visible, Facade, Group


@typhon_type
class Холст:
    TYPHON_DESCRIPTION = "A raster canvas created by Image.new."

    def __init__(self, milieu):
        self.milieu = milieu

    @typhon_visible("Width of the canvas in pixels.")
    def width(self) -> int:
        self.milieu.organism.stress(1)
        return 4

    @typhon_visible("vector::Render the canvas as an SVG text for vector output.")
    def to_svg(self) -> str:
        self.milieu.organism.stress(1)
        return "<svg/>"


@typhon_type
class ImagingSubset:
    TYPHON_DESCRIPTION = "Entry point of the imaging library: creates and opens images."

    def __init__(self, milieu):
        self.milieu = milieu

    @typhon_visible("Create a new blank canvas.")
    def new(self) -> Холст:
        self.milieu.organism.stress(1)
        return Холст(self.milieu)

    @typhon_visible("vector::Parse an SVG text into a canvas for vector work.")
    def from_svg(self, text: str) -> Холст:
        self.milieu.organism.stress(1)
        return Холст(self.milieu)


@typhon_type
class DrawSubset:
    TYPHON_DESCRIPTION = "Entry point for drawing on canvases."

    def __init__(self, milieu):
        self.milieu = milieu

    @typhon_visible("Count of drawing primitives this module knows about.")
    def primitives(self) -> int:
        self.milieu.organism.stress(1)
        return 3


ФАСАД = Facade(
    name="EntriesFacade",
    description="EntriesFacade: a tiny imaging library used to check entry points and sections.",
    objects=[ImagingSubset, DrawSubset, Холст],
    groups=[Group("vector", "SVG input and output for vector graphics")],
    entries={"Image": ImagingSubset, "ImageDraw": DrawSubset},
)
