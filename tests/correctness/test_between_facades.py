# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Граница между фасадами: объекты не переходят, байты платят за длину.

⚠ Две правки, и обе закрывают канал памяти мимо учёта.

**1. Объект чужой пачки в метод не передаётся.** Механика разворачивала хэндл в живой объект
из общего реестра — любой пачки. Фасад, сохранивший ссылку на чужой кадр, держал его память
после того, как кадр закрылся и отдал её в учёт.

**2. Байты и длинные значения из фасада платят за длину.** Раньше уходили в язык за одну
единицу. А в языке нет кортизола, память в нём ограничена только ценой атома —
значение без платы за длину приходило мимо единственного, что его ограничивает.
"""

import os
import unittest

import typhon_heavy

_ТУТ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_ТЕСТ = os.path.join(_ТУТ, "tests_unknown")
КАДРЫ = os.path.join(_ТЕСТ, "_frames_facade.py")
КАРТИНКИ = os.path.join(_ТЕСТ, "_pics_facade.py")
МБ = 1024 * 1024


def прогон(код, значения, фасады, запас=5 * 10 ** 8, кортизол=50 * МБ):
    typhon_heavy.allow_facade_directory(_ТЕСТ)
    return typhon_heavy.run(код, запас, values=значения, facade_module=фасады,
                            cortisol_cap=кортизол, DANGER_run_in_current_process=True)


class ОбъектНеПереходитВЧужуюПачку(unittest.TestCase):

    def test_кадр_в_картинку_ОТКАЗАНО(self):
        """⚠ Сценарий, который до правки проходил: 120 МБ жили при потолке 50."""
        код = ("i = 0\n"
               "while i < 20:\n"
               "    к = д.следующий()\n"
               "    и.взять(к)\n"
               "    к.закрыть()\n"
               "    i = i + 1\n"
               "i")
        r = прогон(код, [typhon_heavy.create("Декодер", as_="д"),
                         typhon_heavy.create("Снимок", as_="и")], [КАДРЫ, КАРТИНКИ])
        self.assertFalse(r.ok, "кадр чужой пачки прошёл в картинку")
        self.assertIn("another package", r.error.message)

    def test_отказ_называет_ЧТО_ДЕЛАТЬ(self):
        # Не просто «нельзя», а рецепт: вынуть данные и передать их.
        r = прогон("к = д.следующий()\nи.взять(к)",
                   [typhon_heavy.create("Декодер", as_="д"),
                    typhon_heavy.create("Снимок", as_="и")], [КАДРЫ, КАРТИНКИ])
        self.assertIn("bytes", r.error.message)

    def test_СВОЯ_пачка_работает(self):
        """⚠ Законная работа — в раскладке потребителя: объекты одной пачки между собой."""
        r = прогон("к = д.следующий()\nк.закрыть()\n1",
                   [typhon_heavy.create("Декодер", as_="д")], [КАДРЫ])
        self.assertTrue(r.ok, r.error.message if r.error else "")


class ВсеПутиЗакрыты(unittest.TestCase):
    """⚠ Каждый путь, которым объект попадает в чужой фасад, — отдельной проверкой.

    Первая версия запрета закрыла только позиционные аргументы. Перебор путей, где хэндл
    разворачивается в объект, нашёл ещё сеттер свойства и обратный путь — возврат из
    метода. Без отдельного теста на каждый путь закрытие одного выглядит как закрытие всех.
    """

    def два(self):
        return [typhon_heavy.create("Декодер", as_="д"),
                typhon_heavy.create("Снимок", as_="и")]

    def отказ(self, код):
        r = прогон(код, self.два(), [КАДРЫ, КАРТИНКИ])
        self.assertFalse(r.ok, "чужой объект прошёл: %s" % код)
        self.assertIn("another package", r.error.message)

    def test_позиционный_аргумент(self):
        self.отказ("к = д.следующий()\nи.взять(к)")

    def test_именованный_аргумент(self):
        self.отказ("к = д.следующий()\nи.взять(кадр=к)")

    def test_внутри_списка(self):
        self.отказ("к = д.следующий()\nи.взять([к])")

    def test_внутри_словаря(self):
        self.отказ("к = д.следующий()\nи.взять({'a': к})")

    def test_СЕТТЕР_свойства(self):
        # ⚠ Этот путь был открыт после первой версии запрета.
        self.отказ("к = д.следующий()\nи.кадр = к")

    def test_ВОЗВРАТ_чужого_из_метода(self):
        # ⚠ И этот: фасад импортировал класс соседа и отдаёт его объект.
        self.отказ("и.отдать_чужой()")

    def test_простые_значения_проходят(self):
        # Граница про объекты, а не про всё подряд: число и байты — законный обмен.
        r = прогон("и.кадр = 5\n1", self.два(), [КАДРЫ, КАРТИНКИ])
        self.assertTrue(r.ok, r.error.message if r.error else "")


class ОдинТипОднаПачка(unittest.TestCase):
    """⚠ Без этого вопрос «чей объект» не имеет ответа, и все проверки выше держатся на песке.

    Первая версия отвергала одноимённый тип ПРИ РЕГИСТРАЦИИ — и сломала 14 существующих
    тестов: реестр типов общий на процесс, пачки с типом одного имени законно сменяют друг
    друга между прогонами («последний загруженный побеждает»). Неоднозначность возникает
    только ВНУТРИ одного прогона — там и отказ.
    """

    def загрузить(self, имя_пачки, имя_модуля):
        from typhon_heavy import Facade
        import importlib.util
        спец = importlib.util.spec_from_file_location(имя_модуля, КАДРЫ)
        м = importlib.util.module_from_spec(спец)
        спец.loader.exec_module(м)
        return Facade(name=имя_пачки, description="A package for the one-name test.",
                      objects=[м.Кадр])

    def test_две_пачки_ОДНОГО_ПРОГОНА_с_одним_именем_РАЗРЕШЕНЫ(self):
        # 0.11.0: ключ типа — «фасад/класс». Два `Кадр` в одном прогоне — два разных типа;
        # «чей объект» по-прежнему имеет один ответ (ключ).
        from typhon_heavy.values.DANGER_facade import TypeRegistry
        р = TypeRegistry()
        р.register_facade(self.загрузить("Первая", "_кадры_1"))
        р.register_facade(self.загрузить("Вторая", "_кадры_2"))
        self.assertEqual(р.types_of_libraries(["Первая", "Вторая"]),
                         {"Первая/Кадр", "Вторая/Кадр"})

    def test_голое_имя_двух_пачек_ОШИБКА_ХОСТА(self):
        # `create("Кадр")` при двух выданных пачках с `Кадр` — хост обязан уточнить фасад.
        from typhon_heavy.errors import TyphonError, ErrorKind
        from typhon_heavy.values.DANGER_facade import TypeRegistry
        р = TypeRegistry()
        р.register_facade(self.загрузить("Первая", "_кадры_7"))
        р.register_facade(self.загрузить("Вторая", "_кадры_8"))
        with self.assertRaises(TyphonError) as поймано:
            р.найти_ключ("Кадр", {"Первая/Кадр", "Вторая/Кадр"})
        self.assertEqual(поймано.exception.kind, ErrorKind.HOST_SETUP)
        self.assertIn("facade=", поймано.exception.debug)
        # Одна выдана — голое имя однозначно.
        self.assertEqual(р.найти_ключ("Кадр", {"Вторая/Кадр"}), "Вторая/Кадр")

    def test_между_прогонами_смена_пачки_РАЗРЕШЕНА(self):
        # Каждый прогон объявляет одну пачку — законно, хоть имена типов и совпадают.
        from typhon_heavy.values.DANGER_facade import TypeRegistry
        р = TypeRegistry()
        р.register_facade(self.загрузить("Первая", "_кадры_3"))
        р.register_facade(self.загрузить("Вторая", "_кадры_4"))
        self.assertEqual(р.types_of_libraries(["Вторая"]), {"Вторая/Кадр"})

    def test_владелец_ПО_КЛЮЧУ(self):
        # Ключ называет пачку; одноимённые классы разных пачек не путаются.
        from typhon_heavy.values.DANGER_facade import TypeRegistry
        р = TypeRegistry()
        р.register_facade(self.загрузить("Первая", "_кадры_5"))
        р.register_facade(self.загрузить("Вторая", "_кадры_6"))
        self.assertEqual(р.library_of("Вторая/Кадр"), "Вторая")
        self.assertEqual(р.library_of("Первая/Кадр"), "Первая")
        self.assertIsNone(р.library_of("Кадр"))         # голое имя двусмысленно — ничьё


class БайтыИзФасадаПлатятЗаДлину(unittest.TestCase):

    def цена(self, метод):
        Б = 4 * 10 ** 9
        r = прогон("x = д.%s()\n1" % метод, [typhon_heavy.create("ДекодерБайт", as_="д")],
                   [КАДРЫ], запас=Б, кортизол=None)
        self.assertTrue(r.ok, r.error.message if r.error else "")
        return Б - r.serotonin_remaining

    def test_фасад_НЕ_плативший_платит_через_шлюз(self):
        """⚠ До правки кадр 6 МБ обходился скрипту в 91 единицу.

        Плату берёт ШЛЮЗ (каждый слой платит сам), а не фасад — прежде это держалось на
        аккуратности фасадописателя.
        """
        self.assertGreater(self.цена("даром"), 6 * МБ)

    def test_цена_как_у_той_же_строки_в_ЯЗЫКЕ(self):
        """Байты из фасада стоят столько же, сколько та же строка, созданная в языке."""
        Б = 4 * 10 ** 9
        r = typhon_heavy.run("x = b'a' * (6*1024*1024)\n1", Б,
                             DANGER_run_in_current_process=True)
        в_языке = Б - r.serotonin_remaining
        из_фасада = self.цена("даром")
        # С точностью до цены самого вызова.
        self.assertLess(abs(из_фасада - в_языке), 1000)


if __name__ == "__main__":
    unittest.main()
