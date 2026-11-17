# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)
import unittest
from typhon_heavy.errors import TyphonError, ErrorKind, Position
from typhon_heavy.serotonin import Serotonin
from typhon_heavy.cortisol import Cortisol, Organism
from typhon_heavy.values import DANGER_exceptions as ex
from typhon_heavy.values import DANGER_calls as calls
from typhon_heavy.values import DANGER_types as types


class ExceptionFoundation(unittest.TestCase):
    def test_opt_in_only(self):
        for kind in (ErrorKind.TYPE,ErrorKind.VALUE,ErrorKind.BURNOUT,ErrorKind.INTERNAL):
            err=TyphonError(kind,'public',debug='secret')
            self.assertIsNone(err.guest_type)
            with self.assertRaises(TyphonError) as cm:
                ex.from_error(Serotonin(1000),err)
            self.assertIs(cm.exception,err)

    def test_protected_kinds_cannot_be_mislabeled(self):
        for kind in (ErrorKind.BURNOUT,ErrorKind.INTERNAL,ErrorKind.FACADE,
                     ErrorKind.HOST_SETUP,ErrorKind.PROTOCOL_VIOLATION,ErrorKind.TIMEOUT):
            with self.assertRaises(ValueError):
                TyphonError(kind,'public',guest_type='ValueError')

    def test_sanitized_snapshot(self):
        error=TyphonError(ErrorKind.VALUE,'public',Position(3,2),debug='secret',guest_type='ValueError')
        value=ex.from_error(Serotonin(1000),error)
        self.assertEqual(value._args,('public',))
        self.assertEqual(ex.text(Serotonin(1000),value),'public')
        self.assertEqual(ex.text(Serotonin(1000),value,True),"ValueError('public')")
        self.assertNotIn('guest_type',error.to_dict())
        self.assertNotIn('secret',repr(error.to_dict()))
        self.assertEqual(error.message,'line 3: public')

    def test_hierarchy_and_identity(self):
        s=Serotonin(10000)
        value=ex.create(s,ex.type_by_name('ZeroDivisionError'),())
        for name in ('ZeroDivisionError','ArithmeticError','Exception','BaseException'):
            self.assertTrue(ex.matches(s,value,ex.type_by_name(name)))
        self.assertFalse(ex.matches(s,value,ex.type_by_name('TypeError')))
        with self.assertRaises(TyphonError):
            ex.matches(s,value,types.тип_пакета('foreign/Exception','Exception'))
        with self.assertRaises(TyphonError):
            ex.matches(s,value,(ex.type_by_name('Exception'),42))

    def test_layers_charge(self):
        value=ex.create(Serotonin(100),ex.type_by_name('Exception'),())
        for op in (lambda s: ex.create(s,value._type,()),
                   lambda s: ex.matches(s,value,value._type),lambda s: ex.text(s,value)):
            with self.assertRaises(TyphonError) as cm:
                op(Serotonin(0))
            self.assertEqual(cm.exception.kind,ErrorKind.BURNOUT)

    def test_swallowed_serotonin_burnout_stays_terminal(self):
        s=Serotonin(5)
        try:
            s.stress(5)
        except TyphonError:
            pass
        s.remaining=1000  # даже ошибочная правка счётчика доверенным кодом не оживляет прогон
        with self.assertRaises(TyphonError):
            s.stress(1)

    def test_swallowed_cortisol_burnout_at_facade_boundary(self):
        for unpaid in (False,True):
            s=Serotonin(1000)
            organism=Organism(s,Cortisol(cap=10))
            def facade():
                try:
                    organism.charge(11)
                except TyphonError:
                    pass
                return 7
            with self.assertRaises(TyphonError) as cm:
                calls._вызвать_и_проверить(s,'Box','method',unpaid,facade)
            self.assertEqual(cm.exception.kind,ErrorKind.BURNOUT)
            self.assertEqual(cm.exception.message,'not enough memory')
            organism.release(1)  # инфраструктурное освобождение остаётся возможным
            with self.assertRaises(TyphonError):
                organism.charge(0)

    def test_swallowed_nested_facade_failure_is_terminal(self):
        for unpaid in (True,False):
            s=Serotonin(10000)
            def crash():
                s.stress(1)
                raise ValueError('host secret')
            def outer():
                try:calls._вызвать_и_проверить(s,'Inner','call',True,crash)
                except TyphonError:pass
                return 42
            with self.subTest(unpaid=unpaid),self.assertRaises(TyphonError) as cm:
                calls._вызвать_и_проверить(s,'Outer','call',unpaid,outer)
            self.assertEqual(cm.exception.kind,ErrorKind.FACADE)
            self.assertNotIn('host secret',cm.exception.message)

    def test_cleanup_scope_cannot_execute_guest(self):
        from typhon_heavy.evaluator import Evaluator
        from typhon_heavy.lang.ast_nodes import Num, ExprStmt
        s=Serotonin(1000);ev=Evaluator(s)
        try:s.stress(1000)
        except TyphonError:pass
        with s._cleanup_scope():
            for action in (lambda:ev.eval_node(Num(42)),lambda:ev._exec(ExprStmt(Num(42)))):
                with self.assertRaises(TyphonError):action()
        self.assertEqual(ev.depth,0)
