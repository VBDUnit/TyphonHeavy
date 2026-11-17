# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""УРОВЕНЬ 1: канал в одном процессе. Ни труб, ни ядра, ни воркера.

## Что проверяется

**Одно: байты дошли туда и обратно НЕИЗМЕННЫМИ.** Плюс поведение при сбоях обработчика.

## Почему без всего остального

Собрав систему целиком и получив «не работает», не узнаешь, где именно: три подставляемые
части на разных уровнях, два процесса, кадры двух видов и вложенные запросы посреди работы.
Отладка превратится в разглядывание.

Здесь канал соединён с обработчиком **напрямую**, в памяти. Поломка на этом уровне означает,
что виноват сам канал, — всё остальное ещё не подключено.

## ⚠ Про весь диапазон 0..255

Пункт 4 из раздела 16 ТЗ — не формальность. Байты, проходящие через кодировки или экранирование,
портятся именно на редких значениях: нулевой байт обрезает строку в C-коде, `0x0D 0x0A`
транслируется на Windows, `0x1A` был признаком конца файла в DOS, `0x1B` начинает
escape-последовательность терминала.

Проверять весь диапазон, а не «привет».
"""

import os
import sys
import unittest

_КОРЕНЬ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_ПОДДЕЛКИ = os.path.join(_КОРЕНЬ, "tests_unknown")
if _ПОДДЕЛКИ not in sys.path:
    sys.path.insert(0, _ПОДДЕЛКИ)

from fakes import FakeChannel, FakeHandler                       # noqa: E402
from typhon_heavy.core_channel import (ChannelError, DirectChannel,  # noqa: E402
                                       EXCHANGE_COST)
from typhon_heavy.serotonin import Serotonin                     # noqa: E402

БОЛЬШОЙ = 2 * 10 ** 9


class БайтыДоходятНеизменными(unittest.TestCase):
    """Пункты 1–5 раздела 16 ТЗ."""

    def канал(self, **поля):
        обработчик = FakeHandler()
        for имя, значение in поля.items():
            setattr(обработчик, имя, значение)
        return DirectChannel(обработчик), обработчик

    def test_пустые_байты(self):
        канал, обработчик = self.канал(echo=True)
        self.assertEqual(канал.ask(b""), b"")
        self.assertEqual(обработчик.requests, [b""])

    def test_один_байт(self):
        канал, _ = self.канал(echo=True)
        for значение in (0, 1, 127, 128, 255):
            with self.subTest(байт=значение):
                self.assertEqual(канал.ask(bytes([значение])), bytes([значение]))

    def test_мегабайт(self):
        # Крупный объём: ошибки согласования вылезают на объёме, а не на «привет».
        канал, _ = self.канал(echo=True)
        данные = bytes(range(256)) * 4096          # 1 МиБ
        self.assertEqual(len(данные), 1024 * 1024)
        self.assertEqual(канал.ask(данные), данные)

    def test_ВСЕ_256_значений(self):
        # ⚠ Главный пункт. Байты портятся именно на редких значениях.
        канал, обработчик = self.канал(echo=True)
        все = bytes(range(256))
        ответ = канал.ask(все)
        self.assertEqual(ответ, все)
        self.assertEqual(len(ответ), 256)
        # Побайтовая сверка: равенство целиком могло бы скрыть перестановку одинаковых.
        for и in range(256):
            self.assertEqual(ответ[и], и, "байт %d испорчен" % и)

    def test_опасные_байты_поодиночке(self):
        # Те, что чаще всего портятся: конец строки C, перевод строки, возврат каретки,
        # конец файла DOS, начало escape-последовательности, DEL, граница знаковости.
        канал, _ = self.канал(echo=True)
        for байт in (0x00, 0x0A, 0x0D, 0x1A, 0x1B, 0x7F, 0x80, 0xFF):
            with self.subTest(байт=hex(байт)):
                данные = bytes([байт]) * 100
                self.assertEqual(канал.ask(данные), данные)

    def test_нулевые_байты_внутри(self):
        # Нулевой байт обрезает строку в C-коде: если где-то по дороге данные попадут в
        # строку, отрежется хвост, и заметить это можно только так.
        канал, _ = self.канал(echo=True)
        данные = b"start\x00middle\x00\x00end"
        ответ = канал.ask(данные)
        self.assertEqual(ответ, данные)
        self.assertEqual(len(ответ), len(данные))

    def test_перевод_строки_не_транслируется(self):
        # На Windows текстовый режим превращает \n в \r\n. Канал переносит байты, а не текст.
        канал, _ = self.канал(echo=True)
        данные = b"a\r\nb\nc\rd"
        self.assertEqual(канал.ask(данные), данные)

    def test_несколько_запросов_подряд_НЕ_путаются(self):
        # Пункт 6 раздела 16 ТЗ: ответы не перепутаны.
        обработчик = FakeHandler(replies=[b"first", b"second", b"third"])
        канал = DirectChannel(обработчик)
        self.assertEqual(канал.ask(b"1"), b"first")
        self.assertEqual(канал.ask(b"2"), b"second")
        self.assertEqual(канал.ask(b"3"), b"third")
        self.assertEqual(обработчик.requests, [b"1", b"2", b"3"])

    def test_сто_запросов_подряд(self):
        # Под нагрузкой: редкие ошибки согласования вылезают на объёме.
        обработчик = FakeHandler()
        обработчик.echo = True
        канал = DirectChannel(обработчик)
        for н in range(100):
            запрос = b"REQ-%d-" % н + bytes([н % 256]) * 64
            self.assertEqual(канал.ask(запрос), запрос)
        self.assertEqual(канал.exchanges, 100)

    def test_bytearray_и_memoryview_принимаются(self):
        # Ядро может отдать любой байтовый объект; канал приводит к bytes сам.
        канал, обработчик = self.канал(echo=True)
        self.assertEqual(канал.ask(bytearray(b"abc")), b"abc")
        self.assertEqual(канал.ask(memoryview(b"def")), b"def")


class СбоиОбработчика(unittest.TestCase):
    """Пункты 7–10 раздела 16 ТЗ. Три случая, которые ТЗ требует обработать явно."""

    def test_обработчик_НЕ_ЗАДАН(self):
        # ⚠ Внятный отказ, НЕ зависание: ядро зовёт канал, а отвечать некому.
        канал = DirectChannel(None)
        with self.assertRaises(ChannelError) as поймано:
            канал.ask(b"question")
        сообщение = поймано.exception.debug        # подробность — разработчику хоста
        self.assertNotRegex(поймано.exception.message, "[А-Яа-яЁё]")
        self.assertIn("не подключён", сообщение)
        self.assertIn("on_core_request", сообщение)

    def test_обработчик_БРОСИЛ(self):
        # Воркер не падает, ядру отказ канала, текст исключения доехал — иначе причина
        # потеряется, а она в чужом коде, который мы не видим.
        обработчик = FakeHandler()
        обработчик.raise_error = ValueError("storage unavailable")
        канал = DirectChannel(обработчик)
        with self.assertRaises(ChannelError) as поймано:
            канал.ask(b"question")
        сообщение = поймано.exception.debug
        self.assertNotRegex(поймано.exception.message, "[А-Яа-яЁё]")
        self.assertIn("упал", сообщение)
        self.assertIn("ValueError", сообщение)
        self.assertIn("storage unavailable", сообщение)

    def test_обработчик_вернул_НЕ_БАЙТЫ(self):
        for мусор in ("строка", 42, [1, 2, 3], {"a": 1}):
            with self.subTest(мусор=type(мусор).__name__):
                обработчик = FakeHandler()
                обработчик.return_non_bytes = мусор
                with self.assertRaises(ChannelError) as поймано:
                    DirectChannel(обработчик).ask(b"q")
                self.assertIn("вместо байтов", поймано.exception.debug)

    def test_обработчик_вернул_None(self):
        обработчик = FakeHandler()
        обработчик.return_none = True
        with self.assertRaises(ChannelError) as поймано:
            DirectChannel(обработчик).ask(b"q")
        self.assertIn("ничего не вернул", поймано.exception.debug)

    def test_ПУСТОЙ_ответ_ЗАКОННЫЙ(self):
        # ⚠ Пункт 10: пустота — законный ответ, а не ошибка. Ядро может спросить о чём-то, на
        # что нечего сказать, и превращать это в отказ значило бы решать за него.
        канал = DirectChannel(FakeHandler(reply=b""))
        self.assertEqual(канал.ask(b"q"), b"")

    def test_запрос_НЕ_БАЙТЫ_отвергается(self):
        # Библиотека не разбирает содержимое, но обязана знать размер.
        канал = DirectChannel(FakeHandler())
        for мусор in ("строка", 42, None, [1]):
            with self.subTest(мусор=type(мусор).__name__):
                with self.assertRaises(ChannelError):
                    канал.ask(мусор)

    def test_отказ_НЕ_превращается_в_файловую_ошибку(self):
        # ⚠ Библиотека не знает, о чём был запрос, и не вправе решать за ядро. Отказ канала
        # это отказ канала, а не «файла нет».
        обработчик = FakeHandler()
        обработчик.raise_error = RuntimeError("boom")
        with self.assertRaises(ChannelError) as поймано:
            DirectChannel(обработчик).ask(b"q")
        self.assertNotIsInstance(поймано.exception, FileNotFoundError)
        self.assertNotIn("No such file", поймано.exception.message)


class БиблиотекаНеРазбираетСодержимое(unittest.TestCase):
    """Пункт 5 раздела 11 ТЗ — главный: библиотека осталась курьером."""

    def test_произвольные_байты_доезжают_как_есть(self):
        # Никакого разбора, никаких заголовков, никакой интерпретации.
        обработчик = FakeHandler()
        обработчик.echo = True
        канал = DirectChannel(обработчик)
        образцы = [
            b"\x00\x01\x02",                       # двоичный мусор
            b"GET /file",                          # похоже на HTTP
            b'{"op": "read"}',                     # похоже на JSON
            b"\xff\xfe\x00\x00",                   # похоже на метку кодировки
            bytes(range(256)),                     # весь диапазон
            b"\x89PNG\r\n\x1a\n",                  # заголовок PNG с опасными байтами
        ]
        for образец in образцы:
            with self.subTest(образец=образец[:12]):
                self.assertEqual(канал.ask(образец), образец)

    def test_канал_не_добавляет_ничего_к_запросу(self):
        # Обработчик получает РОВНО то, что отправило ядро: ни заголовка, ни длины, ни метки.
        обработчик = FakeHandler()
        канал = DirectChannel(обработчик)
        канал.ask(b"exactly this")
        self.assertEqual(обработчик.requests, [b"exactly this"])

    def test_канал_не_трогает_ответ(self):
        обработчик = FakeHandler(reply=b"\x00raw\xff")
        self.assertEqual(DirectChannel(обработчик).ask(b"q"), b"\x00raw\xff")


class ЦенаОбмена(unittest.TestCase):
    """Пункт 8 раздела 11 ТЗ: списывается ДО отправки."""

    def test_обмен_платит(self):
        сер = Serotonin(БОЛЬШОЙ)
        канал = DirectChannel(FakeHandler(reply=b"ok"), serotonin=сер)
        до = сер.remaining
        канал.ask(b"q")
        self.assertGreaterEqual(до - сер.remaining, EXCHANGE_COST)

    def test_платит_ДО_отправки(self):
        # ⚠ Иначе скрипт получает бесплатный способ дёргать хозяина в цикле: запрос ушёл,
        # ответа нет, запаса не потрачено. Проверяется обработчиком, который БРОСАЕТ: плата
        # уже списана к этому моменту.
        сер = Serotonin(БОЛЬШОЙ)
        обработчик = FakeHandler()
        обработчик.raise_error = RuntimeError("boom")
        канал = DirectChannel(обработчик, serotonin=сер)
        до = сер.remaining
        with self.assertRaises(ChannelError):
            канал.ask(b"q")
        self.assertGreaterEqual(до - сер.remaining, EXCHANGE_COST,
                                "неудавшийся обмен ничего не стоил")

    def test_платит_за_размер(self):
        def цена(размер):
            сер = Serotonin(БОЛЬШОЙ)
            канал = DirectChannel(FakeHandler(reply=b""), serotonin=сер)
            до = сер.remaining
            канал.ask(b"x" * размер)
            return до - сер.remaining
        self.assertGreater(цена(10000), цена(10))

    def test_платит_за_размер_ОТВЕТА(self):
        # Иначе ядро тянет мегабайты бесплатно, лишь бы спросить коротко.
        def цена(размер_ответа):
            сер = Serotonin(БОЛЬШОЙ)
            канал = DirectChannel(FakeHandler(reply=b"y" * размер_ответа), serotonin=сер)
            до = сер.remaining
            канал.ask(b"q")
            return до - сер.remaining
        self.assertGreater(цена(10000), цена(10))

    def test_перебор_обменов_упирается_в_запас(self):
        from typhon_heavy.errors import TyphonError
        сер = Serotonin(10 ** 6)
        канал = DirectChannel(FakeHandler(reply=b""), serotonin=сер)
        with self.assertRaises(TyphonError):
            for _ in range(10000):
                канал.ask(b"q")


class ПодделкиСамиПроверены(unittest.TestCase):
    """Подделка сама покрыта тестами.

    ⚠ Иначе ошибку ищут в проверяемом коде, а она в проверялке. Соседняя сессия на
    этом обожглась: три её теста ничего не проверяли, потому что подделка была слишком
    удобной и не воспроизводила то, что подделывает.
    """

    def test_обработчик_считает_вызовы(self):
        обработчик = FakeHandler()
        канал = DirectChannel(обработчик)
        for _ in range(5):
            канал.ask(b"q")
        self.assertEqual(обработчик.calls, 5)
        self.assertEqual(len(обработчик.requests), 5)

    def test_обработчик_отдаёт_ответы_ПО_ОЧЕРЕДИ(self):
        обработчик = FakeHandler(replies=[b"a", b"b"])
        self.assertEqual(обработчик(b"1"), b"a")
        self.assertEqual(обработчик(b"2"), b"b")

    def test_обработчик_ЛОМАЕТСЯ_по_команде(self):
        обработчик = FakeHandler()
        self.assertEqual(обработчик(b"q"), b"")          # пока не сломан
        обработчик.raise_error = ValueError("x")
        with self.assertRaises(ValueError):
            обработчик(b"q")

    def test_обработчик_ЗАДЕРЖИВАЕТ_по_команде(self):
        # Задержка обязана быть настоящей: без неё тесты на ожидание проверяют пустоту.
        import time
        обработчик = FakeHandler()
        обработчик.delay = 0.05
        начало = time.monotonic()
        обработчик(b"q")
        self.assertGreaterEqual(time.monotonic() - начало, 0.04)

    def test_подделка_канала_считает_обмены(self):
        канал = FakeChannel(answer=lambda з: b"answer")
        for _ in range(3):
            канал.ask(b"q")
        self.assertEqual(канал.exchanges, 3)
        self.assertEqual(len(канал.requests), 3)

    def test_подделка_канала_ломается_по_команде(self):
        канал = FakeChannel()
        канал.ask(b"q")                                  # пока работает
        канал.fail_with = ChannelError.__new__(ChannelError)
        with self.assertRaises(BaseException):
            канал.ask(b"q")

    def test_счётчик_обменов_канала_растёт(self):
        канал = DirectChannel(FakeHandler())
        self.assertEqual(канал.exchanges, 0)
        канал.ask(b"q")
        self.assertEqual(канал.exchanges, 1)


if __name__ == "__main__":
    unittest.main()


class ЦенаАтомаМеньшеЕдиницы(unittest.TestCase):
    """⚠ Атом данных стоит ≪ 1.

    Было «единица за байт», и запас серотонина превращался в меру ОБЪЁМА вместо меры
    опасности: скрипт в три строки, открывающий картинку на 40 МБ, был обязан получить запас
    42 млн — не потому что опасен, а потому что картинка большая.

    Зубы живут в числе операций и в упорстве, а не в байтах.
    """

    def цена(self, размер_ответа, размер_запроса=64):
        сер = Serotonin(БОЛЬШОЙ)
        канал = DirectChannel(FakeHandler(reply=b"y" * размер_ответа), serotonin=сер)
        до = сер.remaining
        канал.ask(b"q" * размер_запроса)
        return до - сер.remaining

    def test_мегабайт_НЕ_стоит_миллион(self):
        # Прямая проверка требования: атом ≪ 1.
        цена = self.цена(1024 * 1024)
        self.assertLess(цена, 1024 * 1024 / 10,
                        "байт стоит слишком дорого: мегабайт обошёлся в %d" % цена)

    def test_пять_мегабайт(self):
        # Было 5 247 040. Замер из ТЗ.
        цена = self.цена(5 * 1024 * 1024)
        self.assertLess(цена, 100000, "5 МБ стоят %d" % цена)

    def test_сорок_мегабайт_влезает_в_дефолт(self):
        # ⚠ Тот самый случай: скрипт открывает большую картинку. При цене за байт он был
        # обязан получить запас 42 млн — теперь укладывается в проценты от дефолта.
        цена = self.цена(40 * 1024 * 1024)
        self.assertLess(цена, 200_000_000 / 100,
                        "40 МБ съедают больше процента дефолтного запаса: %d" % цена)

    def test_объём_ВСЁ_РАВНО_платит(self):
        # ⚠ Убирать плату за объём НЕЛЬЗЯ: заявленный размер только повышает страх, никогда
        # не покупает терпимость. Плата остаётся, меняется цена атома.
        self.assertGreater(self.цена(1024 * 1024), self.цена(1024))
        self.assertGreater(self.цена(100 * 1024 * 1024), self.цена(1024 * 1024))

    def test_гигабайты_УШАТЫВАЮТ(self):
        # Абсурд обязан душиться: 5 ГБ — это уже не работа с файлами.
        #
        # ⚠ Считаю по формуле, а не строю пятигигабайтный ответ: тест, съедающий пять
        # гигабайт памяти, убьёт машину раньше, чем что-нибудь проверит. Первая версия так и
        # сделала и упала по памяти.
        from typhon_heavy.core_channel import _объём
        цена = _объём(5 * 1024 * 1024 * 1024)
        self.assertGreater(цена, 200_000_000 / 100,
                           "пять гигабайт прошли слишком дёшево: %d" % цена)

    def test_ПОЛ_В_ЕДИНИЦУ_своей_строкой(self):
        # ⚠ При заряде блоками ответ в 200 байт дал бы 200 // 256 = 0 — бесплатно. Дыра.
        #
        # Проверяется независимо от EXCHANGE_COST: он работает как пол и с запасом, но
        # полагаться на другую константу нельзя — уберут или изменят, останется тихая дыра.
        import inspect

        from typhon_heavy import core_channel
        # Цена обмена вынесена в общие функции (их зовут и канал текущего процесса, и канал
        # воркера) — пол обязан стоять своей строкой в обеих.
        for функция in (core_channel.оплатить_запрос, core_channel.оплатить_ответ):
            исходник = inspect.getsource(функция)
            self.assertIn("stress(1)", исходник,
                          "пола в единицу нет своей строкой в %s" % функция.__name__)

    def test_маленький_ответ_НЕ_бесплатен(self):
        сер = Serotonin(БОЛЬШОЙ)
        канал = DirectChannel(FakeHandler(reply=b"y"), serotonin=сер)
        до = сер.remaining
        канал.ask(b"")
        self.assertGreater(до - сер.remaining, EXCHANGE_COST,
                           "обмен с крошечными данными стоил ровно EXCHANGE_COST — "
                           "значит пола нет")

    def test_пол_ПРОВЕРЯЕТСЯ_ПОВЕДЕНИЕМ_а_не_чтением(self):
        """⚠ Мутация «пол в единицу убран» пережила первую версию проверки.

        Я смотрел, есть ли `stress(1)` в исходнике, — а мутация убирала ОДНУ из двух таких
        строк, и вторая оставалась. Проверка по тексту сказала «есть» и пропустила дыру.

        Поведенческая проверка: обмен, где данных меньше блока в обе стороны, обязан стоить
        РОВНО на два больше EXCHANGE_COST — по единице пола за запрос и за ответ. Уберут одну
        — разница станет единицей, и тест покраснеет.
        """
        сер = Serotonin(БОЛЬШОЙ)
        канал = DirectChannel(FakeHandler(reply=b""), serotonin=сер)
        до = сер.remaining
        канал.ask(b"")                          # ноль байт туда, ноль обратно
        сверх = (до - сер.remaining) - EXCHANGE_COST
        # Четыре, а не два: `stress(0)` сам списывает единицу — счётчик даёт пол в единицу.
        # То есть на каждую сторону приходится две единицы: явный пол и минимум от списания
        # нулевого объёма. Это перекрытие страховок, и его надо знать в лицо: убрав явный
        # пол, получим 2 вместо 4, и тест покраснеет.
        self.assertEqual(сверх, 4,
                         "полы не на месте: сверх EXCHANGE_COST списано %d вместо 4"
                         % сверх)

    def test_объём_округляется_ВВЕРХ(self):
        # Полблока стоит как блок: иначе 255 байт бесплатны, а тысяча таких — бесплатная
        # тысяча.
        from typhon_heavy.core_channel import БЛОК_ОБЪЁМА, _объём
        self.assertEqual(_объём(0), 0)
        self.assertEqual(_объём(1), 1)
        self.assertEqual(_объём(БЛОК_ОБЪЁМА), 1)
        self.assertEqual(_объём(БЛОК_ОБЪЁМА + 1), 2)


class ОсьУпорства(unittest.TestCase):
    """⚠ Третья ось подозрения. Её не было вовсе.

    Сто обменов подряд стоили ровно столько же, сколько сто вразнобой: дёрганье хозяина в
    цикле наказывалось линейно, а поток обязан топить себя сам.
    """

    def цены_обменов(self, сколько, номера):
        сер = Serotonin(50 * 10 ** 9)
        канал = DirectChannel(FakeHandler(reply=b"x" * 100), serotonin=сер)
        собрано = {}
        for н in range(1, сколько + 1):
            до = сер.remaining
            канал.ask(b"q" * 64)
            if н in номера:
                собрано[н] = до - сер.remaining
        return собрано

    def test_цена_РАСТЁТ_с_номером(self):
        цены = self.цены_обменов(1000, {1, 100, 300, 1000})
        self.assertEqual(цены[1], цены[100], "первые обмены должны идти по базовой цене")
        self.assertGreater(цены[300], цены[100])
        self.assertGreater(цены[1000], цены[300] * 10,
                           "накрутка не лавинообразна: 1000-й стоит %d против %d у 300-го"
                           % (цены[1000], цены[300]))

    def test_первые_обмены_ПОЧТИ_ДАРОМ(self):
        # Честная работа — десятки обменов — не должна замечать накрутки вовсе.
        цены = self.цены_обменов(100, {1, 50, 100})
        self.assertEqual(цены[1], цены[50])
        self.assertEqual(цены[1], цены[100])

    def test_поток_ГИБНЕТ_на_тысячах(self):
        # ⚠ Замером, а не чтением: накрутка легко пишется так, что не работает.
        from typhon_heavy.errors import TyphonError
        сер = Serotonin(200_000_000)            # дефолтный запас
        канал = DirectChannel(FakeHandler(reply=b"x" * 100), serotonin=сер)
        номер = 0
        with self.assertRaises(TyphonError):
            while True:
                номер += 1
                канал.ask(b"q" * 64)
        # Сотни обменов обязаны пройти, тысячи — нет.
        self.assertGreater(номер, 500, "поток умер раньше честных сотен: на %d" % номер)
        self.assertLess(номер, 3000, "поток пережил тысячи обменов: %d" % номер)

    def test_накрутка_НЕ_СТАНОВИТСЯ_бомбой(self):
        # Формула опасности сама не смеет быть тяжёлой. При счётчике в миллиард
        # показатель ~7.8 млн, и 2**7_800_000 — длинное число на мегабайты.
        import time
        from typhon_heavy.errors import TyphonError
        сер = Serotonin(10 ** 12)
        канал = DirectChannel(FakeHandler(reply=b""), serotonin=сер)
        канал._exchanges = 10 ** 9
        начало = time.monotonic()
        try:
            канал.ask(b"q")
        except TyphonError:
            pass
        self.assertLess(time.monotonic() - начало, 1.0,
                        "накрутка строит гигантское число вместо гейта")

    def test_считается_на_float(self):
        # Строго на float, Decimal запрещён — показатель разнесёт его в длинное число.
        import inspect

        from typhon_heavy import core_channel
        # ⚠ Смотрим ИСПОЛНЯЕМЫЕ строки, а не докстринг: слово «Decimal» стоит там в
        # объяснении, ПОЧЕМУ он запрещён. Первая версия теста падала на собственном
        # объяснении — проверяла документацию вместо кода.
        исходник = inspect.getsource(core_channel._заплатить_за_упорство)
        код = "\n".join(с for с in исходник.splitlines()
                        if not с.strip().startswith("#"))
        код = код.split('"""')[0] + код.split('"""')[-1] if '"""' in код else код
        self.assertIn("pow(2.0", код)
        self.assertNotIn("Decimal(", код)

    def test_гейт_показателя_есть(self):
        import inspect

        from typhon_heavy import core_channel
        исходник = inspect.getsource(core_channel._заплатить_за_упорство)
        строки = исходник.splitlines()
        гейт = next(н for н, с in enumerate(строки) if "ГЕЙТ_ПОКАЗАТЕЛЯ_ОБМЕНА" in с)
        степень = next(н for н, с in enumerate(строки) if "pow(2.0" in с)
        self.assertLess(гейт, степень, "гейт обязан стоять ДО возведения")
