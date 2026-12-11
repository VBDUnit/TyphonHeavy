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

## Resource limits and documentation

The work budget (`serotonin`) is charged before operations. Facades account for memory through their runtime interface. By default, scripts and facades execute in a worker process with host-side memory and time limits. See the reference for platform behavior and language differences.

- [Typhon.md](Typhon.md) describes the language, TyphonRegex, facade authoring, filesystem rules, host interface, worker processes, errors, and API in Russian.
- [How to write a facade](Typhon.md#как-писать-фасад) describes annotations, exported members, and resource accounting.

Run the test suite from the repository root.

```sh
python -m unittest discover -s tests -t .
```

## Authorship and license

TyphonHeavy was created by Dmitry Moskvin (VBDUnit) for [Intergentum](https://github.com/VBDUnit/intergentum), a system for running swarms of AI agents. [Article about Intergentum on Habr (in Russian)](https://habr.com/ru/articles/1105070/)

Source code is licensed under the [Apache License 2.0](LICENSE). Documentation is licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
