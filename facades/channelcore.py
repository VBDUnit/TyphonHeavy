# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)
# external-environment

"""Эталонное ядро файловой системы поверх КАНАЛА к хозяину.

Данные лежат не на диске, а у вызывающего процесса в памяти. Ядро спрашивает их через канал.

## ⚠ Главное: тянуть ЦЕЛИКОМ, а не по кускам

Совет из п. 10 ТЗ, и он определяет, будет ли всё это работать с приемлемой скоростью.

Семь примитивов работают с **открытым файлом**: открыть, прочитать кусок, переместиться,
записать, закрыть. Превращая каждый в запрос через канал, на один файл получишь десятки
обменов.

```
open        → ОДИН запрос по каналу, получили байты, держим
readinto    → копируем из памяти. КАНАЛ НЕ ТРОГАЕТСЯ
seek        → двигаем позицию. КАНАЛ НЕ ТРОГАЕТСЯ
close       → отпустили байты
```

Может показаться, что тянуть целиком расточительно. Сравните с чтением с диска: там
ввод-вывод на **каждый** кусок. Один обмен через канал дешевле.

**Проверяется счётчиком обменов** — это требование п. 18.1 ТЗ, и без него незаметно, что ядро
дёргает канал на каждые 4 КБ.

## Протокол запросов — договор ЯДРА И ХОЗЯИНА

Библиотека его не знает и не разбирает. Здесь он простейший, потому что это эталон, а не
образец протокола:

```
b"GET <путь>"     → байты файла, либо пустота если нет
b"LIST <путь>"    → имена через \\n
b"STAT <путь>"    → b"F <размер>" | b"D" | b"" (нет)
```

Настоящее ядро вольно придумать что угодно — хоть двоичный формат, хоть JSON: библиотека
переносит непрозрачные байты.
"""


class ChannelCore(object):
    """Ядро, берущее данные у хозяина через канал.

    Канал приходит при создании. Его может не быть — тогда ядро говорит об этом явно, а не
    падает с непонятной ошибкой (п. 18.5 ТЗ).
    """

    def __init__(self, base=None, channel=None):
        self._base = base
        self._channel = channel
        self._open_files = {}          # handle → {"path", "data", "pos", "dirty"}
        self._next = 1
        # Счётчик обменов — для испытаний. Ядро эталонное, и оно обязано показывать, как
        # надо; счётчик делает это проверяемым, а не декларативным.
        self.exchanges = 0

    # ───────────────────────── канал ─────────────────────────

    def _ask(self, запрос):
        if self._channel is None:
            raise OSError(
                "this core works only over a channel: pass on_core_request in run parameters")
        self.exchanges += 1
        return self._channel.ask(запрос)

    # ───────────────────────── пути ─────────────────────────

    def normalize(self, path):
        путь = str(path).replace("\\", "/")
        if not путь.startswith("/"):
            основа = (self._base or "/").replace("\\", "/")
            путь = основа.rstrip("/") + "/" + путь
        части = []
        for кусок in путь.split("/"):
            if not кусок or кусок == ".":
                continue
            if кусок == "..":
                if части:
                    части.pop()
                continue
            части.append(кусок)
        return "/" + "/".join(части)

    def split(self, path):
        return "/", tuple(к for к in self.normalize(path).split("/") if к)

    def join(self, anchor, components):
        return "/" + "/".join(components)

    # ───────────────────────── содержимое ─────────────────────────

    def open(self, path, flags):
        """⚠ ОДИН обмен на файл. Дальше работа в памяти.

        Читаем целиком даже при открытии на запись: скрипт может дописать в середину, и без
        исходного содержимого мы бы его потеряли.
        """
        данные = self._ask(b"GET " + path.encode("utf-8"))
        handle = self._next
        self._next += 1
        self._open_files[handle] = {"path": path, "data": bytearray(данные),
                                    "pos": 0, "dirty": False}
        return handle

    def close(self, handle):
        """Отдать изменённое хозяину и отпустить память.

        Обмен только если писали: закрытие прочитанного файла канал не трогает.
        """
        состояние = self._open_files.pop(handle, None)
        if состояние is None:
            return
        if состояние["dirty"]:
            self._ask(b"PUT " + состояние["path"].encode("utf-8") + b"\n"
                      + bytes(состояние["data"]))

    def readinto(self, handle, mv):
        """⚠ КАНАЛ НЕ ТРОГАЕТСЯ. Копируем из памяти."""
        состояние = self._open_files[handle]
        данные = состояние["data"]
        кусок = данные[состояние["pos"]:состояние["pos"] + len(mv)]
        mv[:len(кусок)] = кусок
        состояние["pos"] += len(кусок)
        return len(кусок)

    def write(self, handle, data):
        """⚠ КАНАЛ НЕ ТРОГАЕТСЯ. Пишем в память, отдадим при закрытии."""
        состояние = self._open_files[handle]
        позиция = состояние["pos"]
        данные = состояние["data"]
        if позиция > len(данные):
            данные.extend(b"\x00" * (позиция - len(данные)))
        данные[позиция:позиция + len(data)] = bytes(data)
        состояние["pos"] = позиция + len(data)
        состояние["dirty"] = True
        return len(data)

    def seek(self, handle, offset, whence):
        """⚠ КАНАЛ НЕ ТРОГАЕТСЯ. Двигаем позицию."""
        состояние = self._open_files[handle]
        если_конец = len(состояние["data"])
        новая = offset if whence == 0 else (
            состояние["pos"] + offset if whence == 1 else если_конец + offset)
        состояние["pos"] = max(0, новая)
        return состояние["pos"]

    def truncate(self, handle, size):
        состояние = self._open_files[handle]
        del состояние["data"][size:]
        состояние["dirty"] = True

    def flush(self, handle):
        """Ничего не делает: данные уедут при закрытии, одним обменом."""

    # ───────────────────────── метаданные ─────────────────────────

    def stat(self, path):
        ответ = self._ask(b"STAT " + path.encode("utf-8"))
        if not ответ:
            return None
        if ответ[:1] == b"D":
            return {"size": 0, "kind": "dir", "mtime": 0.0, "atime": 0.0,
                    "btime": None, "metatime": None, "nlink": 1}
        try:
            размер = int(ответ.split(b" ", 1)[1])
        except (IndexError, ValueError):
            размер = 0
        return {"size": размер, "kind": "file", "mtime": 0.0, "atime": 0.0,
                "btime": None, "metatime": None, "nlink": 1}

    def lstat(self, path):
        # Ссылок за каналом нет по построению: хозяин отдаёт байты, а не файловую систему.
        # Виртуальный том ничего не делает специально — проверка на симлинки отработает
        # вхолостую, и это правильно.
        return self.stat(path)

    # ───────────────────────── пространство имён ─────────────────────────

    def listdir(self, path):
        ответ = self._ask(b"LIST " + path.encode("utf-8"))
        if not ответ:
            return []
        return [и.decode("utf-8", "replace") for и in ответ.split(b"\n") if и]

    def mkdir(self, path):
        self._ask(b"MKDIR " + path.encode("utf-8"))

    def rmdir(self, path):
        self._ask(b"RMDIR " + path.encode("utf-8"))

    def unlink(self, path):
        self._ask(b"DEL " + path.encode("utf-8"))

    def rename(self, src, dst):
        self._ask(b"MOVE " + src.encode("utf-8") + b"\n" + dst.encode("utf-8"))


def build_core(base=None, channel=None):
    """Точка входа для загрузчика ядер. Канал передаёт библиотека."""
    return ChannelCore(base=base, channel=channel)
