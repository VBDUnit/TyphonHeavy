# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Заведомо сломанный фасад. ТОЛЬКО ДЛЯ ТЕСТОВ.

Нужен, чтобы проверить: сломанный фасад одного модуля не лишает агента остальных пакетов.
"""
raise RuntimeError("этот фасад сломан намеренно")
