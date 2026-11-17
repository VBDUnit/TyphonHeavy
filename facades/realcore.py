# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)
# external-environment

"""Ядро ФС поверх настоящей файловой системы. Обёртка над DefaultCore из milieu_fs.

Модуль ядра обязан объявлять `build_core(base)` — этой функцией воркер создаёт ядро. Иначе
непонятно, какой из объектов модуля является ядром.
"""

import milieu_fs


def build_core(base=None):
    return milieu_fs.DefaultCore(base=base)
