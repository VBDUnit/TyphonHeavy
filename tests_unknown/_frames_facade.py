# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

from typhon_heavy import Facade, typhon_type, typhon_visible, typhon_release, TyphonCustomType

@typhon_type
class Кадр(TyphonCustomType):
    TYPHON_DESCRIPTION = "A decoded video frame held in memory."
    def __init__(self, milieu):
        super().__init__(milieu)
        # ⚠ БЕЗ заряда кортизола. Тестовые фасады видны ВСЕМ тестам процесса — реестр типов
        # глобальный. Кадр, заряжавший 6 МБ, попадал в чужой детектор утечки: тот зовёт
        # методы вне прогона, снос реестра не срабатывает, и кортизол висел.
        #
        # Для проверки границы между фасадами кортизол не нужен: передача чужого объекта
        # отвергается ДО всякого учёта памяти.
        self.пиксели = bytearray(16)
        self.открыт = True
    @typhon_visible("Size of the frame buffer in bytes.")
    def размер(self) -> int:
        self.milieu.organism.stress(1)
        return len(self.пиксели)

    @typhon_visible("Release the frame memory back to the budget.")
    @typhon_release
    def закрыть(self) -> None:
        self.milieu.organism.stress(1)
        self.открыт = False

FACADE = Facade(name="FramesTest", description="Frames: decoded video frames for testing.",
                objects=[Кадр])


@typhon_type
class Декодер(TyphonCustomType):
    TYPHON_DESCRIPTION = "A video decoder producing frames one at a time."
    @typhon_visible("Decode the next frame and return it as a Frame object.")
    def следующий(self) -> "Кадр":
        self.milieu.organism.stress(1)
        return Кадр(self.milieu)

FACADE = Facade(name="FramesTest", description="Frames: decoded video frames for testing.",
                objects=[Кадр, Декодер])


@typhon_type
class ДекодерБайт(TyphonCustomType):
    TYPHON_DESCRIPTION = "A decoder that hands frames out as raw bytes."
    @typhon_visible("Decode the next frame and return its pixels as bytes, paying nothing.")
    def даром(self) -> bytes:
        # ⚠ НЕЧЕСТНЫЙ: не платит за объём — так поступит фасад, забывший про серотонин.
        self.milieu.organism.stress(1)
        return bytes(6 * 1024 * 1024)
    @typhon_visible("Decode the next frame and return its pixels as bytes, paying for size.")
    def честно(self) -> bytes:
        данные = bytes(6 * 1024 * 1024)
        self.milieu.organism.stress(len(данные))
        return данные

FACADE = Facade(name="FramesTest", description="Frames: decoded video frames for testing.",
                objects=[Кадр, Декодер, ДекодерБайт])
