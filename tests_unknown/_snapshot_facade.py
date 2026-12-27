# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)
"""A worker fixture. Invalid results never reach the host."""
from facade_kit import Facade, FacadeRefusal, typhon_type, typhon_visible


class Foreign:
    def __repr__(self):
        raise AssertionError("unexpected call to repr")


def export(obj, serotonin):
    if obj.mode == "unpaid":
        return b"bad"
    if obj.mode == "free_refusal":
        raise FacadeRefusal("value", "should be blocked")
    serotonin.stress(1)
    obj.count += 1
    if obj.mode in ("type", "value"):
        raise FacadeRefusal(obj.mode, "choose another format")
    if obj.mode == "broken":
        raise RuntimeError("private detail")
    if obj.mode == "invalid":
        return b"data", "image/png", "../png"
    if obj.mode == "foreign":
        return [{"inner": [Foreign()]}]
    if obj.mode == "key":
        return {Foreign(): 1}
    if obj.mode == "self":
        return [obj]
    if obj.mode == "exhaust":
        serotonin.stress(serotonin.remaining + 1)
    if obj.mode == "binary":
        return b"", "image/png", "png"
    if obj.mode == "large":
        size = 100_000
        serotonin.stress(size)
        obj.milieu.organism.charge(size)
        try:
            return bytes(size), "application/octet-stream", "bin"
        finally:
            obj.milieu.organism.release(size)
    if obj.mode == "raw":
        return b""
    if obj.mode == "none":
        if obj.count != 1:
            raise RuntimeError("second export")
        return None
    if obj.mode == "cycle":
        seq = []
        seq.append(seq)
        return {"a": seq, "b": seq}
    return {"count": obj.count}


@typhon_type
class Probe:
    TYPHON_DESCRIPTION = "Probe used to test a snapshot exporter."
    TYPHON_RETURNABLE = staticmethod(export)

    def __init__(self, milieu):
        self.milieu = milieu
        self._typhon_handle = None
        self.mode = ""
        self.count = 0

    @typhon_visible("Select a test case.")
    def select(self, mode: str) -> None:
        self.milieu.organism.stress(1)
        self.mode = mode


FACADE = Facade(name="SnapshotTest", description="SnapshotTest: test export.", objects=[Probe])
