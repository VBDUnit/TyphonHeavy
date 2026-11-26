# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Фасад протокола объекта (0.10.0). ТОЛЬКО ДЛЯ ТЕСТОВ.

Отрезок — последовательность целых, как у звуковой библиотеки: `seg[i]`, `seg[a:b]`,
`seg + seg`, `0 + seg` (через отражённый `+`, отсюда `sum`), `len`, `in`, `for`, сравнения,
`str`/`repr`, `int`/`float`, унарные. Поток — объект с `@typhon_next`.

Пометки стоят прямо на дандерах: один метод служит обоим мирам. В обычном Python работают
дандеры, в TyphonHeavy — пометки. Тест «два мира» гоняет одни и те же действия там и там.
"""

import typhon_heavy
from typhon_heavy import (TyphonCustomType, typhon_type, typhon_visible, typhon_release,
                          typhon_getitem, typhon_setitem, typhon_delitem, typhon_delattr,
                          typhon_iter, typhon_next, typhon_len, typhon_contains, typhon_bool,
                          typhon_str, typhon_repr, typhon_int, typhon_float,
                          typhon_operator, typhon_unary, typhon_compare, typhon_exclude,
                          NOT_MINE, STOP)


class _Учёт(object):
    """Свой счётчик: сколько раз фасад звали (по имени метода)."""
    вызовы = {}


def _платить(self, имя, сколько=1):
    _Учёт.вызовы[имя] = _Учёт.вызовы.get(имя, 0) + 1
    self.milieu.organism.stress(сколько)


@typhon_type
class Отрезок(TyphonCustomType):
    TYPHON_DESCRIPTION = "A segment: a sequence of integers that supports the object protocol."

    def __init__(self, milieu):
        TyphonCustomType.__init__(self, milieu)
        self._д = []
        self._метки = {}

    def _новый(self, данные):
        н = Отрезок(self.milieu)
        н._д = list(данные)
        return н

    @typhon_visible("Make a segment from a list of integers. Returns a Segment.")
    def make(self, данные: list) -> "Отрезок":
        _платить(self, "make", 1 + len(данные))
        return self._новый(данные)

    @typhon_visible("Set a named tag on the segment; read it back with tag().")
    def set_tag(self, имя: str, значение: int) -> None:
        _платить(self, "set_tag")
        self._метки[имя] = значение

    @typhon_visible("Read a named tag, or None when it is not set.")
    def tag(self, имя: str) -> int:
        _платить(self, "tag")
        return self._метки.get(имя)

    @typhon_visible("Release the segment and its data.")
    @typhon_release
    def close(self) -> None:
        _платить(self, "close")
        self._д = []

    # ── индекс ──

    @typhon_getitem
    def __getitem__(self, ключ):
        _платить(self, "__getitem__")
        if isinstance(ключ, slice):
            return self._новый(self._д[ключ])
        if isinstance(ключ, tuple):
            # `seg[0:2, 1]` — для проверки кортежа срезов: описание ключа строкой.
            return ";".join("slice(%r,%r,%r)" % (к.start, к.stop, к.step)
                            if isinstance(к, slice) else repr(к) for к in ключ)
        if type(ключ) is not int:
            raise typhon_heavy.facade_kit.FacadeRefusal("type", "segment index must be int")
        return self._д[ключ]

    @typhon_setitem
    def __setitem__(self, ключ, значение):
        _платить(self, "__setitem__")
        if isinstance(ключ, slice):
            self._д[ключ] = list(значение)
        else:
            self._д[ключ] = значение

    @typhon_delitem
    def __delitem__(self, ключ):
        _платить(self, "__delitem__")
        del self._д[ключ]

    @typhon_delattr
    def drop_tag(self, имя):
        _платить(self, "drop_tag")
        del self._метки[имя]

    # ── размер, перебор, членство ──

    @typhon_len
    def __len__(self):
        _платить(self, "__len__")
        return len(self._д)

    @typhon_iter
    def __iter__(self):
        _платить(self, "__iter__")
        return iter(list(self._д))         # обычный Python; языку — см. iter_for_typhon

    @typhon_contains
    def __contains__(self, x):
        _платить(self, "__contains__")
        return x in self._д

    # ── операторы ──

    @typhon_operator("+")
    def __add__(self, другой):
        _платить(self, "__add__")
        if isinstance(другой, Отрезок):
            return self._новый(self._д + другой._д)
        if type(другой) is int:
            return self._новый([x + другой for x in self._д])
        return NOT_MINE

    @typhon_operator("+", reflected=True)
    def __radd__(self, другой):
        _платить(self, "__radd__")
        if type(другой) is int and другой == 0:
            return self                        # `sum(...)`: ноль слева
        if type(другой) is int:
            return self._новый([другой + x for x in self._д])
        return NOT_MINE

    @typhon_operator("*")
    def __mul__(self, n):
        _платить(self, "__mul__")
        if type(n) is not int:
            return NOT_MINE
        return self._новый(self._д * n)

    @typhon_operator("@")
    def __matmul__(self, other):
        _платить(self, "__matmul__")
        if type(other) is int:
            return len(self._д) + 10 * other
        return NOT_MINE

    @typhon_operator("@", reflected=True)
    def __rmatmul__(self, other):
        _платить(self, "__rmatmul__")
        if type(other) is int:
            return (other, len(self._д))
        return NOT_MINE

    @typhon_unary("-")
    def __neg__(self):
        _платить(self, "__neg__")
        return self._новый([-x for x in self._д])

    @typhon_unary("abs")
    def __abs__(self):
        _платить(self, "__abs__")
        return self._новый([abs(x) for x in self._д])

    # ── сравнения ──

    @typhon_compare("==")
    def __eq__(self, другой):
        _платить(self, "__eq__")
        if not isinstance(другой, Отрезок):
            return NOT_MINE
        return self._д == другой._д

    __hash__ = None

    @typhon_compare("<")
    def __lt__(self, другой):
        _платить(self, "__lt__")
        if not isinstance(другой, Отрезок):
            return NOT_MINE
        return len(self._д) < len(другой._д)

    # ── текст и числа ──

    @typhon_str
    def __str__(self):
        _платить(self, "__str__")
        return "Segment(%d)" % len(self._д)

    @typhon_repr
    def __repr__(self):
        _платить(self, "__repr__")
        return "<Segment %r>" % (self._д,)

    @typhon_int
    def __int__(self):
        _платить(self, "__int__")
        return sum(self._д)

    @typhon_float
    def __float__(self):
        _платить(self, "__float__")
        return float(sum(self._д)) / 2

    # ── в обычном Python есть, языку не даю ──

    @typhon_exclude
    def __ne__(self, другой):
        return not self.__eq__(другой)


@typhon_type
class Лента(TyphonCustomType):
    """Поток: `for x in tape` идёт через объект-курсор с `@typhon_next`."""
    TYPHON_DESCRIPTION = "A tape: a lazy stream of integers from start up to stop."

    def __init__(self, milieu):
        TyphonCustomType.__init__(self, milieu)
        self._до = 0

    @typhon_visible("Make a tape that yields 0, 1, ... up to n - 1. Returns a Tape.")
    def make(self, n: int) -> "Лента":
        _платить(self, "tape.make")
        л = Лента(self.milieu)
        л._до = n
        return л

    @typhon_iter
    def __iter__(self):
        _платить(self, "tape.iter")
        к = Курсор(self.milieu)
        к._до = self._до
        return к

    @typhon_bool
    def __bool__(self):
        _платить(self, "tape.bool")
        return self._до > 0


@typhon_type
class Курсор(TyphonCustomType):
    TYPHON_DESCRIPTION = "A cursor over a tape: one step at a time, internal to iteration."

    def __init__(self, milieu):
        TyphonCustomType.__init__(self, milieu)
        self._до = 0
        self._i = 0

    @typhon_next
    def step__typhon(self):
        _платить(self, "cursor.next")
        if self._i >= self._до:
            return STOP
        self._i += 1
        return self._i - 1

    @typhon_exclude
    def __iter__(self):
        return self

    @typhon_exclude
    def __next__(self):
        r = self.step__typhon()
        if r is STOP:
            raise StopIteration
        return r


@typhon_type
class Немой(TyphonCustomType):
    """Без единой пометки протокола: всё — нынешние отказы."""
    TYPHON_DESCRIPTION = "A mute object without any protocol support at all."

    @typhon_visible("Make a mute object that supports nothing but this method.")
    def make(self) -> "Немой":
        self.milieu.organism.stress(1)
        return Немой(self.milieu)


typhon_heavy.register_facade(typhon_heavy.Facade(
    name="ProtocolFacade",
    description="ProtocolFacade: a test library for the object protocol of package objects.",
    objects=[Отрезок, Лента, Курсор, Немой],
    entries={"seg": Отрезок, "tape": Лента, "mute": Немой},
))
