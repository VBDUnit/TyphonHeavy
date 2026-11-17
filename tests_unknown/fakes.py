# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Подделки четырёх стыков. ТОЛЬКО ДЛЯ ИСПЫТАНИЙ.

## Зачем они

Не «заглушки ради заглушек», а возможность **отрезать** уровень. Собрав всё целиком и получив
«не работает», не узнаешь, где именно: три подставляемые части на разных уровнях, два
процесса, кадры двух видов и вложенные запросы посреди работы.

    подделка обработчика   возвращает заготовленное
    подделка канала        ядро зовёт ask(), отвечает функция рядом
    подделка ядра          отвечает на 17 примитивов из словаря в памяти
    подделка интерфейса    процессов нет, «труба» — очередь в памяти

## ⚠ Сбой должен быть УПРАВЛЯЕМЫМ

Нельзя проверять «а что если труба порвётся», ломая настоящую трубу: воспроизвести не выйдет,
и тест станет плавающим. Поэтому каждая подделка ломается **по команде** — тогда каждый
сценарий сбоя это воспроизводимый тест, а не случайность.

## ⚠ Подделка сама покрыта тестами

Иначе ошибку ищут в проверяемом коде, а она в проверялке. Соседняя сессия на этом
обожглась: три её теста ничего не проверяли, потому что **подделка была слишком удобной** —
отвечала мгновенно и всегда отдавала кадр целиком, так что ни очередь, ни цикл добора ни разу
не понадобились.

