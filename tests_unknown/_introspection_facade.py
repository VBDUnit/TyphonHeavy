# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)
from facade_kit import Facade, typhon_type, typhon_visible, typhon_release


@typhon_type
class InspectBox:
    TYPHON_DESCRIPTION = 'Object for checking declarative member discovery.'

    def __init__(self, milieu):
        self.milieu = milieu
        self._reads = 0

    @typhon_visible('Read this property and count the access.')
    @property
    def expensive(self) -> int:
        self.milieu.organism.stress(1)
        self._reads += 1
        return self._reads

    @typhon_visible('Return None.')
    @property
    def nothing(self) -> None:
        self.milieu.organism.stress(1)
        return None

    @typhon_visible('Simulate an unexpected package error.')
    @property
    def broken(self) -> int:
        self.milieu.organism.stress(1)
        raise AttributeError('test fixture')

    @typhon_visible('Charge for the property read.')
    @property
    def costly(self) -> int:
        self.milieu.organism.stress(10 ** 7)
        return 0

    @typhon_visible('Return the number of actual property reads.')
    def read_count(self) -> int:
        self.milieu.organism.stress(1)
        return self._reads

    @typhon_visible('Close this object after its use.')
    @typhon_release
    def close(self) -> None:
        self.milieu.organism.stress(1)


FACADE = Facade(name='introspectiontest', description='Test declarative object introspection.',
                objects=[InspectBox])
