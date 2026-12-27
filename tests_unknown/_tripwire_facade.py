# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Растяжка (0.10.0): фасад, у которого КАЖДЫЙ дандер Python при вызове пишет себя в журнал.
ТОЛЬКО ДЛЯ ТЕСТОВ.

Закалка (ТЗ 3.2): ни одна строка Typhon не должна неявно дёргать дандер у настоящего объекта
фасада — истинность, длину, хэш, текст, сравнение, доступ к полю. Через растяжку прогоняется
весь жизненный цикл, и журнал показывает, что звали.

Два типа:

  Растяжка        все дандеры протокола под `@typhon_exclude`: язык не вправе звать НИ ОДНОГО
                  дандера — журнал после любого скрипта пуст;
  Помеченная      дандеры протокола помечены своими пометками (по таблице `ПРОТОКОЛ`, не
                  списком здесь): в журнале — только помеченные.

Запрещённые дандеры (`__getattr__`, `__setattr__`, `__del__`…) не объявлены: регистрация их
не пропустит, это проверяется отдельно.
"""

import typhon_heavy
from typhon_heavy import facade_kit as _kit
from typhon_heavy import TyphonCustomType, typhon_type, typhon_visible, typhon_release

ЖУРНАЛ = []

# Все дандеры, которые класс вправе объявить, кроме `__init__`/`__new__` и запрещённых.
# Протокольные берутся из таблицы; прочие — перечень Python (модель данных).
_ПРОЧИЕ = (
    "__hash__", "__format__", "__sizeof__", "__reduce__", "__reduce_ex__", "__copy__",
    "__deepcopy__", "__dir__", "__getstate__", "__setstate__", "__index__", "__round__",
    "__trunc__", "__floor__", "__ceil__", "__complex__", "__bytes__", "__fspath__",
    "__length_hint__", "__reversed__", "__missing__", "__call__", "__matmul__", "__rmatmul__",
    "__divmod__", "__rdivmod__", "__iadd__", "__isub__", "__imul__", "__itruediv__",
    "__ifloordiv__", "__imod__", "__ipow__", "__iand__", "__ior__", "__ixor__", "__ilshift__",
    "__irshift__", "__imatmul__", "__get__", "__set__", "__delete__", "__set_name__",
    "__buffer__", "__release_buffer__", "__await__", "__aiter__", "__anext__", "__aenter__",
    "__aexit__", "__mro_entries__",
)
ДАНДЕРЫ_ПРОТОКОЛА = tuple(sorted(_kit.ДАНДЕРЫ_ПРОТОКОЛА))


def _ловушка(имя, ответ=NotImplemented):
    def ловушка(self, *a, **k):
        ЖУРНАЛ.append(имя)
        self.milieu.organism.stress(1)          # законный вызов через границу обязан платить
        return ответ
    ловушка.__name__ = имя
    return ловушка


# Что помеченный дандер возвращает, чтобы пройти проверку возврата.
_ОТВЕТЫ = {"value": 1, "none": None, "bool": True, "len": 0, "str": "x", "int": 1,
           "float": 1.0, "iter": [], "next": _kit.STOP, "value|mine": _kit.NOT_MINE,
           "bool|mine": _kit.NOT_MINE}


def _члены_растяжки(помечать):
    члены = {}
    for имя in _ПРОЧИЕ:
        члены[имя] = _ловушка(имя)
    for имя in ДАНДЕРЫ_ПРОТОКОЛА:
        пометки = [п for п in _kit.ПРОТОКОЛ if имя in п.дандеры]
        if помечать and пометки:
            п = пометки[0]
            ф = _ловушка(имя, _ОТВЕТЫ[п.возврат])
            ф.__dict__[_kit.PROTOCOL_ATTR] = (п.ключ,)
        else:
            ф = _kit.typhon_exclude(_ловушка(имя))
        члены[имя] = ф
    return члены


class _Основа(TyphonCustomType):
    """Обычные члены — те же у обоих типов."""

    @staticmethod
    def TYPHON_RETURNABLE(объект, serotonin):
        serotonin.stress(1)
        return {"size": объект._размер}
    ЖУРНАЛ = ЖУРНАЛ          # тесту: модуль фасада в sys.modules не кладётся

    def __init__(self, milieu):
        TyphonCustomType.__init__(self, milieu)
        object.__setattr__(self, "_размер", 1)

    @typhon_visible("Return another object of the same type.")
    def other(self) -> "Растяжка":
        self.milieu.organism.stress(1)
        return type(self)(self.milieu)

    @typhon_visible("Return the same object back.")
    def same(self) -> "Растяжка":
        self.milieu.organism.stress(1)
        return self

    @typhon_visible("Take any value and return how many items it has.")
    def take(self, x: list) -> int:
        self.milieu.organism.stress(1)
        return len(x)

    @typhon_visible("Fail inside the package on purpose.")
    def fail(self) -> int:
        self.milieu.organism.stress(1)
        raise RuntimeError("нарочно")

    @typhon_visible("Size of the object; can be written.")
    @property
    def size(self) -> int:
        self.milieu.organism.stress(1)
        return self._размер

    @size.setter
    def size(self, n):
        self.milieu.organism.stress(1)
        object.__setattr__(self, "_размер", n)

    @typhon_visible("Release the object.")
    @typhon_release
    def close(self) -> None:
        self.milieu.organism.stress(1)


Растяжка = typhon_type(type("Растяжка", (_Основа,), dict(
    _члены_растяжки(False),
    TYPHON_DESCRIPTION="A tripwire object: every dunder logs itself when called.",
    __module__=__name__)))

Помеченная = typhon_type(type("Помеченная", (_Основа,), dict(
    _члены_растяжки(True),
    TYPHON_DESCRIPTION="A tripwire object with every protocol dunder marked.",
    __module__=__name__)))

# Аннотации возврата ссылаются на «Растяжка»; у помеченной `other`/`same` вернут её саму —
# имя в аннотации должно совпадать с фактическим классом.
def _перепривязать(класс):
    for имя in ("other", "same"):
        старый = _Основа.__dict__[имя]
        def новый(self, _ст=старый):
            return _ст(self)
        новый.__name__ = имя
        новый.__annotations__ = {"return": класс.__name__}
        новый.__dict__.update(старый.__dict__)
        setattr(класс, имя, новый)


_перепривязать(Помеченная)


typhon_heavy.register_facade(typhon_heavy.Facade(
    name="TripwireFacade",
    description="TripwireFacade: a test library whose objects log every dunder call.",
    objects=[Растяжка, Помеченная],
    entries={"trip": Растяжка, "marked": Помеченная},
))
