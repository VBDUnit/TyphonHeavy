# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)
"""Native callbacks tested through the same facade loader as installed packages."""
import asyncio
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import typhon_heavy as t

ROOT = Path(__file__).resolve().parents[2]
FILE = ROOT / "tests_unknown" / "_model_facade.py"
CORE = ROOT / "facades" / "realcore.py"


def calc(source):
    return "probe.calculate(%r)" % source


def edit(source):
    return "probe.edit(%r)" % source


class TestModel(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        t.allow_facade_directory(str(FILE.parent))
        t.allow_core_directory(str(CORE.parent))

    def execute(self, script, budget=10_000_000, **kwargs):
        return t.run(script, serotonin=budget, facade_module=[str(FILE)],
                     values=[t.create("ModelProbe", as_="probe", facade="ModelTest")], **kwargs)

    def ok(self, script, **kwargs):
        r = self.execute(script, **kwargs)
        self.assertTrue(r.ok, r.error)
        return r.value

    def error(self, script, **kwargs):
        r = self.execute(script, **kwargs)
        self.assertFalse(r.ok, r.value)
        return r.error

    def test_examples(self):
        for local in (True, False):
            opts = dict(DANGER_run_in_current_process=local)
            with self.subTest(local=local):
                self.assertEqual(self.ok(calc("(u / 1000.0, 0.001)"), **opts), (0.0025, 0.001))
                self.assertEqual(self.ok(calc("v = u * 2\nv + 1"), **opts), 6.0)
                self.assertIsNone(self.ok(calc("v = 1"), **opts))
                self.assertEqual(self.ok(r'probe.generate("n = 2 ** bits\nresult = [n, n - 1]")', **opts),
                                 [["bits", "result"], [8, 7]])
                count, u = self.ok("probe.solve()", **opts)
                self.assertEqual(count, 6)
                self.assertAlmostEqual(u, 2.0617770564, delta=1e-9)

    def test_input_validation_and_full_graph(self):
        for name in ("inputs", "values", "graph"):
            self.assertTrue(self.ok("probe.%s()" % name))
        for i in range(7):
            r = self.execute("probe.invalid(%d)" % i)
            self.assertFalse(r.ok)
            self.assertEqual(r.output, [])
            self.assertIn(r.error.kind, ("type", "value"))

    def test_commit_and_deletion(self):
        self.assertEqual(self.ok(r'probe.generate("del bits\nresult = 8")'), [["result"], 8])
        self.assertEqual(self.ok(r'probe.generate("del bits\nbits = 4\nresult = bits")'),
                         [["bits", "result"], 4])
        self.error('probe.generate("del bits")', allow_del=False)
        for program in ("def result():\n    return 3", "from math import sqrt as result",
                        "import math as result", "import model as result",
                        "from math import pi as result\n[result for result in [3]]"):
            with self.subTest(program=program):
                self.assertEqual(self.error("probe.generate(%r)" % program).kind, "type")

        self.assertEqual(self.ok(r'probe.generate("from math import pi as result\nresult = 2")'),
                         [["bits", "result"], 2])

    def test_atomicity_including_partial_exports(self):
        for body in ("a.append(3)\nb = 1/0", "a.append(8)\nraise ValueError('bad')",
                     "del a\nfrom math import sqrt as b",
                     "import model\na = model.output('')\nb = model.output('refuse')"):
            script = "try:\n    %s\nexcept Exception:\n    pass\nprobe.intact()" % edit(body)
            with self.subTest(body=body):
                self.assertTrue(self.ok(script))
        self.assertEqual(self.error(edit("import model\na = 4\nb = model.output('broken')")).kind, "internal")
        self.assertEqual(self.error(calc("import model\nmodel")).kind, "type")

    def test_shared_snapshot_memory(self):
        script = "import model\na = model.output('large')\nb = "
        self.ok(edit(script + "a"), cortisol_cap=160000)
        err = self.error(edit(script + "model.output('large')"), cortisol_cap=160000)
        self.assertEqual(err.kind, "burnout")
        # No reservations from a previous failed handoff.
        failure = edit(script + "model.output('refuse')")
        self.ok("try:\n    %s\nexcept ValueError:\n    pass\nprobe.reserve(150000)" % failure,
                cortisol_cap=160000)

    def test_isolated_program_and_inline_exec(self):
        source = ("from math import sqrt as op\n"
                  "def change(v=op(16)):\n    global u\n    u = v\n"
                  "change()\nexec('u += 1')\neval('u * 2')")
        script = ("from math import ceil as op\n"
                  "def change(v=op(1.3)):\n    a = 6\n    return v + a + %s\n"
                  "change() + change() + op(0.1) + u" % calc(source))
        result = self.execute(script, inputs={"u": 3})
        self.assertTrue(result.ok, result.error)
        self.assertEqual(result.value, 40)
        self.assertEqual(result.input_reads, {"u": 1})
        self.assertEqual(self.error("private = 2\n" + calc("private")).kind, "name")
        self.assertEqual(self.error("def secret():\n    return 1\n" + calc("secret()")).kind, "name")
        self.assertEqual(self.error(calc("probe.solve()")).kind, "name")
        self.assertEqual(self.ok(calc("import model\nmodel.calculate('4')")), 4)

    def test_exception_isolation_and_restore(self):
        script = """items = [1]
try:
    raise ValueError(items)
except ValueError:
    try:
        %s
    except RuntimeError:
        pass
    try:
        exec('raise')
    except ValueError as outer:
        outer.args[0].append(3)
items""" % calc("try:\n    raise\nexcept ValueError as e:\n    e.args[0].append(2)")
        self.assertEqual(self.ok(script), [1, 3])
        self.assertEqual(self.ok("try:\n    %s\nexcept ValueError as ex:\n    a = ex.args[0]\na"
                                 % calc("raise ValueError([4, 5])")), [4, 5])

    def test_active_imports_follow_this_run(self):
        modules = [str(FILE), str(FILE.with_name("_modules_facade.py"))]
        values = [t.create("ModelProbe", as_="probe", facade="ModelTest")]
        script = calc("import docx\ndocx.version")
        wide = t.run(script, serotonin=10**6, facade_module=modules,
                     values=values + [t.create("МодульныйDocx", as_="docx")])
        self.assertEqual(wide.value, "1.0", wide.error)
        narrow = t.run(script, serotonin=10**6, facade_module=modules, values=values)
        self.assertFalse(narrow.ok)
        self.assertIn("module 'docx' is not available", narrow.error.message)

    def test_control_does_not_target_the_enclosing_scope(self):
        for command in ("break", "continue", "return 3"):
            script = "def f():\n    for i in range(2):\n        %s\n    return 8\nf()" % calc(command)
            self.assertEqual(self.error(script).kind, "syntax")
        self.assertEqual(self.ok("try:\n    %s\nexcept SyntaxError:\n    v = 7\nv" % calc("if True")), 7)

    def test_diagnostics(self):
        for inner, kind in (("if True", "syntax"), ("1/0", "zero_division")):
            program = "a=0\nb=2\n" + calc("a=1\n" + inner)
            err = self.error(program)
            self.assertEqual(err.kind, kind)
            self.assertEqual(err.position.line, 3)
            self.assertIn("model evaluation at line 2, column", err.message)
            self.assertNotIn("Traceback", err.message)
        err = self.error(edit("import model\nmodel.calculate('1/0')"))
        self.assertIn("model execution at line 2", err.message)
        self.assertIn("model evaluation at line 1", err.message)

        err = self.error(calc("def f():\n    return 3/0\nf()"),
                         DANGER_run_in_current_process=True)
        self.assertIn("Milieu.eval at line 2, column 5", err.debug)
        self.assertNotIn("Milieu", err.message)

    def test_text_output_without_publication_channel(self):
        script = "print(%s)" % calc("print('inside')\n42")
        result = self.execute(script)
        self.assertEqual(result.output, ["inside\n", "42\n"], result.error)
        self.assertIn("unavailable", self.error(calc("publish_result(1)")).message)

    def test_exit_is_not_a_package_error_or_commit(self):
        for mode in ("exception", "catch", "translate", "finally", "again"):
            with self.subTest(mode=mode):
                r = self.execute("probe.catch(%r, %r)" % ("a.append(2)\nexit(7)", mode))
                self.assertTrue(r.ok, r.error)
                self.assertEqual(r.value, 7)
                self.assertFalse(r.output)
        script = "try:\n    %s\nfinally:\n    assert probe.intact()\n    exit(9)"
        self.assertEqual(self.ok(script % edit("a.append(8)\nexit(7)")), 9)
        inner = 'with model.output(""):\n    try:\n        exit(7)\n    finally:\n        print(4)'
        r = self.execute('with probe.output(""):\n    %s' % calc("import model\n" + inner))
        self.assertEqual(r.value, 7, r.error)
        self.assertEqual(len(r.trace), 2)
        self.assertTrue(r.output)

    def test_property_and_final_export(self):
        self.assertEqual(self.ok('probe.program("exit(71)")\nprobe.measured\n0'), 71)
        self.assertEqual(self.ok('probe.program("exit(72)")\nlen(probe)\n0'), 72)
        self.assertEqual(self.ok('probe.output("6*7")'), 42)
        self.assertEqual(self.ok('probe.output("exit(8)")'), 8)
        self.assertEqual(self.ok(calc("import model\nmodel.output('exit(6)')")), 6)
        self.assertEqual(self.error('probe.output("unpaid")').kind, "internal")
        self.assertEqual(self.error('probe.output("recursive")', budget=2**32-1).kind, "burnout")
        self.assertEqual(self.error('probe.output("while True: pass")').kind, "burnout")

    def test_terminal_failure_survives_native_and_guest_handlers(self):
        for src, kind in (("class Foo: pass", "python_mismatch"),
                          ("import model\nmodel.reserve(9999999)", "burnout"),
                          ("while True:\n    pass", "burnout")):
            for mode in ("exception", "catch", "translate", "finally", "again"):
                with self.subTest(src=src, mode=mode):
                    script = ("try:\n    probe.catch(%r, %r)\nexcept:\n    print(1)\n"
                              "finally:\n    print(2)\n41" % (src, mode))
                    r = self.execute(script, budget=400000, cortisol_cap=200000)
                    self.assertFalse(r.ok)
                    self.assertEqual(r.error.kind, kind, r.error)
                    self.assertFalse(r.output)

    def test_prepayment_before_model_work(self):
        from typhon_heavy import nested
        original = nested._model
        seen = []

        def observe(ev, *args):
            seen.append(ev.serotonin.remaining)
            return original(ev, *args)

        opts = dict(DANGER_run_in_current_process=True)
        with patch.object(nested, "_model", observe):
            self.assertEqual(self.ok(calc("42"), **opts), 42)
            cost = 10_000_000 - seen.pop()
            # At exactly zero remaining, even preparing model inputs is too late.
            err = self.error(calc("42"), budget=cost, **opts)
            self.assertEqual(err.kind, "burnout")
            self.assertEqual(seen, [])

    def test_payment_and_depth(self):
        self.assertEqual(self.error("probe.unpaid()").kind, "internal")
        self.assertEqual(self.error(calc("import model\nmodel.unpaid()")).kind, "internal")
        self.assertEqual(self.ok("probe.repeat(1500)"), 1500)
        self.assertEqual(self.error("probe.repeat(1500)", budget=60000).kind, "burnout")
        for frames in (0, 12, 48, 96):
            for budget in (200_000_000, 2**32-1):
                with self.subTest(frames=frames, budget=budget):
                    err = self.error("probe.recurse(%d)" % frames, budget=budget)
                    self.assertEqual(err.kind, "burnout", err)
        self.assertEqual(self.ok(calc("n = 4\nf'{n + 2}'")), "6")
        self.assertEqual(self.error(calc("(" * 165 + "1" + ")" * 165), budget=2**32-1).kind, "burnout")

        for source in ("f'{%s}'" % ("(" * 100 + "1" + ")" * 100),
                       "import model\n" + "[" * 48 + "model.output('recursive')" + "]" * 48):
            for _ in range(3):
                source = "import model\nmodel.calculate(%r)" % source
            err = self.error(calc(source), budget=2**32-1)
            self.assertEqual(err.kind, "burnout", err)

    def test_file_system_is_shared_even_on_failure(self):
        t.allow_core_directory(str(CORE.parent))
        with tempfile.TemporaryDirectory() as root:
            work = Path(root).resolve()
            (work / "inner").mkdir()
            body = ("import os\nos.chdir('inner')\nwith open('log', 'w') as f:\n"
                    "    f.write('ok')\na.append(2)\n1/0")
            script = ("try:\n    %s\nexcept ZeroDivisionError:\n    pass\n"
                      "with open('log') as f:\n    v = f.read()\n[v, probe.intact()]" % edit(body))
            opts = dict(core_module=str(CORE), fs_base=str(work), fs_rules=[[str(work), "rw"]], script_files=True)
            result = self.execute(script, **opts)
            self.assertEqual(result.value, ["ok", True], result.error)
            self.assertEqual((work / "inner/log").read_text(), "ok")
            self.assertTrue(result.files_touched["written"])
            opts["fs_rules"] = [[str(work), "ro"]]
            self.error(calc("open('denied', 'w')"), **opts)
            self.assertFalse((work / "denied").exists())
            self.error(calc("open('inner/log')"))

    def test_cancel_during_model(self):
        async def scenario():
            opts = dict(serotonin=2**32-1, facade_module=[str(FILE)],
                        values=[t.create("ModelProbe", as_="probe", facade="ModelTest")])
            started = asyncio.Event()
            output = bytearray()

            def on_output(part):
                output.extend(part if isinstance(part, bytes) else part.encode())
                if b"live" in output:
                    started.set()

            task = asyncio.create_task(t.run_async(
                calc("print('live')\nwhile True:\n    pass"), on_output=on_output, **opts))
            try:
                await asyncio.wait_for(started.wait(), 20)
                self.assertFalse(task.done())
                task.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await task
                self.assertEqual(t.api._асинхронный.pool._total, 0)
                fresh = await t.run_async(calc("6 * 7"), **opts)
                self.assertEqual(fresh.value, 42, fresh.error)
                self.assertFalse(fresh.output)
            finally:
                if not task.done():
                    task.cancel()
                    await asyncio.gather(task, return_exceptions=True)
                await t.aclose()

        asyncio.run(scenario())

    def test_lifetime(self):
        self.assertTrue(self.ok("probe.thread()"))
        self.assertTrue(self.ok("probe.closed()"))
        self.assertTrue(self.ok("probe.save()"))
        self.assertTrue(self.ok("probe.expired()"))
        self.error("probe.save()\n1/0")
        self.assertTrue(self.ok("probe.expired()"))
        self.assertEqual(self.ok("probe.save()\nprobe.expired()"), True)
        self.assertEqual(self.ok("probe.calculate('3')"), 3)
