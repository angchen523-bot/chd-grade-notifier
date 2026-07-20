import unittest

from chd_grade_notifier.core import (
    changed_rows,
    chunk_markdown,
    normalize_table,
    run_forever,
)


class CoreTests(unittest.TestCase):
    def test_normalize_grade_table(self):
        table = normalize_table(
            [
                ["学期", "课程名称", "学分", "成绩"],
                ["2025-2026-2", "高等数学", "4", "92"],
            ]
        )
        self.assertIsNotNone(table)
        self.assertEqual(table["rows"][0]["课程名称"], "高等数学")
        self.assertGreaterEqual(table["score"], 1)

    def test_detect_changed_score(self):
        headers = ["学期", "课程名称", "成绩"]
        old = [{"学期": "1", "课程名称": "英语", "成绩": "80"}]
        new = [{"学期": "1", "课程名称": "英语", "成绩": "85"}]
        self.assertEqual(changed_rows(old, new, headers), new)

    def test_markdown_chunk_is_bounded(self):
        chunks = chunk_markdown("# 成绩", ["- 测试" * 100 for _ in range(10)], 500)
        self.assertGreater(len(chunks), 1)
        self.assertTrue(all(len(chunk.encode("utf-8")) <= 500 for chunk in chunks))

    def test_daemon_rejects_invalid_interval(self):
        with self.assertRaises(ValueError):
            run_forever(0)


if __name__ == "__main__":
    unittest.main()
