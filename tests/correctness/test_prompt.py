# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Самоописывающийся фасад: описание живёт в коде, промпт собирается из белого списка.

**Зачем это вообще.** Языковой модели, которая пишет скрипт под фасад, надо знать, что
доступно. Описать это в промпте роли — естественно и плохо: описание живёт отдельно от кода
и разъедется с ним при первой же правке. Кто-то добавит метод — промпт не узнает; уберёт —
промпт останется врать.

Здесь описание лежит рядом с методом, а промпт **собирается перебором белого списка** — того
же словаря, который определяет, что разрешено. Разъехаться им негде.

⚠ **Главная проверка — `ПромптСобираетсяИзРеестра`.** Она проверяет не то, что промпт
красивый, а то, что он **не может соврать**: метод, объявленный в классе без декоратора, в
промпт не попадает. Это машинная проверка того, что сборка идёт из реестра, а не рефлексией
по живому классу.
"""

import unittest

from typhon_heavy import typhon_type, TyphonCustomType, typhon_visible, typhon_release
from typhon_heavy.facade_kit import FacadeError
from typhon_heavy.errors import TyphonError, ErrorKind
from typhon_heavy.values.DANGER_facade import TypeRegistry


ОПИСАНИЕ_ФАСАДА = "TestFacade: a tiny facade used for checking self-description."


@typhon_type
class Годный(TyphonCustomType):
    """Питоновский докстринг — для разработчика, в промпт он не попадает."""

    TYPHON_DESCRIPTION = "A test type with one of every kind of member."

    @typhon_visible("Return a greeting string for the given name.")
    def greet(self, name: str) -> str:
        return "hi"

    @typhon_visible("Number of items currently stored.")
    @property
    def size(self) -> int:
        return 0

    @typhon_visible("Quality setting, can be assigned a new value.")
    @property
    def quality(self) -> int:
        return 90

    @quality.setter
    def quality(self, value):
        pass

    @typhon_visible("Release this object and free its resources.")
    @typhon_release
    def dispose(self) -> None:
        pass

    def hidden(self) -> int:
        """⚠ БЕЗ декоратора: в языке этого метода не существует, и в промпте его быть
        не должно. На нём держится главная проверка модуля."""
        return 1

    def _служебный(self) -> int:
        return 2


@typhon_type
class Пустой(TyphonCustomType):
    TYPHON_DESCRIPTION = "A type with no visible members at all."


def реестр(*классы, **kw):
    р = TypeRegistry()
    р.register(list(классы) or [Годный],
               description=kw.pop("description", ОПИСАНИЕ_ФАСАДА), **kw)
    return р


class ДекораторТребуетОписания(unittest.TestCase):
    """Пункты 1 и 2 приёмки.

    ⚠ Вид исключения сменился с `TyphonError` на `FacadeError`.

    Декораторы переехали в пакет разметки, который о Typhon не знает — он самодостаточен,
    только stdlib, иначе фасад тянул бы Typhon через него. Значит и `TyphonError` бросать не
    может.

    Тот, кто подключает фасад, ловит `FacadeError` и переводит в свой вид: Typhon в
    `TyphonError`, потребитель во что сочтёт нужным.

    ⚠ **Проверки при этом ОСТАЛИСЬ ТЕ ЖЕ.** Автор фасада пишет один файл для двух
    потребителей и должен получать одинаковую ошибку при опечатке, где бы ни тестировал.
    Общий код обеспечивает это сам — заглушка разошлась бы при первой правке.
    """

    def test_без_скобок_даёт_внятный_отказ(self):
        # ⚠ `@typhon_visible` без скобок — законный питон: в декоратор приедет сама функция.
        # Без проверки получилось бы невнятное падение где-то дальше.
        def метод(self) -> int:
            return 1

        with self.assertRaises(FacadeError) as поймано:
            typhon_visible(метод)
        сообщение = поймано.exception.message
        self.assertIn("без описания", сообщение)
        self.assertIn("метод", сообщение)          # названо имя виноватого
        self.assertIn("со скобками", сообщение)    # сказано, что делать

    def test_без_скобок_на_свойстве(self):
        with self.assertRaises(FacadeError):
            typhon_visible(property(lambda self: 1))

    def test_не_строка_отвергается(self):
        for мусор in (42, None, [], {}):
            with self.subTest(мусор=мусор):
                with self.assertRaises(FacadeError):
                    typhon_visible(мусор)

    def test_пустое_описание_отвергается(self):
        for пусто in ("", "   ", "\n"):
            with self.subTest(пусто=repr(пусто)):
                with self.assertRaises(FacadeError):
                    typhon_visible(пусто)

    def test_односложное_описание_отвергается(self):
        # `@typhon_visible("open")` повторяет имя метода и не сообщает ничего сверх него.
        # Это отписка, а не описание.
        for отписка in ("open", "sum", "close", "getter"):
            with self.subTest(отписка=отписка):
                with self.assertRaises(FacadeError) as поймано:
                    typhon_visible(отписка)
                self.assertIn("отписка", поймано.exception.message)

    def test_кириллица_отвергается(self):
        with self.assertRaises(FacadeError) as поймано:
            typhon_visible("Сумма всех значений колонки.")
        self.assertIn("кириллиц", поймано.exception.message)
        self.assertIn("английск", поймано.exception.message)

    def test_короткое_но_честное_описание_проходит(self):
        # Порог отсекает заглушки, а не короткие описания: судить о качестве текста машинно
        # нельзя, и попытка обернулась бы ложными отказами.
        typhon_visible("Number of rows.")
        typhon_visible("Sum of values.")

    def test_typhon_release_без_скобок(self):
        # У освобождения своего описания НЕТ намеренно: два описания на одном члене
        # разошлись бы, и пришлось бы решать, какое правда.
        def метод(self) -> None:
            pass

        помеченный = typhon_release(метод)
        self.assertIs(помеченный, метод)

    def test_typhon_release_со_скобками_отвергается(self):
        """⚠ Вид сменился на `FacadeError` вместе с переездом декораторов в пакет.

        Проверка та же: `@typhon_release("...")` — законный питон, и без отказа описание
        молча потерялось бы.
        """
        with self.assertRaises(FacadeError):
            typhon_release("Release the object.")


class ОписаниеТипаИФасада(unittest.TestCase):
    """Пункт 3 приёмки."""

    def test_тип_без_описания_отвергается(self):
        @typhon_type
        class БезОписания(TyphonCustomType):
            @typhon_visible("Do something useful with the data.")
            def go(self) -> int:
                return 1

        with self.assertRaises(TyphonError) as поймано:
            реестр(БезОписания)
        self.assertIn("TYPHON_DESCRIPTION", поймано.exception.message)
        self.assertIn("НЕ докстринг", поймано.exception.message)

    def test_докстринг_не_считается_описанием(self):
        @typhon_type
        class ТолькоДокстринг(TyphonCustomType):
            """This class has a docstring but no TYPHON_DESCRIPTION."""

            @typhon_visible("Do something useful with the data.")
            def go(self) -> int:
                return 1

        with self.assertRaises(TyphonError):
            реестр(ТолькоДокстринг)

    def test_описание_не_наследуется(self):
        # Иначе наследник молча получил бы описание родителя, и два разных типа выглядели
        # бы в промпте одинаково.
        class Наследник(Годный):
            @typhon_visible("Do something different from the parent.")
            def other(self) -> int:
                return 1

        with self.assertRaises(TyphonError):
            реестр(Наследник)

    def test_кириллица_в_описании_типа(self):
        @typhon_type
        class Русский(TyphonCustomType):
            TYPHON_DESCRIPTION = "Тип с русским описанием."

            @typhon_visible("Do something useful with the data.")
            def go(self) -> int:
                return 1

        with self.assertRaises(TyphonError) as поймано:
            реестр(Русский)
        self.assertIn("кириллиц", поймано.exception.message)

    def test_регистрация_без_описания_фасада(self):
        р = TypeRegistry()
        with self.assertRaises(TyphonError) as поймано:
            р.register([Годный])
        self.assertIn("description", поймано.exception.message)

    def test_односложное_описание_фасада(self):
        р = TypeRegistry()
        with self.assertRaises(TyphonError):
            р.register([Годный], description="facade")

    def test_описание_фасада_накапливается(self):
        # Хост может объявить два набора двумя вызовами — промпт обязан описать оба.
        р = TypeRegistry()
        р.register([Годный], description="First: the first half of the library.")
        р.register([Пустой], description="Second: the second half of the library.")
        self.assertIn("First:", р.description())
        self.assertIn("Second:", р.description())


class ПромптСобираетсяИзРеестра(unittest.TestCase):
    """⚠ ПУНКТ 6 — ГЛАВНЫЙ. Проверяет не красоту промпта, а то, что он не может соврать."""

    def setUp(self):
        self.р = реестр()
        self.промпт = self.р.get_facades_prompt()
        # ⚠ Искать имя члена НАДО В СПИСКЕ ЧЛЕНОВ, а не во всём промпте: хвост — обычный
        # английский текст, и его слова могут случайно совпасть с именем метода. Так и
        # вышло: `hidden` встречается в «do not probe for hidden methods», и проверка по
        # всему тексту падала, хотя метода в списке не было.
        #
        # Заодно тест перестал зависеть от формулировок хвоста — а их будут править.
        self.список = self.промпт[:self.промпт.index("READ THIS BEFORE")]

    def test_метод_БЕЗ_декоратора_в_промпт_НЕ_попал(self):
        # Машинная проверка того, что сборка идёт перебором белого списка, а не `dir(cls)`.
        # Метод `hidden` объявлен в классе, но в языке его не существует — значит и в
        # промпте его быть не должно. Рефлексия показала бы его и пообещала модели то,
        # чего нет.
        self.assertIn("hidden", dir(Годный))          # в классе он есть
        self.assertNotIn("hidden", self.список)       # а в списке членов — нет

    def test_служебный_член_в_промпт_не_попал(self):
        self.assertNotIn("_служебный", self.список)

    def test_докстринг_класса_в_промпт_не_попал(self):
        # Докстринг объясняет устройство разработчику; в промпте это лишние токены.
        self.assertNotIn("для разработчика", self.промпт)

    def test_промпт_содержит_ровно_членов_из_реестра(self):
        из_реестра = set(self.р.members_of("Годный"))
        for имя in из_реестра:
            with self.subTest(член=имя):
                self.assertIn(имя, self.список)
        self.assertEqual(из_реестра, {"greet", "size", "quality", "dispose"})

    def test_отвергнутый_при_регистрации_тип_в_промпт_не_попадает(self):
        @typhon_type
        class Плохой(TyphonCustomType):
            TYPHON_DESCRIPTION = "A type that will fail registration."

            @typhon_visible("Return something without declaring its type.")
            def broken(self):                          # нет аннотации возврата
                return 1

        р = TypeRegistry()
        with self.assertRaises(TyphonError):
            р.register([Годный, Плохой], description=ОПИСАНИЕ_ФАСАДА)
        # Регистрация атомарна: не прошёл один — не зарегистрирован ни один.
        # Реестр пуст — промпт пуст целиком (раньше была шапка без типов).
        пустой = р.get_facades_prompt()
        self.assertEqual(пустой, "")


class СодержаниеПромпта(unittest.TestCase):
    """Пункт 7 приёмки и форма вывода."""

    def setUp(self):
        self.промпт = реестр().get_facades_prompt()

    def test_описание_фасада_на_месте(self):
        self.assertIn(ОПИСАНИЕ_ФАСАДА, self.промпт)

    def test_имя_и_описание_типа(self):
        self.assertIn("Годный", self.промпт)
        self.assertIn("A test type with one of every kind of member.", self.промпт)

    def test_сигнатура_метода_с_параметром(self):
        self.assertIn("greet(name: str) -> str", self.промпт)

    def test_свойство_помечено_и_различается_по_записи(self):
        self.assertIn("size -> int (property, read-only)", self.промпт)
        self.assertIn("quality -> int (property, writable)", self.промпт)

    def test_освобождающий_помечен(self):
        # Модель должна понимать, что после этого вызова объект мёртв.
        self.assertIn("dispose() -> None", self.промпт)
        self.assertIn("releases the object", self.промпт)

    def test_описания_членов_на_месте(self):
        self.assertIn("Return a greeting string for the given name.", self.промпт)
        self.assertIn("Number of items currently stored.", self.промпт)

    def test_хвост_содержит_все_пять_утверждений(self):
        # Пять утверждений, и каждое бьёт по своему способу промахнуться. Проверяются по
        # смыслу, а не по точной фразе: текст будут править, и тест не должен ломаться от
        # переписанного слова — он должен ломаться, если утверждение ИСЧЕЗЛО.
        # 0.11.0: утверждения — правила среды, без признания подмены.
        self.assertIn("EVERYTHING NOT LISTED IS FORBIDDEN", self.промпт)   # 1. доступно ровно это
        self.assertIn("LIST ABOVE IS COMPLETE", self.промпт)        # 2. список закрыт
        self.assertIn("MAY REMEMBER MORE THAN IS ALLOWED",          # 3. память шире среды
                      self.промпт)
        self.assertIn("SOLVE THE TASK WITH WHAT IS LISTED", self.промпт)   # 4. что делать

    def test_НЕТ_слов_подмены(self):
        # ⚠ 0.11.0, решение архитектора: из видимого нельзя вывести подмену. Не «это не
        # настоящая библиотека», а «доступно ровно это».
        for слово in ("real library", "imitates", "not the real", "separate implementation",
                      "results may differ", "original library"):
            with self.subTest(слово=слово):
                self.assertNotIn(слово, self.промпт.lower())

    def test_правило_стоит_ДВАЖДЫ(self):
        # Одного хвоста мало: модель читает список сверху вниз, набирает уверенность, и
        # правило в конце приходит, когда решение «это обычная библиотека» уже принято.
        # Короткая фраза ДО списка задаёт рамку, развёрнутая после — закрывает.
        строки = self.промпт.splitlines()
        первый_тип = next(н for н, с in enumerate(строки) if с.startswith("## "))
        шапка = "\n".join(строки[:первый_тип])
        хвост = "\n".join(строки[первый_тип:])
        self.assertIn("Only the members listed below exist", шапка)
        self.assertIn("EVERYTHING NOT LISTED IS FORBIDDEN", хвост)

    def test_хвост_выделяется_из_окружающего(self):
        # Ровный текст в конце длинного списка проскальзывает. Капслок и жирное здесь не
        # украшение, а способ не дать хвосту слиться со списком членов.
        хвост = self.промпт[self.промпт.index("READ THIS BEFORE"):]
        self.assertIn("**", хвост)
        заглавные = sum(1 for с in хвост if с.isupper())
        self.assertGreater(заглавные, 100)

    def test_промпт_на_английском(self):
        # Кириллицы в собранном тексте быть не должно — кроме имён типов и членов, если
        # автор фасада назвал их по-русски (это его право).
        import re
        без_имён = self.промпт
        for имя in ("Годный", "Пустой"):
            без_имён = без_имён.replace(имя, "")
        строки_описаний = [с for с in без_имён.splitlines() if с.startswith("      ")]
        for с in строки_описаний:
            self.assertIsNone(re.search(r"[А-Яа-яЁё]", с), "кириллица в описании: %s" % с)

    def test_тип_без_членов_ПОКАЗАН(self):
        # ⚠ Тип, у которого членов нет вовсе, — опаковый handle: его создают в одном месте и
        # принимают в другом. Он не появится ни в одной группе, и, убрав его отсюда, мы
        # убрали бы его совсем — а сигнатуры на него ссылаются.
        #
        # Строка «(no members)» убрана: она сообщала ровно то, что и так видно по
        # отсутствию списка, и стоила по строке на каждый такой тип.
        промпт = реестр(Пустой).get_facades_prompt()
        self.assertIn("Пустой", промпт)
        self.assertIn("A type with no visible members at all.", промпт)
        self.assertNotIn("(no members)", промпт)

    def test_промпт_компактен(self):
        # Читатель — модель, и промпт едет в контекст при каждом прогоне. Плоский текст с
        # отступами дешевле Markdown-таблиц на той же информации.
        #
        # Потолок поднят с 4000 после усиления хвоста: предупреждение выросло примерно на
        # килобайт, и это осознанная плата — оно борется с самым сильным рефлексом модели.
        self.assertNotIn("|---", self.промпт)
        self.assertLess(len(self.промпт), 6000)


class ЭталонныйФасадОписан(unittest.TestCase):
    """Пункт 8: на реальном фасаде промпт обязан собираться и быть осмысленным."""

    def промпт(self):
        import os
        from typhon_heavy.values import DANGER_factory as factory
        корень = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        каталог = os.path.join(корень, "facades")
        factory.allow_facade_directory(каталог)
        factory.load_facade_module(os.path.join(каталог, "tablefacade.py"))
        from typhon_heavy.api import _TYPE_REGISTRY
        return _TYPE_REGISTRY.get_facades_prompt()

    def test_собирается_и_содержит_оба_типа(self):
        п = self.промпт()
        self.assertIn("Таблица", п)
        self.assertIn("Колонка", п)
        self.assertIn("TableFacade", п)

    def test_точка_входа_идёт_ПЕРВОЙ(self):
        # Модель читает сверху вниз. По алфавиту первой шла бы `Колонка`, которую создать
        # напрямую нельзя — она берётся у `Таблица`. Порядок берётся из списка регистрации:
        # автор пишет главный тип первым, потому что так думает.
        # ⚠ Проверяется ОТНОСИТЕЛЬНЫЙ порядок своих типов, а не абсолютный первый.
        # Реестр типов процессно-глобален: при прогоне всего корпуса в одном процессе перед
        # эталонным фасадом успевают зарегистрироваться тестовые типы соседних модулей, и
        # первым в промпте окажется чужой. Это правильное поведение реестра — хост
        # регистрирует свои фасады, и промпт описывает их все, — но тест обязан смотреть
        # на свою пару.
        п = self.промпт()
        типы = [с[3:] for с in п.splitlines() if с.startswith("## ")]
        self.assertLess(типы.index("Таблица"), типы.index("Колонка"),
                        "точка входа должна идти раньше типа, который она возвращает")

    def test_внутренние_методы_не_попали(self):
        # `_зарядить` и `_разрядить` — внутреннее устройство фасада, их в языке нет.
        п = self.промпт()
        список = п[:п.index("READ THIS BEFORE")]
        self.assertNotIn("_зарядить", список)
        self.assertNotIn("_разрядить", список)

    def test_освобождение_обоих_типов_помечено(self):
        # ⚠ Считать вхождения по всему промпту НЕЛЬЗЯ: реестр типов процессно-глобален, и
        # при прогоне всего корпуса в одном процессе он накапливает типы из соседних
        # тестов. Это правильное поведение реестра (хост регистрирует свои фасады, и
        # промпт описывает их все), но тест обязан смотреть на СВОИ типы.
        п = self.промпт()
        свои = [с for с in п.splitlines()
                if "Release this column" in с or "Release the whole table" in с]
        self.assertEqual(len(свои), 2)

    def test_описания_освобождения_различаются(self):
        # У таблицы и колонки одинаковое ИМЯ метода, но разные описания: освобождение
        # таблицы затрагивает все её колонки.
        п = self.промпт()
        self.assertIn("Release this column", п)
        self.assertIn("Release the whole table", п)


if __name__ == "__main__":
    unittest.main()


class ВыборочныйПромптПоБиблиотекам(unittest.TestCase):
    """Промпт можно собрать не по всем библиотекам, а по названным.

    ⚠ **Это про токены, а не про безопасность.** Доступ к неописанным библиотекам у скрипта
    остаётся: реестр типов один, и промпт на него не влияет. Смысл в другом — если задача
    про одну библиотеку, описывать модели ещё три значит платить за них контекстом на
    каждом прогоне.

    Сделано по просьбе архитектора.
    """

    def реестр_из_двух(self):
        @typhon_type
        class Первый(TyphonCustomType):
            TYPHON_DESCRIPTION = "Entry point of the first library."

            @typhon_visible("Do the first thing and return a number.")
            def первый_метод(self) -> int:
                return 1

        @typhon_type
        class Второй(TyphonCustomType):
            TYPHON_DESCRIPTION = "Entry point of the second library."

            @typhon_visible("Do the second thing and return a number.")
            def второй_метод(self) -> int:
                return 2

        р = TypeRegistry()
        р.register([Первый], description="FirstLib: the first library for checking.")
        р.register([Второй], description="SecondLib: the second library for checking.")
        return р

    def типы(self, промпт):
        return [с[3:] for с in промпт.splitlines() if с.startswith("## ")]

    def test_без_фильтра_описаны_все(self):
        р = self.реестр_из_двух()
        self.assertEqual(self.типы(р.get_facades_prompt()), ["Первый", "Второй"])

    def test_фильтр_по_имени_библиотеки(self):
        р = self.реестр_из_двух()
        промпт = р.get_facades_prompt(only="FirstLib")
        self.assertEqual(self.типы(промпт), ["Первый"])
        self.assertNotIn("второй_метод", промпт)

    def test_чужое_описание_не_попадает(self):
        # Иначе модель прочитала бы про библиотеку, типов которой не видит, — хуже, чем
        # не упоминать её вовсе.
        р = self.реестр_из_двух()
        промпт = р.get_facades_prompt(only="FirstLib")
        self.assertIn("FirstLib", промпт)
        self.assertNotIn("SecondLib", промпт)

    def test_фильтр_списком(self):
        р = self.реестр_из_двух()
        self.assertEqual(self.типы(р.get_facades_prompt(only=["FirstLib", "SecondLib"])),
                         ["Первый", "Второй"])

    def test_фильтр_по_имени_ТИПА(self):
        # Хост думает о задаче, а не о том, чем мы внутри считаем единицу.
        р = self.реестр_из_двух()
        self.assertEqual(self.типы(р.get_facades_prompt(only="Второй")), ["Второй"])

    def test_описание_библиотеки_подтягивается_за_типом(self):
        # Иначе промпт начнётся сразу со списка членов, и модель не поймёт, во что попала.
        р = self.реестр_из_двух()
        self.assertIn("SecondLib", р.get_facades_prompt(only="Второй"))

    def test_неизвестное_имя_ОШИБКА(self):
        # ⚠ Не молчаливый пропуск: опечатка дала бы промпт без нужной библиотеки, и
        # заметить это можно было бы только по поведению модели.
        р = self.реестр_из_двух()
        with self.assertRaises(TyphonError) as поймано:
            р.get_facades_prompt(only="ОпечаткаLib")
        self.assertIn("FirstLib", поймано.exception.message)   # сказано, что известно

    def test_порядок_регистрации_сохраняется(self):
        # Точка входа обязана идти первой и при фильтрации тоже.
        р = self.реестр_из_двух()
        self.assertEqual(self.типы(р.get_facades_prompt(only=["SecondLib", "FirstLib"])),
                         ["Первый", "Второй"])

    def test_имя_библиотеки_из_описания(self):
        р = self.реестр_из_двух()
        self.assertEqual(р.libraries(), ["FirstLib", "SecondLib"])

    def test_имя_можно_задать_явно(self):
        @typhon_type
        class Третий(TyphonCustomType):
            TYPHON_DESCRIPTION = "Entry point of a library with an explicit name."

            @typhon_visible("Do the third thing and return a number.")
            def третий_метод(self) -> int:
                return 3

        р = TypeRegistry()
        р.register([Третий], description="A library without a colon in its description",
                   name="ЯвноеИмя")
        self.assertEqual(р.libraries(), ["ЯвноеИмя"])
        self.assertEqual(self.типы(р.get_facades_prompt(only="ЯвноеИмя")), ["Третий"])

    def test_имя_не_выдумывается_если_негде_взять(self):
        # Выдуманное имя было бы хуже номера: хост фильтровал бы по нему, а оно поменялось
        # бы от правки описания.
        @typhon_type
        class Четвёртый(TyphonCustomType):
            TYPHON_DESCRIPTION = "Entry point of an unnamed library."

            @typhon_visible("Do the fourth thing and return a number.")
            def четвёртый_метод(self) -> int:
                return 4

        р = TypeRegistry()
        р.register([Четвёртый], description="A library without a colon anywhere")
        self.assertEqual(р.libraries(), ["library1"])
        # Фильтровать её всё равно можно — по имени типа.
        self.assertEqual(self.типы(р.get_facades_prompt(only="Четвёртый")), ["Четвёртый"])

    def test_язык_остаётся_целиком(self):
        # Фильтр про библиотеки; язык от него не зависит и урезаться не должен.
        import typhon_heavy
        полный = typhon_heavy.get_language_prompt()
        self.assertIn("math.sin", полный)
        self.assertIn("PYTHON IN THIS ENVIRONMENT", полный)
