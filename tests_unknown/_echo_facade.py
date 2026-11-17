# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Фасад-эхо: говорит, ЧТО именно пришло ему аргументом. ТОЛЬКО ДЛЯ ТЕСТОВ (0.9.1).

Проверяет границу вызова: в фасад уходят только значения из белого списка — простые
питоновские, контейнеры из них и объекты своего фасада. Всё прочее — отказ до вызова.
"""

import typhon_heavy
from typhon_heavy import TyphonCustomType, typhon_type, typhon_visible


def _вид(x):
    """Полное описание типов значения, вглубь контейнеров."""
    if isinstance(x, (list, tuple)):
        return "%s[%s]" % (type(x).__name__, ",".join(_вид(э) for э in x))
    if isinstance(x, dict):
        return "dict[%s]" % ",".join("%s:%s" % (_вид(к), _вид(з)) for к, з in x.items())
    if isinstance(x, (set, frozenset)):
        return "set[%s]" % ",".join(sorted(_вид(э) for э in x))
    return "%s.%s" % (type(x).__module__, type(x).__name__)


@typhon_type
class ЭхоГраницы(TyphonCustomType):
    TYPHON_DESCRIPTION = "Echo of the boundary: tells what arrived as an argument."

    @typhon_visible("Describe the Python type of the argument, deep into containers.")
    def kind(self, x: str) -> str:
        # Аннотация — для детектора утечки кортизола (подбирает аргументы по ней); граница
        # аннотации аргументов не проверяет, поэтому сюда приходит что угодно из белого списка.
        self.milieu.organism.stress(1)
        return _вид(x)


typhon_heavy.register_facade(typhon_heavy.Facade(
    name="EchoFacade",
    description="EchoFacade: a test library that reports the types it receives.",
    objects=[ЭхоГраницы],
    entries={"echo": ЭхоГраницы},
))
