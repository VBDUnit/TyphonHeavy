# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from typhon_heavy import api
from typhon_heavy.errors import ErrorKind, TyphonError
from typhon_heavy.serotonin import Serotonin
from typhon_heavy.values import DANGER_files
from tests.correctness.test_with_statement import ЯДРО, ЯДРА


MODES = (None, "", "\n", "\r", "\r\n")


class FileNewlineTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        api.allow_core_directory(ЯДРА)

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def run_script(self, source):
        return api.run(source, 10**7, DANGER_run_in_current_process=True,
                       core_module=ЯДРО, fs_base=str(self.root),
                       fs_rules=[[str(self.root), "rw"]], script_files=True)

    def test_read_modes_match_text_io_wrapper_across_portions(self):
        data = b"a" * 4095 + b"\r\nb\rc\nd\r"
        (self.root / 'in.txt').write_bytes(data)
        for newline in MODES:
            with self.subTest(newline=newline):
                with io.TextIOWrapper(io.BytesIO(data), encoding='utf-8', newline=newline) as file:
                    expected = file.readlines()
                result = self.run_script(
                    f'with open("in.txt", newline={newline!r}) as f:\n'
                    '    lines = f.readlines()\n'
                    f'with open("in.txt", newline={newline!r}) as g:\n'
                    '    loop = [row for row in g]\n'
                    '[lines, loop]')
                self.assertIsNone(result.error, result.error)
                self.assertEqual(result.value, [expected, expected])

    def test_read_and_readline_share_cursor(self):
        data = b'x' * 4095 + b'\r\nB\r\nC\r'
        (self.root / 'in.txt').write_bytes(data)
        for newline in MODES:
            with self.subTest(newline=newline):
                with io.TextIOWrapper(io.BytesIO(data), encoding='utf-8', newline=newline) as file:
                    expected = [file.read(4096), file.readline(), file.read()]
                result = self.run_script(
                    f'with open("in.txt", newline={newline!r}) as f:\n'
                    '    fields = [f.read(4096), f.readline(), f.read()]\nfields')
                self.assertIsNone(result.error, result.error)
                self.assertEqual(result.value, expected)

    def test_explicit_crlf_does_not_read_ahead_for_partial_read(self):
        (self.root / 'in.txt').write_bytes(b'x' * 4095 + b'\r\xff')
        result = self.run_script('with open("in.txt", newline="\\r\\n") as f:\n'
                                 '    last = f.read(4096)[-1]\nlast')
        self.assertIsNone(result.error, result.error)
        self.assertEqual(result.value, '\r')

    def test_read_with_bom_and_split_multibyte_character(self):
        data = b'\xef\xbb\xbf' + b'x' * 4091 + '\rЁ\r\nlast'.encode('utf-8')
        (self.root / 'in.txt').write_bytes(data)
        for newline in MODES:
            with self.subTest(newline=newline):
                with io.TextIOWrapper(io.BytesIO(data), encoding='utf-8-sig', newline=newline) as file:
                    expected = [file.read(0), file.readline(), file.readlines(), file.readline()]
                result = self.run_script(
                    f'with open("in.txt", encoding="utf-8-sig", newline={newline!r}) as f:\n'
                    '    fields = [f.read(0), f.readline(), f.readlines(), f.readline()]\nfields')
                self.assertIsNone(result.error, result.error)
                self.assertEqual(result.value, expected)

    def test_write_modes_match_text_io_wrapper(self):
        for newline in MODES:
            with self.subTest(newline=newline):
                data = io.BytesIO()
                file = io.TextIOWrapper(data, encoding='utf-8', newline=newline, write_through=True)
                file.write('\u0401\r\n')
                file.writelines(['b\n', 'c'])
                expected = data.getvalue()
                file.close()
                result = self.run_script(
                    f'with open("out.txt", "w", **{{"newline": {newline!r}}}) as f:\n'
                    '    count = f.write("\u0401\\r\\n")\n'
                    '    f.writelines(["b\\n", "c"])\n'
                    '    f.flush()\ncount')
                self.assertIsNone(result.error, result.error)
                self.assertEqual(result.value, 3)
                self.assertEqual((self.root / 'out.txt').read_bytes(), expected)

    def test_default_uses_system_separator_and_matches_explicit_none(self):
        with patch.object(DANGER_files, '_SYSTEM_NEWLINE', '\r\n'):
            result = self.run_script('with open("a.txt", "w") as f: f.write("x\\n")\n'
                                     'with open("b.txt", "w", newline=None) as f: f.write("x\\n")\n'
                                     'with open("c.txt", "w", newline="\\n") as f: f.write("x\\n")')
        self.assertIsNone(result.error, result.error)
        for name in ('a.txt', 'b.txt'):
            self.assertEqual((self.root / name).read_bytes(), b'x\r\n')
        self.assertEqual((self.root / 'c.txt').read_bytes(), b'x\n')

    def test_invalid_newline_does_not_open_or_truncate(self):
        path = self.root / 'in.txt'
        path.write_bytes(b'a\r\n')
        for arguments, kind in (('"w", newline="bad"', 'ValueError'),
                                ('"w", newline=123', 'TypeError'),
                                ('"wb", newline=""', 'ValueError'),
                                ('"w", newline="", **{"newline": None}', 'TypeError')):
            with self.subTest(arguments=arguments):
                result = self.run_script(f'caught = False\ntry: open("in.txt", {arguments})\n'
                                         f'except {kind}: caught = True\ncaught')
                self.assertIsNone(result.error, result.error)
                self.assertIs(result.value, True)
                self.assertEqual(path.read_bytes(), b'a\r\n')

    def test_append_exclusive_and_binary_none(self):
        (self.root / 'existing.txt').write_bytes(b'old\r\n')
        result = self.run_script('with open("existing.txt", "a", newline="\\r") as f: f.write("new\\n")\n'
                                 'with open("created.txt", "x", newline="\\r\\n") as f: f.write("new\\n")\n'
                                 'with open("raw.txt", "wb", newline=None) as f: f.write(b"raw\\r\\n")\n'
                                 'with open("raw.txt", "rb", newline=None) as f: data = f.read()\ndata')
        self.assertIsNone(result.error, result.error)
        self.assertEqual(result.value, b'raw\r\n')
        self.assertEqual((self.root / 'existing.txt').read_bytes(), b'old\r\nnew\r')
        self.assertEqual((self.root / 'created.txt').read_bytes(), b'new\r\n')

    def test_invalid_newline_never_flushes_other_streams(self):
        context = Mock()
        context.живые = {}
        with self.assertRaises(TyphonError) as caught:
            DANGER_files.открыть(context, Serotonin(1000000), ['new.txt', 'x'], {'newline': 'invalid'})
        self.assertEqual(caught.exception.guest_type, 'ValueError')
        context.вылить_буферы.assert_not_called()
        context.sfs.open.assert_not_called()

    def test_expansion_is_paid_before_new_bytes_enter_write_buffer(self):
        target = io.BytesIO()
        stream = DANGER_files.ScriptFile(None, target, 'out', 'w', 'w', False, 'utf-8', '\r\n')
        serotonin = Serotonin(60)
        with self.assertRaises(TyphonError) as caught:
            stream.записать(serotonin, '\n' * 20)
        self.assertEqual(caught.exception.kind, ErrorKind.BURNOUT)
        self.assertEqual(stream._запись, [])
        self.assertEqual(target.getvalue(), b'')
