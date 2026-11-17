# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)
import unittest
from typhon_heavy.evaluator import run_source, Evaluator
from typhon_heavy.serotonin import Serotonin
from typhon_heavy.lang import parse, tokenize
from typhon_heavy.errors import TyphonError, ErrorKind
from typhon_heavy.values import DANGER_exceptions as exc


def run(code, amount=10000000):
    return run_source(Serotonin(amount), code)


class VirtualExceptions(unittest.TestCase):
    def test_ordinary_sources(self):
        cases = [('1/0','ZeroDivisionError'), ('[][0]','IndexError'),
                 ('{}[1]','KeyError'), ('1+"x"','TypeError'), ('int("x")','ValueError'),
                 ('unknown_name','NameError'), ('[].missing','AttributeError'),
                 ('[].missing()','AttributeError'), ('len()','TypeError'),
                 ('eval("1+")','SyntaxError'), ('math.sqrt(-1)','ValueError')]
        for source, typ in cases:
            with self.subTest(source=source):
                self.assertEqual(run('try:\n '+source+'\nexcept '+typ+' as e:\n x=type(e) == '+typ+'\nx'), True)

    def test_values_and_types(self):
        self.assertEqual(run("e=ValueError('x',2)\n"
                             "[str(e),repr(e),e.args,dir(e),hasattr(e,'args'),hasattr(e,'_cause'),"
                             "type(e)==ValueError,isinstance(e,Exception),bool(e),e==e,e==ValueError('x',2)]"),
                         ["('x', 2)", "ValueError('x', 2)", ('x',2), ['args'],True,False,True,True,True,True,False])
        self.assertEqual(run('E=ValueError\ne=E("x")\nf"{e}|{e!r}"'), "x|ValueError('x')")
        self.assertEqual(run('repr([ValueError("x")])'), "[ValueError('x')]")
        self.assertEqual(run('str(ValueError())'), '')
        self.assertEqual(run('str(KeyError("x"))'), "'x'")

    def test_order_tuple_and_bare(self):
        self.assertEqual(run('try:\n raise KeyError\nexcept (ValueError,LookupError):\n x=1\nexcept:\n x=2\nx'),1)
        self.assertEqual(run('try:\n raise BaseException\nexcept Exception:\n x=1\nexcept:\n x=2\nx'),2)
        self.assertEqual(run('try:\n try:\n  raise ValueError\n except 3:\n  pass\n except TypeError:\n  x=1\nexcept TypeError:\n x=2\nx'),2)

    def test_else_and_handler_errors_bypass_siblings(self):
        for body in ['try:\n pass\nexcept TypeError:\n x=1\nelse:\n raise TypeError',
                     'try:\n raise ValueError\nexcept ValueError:\n raise TypeError\nexcept TypeError:\n x=1']:
            code='try:\n'+''.join(' '+line+'\n' for line in body.splitlines())+'except TypeError:\n x=2\nx'
            self.assertEqual(run(code),2)
        self.assertEqual(run('x=[]\ntry:\n x.append(1)\nexcept:\n x.append(2)\nelse:\n x.append(3)\nfinally:\n x.append(4)\nx'),[1,3,4])

    def test_finally_control(self):
        self.assertEqual(run('def f():\n try:\n  return 1\n finally:\n  return 2\nf()'),2)
        self.assertEqual(run('def f():\n try:\n  raise ValueError\n finally:\n  return 3\nf()'),3)
        self.assertEqual(run('try:\n exit(1)\nfinally:\n exit(2)'),2)
        self.assertEqual(run('x=[]\nfor i in range(4):\n try:\n  if i==0: continue\n  if i==2: break\n  x.append(i)\n finally:\n  x.append(10+i)\nx'),[10,1,11,12])
        self.assertEqual(run('def f():\n try:\n  return 1\n except:\n  return 9\n else:\n  return 8\nf()'),1)

    def test_active_exception_across_calls_and_nested_code(self):
        self.assertEqual(run('def r(): raise\ntry:\n try:\n  raise ValueError("outer")\n except ValueError as e:\n  try:\n   raise TypeError("inner")\n  except TypeError:\n   pass\n  r()\nexcept ValueError as e:\n x=str(e)\nx'),'outer')
        self.assertEqual(run('try:\n try:\n  raise ValueError("x")\n finally:\n  raise\nexcept ValueError as e:\n x=str(e)\nx'),'x')
        self.assertEqual(run('try:\n try:\n  raise ValueError("x")\n except:\n  exec("raise")\nexcept ValueError as e:\n x=str(e)\nx'),'x')
        self.assertEqual(run('try:\n raise\nexcept RuntimeError:\n x=1\nx'),1)

    def test_raise_causes_and_invalid_values(self):
        for form in ['raise 3','raise ValueError from 3','raise ValueError(a=1)']:
            self.assertEqual(run('try:\n '+form+'\nexcept TypeError:\n x=1\nx'),1)
        for cause in ['None','KeyError','KeyError("k")']:
            self.assertEqual(run('try:\n raise ValueError("v") from '+cause+'\nexcept ValueError as e:\n x=str(e)\nx'),'v')
        self.assertEqual(run('e=ValueError("x")\ntry:\n raise e from e\nexcept ValueError as other:\n x=other is e\nx'),True)

    def test_binding_deleted_even_when_del_disabled(self):
        import typhon_heavy
        code='e=10\ntry:\n raise ValueError\nexcept ValueError as e:\n pass\ntry:\n e\nexcept NameError:\n x=1\nx'
        rr=typhon_heavy.run(code,1000000,DANGER_run_in_current_process=True,allow_del=False)
        self.assertTrue(rr.ok,rr.error);self.assertEqual(rr.value,1)
        self.assertEqual(run('e=5\ndef f():\n try:\n  raise ValueError\n except ValueError as e:\n  pass\n try:\n  return e\n except UnboundLocalError:\n  return 1\nf()'),1)
        self.assertEqual(run('e=5\ndef f():\n global e\n try:\n  raise ValueError\n except ValueError as e:\n  pass\nf()\ntry:\n e\nexcept NameError:\n x=1\nx'),1)

    def test_assert_is_lazy(self):
        self.assertEqual(run('assert True, missing\ntry:\n assert False, "bad"\nexcept AssertionError as e:\n x=str(e)\nx'),'bad')

    def test_terminal_skips_handlers_and_finally(self):
        for source in ['[].__class__','[].foo_','m=[].append','eval("class X: pass")',
                       'eval("try: import math\\nexcept: pass")', 'while True: pass']:
            s=Serotonin(20000);ev=Evaluator(s)
            code='events=[]\ndef f():\n try:\n'+''.join('  '+l+'\n' for l in source.splitlines())+' except:\n  events.append(1)\n finally:\n  events.append(2)\n  return 42\nf()'
            with self.subTest(source=source):
                tree=parse(s,tokenize(s,code))
                with self.assertRaises(TyphonError):ev.run(tree)
                self.assertEqual(ev.names['events'],[])
                self.assertEqual(ev.depth,0)
                self.assertEqual(ev._active_exceptions,[])

    def test_error_loop_burns_out(self):
        with self.assertRaises(TyphonError) as cm:
            run('while True:\n try:\n  1/0\n except Exception:\n  pass',20000)
        self.assertEqual(cm.exception.kind,ErrorKind.BURNOUT)

    def test_render_cycle_burns_out(self):
        with self.assertRaises(TyphonError) as cm:
            run('a=[]\ne=ValueError(a)\na.append(e)\nrepr(e)',100000)
        self.assertEqual(cm.exception.kind,ErrorKind.BURNOUT)

    def test_no_exception_object_exports(self):
        import typhon_heavy
        for code in ['ValueError("x")','[ValueError("x")]']:
            rr=typhon_heavy.run(code,1000000,DANGER_run_in_current_process=True)
            self.assertFalse(rr.ok);self.assertNotEqual(rr.error.kind,ErrorKind.INTERNAL)

    def test_analyzer_inputs_and_effects(self):
        import typhon_heavy
        code='try:\n raise ValueError\nexcept Exception as e:\n print(source)\nfinally:\n x=other\nx'
        result=typhon_heavy.analyze(code,1000000,DANGER_run_in_current_process=True)
        self.assertTrue(result.ok,result.error); self.assertEqual(set(result.free),{'source','other'})
        rr=typhon_heavy.run(code,1000000,inputs={'source':1,'other':2,'unused':3},DANGER_run_in_current_process=True)
        self.assertTrue(rr.ok,rr.error);self.assertEqual(rr.output,['1\n'])
        self.assertEqual(rr.input_reads,{'source':1,'other':1,'unused':0})

    def test_invalid_syntax_and_deferred_constructs(self):
        for code in ['try: pass','try: pass\nelse: pass','try: pass\nexcept: pass\nexcept ValueError: pass',
                     'try: pass\nexcept* Exception: pass', 'try: import math\nexcept: pass',
                     'try:\n def f(): pass\nexcept: pass']:
            with self.subTest(code=code),self.assertRaises(TyphonError):run(code)

    def test_each_new_operation_charges(self):
        for name,action in {'normalize':lambda s:exc.normalize(s,exc.type_by_name('ValueError')),
                            'to_error':lambda s:exc.to_error(s,exc.ExceptionValue(exc.type_by_name('ValueError'),())),
                            'args':lambda s:exc.READ['args'](s,exc.ExceptionValue(None,()))}.items():
            with self.subTest(name=name),self.assertRaises(TyphonError) as cm:action(Serotonin(0))
            self.assertEqual(cm.exception.kind,ErrorKind.BURNOUT)

