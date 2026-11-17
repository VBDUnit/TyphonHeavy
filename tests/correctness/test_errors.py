# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Тесты корректности единого типа ошибки Typhon (слой 1). Безобидные."""

import unittest

from typhon_heavy.errors import (
    TyphonError, ErrorKind, Position, burnout,
    worker_crashed, timed_out, protocol_violation,
)


class TestTyphonError(unittest.TestCase):

    def test_fields_stored(self):
        e = TyphonError(ErrorKind.BURNOUT, "серотонин исчерпан")
        self.assertEqual(e.kind, "burnout")
        self.assertEqual(e.message, "серотонин исчерпан")
        self.assertIsNone(e.position)

    def test_is_exception(self):
        # Это исключение — его можно бросать и ловить как обычно.
        with self.assertRaises(TyphonError):
            raise TyphonError(ErrorKind.INTERNAL, "что-то пошло не так")

    def test_str_is_the_public_text(self):
        """`str(ошибки)` = PUBLIC-текст, и ничего сверх.

        ⚠ Прежний формат дописывал « (строка N, столбец M)» по-русски — то есть `str` был
        вторым каналом с кириллицей к тому, кто его напечатает. Теперь позиция уже впереди
        public-текста («line N: …»), а `str` его просто возвращает."""
        e = TyphonError(ErrorKind.INTERNAL, "internal error")
        self.assertEqual(str(e), "internal error")
        e = TyphonError("syntax", "invalid syntax", Position(3, 7))
        self.assertEqual(str(e), "line 3: invalid syntax")

    def test_to_dict_without_position(self):
        e = TyphonError(ErrorKind.BURNOUT, "серотонин исчерпан")
        self.assertEqual(
            e.to_dict(),
            {"kind": "burnout", "message": "серотонин исчерпан", "position": None,
             "mismatch": None},
        )

    def test_to_dict_carries_mismatch(self):
        # Признак расхождения с Python едет и в словаре: хост накапливает по нему опыт агента.
        e = TyphonError(ErrorKind.PYTHON_MISMATCH, "`lambda` is blocked here", Position(1, 1),
                        mismatch="lambda")
        self.assertEqual(e.to_dict()["mismatch"], "lambda")

    def test_to_dict_with_position(self):
        """⚠ Позиция теперь входит и В ТЕКСТ, а не только в поле.

        Для синтаксической ошибки позиция — главное, что нужно, а наружу через кадр
        результата едет `message`: поле оставалось у нас, читатель его не видел.

        Префикс английский (`line N:`), потому что тексты расхождений с Python переведены, и
        русская приписка к ним выглядела бы сбоем окружения. Позиция — часть машинной рамки,
        а не сообщения; так же поступают компиляторы.
        """
        e = TyphonError("name", "имя не найдено", Position(2, 5))
        self.assertEqual(
            e.to_dict(),
            {"kind": "name", "message": "line 2: имя не найдено",
             "position": {"line": 2, "column": 5}, "mismatch": None},
        )

    def test_позиция_НЕ_ДУБЛИРУЕТСЯ(self):
        # Перезаворачивание ошибки не должно давать «line 2: line 2: ...».
        e = TyphonError("name", "line 2: уже с позицией", Position(2, 5))
        self.assertEqual(e.message, "line 2: уже с позицией")

    def test_без_позиции_текст_НЕ_ТРОГАЕТСЯ(self):
        e = TyphonError("value", "без позиции")
        self.assertEqual(e.message, "без позиции")

    def test_kinds_exist(self):
        self.assertEqual(ErrorKind.BURNOUT, "burnout")
        self.assertEqual(ErrorKind.INTERNAL, "internal")

    def test_out_of_serotonin_helper(self):
        e = burnout()
        self.assertIsInstance(e, TyphonError)
        self.assertEqual(e.kind, ErrorKind.BURNOUT)

    def test_bad_kind_rejected(self):
        with self.assertRaises(ValueError):
            TyphonError("", "пусто")
        with self.assertRaises(ValueError):
            TyphonError(123, "не строка")

    def test_bad_position_rejected(self):
        with self.assertRaises(ValueError):
            TyphonError("syntax", "x", position=(3, 7))  # должен быть Position, не кортеж


class TestLayer8Kinds(unittest.TestCase):
    """Виды ошибок слоя 8 (исполнение в отдельном процессе) и их фабрики."""

    def test_kind_values(self):
        self.assertEqual(ErrorKind.WORKER_CRASHED, "worker_crashed")
        self.assertEqual(ErrorKind.TIMEOUT, "timeout")
        self.assertEqual(ErrorKind.PROTOCOL_VIOLATION, "protocol_violation")

    def test_kinds_distinct(self):
        kinds = {ErrorKind.WORKER_CRASHED, ErrorKind.TIMEOUT, ErrorKind.PROTOCOL_VIOLATION,
                 ErrorKind.BURNOUT, ErrorKind.INTERNAL}
        self.assertEqual(len(kinds), 5)   # все пять различны

    def test_worker_crashed_factory(self):
        e = worker_crashed()
        self.assertIsInstance(e, TyphonError)
        self.assertEqual(e.kind, ErrorKind.WORKER_CRASHED)
        self.assertIn("исполнитель", e.debug)

    def test_worker_crashed_detail_appended(self):
        e = worker_crashed("код выхода 139")
        self.assertEqual(e.kind, ErrorKind.WORKER_CRASHED)
        self.assertIn("код выхода 139", e.debug)

    def test_timed_out_factory(self):
        e = timed_out()
        self.assertIsInstance(e, TyphonError)
        self.assertEqual(e.kind, ErrorKind.TIMEOUT)
        self.assertIn("сторож", e.debug)

    def test_protocol_violation_factory(self):
        e = protocol_violation()
        self.assertIsInstance(e, TyphonError)
        self.assertEqual(e.kind, ErrorKind.PROTOCOL_VIOLATION)

    def test_protocol_violation_detail_appended(self):
        e = protocol_violation("остаток серотонина больше посланного")
        self.assertEqual(e.kind, ErrorKind.PROTOCOL_VIOLATION)
        self.assertIn("остаток серотонина больше посланного", e.debug)

    def test_layer8_errors_are_catchable(self):
        for factory in (worker_crashed, timed_out, protocol_violation):
            with self.assertRaises(TyphonError):
                raise factory()


if __name__ == "__main__":
    unittest.main()
