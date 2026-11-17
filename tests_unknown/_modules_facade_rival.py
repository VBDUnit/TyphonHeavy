# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Соперник `_modules_facade`: заявляет тот же модуль `PIL`. ТОЛЬКО ДЛЯ ТЕСТОВ.

Выданные ОДНОМУ прогону вместе, два фасада сделали бы `from PIL import Image` неоднозначным —
это ошибка настройки хоста (`host_setup`) до старта скрипта. По отдельности — законны.
"""

import typhon_heavy
from typhon_heavy import TyphonCustomType, typhon_type, typhon_visible


@typhon_type
class СоперникImage(TyphonCustomType):
    TYPHON_DESCRIPTION = "Entry point of the rival imaging library."

    @typhon_visible("Width of a new image.")
    def width(self) -> int:
        self.milieu.organism.stress(1)
        return 1


typhon_heavy.register_facade(typhon_heavy.Facade(
    name="RivalFacade",
    description="RivalFacade: claims the same Python module as ModulesFacade.",
    objects=[СоперникImage],
    entries={"Image": СоперникImage},
    python_modules={"PIL": ["Image"]},
))
