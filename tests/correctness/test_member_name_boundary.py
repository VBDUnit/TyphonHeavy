# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)
"""Запрет краевых подчёркиваний действует ДО таблиц, даже ошибочно расширенных."""
import unittest
from unittest.mock import patch

from typhon_heavy.errors import TyphonError, ErrorKind
from typhon_heavy.serotonin import Serotonin
from typhon_heavy.evaluator import run_source
from typhon_heavy.values import DANGER_ops as ops, DANGER_methods as methods
from typhon_heavy import builtins


class MemberNameBoundary(unittest.TestCase):
    def test_lookup_never_sees_forbidden_name(self):
        for resolver, lookup in ((ops.resolve_method, 'lookup'),
                                 (ops.resolve_member_read, 'member_read_lookup'),
                                 (ops.resolve_member_write, 'member_write_lookup')):
            for name in ('_private', 'private_', '_', '__class__', '__dict__'):
                with self.subTest(resolver=resolver.__name__, name=name):
                    with patch.object(methods, lookup, return_value=lambda *a: None) as table:
                        with self.assertRaises(TyphonError) as caught:
                            resolver(Serotonin(10000), 'object', name)
                        self.assertEqual(caught.exception.kind, ErrorKind.VALUE)
                        table.assert_not_called()

    def test_internal_underscore_allowed(self):
        with patch.object(methods, 'lookup', return_value=lambda *a: None) as table:
            ops.resolve_method(Serotonin(10000), 'object', 'some_name')
            table.assert_called_once()

    def test_static_table_cannot_override_rule(self):
        for name in ('_hidden', 'hidden_', '_'):
            with self.subTest(name=name):
                with patch.dict(builtins._STATICS['str'], {name: lambda *a: 99}):
                    with self.assertRaises(TyphonError):
                        run_source(Serotonin(100000), 'str.%s()' % name)

    def test_delete_checks_name_before_protocol(self):
        for name in ('_hidden', 'hidden_', '_'):
            with self.subTest(name=name):
                with self.assertRaises(TyphonError) as caught:
                    ops.delete_member(Serotonin(10000), 'object', name)
                self.assertEqual(caught.exception.kind, ErrorKind.VALUE)

    def test_identifiers_are_not_member_names(self):
        self.assertEqual(run_source(Serotonin(100000), 'value_ = 7\nvalue_'), 7)
