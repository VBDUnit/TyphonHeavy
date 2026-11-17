# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

from typhon_heavy import Facade, typhon_type, typhon_visible, TyphonCustomType

@typhon_type
class Снимок(TyphonCustomType):
    TYPHON_DESCRIPTION = "A picture built from someone else's frame."
    @typhon_visible("Keep a reference to a frame object passed in from another facade.")
    def взять(self, кадр: object) -> int:
        # ⚠ Сохраняет ССЫЛКУ на чужой объект — так поступит любой фасад, строящий
        # картинку «без копирования».
        self.milieu.organism.stress(1)
        if not hasattr(self, "держу_все"):
            self.держу_все = []
        self.держу_все.append(кадр)
        self.держу = кадр
        return len(кадр.пиксели)
    @typhon_visible("Number of frames this picture holds references to.")
    def размер(self) -> int:
        self.milieu.organism.stress(1)
        # ⚠ Безопасно без предварительного `взять`: детектор утечки зовёт методы по
        # одному, в произвольном порядке, и метод, падающий на пустом объекте, для него
        # «не позван».
        return len(getattr(self, "держу_все", ()))

    @typhon_visible("A frame reference that can be assigned from a script.")
    @property
    def кадр(self) -> int:
        self.milieu.organism.stress(1)
        return 0

    @кадр.setter
    def кадр(self, значение):
        # ⚠ Путь СЕТТЕРА: присваивание чужого объекта — такой же вход, как аргумент.
        self.milieu.organism.stress(1)
        self.держу = значение

    @typhon_visible("Return a Frame built with the class of the OTHER package.")
    def отдать_чужой(self) -> "Кадр":
        # ⚠ Аннотация ЧЕСТНАЯ. С `-> object` отказ давала проверка аннотации, а не пачки, и
        # тест доказывал не то: проверка пачки на возврате не исполнялась вовсе.
        # ⚠ Путь ВОЗВРАТА: фасад импортировал класс соседа, как в письме фасадописателя
        # (`import pilfacade as _pil`), и отдаёт его объект скрипту.
        self.milieu.organism.stress(1)
        import importlib.util, os
        путь = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_frames_facade.py")
        спец = importlib.util.spec_from_file_location("_чужие_кадры", путь)
        модуль = importlib.util.module_from_spec(спец)
        спец.loader.exec_module(модуль)
        return модуль.Кадр(self.milieu)


FACADE = Facade(name="PicsTest", description="Pics: pictures that borrow frames for testing.",
                objects=[Снимок])
