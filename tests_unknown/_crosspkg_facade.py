# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Недисциплинированный фасад: метод возвращает объект ЧУЖОГО пакета. ТОЛЬКО ДЛЯ ТЕСТОВ.

⚠ Архитектурно такой фасад невалиден: библиотеки автономны, написаны на голом stdlib и друг
про друга не знают — принимать и отдавать чужие типы им нечем.

Но проверка на возврате нужна вторым поясом: недисциплинированный фасад должен упереться в
отказ, а не протащить объект необъявленного пакета в язык.
"""

import os

import typhon_heavy
from typhon_heavy import typhon_type
from typhon_heavy import TyphonCustomType, typhon_visible

# ⚠ Чужой пакет грузится ПРИ ИМПОРТЕ этого файла, а не при вызове метода.
#
# Причина: реестр проверяет аннотации возврата в момент регистрации — тип, который метод
# обещает вернуть, обязан быть уже известен. Без этого файл просто не загрузится, и до
# второго пояса дело не дойдёт.
#
# Так и получается настоящий недисциплинированный фасад: он ЗНАЕТ про чужой пакет и умеет
# отдавать его объекты. Архитектурно это невалидно — библиотеки автономны, — но проверка на
# возврате обязана поймать именно такой случай.
from typhon_heavy.values import DANGER_factory as _factory

_ЧУЖОЙ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_facades_sample.py")
_чужой_модуль = _factory.load_facade_module(_ЧУЖОЙ)
Картинка = _чужой_модуль.Картинка


@typhon_type
class Проводник(TyphonCustomType):
    TYPHON_DESCRIPTION = "Returns an object that belongs to a different package."

    # ⚠ Аннотация — имя чужого типа, а не `object`: иначе отказ приходит раньше, от проверки
    # соответствия аннотации, и до второго пояса дело не доходит. Первая версия теста так и
    # сделала и проверяла не то.
    @typhon_visible("Return an object of a foreign package. Should be refused.")
    def чужой(self) -> "Картинка":
        self.milieu.organism.stress(1)
        # Отдаём объект ЧУЖОГО пакета. Так делать нельзя — проверка на возврате обязана это
        # поймать, если пакет не объявлен на прогоне.
        return Картинка(self.milieu)


typhon_heavy.register_facade(typhon_heavy.Facade(
    name="CrossPkg",
    description="CrossPkg: a facade that returns objects of another package.",
    objects=[Проводник],
))
