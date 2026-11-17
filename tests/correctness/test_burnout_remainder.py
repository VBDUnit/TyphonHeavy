# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Остаток после выгорания — ноль, в каком бы процессе ни шёл прогон.

⚠ Найдено при подготовке публикации: в отдельном процессе `run("while True: pass", N)`
возвращал `burnout` с `serotonin_remaining == 3721` при ЛЮБОМ `N`. Это не остаток прогона, а
служебный запас, на котором исполнитель упаковал ответ с trace: хозяин распаковывает кадр на
остатке из заголовка, и урезать заголовок нельзя — спасённые сообщения потерялись бы на
распаковке. Значит, правило на стороне хозяина: распаковывать на остатке из заголовка, а
сообщать ноль, если прогон выгорел. В текущем процессе так было и раньше; у TyphonLight —
тоже ноль.
"""

import asyncio
import unittest

import typhon_heavy

ВЕЧНЫЙ = "while True:\n    pass"


class ОстатокПослеВыгорания(unittest.TestCase):

    def test_в_текущем_процессе(self):
        r = typhon_heavy.run(ВЕЧНЫЙ, 1_000_000, DANGER_run_in_current_process=True)
        self.assertEqual(r.error.kind, "burnout")
        self.assertLessEqual(r.serotonin_remaining, 0)

    def test_в_отдельном_процессе_синхронно(self):
        for запас in (100_000, 1_000_000, 10_000_000):
            with self.subTest(запас=запас):
                r = typhon_heavy.run(ВЕЧНЫЙ, запас)
                self.assertEqual(r.error.kind, "burnout")
                self.assertEqual(r.serotonin_remaining, 0)

    def test_в_отдельном_процессе_асинхронно(self):
        async def прогон():
            try:
                return await typhon_heavy.run_async(ВЕЧНЫЙ, 1_000_000)
            finally:
                await typhon_heavy.aclose()
        r = asyncio.run(прогон())
        self.assertEqual(r.error.kind, "burnout")
        self.assertEqual(r.serotonin_remaining, 0)

    def test_успешный_прогон_отдаёт_настоящий_остаток(self):
        # Обратная сторона: правило касается только выгорания.
        r = typhon_heavy.run("1 + 1", 1_000_000)
        self.assertTrue(r.ok)
        self.assertGreater(r.serotonin_remaining, 0)
        self.assertLess(r.serotonin_remaining, 1_000_000)


if __name__ == "__main__":
    unittest.main()
