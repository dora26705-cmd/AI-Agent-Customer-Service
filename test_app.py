"""不需要 API Key 的後端核心測試。執行：python -m unittest -v"""

import unittest

from app import (  # noqa: E402
    MAX_QUESTION_LENGTH,
    demo_classify,
    normalize_question,
    run_pipeline,
    search_faq,
)


class PipelineTests(unittest.IsolatedAsyncioTestCase):
    def test_classifier_and_search(self):
        result = demo_classify("我的印表機一直閃紅燈，不能列印。")
        self.assertEqual(result.category, "設備故障")
        search = search_faq("我的印表機一直閃紅燈，不能列印。", result)
        self.assertEqual(search.title, "印表機紅燈")

    async def test_demo_pipeline(self):
        result = await run_pipeline("我無法登入帳號")
        self.assertEqual(result.mode, "demo")
        self.assertEqual(result.classification.category, "帳號問題")
        self.assertTrue(result.answer)

    async def test_unknown_question_uses_human_support_fallback(self):
        result = await run_pipeline("想詢問完全沒有收錄的特殊服務")
        self.assertEqual(result.search.matched_count, 0)
        self.assertEqual(result.answer, "目前資料不足，建議聯絡真人客服。")

    def test_blank_input(self):
        with self.assertRaises(Exception):
            normalize_question("   ")

    def test_too_long_input(self):
        with self.assertRaises(Exception):
            normalize_question("測" * (MAX_QUESTION_LENGTH + 1))


if __name__ == "__main__":
    unittest.main()