class ExceptionIntegration(unittest.TestCase):
    def test_partial_with_entry_and_close_error_order(self):
        events=[]
        class TestEvaluator(Evaluator):
            def _закрыватель(self,value,pos):
                self.serotonin.stress(1)
                if value=='bad':
                    raise TyphonError(ErrorKind.TYPE,'entry',guest_type='TypeError')
                def close():
                    self.serotonin.stress(1)
                    events.append(value)
                    if value=='b':
                        raise TyphonError(ErrorKind.VALUE,'close',guest_type='ValueError')
                return close
        for source,expected,kind in [('with a, b:\n 1/0',['b','a'],'ValueError'),
                                     ('with a, bad:\n pass',['a'],'TypeError')]:
            events.clear();s=Serotonin(100000)
            ev=TestEvaluator(s,names={'a':'a','b':'b','bad':'bad'})
            code='try:\n'+''.join(' '+line+'\n' for line in source.splitlines())+'except '+kind+' as e:\n x=str(e)\nx'
            value=ev.run(parse(s,tokenize(s,code)))
            self.assertIn(value,('close','entry')); self.assertEqual(events,expected)

    def test_real_files_closed_before_handler_and_hidden_indistinguishable(self):
        import tempfile
        from pathlib import Path
        import typhon_heavy
        repo=Path(__file__).resolve().parents[2]
        typhon_heavy.allow_core_directory(str(repo/'facades'))
        with tempfile.TemporaryDirectory() as temp:
            Path(temp,'a.txt').write_text('x');Path(temp,'hidden.txt').write_text('secret')
            def invoke(code):
                return typhon_heavy.run(code,1000000,core_module=str(repo/'facades/realcore.py'),fs_base=temp,
                    fs_rules=[[temp,'rw'],[temp+'/hidden.txt','hide_and_deny']],script_files=True,DANGER_run_in_current_process=True)
            result=invoke('try:\n with open("a.txt") as f, open("missing") as g:\n  pass\nexcept FileNotFoundError:\n x=f.closed\nx')
            self.assertTrue(result.ok,result.error);self.assertTrue(result.value)
            result=invoke('out=[]\nfor p in ["hidden.txt","absent.txt"]:\n try:\n  open(p)\n except OSError as e:\n  out.append(type(e)==FileNotFoundError)\nout')
            self.assertTrue(result.ok,result.error);self.assertEqual(result.value,[True,True])

    def test_facade_refusal_and_unexplained_failure(self):
        from pathlib import Path
        import typhon_heavy
        folder=Path(__file__).resolve().parents[2]/'tests_unknown'
        typhon_heavy.allow_facade_directory(str(folder))
        for request,ok in [('WhiteNoise',True),('сырое',False)]:
            rr=typhon_heavy.run('try:\n z.волна("'+request+'")\nexcept ValueError as e:\n x=str(e)\nfinally:\n print("cleanup")\nx',1000000,
                values=[typhon_heavy.create('Звук',as_='z')],facade_module=[str(folder/'_refusal_facade.py')],DANGER_run_in_current_process=True)
            self.assertEqual(rr.ok,ok,rr.error)
            self.assertEqual(rr.output,['cleanup\n'] if ok else [])
            if ok:self.assertIn('Sine',rr.value)
            else:self.assertEqual(rr.error.kind,ErrorKind.FACADE)

    def test_cleanup_reserve_does_not_revive_guest(self):
        from typhon_heavy.values.DANGER_registry import InstanceRegistry
        s=Serotonin(1000);reg=InstanceRegistry();closed=[]
        obj=type('Resource',(),{})();reg.get_or_add(s,obj,'Test')
        try:s.stress(1000)
        except TyphonError:pass
        remaining=s.remaining
        def release(value):
            s.stress(1)
            closed.append(value)
        self.assertEqual(reg.teardown(s,lambda name:release),(1,0))
        self.assertEqual(closed,[obj]);self.assertEqual(s.remaining,remaining)
        with self.assertRaises(TyphonError):s.stress(1)
        with self.assertRaises(TyphonError):s.check_running()

    def test_exhausted_cleanup_marks_failure_and_cannot_replenish(self):
        from typhon_heavy.values.DANGER_registry import InstanceRegistry
        s=Serotonin(1000);reg=InstanceRegistry()
        reg.get_or_add(s,type('Resource',(),{})(),'Test')
        try:s.stress(1000)
        except TyphonError:pass
        def release(value):s.stress(10000)
        count,failures=reg.teardown(s,lambda name:release)
        self.assertEqual((count,failures),(1,1));self.assertEqual(reg.live_count(),0)
        with s._cleanup_scope():
            with self.assertRaises(TyphonError):s.stress(1)

    def test_all_execution_modes(self):
        import asyncio
        import typhon_heavy
        samples=[('try:\n int("x")\nexcept ValueError as e:\n x=str(e)\nx',True,None),
                 ('raise ValueError("message")',False,ErrorKind.VALUE),
                 ('def f():\n try:\n  while True: pass\n finally:\n  return 42\nf()',False,ErrorKind.BURNOUT)]
        async def check_async():
            try:
                return [await typhon_heavy.run_async(source,100000) for source,_,_ in samples]
            finally:
                await typhon_heavy.aclose()
        async_results=asyncio.run(check_async())
        for (source,ok,kind),async_result in zip(samples,async_results):
            for rr in [typhon_heavy.run(source,100000),typhon_heavy.run(source,100000,DANGER_run_in_current_process=True),async_result]:
                self.assertEqual(rr.ok,ok,rr.error)
                if not ok:
                    self.assertEqual(rr.error.kind,kind)
                    self.assertIsNone(rr.error.guest_value)

