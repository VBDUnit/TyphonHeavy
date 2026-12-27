# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)
"""A test package with a native consumer, nested calls and a result exporter."""
from contextvars import copy_context
from decimal import Decimal
from threading import Thread

from facade_kit import Facade, FacadeRefusal, typhon_type, typhon_visible, typhon_release, typhon_len


def solve(evaluate, stress):
    """The numerical library needs only Python callables and native data."""
    u = 0.25
    for step in range(1, 21):
        stress(1)
        i, g = evaluate("(0.001*u + 0.0001*u*u*u, 0.001 + 0.0003*u*u)", {"u": u})
        next_u = u - ((u - 5.0) / 1000.0 + i) / (0.001 + g)
        if abs(next_u - u) < 1e-10:
            return [step, next_u]
        u = next_u
    raise AssertionError("did not converge")


def export(obj, s):
    if obj.source == "unpaid":
        return obj.milieu.eval("23")
    s.stress(1)
    obj.count += 1
    if obj.source == "refuse":
        raise FacadeRefusal("value", "choose another format")
    if obj.source == "broken":
        return object()
    if obj.source == "large":
        s.stress(100_000)
        obj.milieu.organism.charge(100_000)
        try:
            return b"x" * 100_000
        finally:
            obj.milieu.organism.release(100_000)
    if obj.source == "recursive":
        return obj.milieu.eval("import model\nmodel.output('recursive')")
    if obj.source:
        return obj.milieu.eval(obj.source)
    return {"count": obj.count}


@typhon_type
class ModelOutput:
    TYPHON_DESCRIPTION = "An exportable result of a calculation."
    TYPHON_RETURNABLE = staticmethod(export)

    def __init__(self, milieu, source=""):
        self.milieu = milieu
        self.source = source
        self.count = 0

    @typhon_visible("Close the resource.")
    @typhon_release
    def close(self) -> None:
        self.milieu.organism.stress(1)
        self.milieu.trace("closed")


