<!-- SPDX-License-Identifier: CC-BY-4.0 -->
<!-- Copyright (c) 2026 Dmitry Moskvin (VBDUnit) -->

# Известные недочёты

Найдены при подготовке публикации и пока не исправлены.

## Мёртвый код

- `stress_then` (`typhon_heavy/serotonin.py`) вызывается только из тестов.
- `Evaluator._const` (`typhon_heavy/evaluator.py`): после `return` осталась недостижимая копия
  сбора функций.

## Тесты

Общие с TyphonLight файлы; в публичной половине у них остались помощники, которые больше
ничем не используются:

- `tests/correctness/test_re_edge_cases.py`: `ref_span`, `ref_groups`, `assert_match` —
  ссылаются на неимпортированный `pyre`, и `assert_match` никто не зовёт.
- `tests/correctness/test_re_named_groups.py`: `_syntax` — не вызывается и ссылается на
  неимпортированный `pyre`.
- `tests/correctness/test_size_surcharge.py`: `_подменить` — не вызывается.
- `tests/correctness/test_regex_realworld2.py`: `PAT[19]` и `DATA[19]` — шаблон с рекурсией
  исключён из сверки (`RECURSIVE_IDS`), и других тестов над ним в файле нет.
