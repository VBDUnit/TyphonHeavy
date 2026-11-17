# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Фасад, принимающий файл скрипта (0.10.0): жетон `facade_kit.ScriptFileToken`.
ТОЛЬКО ДЛЯ ТЕСТОВ. Работает и в обычном Python — с двоичным файлом `open(path, "rb")`."""

import typhon_heavy
from typhon_heavy import facade_kit as kit
from typhon_heavy import TyphonCustomType, typhon_type, typhon_visible


@typhon_type
class Читатель(TyphonCustomType):
    TYPHON_DESCRIPTION = "A reader that accepts files opened by the script in binary mode."

    def __init__(self, milieu):
        TyphonCustomType.__init__(self, milieu)
        self._держу = None

    @typhon_visible("Read the whole file in chunks and return its bytes.")
    def load(self, f: bytes) -> bytes:
        self.milieu.organism.stress(1)
        if not kit.is_script_file(f):
            raise kit.FacadeRefusal("type", "load() takes a file opened with 'rb'")
        куски = []
        while True:
            кусок = kit.script_file_read(f, 4096)
            if not кусок:
                break
            куски.append(кусок)
        данные = b"".join(куски)
        # Байты уходят скрипту — память фасада отпущена.
        self.milieu.organism.release(len(данные))
        return данные

    @typhon_visible("Read up to n bytes and keep them inside; returns how many were read.")
    def hold(self, f: bytes, n: int) -> int:
        self.milieu.organism.stress(1)
        данные = kit.script_file_read(f, n)
        return len(данные)                     # память НЕ отпущена — держит фасад

    @typhon_visible("Write bytes into a file opened with 'wb'; returns how many were written.")
    def save(self, f: bytes, data: bytes) -> int:
        self.milieu.organism.stress(1)
        return kit.script_file_write(f, data)

    @typhon_visible("Return the path of the file as the script wrote it.")
    def name(self, f: bytes) -> str:
        self.milieu.organism.stress(1)
        return kit.script_file_name(f)

    @typhon_visible("Keep the file to use it later (which is not allowed).")
    def keep(self, f: bytes) -> None:
        self.milieu.organism.stress(1)
        self._держу = f

    @typhon_visible("Read from the file kept earlier.")
    def use_kept(self) -> bytes:
        self.milieu.organism.stress(1)
        return kit.script_file_read(self._держу, 10)


typhon_heavy.register_facade(typhon_heavy.Facade(
    name="FileTokenFacade",
    description="FileTokenFacade: a test library whose methods take script files.",
    objects=[Читатель],
    entries={"reader": Читатель},
))
