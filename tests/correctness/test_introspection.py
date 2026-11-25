# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)
import os
import unittest
from unittest.mock import patch
import typhon_heavy as typhon
from typhon_heavy.serotonin import Serotonin
from typhon_heavy.errors import TyphonError, ErrorKind
from typhon_heavy.values import DANGER_introspection as intro
from typhon_heavy.values import DANGER_methods as methods

FACADES = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', 'tests_unknown'))


def run(code, **kw):
    return typhon.run(code, 1000000, DANGER_run_in_current_process=True, **kw)


class Introspection(unittest.TestCase):
    def test_all_declared_members_resolve(self):
        samples = ('None', 'True', '1', '1.5', '"a"', 'b"a"', '[]', '()', '{}', 'set()',
                   'Decimal("1")', 'range(3)', 'enumerate([])', 'zip([])', 'reversed([])',
                   'math', 'tre', 'tre.compile("a")', 'tre.search("a","a")',
                   'float', 'dict', 'str', 'bytes', 'int')
        for sample in samples:
            with self.subTest(sample=sample):
                r=run('x='+sample+'\nnames=dir(x)\n[names,all(hasattr(x,n) for n in names)]')
                self.assertTrue(r.ok,r.error)
                names, found = r.value
                self.assertTrue(found)
                self.assertEqual(names, sorted(set(names)))
                self.assertTrue(all(not n.startswith('_') and not n.endswith('_') for n in names))

    def test_expected_members(self):
        for expression, names in [('math',['sin','pi']),('tre',['compile','I']),
                                  ('tre.search("a","a")',['group','string']),
                                  ('[]',['append','sort']),('float',['fromhex'])]:
            for name in names:
                with self.subTest(expression=expression,name=name):
                    r=run('hasattr('+expression+','+repr(name)+')')
                    self.assertTrue(r.ok,r.error)
                    self.assertIs(r.value,True)

    def test_private_missing_and_arity(self):
        r=run('[hasattr([],"missing"),hasattr([],"__class__"),hasattr([],"x_"),hasattr([],"")]')
        self.assertEqual(r.value,[False]*4)
        for code in ('dir()', 'dir([],[])', 'hasattr([],1)', 'hasattr([])', 'dir(x=[])'):
            with self.subTest(code=code):
                r=run(code)
                self.assertFalse(r.ok)
                self.assertEqual(r.error.kind,ErrorKind.TYPE)

    def test_defensive_filter_and_independent_result(self):
        with patch.dict(methods._LIST_METHODS, {'hidden_': lambda *a: None}):
            r=run('a=dir([])\na.clear()\n[hasattr([],"hidden_"),"hidden_" in dir([]),"append" in dir([])]')
            self.assertEqual(r.value,[False,False,True])

    def test_layers_charge(self):
        for op in (lambda s: intro.interface_tables(s,[]),
                   lambda s: intro.member_names(s,[]),
                   lambda s: intro.has_member(s,[],'append')):
            with self.assertRaises(TyphonError) as cm:
                op(Serotonin(0))
            self.assertEqual(cm.exception.kind,ErrorKind.BURNOUT)

    def test_charge_before_large_table_traversal(self):
        class Table(dict):
            def __iter__(self):
                raise AssertionError('unpaid traversal')
        table = Table((str(i),None) for i in range(100))
        with patch.object(methods, '_LIST_METHODS', table):
            with self.assertRaises(TyphonError) as cm:
                intro.member_names(Serotonin(10),[])
            self.assertEqual(cm.exception.kind,ErrorKind.BURNOUT)

    def test_file_interfaces_without_reading_object(self):
        from typhon_heavy.values import DANGER_files as files
        # Неинициализированные тестовые значения: обращение к их состоянию упало бы.
        for cls, expected in ((files.ScriptFile, 'read'), (files.OsModule, 'path'),
                              (files.OsPathModule, 'join')):
            value = object.__new__(cls)
            self.assertIn(expected, intro.member_names(Serotonin(100000),value))
            self.assertTrue(intro.has_member(Serotonin(100000),value,expected))

    def test_facade_type_name_is_not_builtin_identity(self):
        from typhon_heavy.values import DANGER_types as types
        value = types.тип_пакета('test/float','float')
        self.assertEqual(intro.member_names(Serotonin(10000),value),[])
        self.assertIsNone(methods.lookup(value,'fromhex'))

    def test_no_getter_and_stale_handle(self):
        typhon.allow_facade_directory(FACADES)
        options = dict(facade_module=os.path.join(FACADES,'_introspection_facade.py'),
                       values=[typhon.create('InspectBox',as_='box')])
        r=run('names=dir(box)\n[hasattr(box,"expensive"),box.read_count(),names]',**options)
        self.assertTrue(r.ok,r.error)
        self.assertEqual(r.value,[True,0,['broken','close','costly','expensive','nothing','read_count']])
        for code in ('box.close()\ndir(box)', 'box.close()\nhasattr(box,"expensive")'):
            r=run(code,**options)
            self.assertFalse(r.ok)
            self.assertIn('stale reference',r.error.message)

    def test_facade_exports_and_namespace(self):
        typhon.allow_facade_directory(FACADES)
        r=run('import PIL.Image as I\n["Image" in dir(I),hasattr(I,"Font")]',
              facade_module=[os.path.join(FACADES,'_names_pil_facade.py')],
              values=[typhon.create('ZqPilModuleMarkerInternal',as_='Image')])
        self.assertTrue(r.ok,r.error)
        self.assertEqual(r.value,[True,True])
        from typhon_heavy.values.DANGER_files import FacadeNamespace
        namespace = FacadeNamespace('package', {'child': 1})
        self.assertEqual(intro.member_names(Serotonin(10000),namespace),['child'])

    def test_analysis(self):
        a=typhon.analyze('hasattr(obj,"size")',1000000,DANGER_run_in_current_process=True)
        self.assertTrue(a.ok)
        self.assertEqual(a.member_calls.get('obj'),('size',))
        for code in ('dir(obj)','hasattr(obj,name)'):
            a=typhon.analyze(code,1000000,DANGER_run_in_current_process=True)
            self.assertTrue(a.ok)
            self.assertTrue(a.dynamic_members)
