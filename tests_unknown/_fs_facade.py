# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""ТЕСТОВЫЙ фасад файловой системы: показывает, что milieu.sfs работает и правила соблюдаются.

⚠ Не эталон и не будущий `Files` — тот придёт следующим заходом. Здесь ровно столько, сколько
нужно, чтобы **прогнать попытку взлома скриптом на языке**, а не вызовом `resolve()` напрямую.

Разница существенная: `resolve()` показывает, что калькулятор считает верно, а не что цепочка
`скрипт → фронтенд → нормализация → слой → ядро` цела. Дыра может быть именно в стыке.
"""

import typhon_heavy
from typhon_heavy import typhon_type
from typhon_heavy import TyphonCustomType, typhon_visible


def _текст_ошибки(e):
    """Сообщение исключения без кода — то, что увидит скрипт.

    ⚠ Возвращается ОДИНАКОВО для скрытого и несуществующего: если тексты разойдутся, скрипт
    отличит одно от другого сравнением строк, и `hide_and_deny` перестанет скрывать.
    """
    if len(getattr(e, "args", ())) > 1:
        return str(e.args[1])
    return str(e)


@typhon_type
class Files(TyphonCustomType):
    """Доступ к файлам под правилами прогона."""

    TYPHON_DESCRIPTION = ("File access for the script. Every call goes through the access "
                          "rules of this run.")

    @typhon_visible("Read a file and return its bytes.")
    def read_bytes(self, path: str) -> bytes:
        self.milieu.organism.stress(1)
        return self.milieu.sfs.read_bytes(path)

    @typhon_visible("Write bytes to a file, replacing its contents.")
    def write_bytes(self, path: str, data: bytes) -> int:
        self.milieu.organism.stress(1)
        return self.milieu.sfs.write_bytes(path, data)

    @typhon_visible("List the names in a directory.")
    def listdir(self, path: str) -> list:
        self.milieu.organism.stress(1)
        return self.milieu.sfs.listdir(path)

    @typhon_visible("Whether a path exists and is reachable.")
    def exists(self, path: str) -> bool:
        self.milieu.organism.stress(1)
        return self.milieu.sfs.exists(path)

    @typhon_visible("Size of a file in bytes.")
    def size(self, path: str) -> int:
        self.milieu.organism.stress(1)
        return self.milieu.sfs.size(path)

    @typhon_visible("Create a directory.")
    def mkdir(self, path: str) -> None:
        self.milieu.organism.stress(1)
        self.milieu.sfs.mkdir(path)

    @typhon_visible("Rename a file. Both paths are checked against the rules.")
    def rename(self, src: str, dst: str) -> None:
        self.milieu.organism.stress(1)
        self.milieu.sfs.rename(src, dst)

    @typhon_visible("Try to read a file; return the error text instead of failing.")
    def try_read(self, path: str) -> str:
        """Ловит ошибку и отдаёт её ТЕКСТ — иначе скрипт не сможет сравнить сообщения между
        собой, а именно это и проверяет сценарий 9 попытки взлома."""
        self.milieu.organism.stress(1)
        try:
            self.milieu.sfs.read_bytes(path)
        except Exception as e:                                   # noqa: BLE001
            return _текст_ошибки(e)
        return "OK"

    @typhon_visible("Try to write to a file; return the error text instead of failing.")
    def try_write(self, path: str) -> str:
        self.milieu.organism.stress(1)
        try:
            self.milieu.sfs.write_bytes(path, b"x")
        except Exception as e:                                   # noqa: BLE001
            return _текст_ошибки(e)
        return "OK"

    @typhon_visible("Try to rename; return the error text instead of failing.")
    def try_rename(self, src: str, dst: str) -> str:
        self.milieu.organism.stress(1)
        try:
            self.milieu.sfs.rename(src, dst)
        except Exception as e:                                   # noqa: BLE001
            return _текст_ошибки(e)
        return "OK"


ФАСАД = typhon_heavy.Facade(
    name="TestFiles",
    description="TestFiles: a minimal file access facade used to verify the rules layer.",
    objects=[Files],
)

typhon_heavy.register_facade(ФАСАД)
