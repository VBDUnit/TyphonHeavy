# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Фасад с модулями Python (`python_modules`, 0.9.0) — для тестов `import` и `with`. ТОЛЬКО ДЛЯ ТЕСТОВ.

Два модуля:

    PIL     список точек входа: `from PIL import Image, ImageDraw`
    docx    одна точка входа и есть модуль: `import docx; docx.Document()`

У документа есть освобождающий метод — по нему `with` закрывает объект. Счётчик закрытий —
классовый: тесты `with` идут в текущем процессе и читают его напрямую.
"""

import typhon_heavy
from typhon_heavy import TyphonCustomType, typhon_type, typhon_visible, typhon_release


@typhon_type
class МодульныйДокумент(TyphonCustomType):
    TYPHON_DESCRIPTION = "A test document; close it when done."

    закрытий = 0

    @typhon_visible("Number of paragraphs.")
    @property
    def paragraphs(self) -> int:
        self.milieu.organism.stress(1)
        return 3

    @typhon_visible("Add a paragraph and return the count.")
    def add(self, text: str) -> int:
        self.milieu.organism.stress(1)
        return 4

    @typhon_visible("Close the document.")
    @typhon_release
    def close(self) -> None:
        self.milieu.organism.stress(1)
        type(self).закрытий += 1


@typhon_type
class МодульныйDocx(TyphonCustomType):
    TYPHON_DESCRIPTION = "Entry point of the test docx library."

    @typhon_visible("Create a new document.")
    def Document(self) -> МодульныйДокумент:
        self.milieu.organism.stress(1)
        return МодульныйДокумент(self.milieu)

    @typhon_visible("Library version.")
    @property
    def version(self) -> str:
        self.milieu.organism.stress(1)
        return "1.0"


@typhon_type
class МодульныйImage(TyphonCustomType):
    TYPHON_DESCRIPTION = "Entry point of the test imaging library."

    @typhon_visible("Width of a new image.")
    def width(self) -> int:
        self.milieu.organism.stress(1)
        return 640


@typhon_type
class МодульныйDraw(TyphonCustomType):
    TYPHON_DESCRIPTION = "Entry point for drawing."

    @typhon_visible("Count of primitives.")
    def primitives(self) -> int:
        self.milieu.organism.stress(1)
        return 3


typhon_heavy.register_facade(typhon_heavy.Facade(
    name="ModulesFacade",
    description="ModulesFacade: a tiny library used to check import of Python modules.",
    objects=[МодульныйDocx, МодульныйДокумент, МодульныйImage, МодульныйDraw],
    entries={"docx": МодульныйDocx, "Image": МодульныйImage, "ImageDraw": МодульныйDraw},
    python_modules={"docx": "docx", "PIL": ["Image", "ImageDraw"]},
))
