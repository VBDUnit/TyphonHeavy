# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Фасад, читающий настройки модулей-поставщиков, — для тестов `provider_settings`. ТОЛЬКО ДЛЯ ТЕСТОВ.

Читает настройки так же, как будет читать настоящий фасад: `import provider_settings` на верхнем
уровне файла, `provider_settings.get("images")` в методе. Своего чтения файла настроек у фасада
нет — настройки приезжают в исполнитель от хозяина.
"""

import provider_settings

from typhon_heavy import typhon_type, typhon_visible, Facade


@typhon_type
class SettingsProbe:
    TYPHON_DESCRIPTION = "Test object that reports the provider settings it sees."

    def __init__(self, milieu):
        self.milieu = milieu

    @typhon_visible("Text form of the sections of the given provider module.")
    def sections(self, module: str) -> str:
        self.milieu.organism.stress(1)
        return repr(sorted(provider_settings.get(module).items()))

    @typhon_visible("Names of all provider modules in the settings.")
    def modules(self) -> list:
        self.milieu.organism.stress(1)
        return sorted(provider_settings.SETTINGS)

    @typhon_visible("Try to change the shared settings; report what happened.")
    def try_change(self, module: str) -> str:
        self.milieu.organism.stress(1)
        копия = provider_settings.get(module)
        копия["вписано"] = {"фасадом": True}
        try:
            provider_settings.SETTINGS[module]["вписано"] = {}
        except TypeError:
            return "read-only; get still %r" % sorted(provider_settings.get(module))
        return "CHANGED"


ФАСАД = Facade(
    name="SettingsProbe",
    description="SettingsProbe: a test facade that reads provider settings.",
    objects=[SettingsProbe],
    entries={"Probe": SettingsProbe},
)