@typhon_type
class ModelProbe:
    TYPHON_DESCRIPTION = "A native library accepting calculation programs."
    saved = None
    blocked_on_close = False

    def __init__(self, milieu):
        self.milieu = milieu
        self.evaluate = milieu.eval
        self.execute = milieu.exec
        self.env = {"a": [1], "b": 0}
        self.old = self.env["a"]
        self.on_read = "0"
        try:
            self.evaluate("1")
        except RuntimeError:
            self.early_rejected = True
        else:
            self.early_rejected = False

    @typhon_visible("Evaluate a model with a fixed input.")
    def calculate(self, source: str) -> int | float | bool | str | list | tuple | None:
        self.milieu.organism.stress(1)
        return self.evaluate(source, {"u": 2.5})

    @typhon_visible("Compute the example voltage.")
    def solve(self) -> list:
        return solve(self.evaluate, self.milieu.organism.stress)

    @typhon_visible("Generate two output values.")
    def generate(self, source: str) -> list:
        self.milieu.organism.stress(1)
        data = {"bits": 3, "result": None}
        assert self.execute(source, data) is None
        return [list(data), data.get("result")]

    @typhon_visible("Change two fields together.")
    def edit(self, source: str) -> None:
        self.milieu.organism.stress(1)
        self.execute(source, self.env)

    @typhon_visible("Check for unintended changes.")
    def intact(self) -> bool:
        self.milieu.organism.stress(1)
        return self.env == {"a": [1], "b": 0} and self.env["a"] is self.old

    @typhon_visible("Return an exportable test value.")
    def output(self, source: str) -> ModelOutput:
        self.milieu.organism.stress(1)
        return ModelOutput(self.milieu, source)

    @typhon_visible("Check identity on the native side.")
    def graph(self) -> bool:
        self.milieu.organism.stress(1)
        items = []
        root = (items,)
        items.append(root)
        data = {"a": root, "b": root}
        assert self.evaluate("a is b and a[0][0] is b", data)
        self.execute("a[0].append(2)", data)
        a = data["a"]
        assert a is data["b"] and a[0][0] is a and a[0][1] == 2
        assert len(items) == 1 and a is not root
        return True

    @typhon_visible("Test snapshots, sets, decimals, iterables and types.")
    def values(self) -> bool:
        self.milieu.organism.stress(1)
        data = {"d": Decimal("1.5"), "s": {2, 3}, "a": None, "b": None}
        self.execute("import model\na = model.output('')\nb = a", data)
        assert data["a"] is data["b"] and data["a"] == {"count": 1}
        assert data["s"] == {2, 3} and data["d"] == Decimal("1.5")
        assert self.evaluate("range(3)") == [0, 1, 2]
        assert self.evaluate("type(3)") == "typhon_int"
        assert isinstance(self.evaluate("import re\nre.search('a', 'bat')"), dict)
        self.execute("import model\na = range(2)\nb = type(3)\nmodel.output('broken')", data)
        return data["a"] == [0, 1] and data["b"] == "typhon_int"

    @typhon_visible("Check names and separation from the native data.")
    def inputs(self) -> bool:
        self.milieu.organism.stress(1)
        value = "string with ' quotes\nand a line break"
        data = {"значение": [value], "zero": None}
        data["zero"] = data
        assert self.evaluate("значение.append(3)\nзначение[0]", data) == value
        assert data["значение"] == [value]
        self.execute("copy = zero['значение']", data)
        return data["zero"] is not data and data["zero"]["значение"] is data["значение"]

    @typhon_visible("Supply an invalid second input.")
    def invalid(self, which: int) -> None:
        self.milieu.organism.stress(1)
        name = ["x!", "if", "", 4, "name", "name", "name"][which]
        value = [None, None, None, None, self.milieu, self.execute, [object()]][which]
        self.execute("print('executed')", {"ok": 1, name: value})

    @typhon_visible("Enter the next computation from inside a resource check.")
    def reserve(self, size: int) -> None:
        self.milieu.organism.stress(1)
        self.milieu.organism.charge(size)
        self.milieu.organism.release(size)

    @typhon_visible("Call without a native payment.")
    def unpaid(self) -> int:
        return self.evaluate("21 * 2")

    @typhon_visible("Repeat the same calculation.")
    def repeat(self, count: int) -> int:
        for i in range(count):
            self.milieu.organism.stress(1)
            assert self.evaluate("u", {"u": i}) == i
        return count

    @typhon_visible("Try to intercept a control transfer.")
    def catch(self, source: str, mode: str) -> int:
        self.milieu.organism.stress(1)
        if mode == "finally":
            try:
                self.execute(source, self.env)
            finally:
                return 41
        if mode == "exception":
            try:
                self.execute(source, self.env)
            except Exception:
                return 41
        try:
            self.execute(source, self.env)
        except BaseException:
            if mode == "again":
                return self.evaluate("print('wrong')\n41")
            if mode == "translate":
                raise ValueError("private detail")
            return 41
        return 42

    @typhon_visible("Enter another model after native work.")
    def recurse(self, frames: int) -> int:
        self.milieu.organism.stress(1)
        def descend(n):
            self.milieu.organism.stress(1)
            if n:
                return descend(n - 1)
            return self.evaluate("import model\nmodel.recurse(n)", {"n": frames})
        return descend(frames)

    @typhon_visible("Choose a program to evaluate when reading a property.")
    def program(self, source: str) -> None:
        self.milieu.organism.stress(1)
        self.on_read = source

    @typhon_visible("Compute a property.")
    @property
    def measured(self) -> int:
        self.milieu.organism.stress(1)
        return self.evaluate(self.on_read)

    @typhon_len
    def __len__(self):
        self.milieu.organism.stress(1)
        return self.evaluate(self.on_read)

    @typhon_visible("Release the native model.")
    @typhon_release
    def close(self) -> None:
        self.milieu.organism.stress(1)
        type(self).blocked_on_close = False
        try:
            self.evaluate("1")
        except RuntimeError:
            type(self).blocked_on_close = True

    @typhon_visible("Check cleanup of the previous task.")
    def closed(self) -> bool:
        self.milieu.organism.stress(1)
        return type(self).blocked_on_close

    @typhon_visible("Remember a callback for the next run.")
    def save(self) -> bool:
        self.milieu.organism.stress(1)
        type(self).saved = (copy_context(), self.evaluate)
        return self.early_rejected

    @typhon_visible("Test an expired callback.")
    def expired(self) -> bool:
        self.milieu.organism.stress(1)
        ctx, callback = type(self).saved
        try:
            ctx.run(callback, "1")
        except RuntimeError:
            return True
        return False

    @typhon_visible("Check a callback in a copied context on another thread.")
    def thread(self) -> bool:
        self.milieu.organism.stress(1)
        ctx, rejected = copy_context(), []
        def check():
            try:
                ctx.run(self.evaluate, "1")
            except RuntimeError:
                rejected.append(True)
        check()
        thread = Thread(target=check)
        thread.start()
        thread.join()
        return rejected == [True, True] and self.evaluate("1") == 1


FACADE = Facade(name="ModelTest", description="ModelTest: native model calculations.",
                objects=[ModelProbe, ModelOutput], entries={"probe": ModelProbe},
                python_modules={"model": "probe"})
