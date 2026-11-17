# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)
"""Импорт — привязка выданного интерфейса в блоках модуля, без загрузки хоста."""
import asyncio
import unittest
from unittest.mock import patch
import typhon_heavy as ty
from typhon_heavy.evaluator import Evaluator, run_source
from typhon_heavy.lang import parse, tokenize
from typhon_heavy.serotonin import Serotonin
from typhon_heavy.errors import TyphonError, ErrorKind
from typhon_heavy.values import DANGER_imports as imports, DANGER_files as files
from tests.correctness.test_import_statement import с_фасадом, ФАСАДЫ


def run(code):
    return run_source(Serotonin(1000000),code)


class ImportBlocks(unittest.TestCase):
    def test_module_blocks_and_one_line_suites(self):
        snippets=['if True: import math as m',
                  'try: import math as m\nexcept: pass',
                  'try: pass\nexcept: pass\nelse: import math as m',
                  'try: raise ValueError\nexcept ValueError: import math as m',
                  'try: pass\nfinally: import math as m',
                  'for i in [1]: import math as m',
                  'while True:\n import math as m\n break',
                  'if True:\n for i in [1]:\n  try: import math as m\n  finally: pass']
        for snippet in snippets:
            with self.subTest(snippet=snippet):self.assertEqual(run(snippet+'\nm.sqrt(9)'),3.0)

    def test_catch_missing_module_and_member(self):
        for source,expected in [('import not_available','ModuleNotFoundError'),
                                ('from math import missing','ImportError')]:
            for handler in [expected,'ImportError','Exception']:
                code='try:\n '+source+'\nexcept '+handler+' as e:\n x=[type(e)=='+expected+',str(e)]\nx'
                with self.subTest(source=source,handler=handler):
                    value=run(code);self.assertTrue(value[0]);self.assertTrue(value[1])

    def test_branch_visibility_and_partial_binding(self):
        self.assertEqual(run('m=17\nif False: import math as m\nm'),17)
        self.assertEqual(run('m=17\ntry: import missing as m\nexcept ImportError: pass\nm'),17)
        self.assertEqual(run('try:\n from math import pi as p, missing\nexcept ImportError: pass\np == math.pi'),True)
        self.assertEqual(run('try:\n import math as m, missing\nexcept ImportError: pass\nm.sqrt(9)'),3.0)
        self.assertEqual(run('m=17\nif True: import math as m\nm.sqrt(9)'),3.0)
        self.assertEqual(run('math=17\nif True: import math\nmath.sqrt(9)'),3.0)
        self.assertEqual(run('if True: from math import sqrt as root\nroot(9)'),3.0)
        self.assertEqual(run('root=17\ntry: from math import sqrt as root\nfinally: pass\nroot(9)'),3.0)

    def test_underscore_aliases_are_variables_not_members(self):
        self.assertEqual(run('try: import math as _m_\nfinally: pass\n_m_.sqrt(9)'),3.0)
        self.assertEqual(run('if True: from math import sqrt as _root_\n_root_(9)'),3.0)

    def test_facade_and_submodule_imports(self):
        ty.allow_facade_directory(ФАСАДЫ)
        for code,expected in [
            ('try:\n import docx\n from PIL import Image\nexcept ImportError: pass\n[docx.Document().paragraphs,Image.width()]',[3,640]),
            ('try: from docx import missing\nexcept ImportError as e: x=type(e)==ImportError\nx',True),
            ('with docx.Document():\n from PIL import Image\nImage.width()',640)]:
            rr=с_фасадом(code);self.assertTrue(rr.ok,rr.error);self.assertEqual(rr.value,expected)

    def test_hidden_and_absent_indistinguishable_after_catch(self):
        ty.allow_facade_directory(ФАСАДЫ)
        с_фасадом('1')
        def attempt(name):
            return ty.run('try:\n from '+name+' import Image\nexcept ImportError as e:\n x=[type(e)==ModuleNotFoundError,str(e)]\nx',1000000,DANGER_run_in_current_process=True)
        a,b=attempt('PIL'),attempt('PIX')
        self.assertTrue(a.ok,a.error);self.assertTrue(b.ok,b.error)
        self.assertEqual(a.value[0],b.value[0]);self.assertTrue(a.value[0])
        self.assertEqual(a.value[1].replace('PIL','PIX'),b.value[1])
        self.assertEqual(a.serotonin_remaining,b.serotonin_remaining)

    def test_protective_imports_skip_except_and_finally(self):
        for source in ['from math import _x','from math import x_','import math._x',
                       'import missing.x_','from math import *','from absent import *','from . import x']:
            s=Serotonin(100000);ev=Evaluator(s)
            code='events=[]\ntry:\n '+source+'\nexcept BaseException: events.append(1)\nfinally: events.append(2)'
            with self.subTest(source=source),self.assertRaises(TyphonError) as cm:ev.run(parse(s,tokenize(s,code)))
            self.assertIsNone(cm.exception.guest_type);self.assertEqual(ev.names['events'],[])

    def test_function_imports_direct_and_nested_exec_are_terminal(self):
        for body in ['import math','if True: from math import pi',
                     'try: import math\nexcept: pass', 'exec("import math")',
                     'eval("if True: from math import sqrt")',
                     'exec("exec(\\\"import math\\\")")']:
            code='def f():\n'+''.join(' '+line+'\n' for line in body.splitlines())+'f()'
            with self.subTest(body=body),self.assertRaises(TyphonError) as cm:run(code)
            self.assertEqual(cm.exception.mismatch,'import-nested');self.assertIsNone(cm.exception.guest_type)
        self.assertEqual(run('def f(): return 1\nf()\nexec("if True: from math import sqrt")\nsqrt(9)'),3.0)

    def test_nested_eval_preserves_guest_exception_type(self):
        self.assertEqual(run('try:\n exec("if True: import missing")\nexcept ModuleNotFoundError as e:\n x=str(e)\nx').count('line'),0)
        self.assertEqual(run('try:\n exec("try: import missing\\nexcept ImportError: x=42")\nfinally: pass\nx'),42)

    def test_failed_import_loop_burns_out(self):
        s=Serotonin(10000);ev=Evaluator(s)
        code='events=[]\ntry:\n while True:\n  try: import absent\n  except ImportError: pass\nfinally: events.append(1)'
        with self.assertRaises(TyphonError) as cm:ev.run(parse(s,tokenize(s,code)))
        self.assertEqual(cm.exception.kind,ErrorKind.BURNOUT);self.assertEqual(ev.names['events'],[])

    def test_independent_layer_charges(self):
        for op in [lambda s:imports.модули_фасадов(Evaluator(s)),
                   lambda s:imports.найти_модуль(Evaluator(s),{},'x',None),
                   lambda s:imports.нет_модуля(Evaluator(s),{},'x',None),
                   lambda s:imports._нет_имени(s,'x','math',None),
                   lambda s:imports._перечень(s,{}),
                   lambda s:imports.отказ_звёздочке(Evaluator(s),None,'x',None),
                   lambda s:imports._члены(Evaluator(s),None),
                   lambda s:files.точки_пространства(s,None),
                   lambda s:imports.член_модуля(Evaluator(s),None,'math','x',None),
                   lambda s:Evaluator(s)._модули_прогона(),
                   lambda s:Evaluator(s)._проверить_контекст_импорта(None)]:
            with self.assertRaises(TyphonError) as cm:op(Serotonin(0))
            self.assertEqual(cm.exception.kind,ErrorKind.BURNOUT)
        class Unpaid(dict):
            def __iter__(self):raise AssertionError('unpaid traversal')
        with self.assertRaises(TyphonError):imports._перечень(Serotonin(10),Unpaid((str(i),None) for i in range(100)))

    def test_analyzer_tracks_conditional_imports(self):
        r=ty.analyze('try:\n from math import sqrt as root\nexcept ImportError:\n root=source\nroot(9)',1000000,DANGER_run_in_current_process=True)
        self.assertTrue(r.ok,r.error);self.assertIn('root',r.assigns);self.assertEqual(set(r.free),{'source'})

    def test_no_host_import_fallback(self):
        with patch('importlib.import_module',side_effect=AssertionError('host import attempted')):
            self.assertTrue(run('try: import package_not_issued\nexcept ModuleNotFoundError: x=True\nx'))

    def test_modes_and_public_error_transport(self):
        source='try: import absent\nexcept ImportError as e: x=[type(e)==ModuleNotFoundError,str(e)]\nx'
        async def scenario():
            try:return await ty.run_async(source,1000000)
            finally:await ty.aclose()
        modes=[ty.run(source,1000000,DANGER_run_in_current_process=True),ty.run(source,1000000),asyncio.run(scenario())]
        for result in modes:self.assertTrue(result.ok,result.error);self.assertEqual(result.value,modes[0].value)
        for direct in (True,False):
            result=ty.run('import absent',1000000,DANGER_run_in_current_process=direct)
            self.assertEqual(result.error.kind,ErrorKind.NAME);self.assertIsNone(result.error.mismatch)