Отсюда правило: подделка обязана уметь вести себя **неудобно** — задерживать, рвать, молчать.
"""

import asyncio
import time


# ─────────────────────────── обработчик хозяина ───────────────────────────

class FakeHandler(object):
    """Обработчик запросов ядра. Отвечает заготовленным и ломается по команде.

    Считает вызовы и хранит все полученные запросы: без этого не проверить, что байты дошли
    **неизменными** и что ответы не перепутаны.
    """

    def __init__(self, reply=b"", replies=None):
        self.reply = reply                 # что отвечать по умолчанию
        self.replies = list(replies or ())  # или по очереди, если задано
        self.requests = []                  # что получили — для сверки байт в байт
        self.calls = 0

        # ── чем ломаться, по команде ──
        self.raise_error = None             # бросить это исключение
        self.delay = 0.0                    # ответить через N секунд
        self.hang = False                   # не ответить вовсе
        self.return_non_bytes = None        # вернуть не байты
        self.return_none = False            # вернуть None
        self.echo = False                   # вернуть запрос как ответ

    def __call__(self, request):
        self.calls += 1
        self.requests.append(bytes(request))

        if self.raise_error is not None:
            raise self.raise_error
        if self.hang:
            # Не «вечно», а достаточно долго: вечное ожидание в тесте — это зависший тест.
            time.sleep(3600)
        if self.delay:
            time.sleep(self.delay)
        if self.return_none:
            return None
        if self.return_non_bytes is not None:
            return self.return_non_bytes
        if self.echo:
            return bytes(request)
        if self.replies:
            return self.replies.pop(0)
        return self.reply


class AsyncFakeHandler(FakeHandler):
    """То же, но корутина: обработчик хозяина по контракту асинхронный."""

    async def __call__(self, request):                           # type: ignore[override]
        self.calls += 1
        self.requests.append(bytes(request))
        if self.raise_error is not None:
            raise self.raise_error
        if self.hang:
            await asyncio.sleep(3600)
        if self.delay:
            await asyncio.sleep(self.delay)
        if self.return_none:
            return None
        if self.return_non_bytes is not None:
            return self.return_non_bytes
        if self.echo:
            return bytes(request)
        if self.replies:
            return self.replies.pop(0)
        return self.reply


# ─────────────────────────── канал ───────────────────────────

class FakeChannel(object):
    """Подделка канала для ядра: `ask` отвечает функцией рядом.

    Нужна уровню 3: ядро проверяется БЕЗ процессов и труб, а счётчик обменов показывает,
    тянет ли оно файл целиком или дёргает канал на каждый кусок.
    """

    def __init__(self, answer=None):
        self.answer = answer or (lambda запрос: b"")
        self.requests = []
        self.exchanges = 0
        self.fail_with = None               # ломаться по команде

    def ask(self, request):
        self.exchanges += 1
        self.requests.append(bytes(request))
        if self.fail_with is not None:
            raise self.fail_with
        return self.answer(bytes(request))


# ─────────────────────────── ядро файловой системы ───────────────────────────

class FakeCore(object):
    """Ядро из словаря в памяти. Отвечает на примитивы, не трогая диск.

    ⚠ Держит содержимое в словаре `files`, а не выдумывает: проверяется поведение слоёв над
    ядром, и ядро должно быть предсказуемым. Всё, что за ядром, — его дело, и здесь этой
    своеобразности намеренно минимум.
    """

    def __init__(self, files=None, channel=None):
        self.files = dict(files or {})      # путь → байты
        self.dirs = set()
        self.channel = channel
        self.calls = []                     # какие примитивы звали — для счётчиков

    # ── пути ──

    def normalize(self, path):
        путь = str(path).replace("\\", "/")
        if not путь.startswith("/"):
            путь = "/" + путь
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
        части = tuple(к for к in self.normalize(path).split("/") if к)
        return "/", части

    def join(self, anchor, components):
        return self.normalize("/" + "/".join(components))

    # ── содержимое ──

    def open(self, path, flags):
        self.calls.append(("open", path))
        if self.channel is not None:
            # ⚠ ОДИН запрос на файл, дальше работа в памяти. Это и есть образец из п. 10 ТЗ:
            # семь примитивов работают с открытым файлом, и превращать каждый в обмен
            # значило бы десятки обменов вместо одного.
            данные = self.channel.ask(b"GET " + path.encode("utf-8"))
            self.files[path] = данные
        return {"path": path, "pos": 0}

    def close(self, handle):
        self.calls.append(("close", handle.get("path")))

    def readinto(self, handle, mv):
        self.calls.append(("readinto", handle.get("path")))
        данные = self.files.get(handle["path"], b"")
        кусок = данные[handle["pos"]:handle["pos"] + len(mv)]
        mv[:len(кусок)] = кусок
        handle["pos"] += len(кусок)
        return len(кусок)

    def write(self, handle, data):
        self.calls.append(("write", handle.get("path")))
        self.files[handle["path"]] = self.files.get(handle["path"], b"") + bytes(data)
        return len(data)

    def seek(self, handle, offset, whence):
        self.calls.append(("seek", handle.get("path")))
        handle["pos"] = offset
        return offset

    def truncate(self, handle, size):
        self.calls.append(("truncate", handle.get("path")))

    def flush(self, handle):
        self.calls.append(("flush", handle.get("path")))

    # ── метаданные ──

    def stat(self, path):
        self.calls.append(("stat", path))
        if path in self.files:
            return {"size": len(self.files[path]), "kind": "file", "mtime": 0.0,
                    "atime": 0.0, "btime": None, "metatime": None, "nlink": 1}
        if path in self.dirs:
            return {"size": 0, "kind": "dir", "mtime": 0.0, "atime": 0.0,
                    "btime": None, "metatime": None, "nlink": 2}
        return None

    def lstat(self, path):
        return self.stat(path)

    # ── пространство имён ──

    def listdir(self, path):
        self.calls.append(("listdir", path))
        основа = path.rstrip("/") + "/"
        имена = set()
        for п in list(self.files) + list(self.dirs):
            if п.startswith(основа):
                имена.add(п[len(основа):].split("/")[0])
        return sorted(имена)

    def mkdir(self, path):
        self.calls.append(("mkdir", path))
        self.dirs.add(path)

    def rmdir(self, path):
        self.calls.append(("rmdir", path))
        self.dirs.discard(path)

    def unlink(self, path):
        self.calls.append(("unlink", path))
        self.files.pop(path, None)

    def rename(self, src, dst):
        self.calls.append(("rename", src))
        if src in self.files:
            self.files[dst] = self.files.pop(src)

    def count(self, имя):
        """Сколько раз звали примитив. Счётчик обязателен: без него не видно, тянет ли ядро
        файл целиком или дёргает канал на каждый кусок."""
        return sum(1 for и, _ in self.calls if и == имя)


def build_core(base=None, channel=None):
    """Точка входа для загрузчика ядер: модуль обязан объявлять `build_core`."""
    return FakeCore(channel=channel)