class ExceptionStressBoundaries(unittest.TestCase):
    def test_burnout_at_each_try_phase_is_terminal(self):
        fragments=[
            'try:\n burn()\nexcept: events.append(1)\nfinally: events.append(2)',
            'try:\n raise ValueError\nexcept burn(): events.append(1)\nfinally: events.append(2)',
            'try:\n raise ValueError\nexcept:\n burn()\nfinally: events.append(2)',
            'try:\n pass\nexcept: events.append(1)\nelse:\n burn()\nfinally: events.append(2)',
            'try:\n pass\nfinally:\n burn()\n events.append(2)',
        ]
        for fragment in fragments:
            s=Serotonin(50000);ev=Evaluator(s)
            code='events=[]\ndef burn():\n while True: pass\n'+fragment
            with self.subTest(fragment=fragment):
                with self.assertRaises(TyphonError) as cm:ev.run(parse(s,tokenize(s,code)))
                self.assertEqual(cm.exception.kind,ErrorKind.BURNOUT)
                self.assertEqual(ev.names['events'],[])
                self.assertEqual(ev._active_exceptions,[]);self.assertEqual(ev.depth,0)
                with self.assertRaises(TyphonError):s.check_running()

    def test_output_limit_is_not_an_ordinary_value_error(self):
        s=Serotonin(100000);ev=Evaluator(s);ev.предел_вывода=1
        with self.assertRaises(TyphonError) as cm:
            ev.run(parse(s,tokenize(s,'events=[]\ntry:\n print("too much")\nexcept ValueError:\n events.append(1)\nfinally:\n events.append(2)')))
        self.assertIsNone(cm.exception.guest_type);self.assertEqual(ev.names['events'],[])

    def test_scope_walker_and_exception_catalog_coverage(self):
        from typhon_heavy.evaluator import _присваиваемые_имена
        from typhon_heavy.exception_catalog import PARENTS
        with self.assertRaises(TyphonError):_присваиваемые_имена(Serotonin(0),[])
        for name,parent in PARENTS.items():
            with self.subTest(name=name):
                value=exc.create(Serotonin(1000),exc.type_by_name(name),())
                if parent:self.assertTrue(exc.matches(Serotonin(1000),value,exc.type_by_name(parent)))
                self.assertEqual(run('type('+name+'()) == '+name),True)
        for field,getter in exc.READ.items():
            with self.subTest(field=field),self.assertRaises(TyphonError):getter(Serotonin(0),value)

    def test_rethrow_keeps_safe_data_and_no_line_duplication(self):
        result=run('try:\n try:\n  1/0\n except Exception as e:\n  raise e\nexcept Exception as e:\n x=str(e)\nx')
        self.assertEqual(result,'division by zero')
        self.assertEqual(run('try:\n math.exp(10000)\nexcept OverflowError:\n x=1\nx'),1)
        self.assertEqual(run('try:\n math.log(3,1)\nexcept ZeroDivisionError:\n x=1\nx'),1)

    def test_ordinary_error_does_not_allow_forbidden_side_paths(self):
        for source in ['x=[]\nx[:]=[]','getattr([],"append")','m=[].append','ValueError().args = ()']:
            s=Serotonin(100000);ev=Evaluator(s)
            code='events=[]\ntry:\n'+''.join(' '+line+'\n' for line in source.splitlines())+'except BaseException:\n events.append(1)\nfinally:\n events.append(2)'
            with self.subTest(source=source),self.assertRaises(TyphonError):ev.run(parse(s,tokenize(s,code)))
            self.assertEqual(ev.names['events'],[])

    def test_repeated_bare_raise_does_not_accumulate_host_tracebacks(self):
        depths=[]
        class Observe(Evaluator):
            def _exec_pass(self,node):
                if self._active_exceptions:
                    tb=self._active_exceptions[-1].__traceback__;depth=0
                    while tb is not None:
                        depth+=1;tb=tb.tb_next
                    depths.append(depth)
        s=Serotonin(1000000);ev=Observe(s)
        ev.run(parse(s,tokenize(s,'try:\n 1/0\nexcept:\n for i in range(100):\n  try:\n   raise\n  except:\n   pass')))
        self.assertEqual(len(depths),100)
        self.assertEqual(min(depths),max(depths))

    def test_frame_unchanged_if_scope_analysis_fails(self):
        from unittest.mock import patch
        s=Serotonin(100000);ev=Evaluator(s)
        tree=parse(s,tokenize(s,'def f():\n x=1\nf()'))
        with patch('typhon_heavy.evaluator._присваиваемые_имена',side_effect=TyphonError(ErrorKind.BURNOUT,'stop')):
            with self.assertRaises(TyphonError):ev.run(tree)
        self.assertIsNone(ev._frame);self.assertIsNone(ev._globals);self.assertEqual(ev.depth,0)
