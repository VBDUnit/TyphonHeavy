# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Фасады для тестов границы процессов. ТОЛЬКО ДЛЯ ТЕСТОВ.

Отдельным файлом, а не внутри теста, — потому что воркер **загружает файл**: класс по трубе
не передать, у воркера своя память. Это не декорация теста, а единственный способ, каким
фасады вообще попадают в воркер.

Модуль сам зовёт `register_facade` при импорте: воркер загружает файл и получает
зарегистрированные типы одним действием.
"""

import typhon_heavy
from typhon_heavy import typhon_type
from typhon_heavy import TyphonCustomType, typhon_visible, typhon_release

МИБ = 1024 * 1024


@typhon_type
class Полоса(TyphonCustomType):
    TYPHON_DESCRIPTION = "Test type Polosa used for checking the mechanics."

    @typhon_visible("Test stub member kto used for checking the mechanics.")
    def кто(self) -> str:
        self.milieu.organism.stress(1)
        return "полоса"


def _снимок_картинки(объект, serotonin):
    """Снимок картинки для выдачи наружу: байты и формат.

    ⚠ Отдаём ДАННЫЕ, а не объект: сам объект живёт в воркере и умрёт вместе с ним. Кортеж
    из трёх — то, что хост и ждёт от библиотеки картинок: содержимое, тип, расширение.
    """
    serotonin.stress(1)
    return (b"PNGDATA", "image/png", "png")


@typhon_type
class Картинка(TyphonCustomType):
    """Обычный фасад: занимает память, освобождает по декоратору."""
    TYPHON_DESCRIPTION = "Test type Kartinka used for checking the mechanics."

    # ⚠ Разрешение возвращать объект наружу. Даёт ТИП, а не хост: только автор пакета знает,
    # переживёт ли объект границу процессов. Хост получает не объект, а снимок — данные,
    # которые живут сами по себе.
    TYPHON_RETURNABLE = staticmethod(_снимок_картинки)

    def __init__(self, milieu, ширина=800):
        super().__init__(milieu)
        self._ширина = ширина
        self.milieu.organism.charge(МИБ)
        self.данные = bytearray(МИБ)

    @typhon_visible("Test stub member imya used for checking the mechanics.")
    def имя(self) -> str:
        self.milieu.organism.stress(1)
        return "картинка"

    @typhon_visible("Test stub member shirina used for checking the mechanics.")
    @property
    def ширина(self) -> int:
        self.milieu.organism.stress(1)
        return self._ширина

    @typhon_visible("Test stub member razdelit used for checking the mechanics.")
    def разделить(self) -> list:
        self.milieu.organism.stress(1)
        return [Полоса(self.milieu), Полоса(self.milieu)]

    @typhon_visible("Test stub member dispose used for checking the mechanics.")
    @typhon_release
    def dispose(self) -> None:
        """Освобождение названо НЕ `close` намеренно: проверяет, что опознание идёт по
        декоратору, а не по имени."""
        self.milieu.organism.stress(1)
        self.данные = None
        self.milieu.organism.release(МИБ)


@typhon_type
class Жадный(TyphonCustomType):
    """Занимает 2 МиБ и не освобождает сам — проверка обнуления кортизола между задачами."""
    TYPHON_DESCRIPTION = "Test type Zhadnyy used for checking the mechanics."

    def __init__(self, milieu):
        super().__init__(milieu)
        self.milieu.organism.charge(2 * МИБ)

    @typhon_visible("Test stub member rabotat used for checking the mechanics.")
    def работать(self) -> int:
        self.milieu.organism.stress(1)
        return 1

    @typhon_visible("Test stub member zakryt used for checking the mechanics.")
    @typhon_release
    def закрыть(self) -> None:
        self.milieu.organism.stress(1)
        self.milieu.organism.release(2 * МИБ)


@typhon_type
class Рисующий(TyphonCustomType):
    """Фасад, который принимает решения и сообщает о них хосту через trace.

    Здесь и проверяется главный случай: метод ЕСТЬ, вызов НЕ падает, но работа сделана не
    совсем так, как просили. Без trace об этом не узнал бы никто.
    """

    TYPHON_DESCRIPTION = "Test type Risuyuschiy used for checking the trace channel."

    @typhon_visible("Draw text with the given font. Only three built-in fonts exist.")
    def нарисовать(self, шрифт: str) -> str:
        self.milieu.organism.stress(1)
        встроенные = ("serif", "sans", "mono")
        if шрифт in встроенные:
            return шрифт
        # ⚠ Вот он, третий случай промаха: работа сделана и сделана разумно, вызов не упал,
        # и никто бы не узнал, что просили не это.
        # ⚠ Имя шрифта пришло ИЗ СКРИПТА, то есть от языковой модели, и в текст сообщения
        # оно не подставляется: сообщения trace хост может отдать модели следующим ходом, и
        # текст читается как факт о работе системы. Через detail= данные помечаются как
        # цитата и обрезаются по длине. Проверяется `tools/facade_lint.py`.
        self.milieu.trace("requested font is not available, used built-in sans",
                          detail=шрифт)
        return "sans"

    @typhon_visible("Emit the given number of trace messages, for cost measurement.")
    def много_сообщений(self, сколько: int) -> int:
        self.milieu.organism.stress(1)
        for н in range(сколько):
            self.milieu.trace("test message for cost measurement", detail=н)
        return сколько


@typhon_type
class Ломучий(TyphonCustomType):
    """Освобождение падает НАМЕРЕННО: воркер обязан умереть, а не вернуться в пул."""
    TYPHON_DESCRIPTION = "Test type Lomuchiy used for checking the mechanics."

    @typhon_visible("Test stub member rabotat used for checking the mechanics.")
    def работать(self) -> int:
        self.milieu.organism.stress(1)
        return 1

    @typhon_visible("Test stub member zakryt used for checking the mechanics.")
    @typhon_release
    def закрыть(self) -> None:
        raise RuntimeError("освобождение сломано намеренно")


@typhon_type
class Следящий(TyphonCustomType):
    """Считает, сколько раз его конструировали В ЭТОМ ПРОЦЕССЕ.

    Нужен для проверки, что `analyze` НИЧЕГО НЕ СОЗДАЁТ: счётчик обязан остаться нулём.
    """
    TYPHON_DESCRIPTION = "Test type Sledyaschiy used for checking the mechanics."

    создано = 0

    def __init__(self, milieu):
        super().__init__(milieu)
        Следящий.создано += 1

    @typhon_visible("Test stub member skolko used for checking the mechanics.")
    def сколько(self) -> int:
        self.milieu.organism.stress(1)
        return Следящий.создано


typhon_heavy.register_facade(typhon_heavy.Facade(
    name="TestFacades",
    description="TestFacades: stub types used for checking the process boundary.",
    objects=[Картинка, Полоса, Жадный, Ломучий, Следящий, Рисующий],
))
