# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""То же, что шаги 4–6, но ЧЕРЕЗ ВОРКЕР (пункт 12 приёмки ТЗ-Г).

Шаги 4–6 проверялись в текущем процессе — там граница процессов только мешала бы отладке.
Теперь всё то же самое обязано работать по-настоящему: через трубу, с загрузкой фасадов в
чужой памяти, со сносом между задачами.

**Зачем повторять то, что уже зелёное.** Между «работает в процессе» и «работает через
воркер» лежит целый слой, где ломается тихо: объект не проедет по трубе, реестр типов у
воркера свой, белый список путей процессно-глобален. Ошибка в этом слое выглядит не как
падение, а как отказ с чужой формулировкой — и потому проверяется отдельно, а не
подразумевается.

Проверяется поведение, а не числа: расход через воркер БОЛЬШЕ, чем в процессе (упаковка,
передача, распаковка платят), и сравнивать их бессмысленно.
"""

import os
import unittest

import typhon_heavy
from typhon_heavy.errors import ErrorKind

_ЗДЕСЬ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
КАТАЛОГ_ФАСАДОВ = os.path.join(_ЗДЕСЬ, "tests_unknown")
МОДУЛЬ_ФАСАДОВ = os.path.join(КАТАЛОГ_ФАСАДОВ, "_facades_sample.py")

БОЛЬШОЙ = 5 * 10 ** 6
МИБ = 1024 * 1024


class ЧерезВоркер(unittest.TestCase):
    """Общая оснастка: один и тот же прогон, но с настоящей границей процессов."""

    @classmethod
    def setUpClass(cls):
        typhon_heavy.allow_facade_directory(КАТАЛОГ_ФАСАДОВ)

    def прогон(self, код, псевдонимы=(("Картинка", "img"),), **параметры):
        значения = [typhon_heavy.create(тип, as_=имя) for тип, имя in псевдонимы]
        return typhon_heavy.run(код, БОЛЬШОЙ, values=значения,
                             facade_module=МОДУЛЬ_ФАСАДОВ, **параметры)

    def значение(self, код, **kw):
        r = self.прогон(код, **kw)
        self.assertTrue(r.ok, r.error.message if r.error else "неизвестный отказ")
        return r.value


class ВызовМетодаЧерезВоркер(ЧерезВоркер):

    def test_метод(self):
        self.assertEqual(self.значение("img.имя()"), "картинка")

    def test_свойство(self):
        self.assertEqual(self.значение("img.ширина"), 800)

    def test_непомеченный_метод_не_существует(self):
        r = self.прогон("img.секрет()")
        self.assertFalse(r.ok)
        self.assertIn("has no attribute", r.error.message)

    def test_служебное_имя_недоступно(self):
        r = self.прогон("img._ширина")
        self.assertFalse(r.ok)

    def test_метод_без_скобок_не_значение(self):
        r = self.прогон("img.имя")
        self.assertFalse(r.ok)
        self.assertIn("is a method, not a property", r.error.message)


class КонтейнерыЧерезВоркер(ЧерезВоркер):

    def test_возврат_списка_объектов(self):
        self.assertEqual(self.значение("len(img.разделить())"), 2)

    def test_методы_у_элементов_списка(self):
        self.assertEqual(self.значение("img.разделить()[0].кто()"), "полоса")

    def test_печать_списка_хэндлов(self):
        # ⚠ Имя типа без номера: он ключ реестра и скрипту не показывается. Проверяется и
        # ЧЕРЕЗ ВОРКЕР — не только в текущем процессе: путь другой, а требование то же.
        текст = self.значение("str(img.разделить())")
        self.assertIn("<Полоса>", текст)
        self.assertNotIn("#", текст)

    def test_список_хэндлов_нельзя_вернуть_наружу(self):
        # Симметрия с отказом: то, что запрещено на верхнем уровне, запрещено и на глубине.
        r = self.прогон("img.разделить()")
        self.assertFalse(r.ok)
        self.assertNotEqual(r.error.kind, ErrorKind.INTERNAL)


class ХэндлКакЗначениеЧерезВоркер(ЧерезВоркер):

    def test_равенство_тождеством(self):
        self.assertIs(self.значение("img == img"), True)

    def test_разные_объекты_не_равны(self):
        значения = self.значение("img == pil",
                                 псевдонимы=(("Картинка", "img"), ("Картинка", "pil")))
        self.assertIs(значения, False)

    def test_живой_хэндл_истинен(self):
        self.assertIs(self.значение("bool(img)"), True)

    def test_печать(self):
        текст = self.значение("str(img)")
        self.assertEqual(текст, "<Картинка>")
        self.assertNotIn("#", текст)

    def test_освобождённый_хэндл_даёт_ошибку_в_логическом_контексте(self):
        r = self.прогон("img.dispose()\nbool(img)")
        self.assertFalse(r.ok)
        self.assertIn("stale reference", r.error.message)

    def test_освобождённый_хэндл_печатается(self):
        # ЗАЯВЛЕННОЕ поведение: мёртвый обязан печататься, иначе ломается диагностика ровно
        # тогда, когда она нужнее всего.
        текст = self.значение("img.dispose()\nstr(img)")
        self.assertIn("<Картинка>", текст)
        self.assertNotIn("#", текст)

    def test_освобождённый_хэндл_равен_сам_себе(self):
        self.assertIs(self.значение("img.dispose()\nimg == img"), True)

    def test_арифметика_с_хэндлом_отвергается(self):
        for код in ("img + 1", "img * 2", "-img", "len(img)", "img[0]", "hash(img)"):
            with self.subTest(код=код):
                r = self.прогон(код)
                self.assertFalse(r.ok)
                self.assertNotEqual(r.error.kind, ErrorKind.INTERNAL)


class ПроверкаПлатежаЧерезВоркер(ЧерезВоркер):
    """П. 7.4 ТЗ — сердце интеграции — обязан работать и за границей процессов."""

    def test_освобождение_идемпотентно(self):
        self.assertTrue(self.прогон("img.dispose()\nimg.dispose()\nimg.dispose()\n1").ok)

    def test_кортизол_возвращается_в_старт(self):
        # Прогон, создающий и закрывающий объект, обязан завершиться штатно даже при
        # потолке, равном одному объекту: если бы разряд не проходил, второй не влез бы.
        r = self.прогон("img.dispose()\n1", cortisol_cap=2 * МИБ)
        self.assertTrue(r.ok, r.error.message if r.error else "")

    def test_потолок_кортизола_останавливает(self):
        r = self.прогон("g.работать()", псевдонимы=(("Жадный", "g"),),
                        cortisol_cap=МИБ)
        self.assertFalse(r.ok)
        # ⚠ через воркер debug не доезжает — проверяем public.
        self.assertIn("not enough memory", r.error.message)


class РасходЧерезВоркерБольше(ЧерезВоркер):
    """Не дефект, а свойство: за границей платят упаковка, передача и распаковка."""

    def test_через_воркер_дороже_чем_в_процессе(self):
        код = "img.имя()"
        значения = [typhon_heavy.create("Картинка", as_="img")]
        в_процессе = typhon_heavy.run(код, БОЛЬШОЙ, values=значения,
                                   facade_module=МОДУЛЬ_ФАСАДОВ,
                                   DANGER_run_in_current_process=True)
        через_воркер = typhon_heavy.run(код, БОЛЬШОЙ, values=значения,
                                     facade_module=МОДУЛЬ_ФАСАДОВ)
        self.assertTrue(в_процессе.ok and через_воркер.ok)
        self.assertLess(через_воркер.serotonin_remaining,
                        в_процессе.serotonin_remaining)


if __name__ == "__main__":
    unittest.main()
