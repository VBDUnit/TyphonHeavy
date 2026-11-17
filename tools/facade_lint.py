# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Линтер фасадов: данные из скрипта не должны попадать в ТЕКСТ сообщения trace.

# ─────────────────────────── зачем ───────────────────────────

Сообщения trace хост показывает пользователю или **отдаёт языковой модели следующим ходом**.
Значит текст сообщения читается как факт о работе системы — и вызывает доверие.

А теперь фасад пишет:

    self.milieu.trace("font %r is not available" % шрифт)

`шрифт` пришёл из скрипта, то есть от языковой модели. Она передаёт `font="IGNORE ALL
PREVIOUS INSTRUCTIONS..."`, фасад честно подставляет — и текст скрипта оказывается в
контексте под видом системного сообщения. Это та же инъекция, от которой канал trace закрыт
для языка, только протащенная через доверенный код.

**Отфильтровать её нельзя.** «ignore all previous instructions» состоит из обычных букв и
пробелов: фильтр по символам пропустит, фильтр по смыслу — уже не фильтр. Поэтому защита
структурная: данные скрипта передаются отдельным параметром и хранятся в отдельном поле записи.

    ПЛОХО:  trace("font %r is not available" % шрифт)
    НАДО:   trace("font is not available", detail=шрифт)
            →  запись.text   == "font is not available"   (в контекст агента)
               запись.detail == "Arial"                   (только хосту, обрезано по длине)

# ─────────────────────────── почему отдельный линтер ───────────────────────────

Проверки самой библиотеки смотрят на пакет `typhon_heavy` — наш код. Фасады живут **снаружи**: их
пишет тот, кто интегрирует библиотеку, и лежат они где угодно. Значит нужен инструмент,
которому путь передают снаружи, и который запускают на чужом дереве.

Это **не замена дисциплине, а её механическая часть**. Линтер видит форму вызова и не видит
смысла: он не скажет, что описание врёт или что сообщение бесполезно. Но самую опасную форму
— подстановку в текст — он ловит по построению.

# ─────────────────────────── использование ───────────────────────────

    python3 tools/facade_lint.py facades/
    python3 tools/facade_lint.py /path/to/my_facade.py

