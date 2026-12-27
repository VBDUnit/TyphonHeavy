# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)
"""Same boundary in a worker and a trusted local run."""
from pathlib import Path
import unittest

import typhon_heavy as t
from typhon_heavy.errors import ErrorKind

FILE = str(Path(__file__).resolve().parents[2] / "tests_unknown" / "_snapshot_facade.py")


class SnapshotTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        t.allow_facade_directory(str(Path(FILE).parent))

    def execute(self, mode, last, local):
        return t.run(f'x.select("{mode}")\n{last}', serotonin=1_000_000,
                     DANGER_run_in_current_process=local, facade_module=[FILE],
                     values=[t.create("Probe", as_="x", facade="SnapshotTest")])

    def test_refusals_and_terminal_failures(self):
        for local in (False, True):
            for mode, kind in (("value", ErrorKind.VALUE), ("type", ErrorKind.TYPE),
                               ("broken", ErrorKind.FACADE), ("exhaust", ErrorKind.BURNOUT),
                               *((m, ErrorKind.INTERNAL) for m in
                                 ("unpaid", "free_refusal", "invalid", "foreign", "key", "self"))):
                for last in ("exit(x)", '{"k": [x, x]}'):
                    with self.subTest(local=local, mode=mode, last=last):
                        result = self.execute(mode, last, local)
                        self.assertFalse(result.ok)
                        self.assertEqual(result.error.kind, kind, result.error)
                        self.assertNotIn("private detail", result.error.message)
                        if mode in ("type", "value"):
                            self.assertIn("choose another format", result.error.message)
            self.assertTrue(self.execute("binary", "x", local).ok)

    def test_values_references_and_cycles(self):
        for local in (False, True):
            for mode, expected in (("binary", (b"", "image/png", "png")),
                                   ("none", None), ("raw", b""), ("mapping", {"count": 1})):
                with self.subTest(mode=mode, local=local):
                    result = self.execute(mode, "exit([x, x])", local)
                    self.assertTrue(result.ok, result.error)
                    self.assertEqual(result.value, [expected, expected])
                    self.assertIs(result.value[0], result.value[1])
            result = self.execute("cycle", "x", local)
            self.assertTrue(result.ok, result.error)
            self.assertIs(result.value["a"][0], result.value["b"])
            self.assertIs(result.value["a"], result.value["b"])

    def test_snapshot_shared_across_a_tuple_cycle(self):
        for local in (False, True):
            with self.subTest(local=local):
                # Build the outer list before closing the cycle. List construction
                # intentionally charges a full traversal of its operands.
                r = self.execute("mapping", "a = []\nt = (a, x)\nout = [t, x]\na.append(t)\nout", local)
                self.assertTrue(r.ok, r.error)
                root, snapshot = r.value
                self.assertIs(root[0][0], root)
                self.assertIs(root[1], snapshot)
                self.assertEqual(snapshot, {"count": 1})

    def test_memory_is_retained_once_per_snapshot_until_handoff(self):
        for local in (False, True):
            for expr in ("[x,y]", "[x,x]"):
                result = t.run('x.select("large")\ny.select("large")\n' + expr,
                               serotonin=1_000_000, cortisol_cap=160_000,
                               DANGER_run_in_current_process=local, facade_module=[FILE],
                               values=[t.create("Probe", as_=name, facade="SnapshotTest") for name in "xy"])
                if expr == "[x,y]":
                    self.assertFalse(result.ok)
                    self.assertEqual(result.error.kind, ErrorKind.BURNOUT)
                else:
                    self.assertTrue(result.ok, result.error)
                    self.assertIs(result.value[0], result.value[1])

    def test_guest_tuple_is_ordinary_data(self):
        for local in (False, True):
            value = (b"test", "not a media type", "../wrong")
            self.assertEqual(self.execute("invalid", repr(value), local).value, value)
