<!-- SPDX-License-Identifier: CC-BY-4.0 -->
<!-- Copyright (c) 2026 Dmitry Moskvin (VBDUnit) -->

# TyphonHeavy

**English** · [Русский](README_RU.md)

TyphonHeavy is a sandboxed interpreter for a restricted subset of Python with **zero third-party runtime dependencies**. Its lexer, parser, and interpreter are implemented in Python using only the standard library. The host can expose selected library APIs through facades and grant file access for each run. Scripts also have a built-in regular expression engine.

| Area | Support |
|---|---|
| Scripts | Numeric and collection types, loops, comprehensions, functions, and exception handling. Pass application data through `inputs`. |
| Regular expressions | Built-in TyphonRegex via `import re` in a script and `typhon_heavy.tre` in host code. |
| Libraries | Facades declare which modules, types, methods, properties, and operators a run can use. |
| Files | Optional filesystem access through a host-supplied backend and per-run path rules. |
| Execution | Synchronous and asynchronous APIs, worker processes by default, and per-run work and memory accounting. |
| Help | Language and facade references generated from the supported interface. |

For calculations and text processing without library or filesystem access, see [TyphonLight](https://github.com/VBDUnit/TyphonLight).

## Quick start

Requires Python 3.11 or later. Run the example from the root of a source checkout.

```sh
git clone https://github.com/VBDUnit/TyphonHeavy.git
cd TyphonHeavy
```

```python
import typhon_heavy as typhon

result = typhon.run(
    "print(len(values))\nsum(x * x for x in values)",
    serotonin=1_000_000,
    inputs={"values": [2, 3, 5]},
)
assert result.ok, result.error
print(result.value)   # 38
print(result.output)  # ['3\n']
```

The last expression supplies the result. If the script fails, `result.error` carries the error kind, message, and source position when available. `await typhon.run_async(...)` supports a callback for live print output. Close the async worker pool with `await typhon.aclose()` before closing the event loop.

## Facades and file access

A facade is trusted Python code supplied by the host. It declares the interface a script can reach. The host chooses which facades to load for each run. Review the methods a facade exports and route its file operations through the run's filesystem interface.

The table facade in `facades/` is a test fixture. For application facades, use `milieu.sfs` to apply the run's filesystem rules.

For direct file access in scripts, configure a filesystem backend and per-run access rules and enable `script_files`. A script can import built-in modules such as `math` and `re`, and the modules declared by its loaded facades.

Use `typhon.get_language_prompt()` to describe the language to a script author or language model. Use `typhon.catalog(facade_paths)` to inspect facade descriptions, sections, and signatures. The catalog loads the supplied facade files in a worker process.

## How Typhon limits resource use

An untrusted script can tie up a CPU with an endless loop or exhaust memory with a single expensive operation. Typhon estimates the cost of work up front. Before each run, the host sets a supply of serotonin (`serotonin`), the interpreter’s “calming hormone”. This is one work budget shared across all stages, from source text to result.

The lexer spends serotonin as it reads characters and emits tokens, the parser as it builds the syntax tree, and the interpreter as it evaluates expressions and executes each loop iteration. Each such step costs at least one unit. Typhon calls this charge *stress*. The charge increases with the potential cost of the operation. For example, parsing an expression costs more as its nesting gets deeper. If the remaining budget cannot cover a step, Typhon stops the run before taking that step.

Facades also share a memory counter called *cortisol*. A facade charges it before allocating memory and releases the charge when it frees that memory. An allocation that would exceed the shared limit is rejected in advance.

By default, the script runs in a separate worker process. The reference describes the additional host-side memory and time limits and how they vary by platform.

## Reference

- [Typhon.md](Typhon.md) describes the language, TyphonRegex, facade authoring, filesystem rules, host interface, worker processes, errors, and API in Russian.
- [How to write a facade](Typhon.md#как-писать-фасад) describes annotations, exported members, and resource accounting.

After installation with pip, use the Python standard library to read the bundled `README.md`, `README_RU.md`, and `Typhon.md` files.

```python
from importlib.resources import files

reference = files("typhon_heavy").joinpath("docs", "Typhon.md").read_text(encoding="utf-8")
```

## Tests

Run the test suite from the repository root.

```sh
python -m unittest discover -s tests -t .
```

## Authorship and license

TyphonHeavy was created by Dmitry Moskvin (VBDUnit) for [Intergentum](https://github.com/VBDUnit/intergentum), a system for running swarms of AI agents. [Article about Intergentum on Habr (in Russian)](https://habr.com/ru/articles/1105070/)

Source code is licensed under the [Apache License 2.0](LICENSE). Documentation is licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