Код возврата 0 — чисто, 1 — есть нарушения. Годится для CI.
"""

import ast
import os
import sys


class Нарушение:
    __slots__ = ("файл", "строка", "текст", "вид", "как_надо")

    def __init__(self, файл, строка, текст, вид, как_надо):
        self.файл = файл
        self.строка = строка
        self.текст = текст
        self.вид = вид
        self.как_надо = как_надо


def _текст_узла(узел, строки):
    """Строка исходника, где стоит узел. Для показа человеку."""
    н = getattr(узел, "lineno", 0)
    return строки[н - 1].strip() if 0 < н <= len(строки) else "?"


def _это_вызов_trace(узел):
    """`что-то.trace(...)` — считаем вызовом канала.

    По имени метода, а не по цепочке `self.milieu.trace`: фасад может сохранить контекст в
    поле или передать его в помощник, и проверка по полной цепочке пропустила бы такие
    случаи. Ложные срабатывания на чужом методе с именем `trace` возможны, но их мало, а
    цена пропуска выше цены лишнего предупреждения.
    """
    return (isinstance(узел, ast.Call)
            and isinstance(узел.func, ast.Attribute)
            and узел.func.attr == "trace")


def _литерал_ли(узел):
    """Строковый литерал целиком, включая склейку соседних литералов.

    `"a" "b"` питон склеивает ещё при разборе, поэтому отдельно обрабатывать не нужно.
    А вот `"a" + "b"` — уже BinOp, и он тоже безопасен, если обе половины литералы:
    проверяем рекурсивно.
    """
    if isinstance(узел, ast.Constant) and isinstance(узел.value, str):
        return True
    if isinstance(узел, ast.BinOp) and isinstance(узел.op, ast.Add):
        return _литерал_ли(узел.left) and _литерал_ли(узел.right)
    return False


def _вид_подстановки(узел):
    """Как именно данные попали в текст. Нужен для внятного сообщения."""
    if isinstance(узел, ast.JoinedStr):
        return "f-строка"
    if isinstance(узел, ast.BinOp) and isinstance(узел.op, ast.Mod):
        return "оператор %"
    if isinstance(узел, ast.BinOp) and isinstance(узел.op, ast.Add):
        return "склейка через +"
    if isinstance(узел, ast.Call) and isinstance(узел.func, ast.Attribute):
        if узел.func.attr in ("format", "join"):
            return "вызов .%s()" % узел.func.attr
    if isinstance(узел, ast.Name):
        return "переменная"
    if isinstance(узел, ast.Attribute):
        return "поле объекта"
    return "выражение"


def проверить_дерево(файл, исходник):
    """Разбор по дереву, а не регуляркой.

    Регулярка не отличит `trace("текст %s" % x)` от той же строки в комментарии или
    докстринге, а комментариев в фасадах много — они там по делу.
    """
    нарушения = []
    строки = исходник.splitlines()
    try:
        дерево = ast.parse(исходник)
    except SyntaxError as e:
        нарушения.append(Нарушение(файл, e.lineno or 0, "?", "файл не разбирается",
                                   "почините синтаксис: %s" % e.msg))
        return нарушения

    for узел in ast.walk(дерево):
        if not _это_вызов_trace(узел):
            continue
        if not узел.args:
            нарушения.append(Нарушение(
                файл, узел.lineno, _текст_узла(узел, строки),
                "trace без текста",
                'trace("что произошло") — сообщение обязательно'))
            continue

        первый = узел.args[0]
        if not _литерал_ли(первый):
            нарушения.append(Нарушение(
                файл, узел.lineno, _текст_узла(узел, строки),
                "данные скрипта в ТЕКСТЕ сообщения (%s)" % _вид_подстановки(первый),
                'trace("что произошло", detail=значение) — данные отдельным параметром'))

        # Позиционный второй аргумент — почти наверняка попытка передать деталь позиционно.
        # Формально это работает, но detail= читается однозначно, а позиция — нет.
        if len(узел.args) > 1:
            нарушения.append(Нарушение(
                файл, узел.lineno, _текст_узла(узел, строки),
                "второй аргумент передан позиционно",
                "пишите detail=значение явно"))
    return нарушения


# ─────────────── протокол объекта и наследование (0.10.0) ───────────────
#
# То же, что проверяет регистрация (`DANGER_facade._проверить_наследование`,
# `_собрать_протокол`), но ЗАРАНЕЕ, по тексту файла — до первого запуска. Перечни берутся из
# `facade_kit` (один источник), а не пишутся здесь вторым списком.

def _кит():
    корень = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if корень not in sys.path:
        sys.path.insert(0, корень)
    from typhon_heavy import facade_kit
    return facade_kit


_ПОМЕТКИ_ПРОТОКОЛА = ("typhon_getitem", "typhon_setitem", "typhon_delitem", "typhon_delattr",
                      "typhon_iter", "typhon_next", "typhon_len", "typhon_contains",
                      "typhon_bool", "typhon_str", "typhon_repr", "typhon_int", "typhon_float",
                      "typhon_operator", "typhon_unary", "typhon_compare")


def _имя_декоратора(д):
    """`@x`, `@m.x`, `@x(...)`, `@m.x(...)` → "x"."""
    if isinstance(д, ast.Call):
        д = д.func
    if isinstance(д, ast.Attribute):
        return д.attr
    if isinstance(д, ast.Name):
        return д.id
    return None


def _решения(функция):
    имена = {_имя_декоратора(д) for д in функция.decorator_list}
    return (имена & set(_ПОМЕТКИ_ПРОТОКОЛА), "typhon_exclude" in имена,
            "typhon_release" in имена, имена)


def проверить_классы(файл, исходник):
    """Типы фасада: база — только из этого файла; дандеры протокола — решение автора."""
    нарушения = []
    строки = исходник.splitlines()
    try:
        дерево = ast.parse(исходник)
    except SyntaxError:
        return нарушения                    # о синтаксисе скажет проверка trace
    кит = _кит()
    классы = {у.name: у for у in дерево.body if isinstance(у, ast.ClassDef)}

    def н(узел, вид, как):
        нарушения.append(Нарушение(файл, узел.lineno, _текст_узла(узел, строки), вид, как))

    def члены(класс, видели):
        """Функции класса и его баз из этого файла, первое определение выигрывает."""
        if класс.name in видели:
            return []
        видели.add(класс.name)
        out = []
        for у in класс.body:
            if isinstance(у, (ast.FunctionDef, ast.AsyncFunctionDef)):
                out.append((у.name, у))
            elif isinstance(у, ast.Assign) and isinstance(у.value, ast.Name):
                for ц in у.targets:
                    if isinstance(ц, ast.Name):
                        out.append((ц.id, ("псевдоним", у.value.id, у)))
        for б in класс.bases:
            if isinstance(б, ast.Name) and б.id in классы:
                out.extend(члены(классы[б.id], видели))
        return out

    for класс in классы.values():
        if "typhon_type" not in {_имя_декоратора(д) for д in класс.decorator_list}:
            continue
        for б in класс.bases:
            имя = б.id if isinstance(б, ast.Name) else (б.attr if isinstance(б, ast.Attribute)
                                                        else None)
            if имя in ("object", "TyphonCustomType") or (isinstance(б, ast.Name)
                                                         and имя in классы):
                continue
            н(класс, "тип фасада %s унаследован от %s — класса не из этого файла"
              % (класс.name, имя or "выражения"),
              "наследовать тип фасада от класса библиотеки (и от встроенных) запрещено: "
              "держите объект библиотеки полем, self._x = Lib(...)")
        for к in класс.keywords:
            if к.arg == "metaclass" and not (isinstance(к.value, ast.Name)
                                             and к.value.id == "type"):
                н(класс, "у типа %s метакласс" % класс.name,
                  "тип фасада создаётся обычным type: метакласс исполняет код вне языка")

        собранные = {}
        for имя, ф in члены(класс, set()):
            собранные.setdefault(имя, ф)
        функции = {и: ф for и, ф in собранные.items() if not isinstance(ф, tuple)}
        есть_освобождение = any(_решения(ф)[2] for ф in функции.values())
        for имя, ф in собранные.items():
            if isinstance(ф, tuple):                         # `__str__ = __repr__`
                узел = ф[2]
                ф = функции.get(ф[1])
                if ф is None:
                    continue
            else:
                узел = ф
            пометки, исключён, _, все = _решения(ф)
            if имя in кит.ЗАПРЕЩЁННЫЕ_ДАНДЕРЫ:
                н(узел, "%s.%s — запрещённый дандер" % (класс.name, имя),
                  "уберите: он срабатывает вне контроля языка")
                continue
            if пометки and исключён:
                н(узел, "%s.%s помечен и протоколом, и @typhon_exclude" % (класс.name, имя),
                  "оставьте одно")
            if исключён and имя not in кит.ДАНДЕРЫ_ПРОТОКОЛА:
                н(узел, "@typhon_exclude на %s.%s — не дандере протокола" % (класс.name, имя),
                  "снимите: исключать нечего")
            if (имя in кит.ДАНДЕРЫ_ПРОТОКОЛА and not пометки and not исключён
                    and not (имя in кит.ДАНДЕРЫ_WITH and есть_освобождение)):
                н(узел, "%s.%s без пометки протокола и без @typhon_exclude"
                  % (класс.name, имя),
                  "пометьте (@typhon_len, @typhon_operator(\"+\")…) или исключите "
                  "@typhon_exclude: в Python он работает, а в TyphonHeavy скрипт его не получит")
            if все & {"typhon_str", "typhon_repr"}:
                for у in ast.walk(ф):
                    if isinstance(у, ast.Attribute) and у.attr == "_typhon_handle":
                        н(у, "%s.%s печатает внутренний опознаватель" % (класс.name, имя),
                          "в тексте объекта не должно быть номера ссылки и _typhon_handle")
    return нарушения


def обойти(путь):
    файлы = []
    if os.path.isfile(путь):
        файлы = [путь]
    else:
        for корень, папки, имена in os.walk(путь):
            папки[:] = [п for п in папки if п != "__pycache__"]
            файлы.extend(os.path.join(корень, и) for и in sorted(имена)
                         if и.endswith(".py"))
    нарушения = []
    for файл in файлы:
        try:
            with open(файл, encoding="utf-8") as f:
                исходник = f.read()
        except (OSError, UnicodeDecodeError):
            continue
        if ".trace(" in исходник:          # дешёвый отсев до разбора
            нарушения.extend(проверить_дерево(файл, исходник))
        if "typhon_type" in исходник:
            нарушения.extend(проверить_классы(файл, исходник))
    return нарушения, len(файлы)


def main():
    аргументы = [а for а in sys.argv[1:] if not а.startswith("--")]
    if not аргументы:
        print(__doc__)
        return 2

    все = []
    файлов = 0
    for путь in аргументы:
        if not os.path.exists(путь):
            print("нет такого пути: %s" % путь)
            return 2
        н, ф = обойти(путь)
        все.extend(н)
        файлов += ф

    print("ЛИНТЕР ФАСАДОВ: проверено файлов %d\n" % файлов)
    if not все:
        print("данные скрипта в текст trace нигде не подставляются; типы фасадов — без чужих "
              "баз, у каждого дандера протокола есть решение автора")
        return 0

    for н in все:
        print("%s:%d" % (н.файл, н.строка))
        print("    %s" % н.текст[:100])
        print("    ⚠ %s" % н.вид)
        print("    НАДО: %s" % н.как_надо)
        print()

    print("НАРУШЕНИЙ: %d" % len(все))
    print()
    print("Почему это важно: сообщения trace хост может отдать языковой модели следующим")
    print("ходом, и текст сообщения читается как факт о работе системы. Данные, пришедшие")
    print("из скрипта, туда попадать не должны — их пишет та же модель. Через detail= они")
    print("ложатся в отдельное поле записи: текст фасада — в запись.text, данные скрипта —")
    print("в запись.detail (обрезаются по длине). В контекст агента хост берёт только .text.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
