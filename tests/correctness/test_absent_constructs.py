# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Сообщения о конструкциях Python, которых в Typhon нет.

Все они отсутствуют ПО ПОСТРОЕНИЮ: язык умышленно сужен и лишён побочных эффектов,
и именно на этом держится безопасность. Раньше любая из них падала с «ожидался конец
строки» — сообщением, из которого нельзя понять ни что случилось, ни что делать.

Проверяется обе стороны: подсказка появляется там, где надо, и НЕ появляется там, где не надо.
Вторая половина важнее: эти слова не являются ключевыми для лексера, поэтому `class = 5` и
`def_count` обязаны продолжать работать ровно как работали.
"""

import unittest

from typhon_heavy import analyze
from typhon_heavy.errors import ErrorKind

from tests.correctness._langhelp import run_ty

BIG = 10 ** 7


class AbsentConstructMessages(unittest.TestCase):
    """Питоновские конструкции, которых в Typhon нет, обязаны объяснять себя.

    Раньше любая из них падала с «ожидался конец строки»: парсер видел два имени подряд и не
    понимал, что перед ним `def`. Для модели, пишущей код против Typhon, это разница между
    «сломалось непонятно почему» и «понял, пишу иначе»."""

    # ⚠ `def`, `return` и `global` УБРАНЫ из этого списка: подпрограммы появились в языке.
    # Их поведение проверяется в `test_functions.py`, а здесь остались только те, которых
    # действительно нет.
    #
    # `return` и `global` вне функции по-прежнему отвергаются — но не как «конструкции нет»,
    # а с объяснением, где они уместны. Это проверяется отдельным тестом ниже.
    #
    # 0.9.0: убраны и `import`, `from`, `with` — они появились. Их поведение проверяют
    # test_with_statement и test_import_statement.
    WORDS = ("lambda", "class", "try", "except", "finally",
             "raise", "yield", "async", "await", "nonlocal", "assert", "del")

    SAMPLES = ("lambda x: x", "class A:\n    1",
               "try:\n    1", "except E:\n    1", "finally:\n    1",
               "raise E", "yield 5", "async def f():\n    1", "await x",
               "nonlocal g", "assert 1 == 1", "del x")

    def _fail(self, src):
        # ⚠ 0.10.0: `del` есть по умолчанию; его отказ живёт при `allow_del=False`. Анализ
        # параметров запуска не знает и разбирает с `del`, поэтому `del` — через `run`.
        if src.startswith("del"):
            import typhon_heavy
            r = typhon_heavy.run(src, BIG, DANGER_run_in_current_process=True,
                                 allow_del=False)
        else:
            r = analyze(src, BIG)  # разбор — общая часть analyze и run, ошибка одна и та же
        self.assertFalse(r.ok, "ожидалась синтаксическая ошибка: %r" % src)
        # ⚠ Вид теперь PYTHON_MISMATCH, а не SYNTAX: расхождение с Python адресовано модели,
        # которая написала верный Python, и требует другой реакции, чем опечатка.
        self.assertEqual(r.error.kind, ErrorKind.PYTHON_MISMATCH)
        return r.error.message

    def test_every_word_explains_itself(self):
        self.assertEqual(len(self.WORDS), len(self.SAMPLES))
        for word, src in zip(self.WORDS, self.SAMPLES):
            message = self._fail(src)
            # ⚠ Тексты стали АНГЛИЙСКИМИ: их читает модель в англоязычном контексте.
            # Поэтому проверяется существо, а не русские слова.
            self.assertNotIn("ожидался конец строки", message,
                             "'%s' по-прежнему падает бессмысленно" % word)
            self.assertIn(word, message,
                          "сообщение не называет конструкцию: %r" % message)
            self.assertTrue(
                # ⚠ Признаки обновлены: тексты говорят `blocked`, а не «этого не существует».
                any(m in message.lower() for m in
                    ("is blocked here", "are blocked here", "blocked too",
                     "there is no", "there are no", "cannot", "are not")),
                "сообщение не объясняет причину: %r" % message)
            # Приписка обязана быть: без неё модель не знает, где находится.
            # ⚠ Приписка переписана: «a separate language» убрано. Теперь она задаёт белый
            # список.
            self.assertIn("Only what is listed", message)
            self.assertGreater(len(message), 60, "сообщение слишком куцее: %r" % message)

    def test_messages_are_distinct_per_topic(self):
        # Разные конструкции — разные объяснения (у синонимов вроде import/from они совпадают
        # по существу, поэтому сверяем не поштучно, а по числу тем).
        # Приписка общая, поэтому сравниваем тексты БЕЗ неё — иначе все выглядели бы
        # похожими на 180 символов.
        from typhon_heavy.lang.parser import ПРИПИСКА
        messages = {self._fail(src).replace(ПРИПИСКА, "").strip() for src in self.SAMPLES}
        self.assertGreaterEqual(len(messages), 10)

    def test_word_as_ordinary_name_still_works(self):
        # Главная опасность подсказки — ложные срабатывания. Эти слова НЕ являются ключевыми
        # для лексера, и код, который их так использует, обязан продолжать работать.
        for src, expected in (("class = 5\nclass", 5),
                              ("del = 7\ndel", 7),
                              ("try = 1\ntry + 1", 2),
                              ("lambda = 2\nlambda * 3", 6),
                              ("import = 4\nimport - 1", 3),
                              ("assert = 1\nassert if assert else 0", 1),
                              ("d = {'class': 3}\nd['class']", 3),
                              ("def_count = 5\ndef_count", 5),
                              ("lambda_x = 1\nlambda_x", 1)):
            self.assertEqual(run_ty(src), expected, "ложное срабатывание подсказки: %r" % src)

    def test_attribute_named_like_construct_is_untouched(self):
        self.assertEqual(run_ty("'abc'.upper()"), "ABC")
        self.assertEqual(run_ty("x = [3, 1]\nx.sort()\nx"), [1, 3])

    def test_ordinary_syntax_errors_unchanged(self):
        # Подсказка не должна перехватывать обычный синтаксический мусор.
        for src in ("1 +", "(1, 2", "x ===== 3", "if:\n    1"):
            r = analyze(src, BIG)
            self.assertFalse(r.ok)
            self.assertEqual(r.error.kind, ErrorKind.SYNTAX)


if __name__ == "__main__":
    unittest.main(verbosity=2)
