# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)
"""Cost, cleanup and wire ordering at the host boundary."""
import posixpath
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from typhon_heavy import output_parts as output
from typhon_heavy import builtins
from typhon_heavy.errors import ErrorKind, TyphonError
from typhon_heavy.evaluator import Evaluator
from typhon_heavy.serotonin import Serotonin


class PartsTest(unittest.TestCase):
    def make(self, budget=10**8, sink=None):
        self.ev = Evaluator(Serotonin(budget))
        self.frames = []
        self.parts = output.OutputParts(self.ev, sink or (lambda *args: self.frames.append(args)))
        self.ev.output_parts = self.parts
        self.cortisol = self.ev.milieu.organism.cortisol
        self.parts.publish, self.parts.first = True, True
        return self.parts

    def test_only_opted_in_hosts_get_the_leaf_in_the_first_frame(self):
        for enabled, kind, hint, ext in ((False, 'bytes', None, 'CSV'), (True, 'file', 'Отчёт.v2.CSV', None)):
            with self.subTest(named=enabled):
                writer = self.make()
                writer.named_files = enabled
                self.ev.script_fs = SimpleNamespace(os_path=SimpleNamespace(_ctx=SimpleNamespace(_пути=posixpath)))
                data = iter((b'X', b''))
                closed = []
                source = SimpleNamespace(прочитать=lambda s, n: next(data), закрыть=closed.append)
                with patch.object(output.files, '_п_getsize', return_value=1), \
                        patch.object(output.files, 'открыть', return_value=source):
                    writer.write(True, [], {'file': r'C:\private/first\Отчёт.v2.CSV'})
                self.assertEqual(self.frames, [('piece', (True, True, kind, hint, ext, 1), b'X', False),
                                               ('piece', None, b'', True)])
                self.assertEqual(closed, [self.ev.serotonin])
                self.assertEqual(self.cortisol.current, 0)

    def test_exact_charge_for_transfer_only(self):
        for size in (0, 1, 2, output.WINDOW - 1, output.WINDOW, output.WINDOW + 1):
            with self.subTest(size=size):
                parts = self.make()
                before = self.ev.serotonin.remaining
                parts._binary(b'a' * size, None, 'bin')
                self.assertEqual(before - self.ev.serotonin.remaining, 1 + size)
                self.assertEqual(sum(r[3] for r in self.frames), 1)
                self.assertEqual([r[2] for r in self.frames],
                                 [b'a' * min(size, output.WINDOW)] + ([b'a'] if size > output.WINDOW else []))
                self.assertEqual(self.cortisol.current, 0)
                self.assertLessEqual(self.cortisol.peak, 1024 + output.WINDOW * 3)

    def test_transfer_cost_does_not_depend_on_fragmentation(self):
        for parts in ((30,), (10, 20), (1,) * 30):
            receiver = self.make()
            before = self.ev.serotonin.remaining
            receiver._begin('text')
            for n in parts:
                receiver._pay(n)
            self.assertEqual(before - self.ev.serotonin.remaining, 31)

    def test_fragmentation_into_distinct_operations_has_a_cost(self):
        writer = self.make()
        start = self.ev.serotonin.remaining
        for _ in range(100):
            writer._binary(b'x', None, 'bin')
        self.assertEqual(start - self.ev.serotonin.remaining, 200)
        self.assertEqual(self.cortisol.current, 0)

    def test_minimum_budget_and_no_free_transfer(self):
        for args, kwargs in (([b''], {}), (['x'], {}), ([], {'attachment': 0}), ([], {'file': 'file'})):
            with self.subTest(kwargs=kwargs):
                sink = self.make(1)
                with self.assertRaises(TyphonError) as error:
                    sink.write(True, args, kwargs)
                self.assertEqual(error.exception.kind, ErrorKind.BURNOUT)
                self.assertEqual(self.frames, [])
        for budget in (1, 2):
            writer = self.make(budget)
            with self.assertRaises(TyphonError) as error:
                writer._binary(b'x', None, 'bin')
            self.assertEqual(error.exception.kind, ErrorKind.BURNOUT)
            self.assertEqual(self.frames, [])

    def test_failure_after_a_frame_stops_with_no_end_and_releases_memory(self):
        for text in (False, True):
            def refuse(*args):
                self.frames.append(args)
                raise OSError('private transport error')
            writer = self.make(sink=refuse)
            value = '🌱' * (output.TEXT_WINDOW + 1) if text else b'a' * (output.WINDOW + 1)
            with self.assertRaises(TyphonError) as error:
                writer.write(True, [value], {'end': ''})
            self.assertNotIn('private', error.exception.message)
            self.assertEqual(len(self.frames), 1)
            self.assertFalse(self.frames[0][-1])
            self.assertEqual(self.cortisol.current, 0)

    def test_memory_checked_before_sending(self):
        for value in (b'raw', 'text'):
            writer = self.make()
            self.cortisol.cap = 1
            with self.assertRaises(TyphonError) as error:
                writer.write(True, [value], {})
            self.assertEqual(error.exception.kind, ErrorKind.BURNOUT)
            self.assertEqual(self.cortisol.current, 0)
            self.assertEqual(self.frames, [])

    def test_limits_apply_across_print_and_publication(self):
        for cap, number in (('MAX_CALLS', 2), ('MAX_PARTS', 2), ('MAX_TOTAL_BYTES', 2)):
            with patch.object(output, cap, number):
                writer = self.make()
                for publish in (True, False):
                    writer.write(publish, ['x'], {'end': ''})
                with self.assertRaises(TyphonError):
                    writer.write(True, ['x'], {'end': ''})
                self.assertEqual(len(self.frames), 2)
        with patch.object(output, 'MAX_OBJECT_BYTES', 3):
            writer = self.make()
            with self.assertRaises(TyphonError):
                writer.write(True, [b'1234'], {'end': ''})
            self.assertEqual(self.frames, [])

    def test_plain_print_batches_many_small_fields(self):
        self.make()
        builtins.call(self.ev, 'print', ['A'] * 100, {'sep': '|', 'end': '\r\n'})
        self.assertEqual(len(self.frames), 1)
        self.assertEqual(self.frames[0][2], b'|'.join([b'A'] * 100) + b'\r\n')
        self.assertEqual(self.cortisol.current, 0)

    def test_argument_validation(self):
        for args, kwargs in (([], {'attachment': -1}), ([], {'attachment': True}),
                             (['text'], {'attachment': 0}), ([], {'file': 'x', 'end': ''}),
                             ([], {'end': 7}), ([], {'sep': b'.'}), ([], {'unknown': 1})):
            writer = self.make()
            with self.assertRaises(TyphonError):
                writer.write(True, args, kwargs)
            self.assertEqual(self.frames, [])
