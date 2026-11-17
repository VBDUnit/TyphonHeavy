# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Зеркало формата 078 (`typhon_heavy/serial078.py`): golden-набор и обязательный тест-набор формата.

Golden-набор (`tests/golden_078/`) — эталон формата системы. Зеркало обязано писать те же байты и читать те же значения; эталон под код не
подгоняется — расхождение пишется в письмо. Структурные блоки (`structural/`) этому зеркалу
толковать незачем, но они уложены базовым слоем: зеркало обязано их прочитать и уложить
заново байт в байт.
"""

import datetime
import decimal
import fractions
import math
import os
import struct
import tomllib
import unittest
import zlib

from typhon_heavy import serial078 as s

_КОРЕНЬ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GOLDEN = os.path.join(_КОРЕНЬ, "golden_078")
ИМЕНА = {"Decimal": decimal.Decimal, "Fraction": fractions.Fraction,
         "datetime": datetime.datetime, "timedelta": datetime.timedelta,
         "timezone": datetime.timezone, "UTC": datetime.timezone.utc,
         "inf": float("inf"), "nan": float("nan"), "frozenset": frozenset, "set": set}


def _случаи(каталог):
    with open(os.path.join(каталог, "cases.toml"), "rb") as ф:
        return tomllib.load(ф)["case"]


def _байты(каталог, имя):
    with open(os.path.join(каталог, "case_%s.bin" % имя), "rb") as ф:
        return ф.read()


def _значения(выражение):
    # Выражение — данные эталона: имена только из замкнутого набора, встроенных нет.
    return eval(выражение, {"__builtins__": {"bytes": bytes, "range": range}}, ИМЕНА)


def _одно_и_то_же(а, б):
    """Равенство значений с типами: NaN равен NaN, -0.0 — не 0.0, list — не tuple."""
    if isinstance(а, float) and isinstance(б, float):
        if math.isnan(а) or math.isnan(б):
            return math.isnan(а) and math.isnan(б)
        return а == б and math.copysign(1, а) == math.copysign(1, б)
    if isinstance(а, decimal.Decimal) and isinstance(б, decimal.Decimal):
        return str(а) == str(б)
    if isinstance(а, (set, frozenset)) and isinstance(б, (set, frozenset)):
        return а == б
    if type(а) is not type(б):
        return False
    if isinstance(а, (list, tuple)):
        return len(а) == len(б) and all(_одно_и_то_же(х, у) for х, у in zip(а, б))
    if isinstance(а, dict):
        return list(а) == list(б) and all(_одно_и_то_же(а[к], б[к]) for к in а)
    if isinstance(а, datetime.datetime):
        return а == б and (а.tzinfo is None) == (б.tzinfo is None)
    return а == б


class GoldenНабор(unittest.TestCase):

    def test_каждому_случаю_файл_и_каждому_файлу_случай(self):
        for каталог in (GOLDEN, os.path.join(GOLDEN, "structural")):
            имена = {с["name"] for с in _случаи(каталог)}
            файлы = {и[len("case_"):-len(".bin")] for и in os.listdir(каталог)
                     if и.startswith("case_") and и.endswith(".bin")}
            self.assertEqual(имена, файлы, каталог)

    def test_пишет_те_же_байты(self):
        for случай in _случаи(GOLDEN):
            with self.subTest(случай["name"]):
                значения = _значения(случай["values"])
                self.assertEqual(s.dump_block(значения, compress=случай.get("compress", False)),
                                 _байты(GOLDEN, случай["name"]))

    def test_читает_те_же_значения(self):
        for случай in _случаи(GOLDEN):
            with self.subTest(случай["name"]):
                эталон = _байты(GOLDEN, случай["name"])
                значения, конец = s.load_block(эталон)
                self.assertEqual(конец, len(эталон))
                self.assertTrue(_одно_и_то_же(значения, _значения(случай["values"])),
                                "%r" % (значения,))

    def test_структурные_блоки_читаются_и_укладываются_заново_байт_в_байт(self):
        for случай in _случаи(os.path.join(GOLDEN, "structural")):
            with self.subTest(случай["name"]):
                эталон = _байты(os.path.join(GOLDEN, "structural"), случай["name"])
                значения, конец = s.load_block(эталон)
                self.assertEqual(конец, len(эталон))
                self.assertTrue(any(isinstance(з, s.Record) for з in значения))
                self.assertEqual(s.dump_block(значения), эталон)


class ОбязательныйНаборКанона(unittest.TestCase):
    """Обязательный тест-набор формата 078, пп. 1–7."""

    def test_1_любые_байты_едут_как_есть(self):
        for данные in (bytes(range(256)), b"\x00" * 7, b"\xff\xfe", s.СТАРТ + s.КОНЕЦ):
            self.assertEqual(s.loads(s.dumps(данные)), данные)

    def test_2_пустые_не_теряются_и_не_сдвигают(self):
        self.assertEqual(s.loads(s.dumps(["", b"", [], "после"])), ["", b"", [], "после"])
        self.assertEqual(s.loads(s.dumps(["", "конец"])), ["", "конец"])

    def test_2а_пустой_блок_не_равен_пустому_значению(self):
        self.assertEqual(s.dump_block(()), b"\x09\xf8\x2f\x02")
        self.assertEqual(s.load_block(s.dump_block(())), ((), 4))
        self.assertNotEqual(s.dump_block(("",)), s.dump_block(()))
        self.assertEqual(s.loads(s.dumps("")), "")

    def test_3_текст_и_байты_различены_укладкой(self):
        текст, байты = s.load_block(s.dump_block(("AB", b"AB")))[0]
        self.assertEqual((type(текст), type(байты)), (str, bytes))

    def test_4_блок_сверх_предела_отказ_на_укладке(self):
        with self.assertRaises(s.SerialError):
            s.dump_block((b"x" * 100,), max_block_bytes=50)
        блок = s.dumps(b"x" * 100)
        with self.assertRaises(s.BlockCorruptError):
            s.loads(блок, max_block_bytes=50)

    def test_5_ширина_укладки_не_семантика(self):
        # u8 там, где ждали бы i64, — то же число; и большое целое для малого — тоже.
        тело = struct.pack("<H", s.U8) + bytes([7])
        self.assertEqual(s.loads(self._блок(тело)), 7)
        большое = struct.pack("<H", s.BIG_INT) + bytes([0, 1, 7])
        self.assertEqual(s.loads(self._блок(большое)), 7)
        отрицательное = struct.pack("<H", s.I64) + struct.pack("<q", -5)
        self.assertEqual(s.loads(self._блок(отрицательное)), -5)

    def test_6_симметрия_с_зеркалом_ядра(self):
        # Попарная симметрия с ядром — через его эталон: ядро писало golden-набор, мы его
        # читаем (выше), а наши байты совпадают с его байтами (выше) — значит, ядро прочтёт их.
        for случай in _случаи(GOLDEN):
            эталон = _байты(GOLDEN, случай["name"])
            self.assertEqual(s.dump_block(s.load_block(эталон)[0],
                                          compress=случай.get("compress", False)), эталон)

    def test_7_порча_середины_теряет_только_этот_блок(self):
        первый, второй, третий = s.dumps([1, 2]), s.dumps("середина"), s.dumps({"k": 3})
        испорченный = bytearray(второй)
        испорченный[len(испорченный) // 2] ^= 0xFF
        блоки, потери = s.load_stream(первый + bytes(испорченный) + b"\x00\x01garbage" + третий)
        self.assertEqual(блоки, [([1, 2],), ({"k": 3},)])
        # Одна потеря: испорченный блок; мусор за ним перешагнут тем же сканом по магии.
        self.assertEqual([место for место, _ in потери], [len(первый)])

    @staticmethod
    def _блок(тело):
        return b"".join((s.СТАРТ, struct.pack("<I", 1), struct.pack("<H", 0), bytes([len(тело)]),
                         тело, struct.pack("<Q", s.свёртка(тело)), s.КОНЕЦ))


class СтрогоеЧтение(unittest.TestCase):

    _блок = staticmethod(ОбязательныйНаборКанона._блок)

    def test_незнакомый_id_отказ_с_позицией(self):
        with self.assertRaises(s.BlockCorruptError) as поймано:
            s.loads(self._блок(struct.pack("<H", 0x0030) + b"\x00"))
        self.assertIn("0x0030", str(поймано.exception))

    def test_чужая_версия_отдельным_родом(self):
        блок = bytearray(s.dumps(1))
        блок[4] = 2
        with self.assertRaises(s.BlockVersionError):
            s.loads(bytes(блок))

    def test_свёртка_и_конечная_магия(self):
        блок = bytearray(s.dumps("текст"))
        блок[-17] ^= 1                                   # байт свёртки
        with self.assertRaises(s.BlockCorruptError):
            s.loads(bytes(блок))
        блок = bytearray(s.dumps("текст"))
        блок[-1] ^= 1                                    # конечная магия
        with self.assertRaises(s.BlockCorruptError):
            s.loads(bytes(блок))

    def test_резервные_биты_флагов(self):
        блок = bytearray(s.dumps(1))
        блок[8] = 0x02
        with self.assertRaises(s.BlockCorruptError):
            s.loads(bytes(блок))

    def test_лишние_байты_и_не_одно_значение(self):
        with self.assertRaises(s.SerialError):
            s.loads(s.dumps(1) + b"\x00")
        with self.assertRaises(s.SerialError):
            s.loads(s.dump_block((1, 2)))

    def test_бомба_вложенности_отказ_а_не_переполнение_стека(self):
        тело = (struct.pack("<H", s.LIST) + b"\x01") * 5000 + struct.pack("<H", s.NONE)
        with self.assertRaises(s.BlockCorruptError):
            s.loads(self._блок_длинный(тело))

    def test_zlib_бомба_упирается_в_предел(self):
        тело = zlib.compress(struct.pack("<H", s.BYTES) + b"\x80\x80\x40" + b"\x00" * 1048576)
        блок = b"".join((s.СТАРТ, struct.pack("<I", 1), struct.pack("<H", s.СЖАТО),
                         s._vint(len(тело)), тело, struct.pack("<Q", s.свёртка(тело)), s.КОНЕЦ))
        with self.assertRaises(s.BlockCorruptError):
            s.loads(блок, max_block_bytes=64 * 1024)

    def test_длинный_varint_отказ(self):
        with self.assertRaises(s.BlockCorruptError):
            s.loads(self._блок(struct.pack("<H", s.BYTES) + b"\x80" * 11))

    def test_кольцо_отказ_на_укладке(self):
        кольцо = []
        кольцо.append(кольцо)
        with self.assertRaises(s.SerialError):
            s.dumps(кольцо)

    def test_голой_даты_в_078_нет(self):
        with self.assertRaises(s.SerialError):
            s.dumps(datetime.date(2026, 10, 27))

    def test_файл_зеркала_чистый(self):
        import inspect
        источник = inspect.getsource(s)
        for запрещённое in ("import os", "import sys", "import time", "importlib", "open("):
            self.assertNotIn(запрещённое, источник)

    @staticmethod
    def _блок_длинный(тело):
        return b"".join((s.СТАРТ, struct.pack("<I", 1), struct.pack("<H", 0), s._vint(len(тело)),
                         тело, struct.pack("<Q", s.свёртка(тело)), s.КОНЕЦ))


if __name__ == "__main__":
    unittest.main()
