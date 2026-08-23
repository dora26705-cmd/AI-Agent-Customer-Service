"""Demo Mode 完整核心測試。執行：python -m unittest -v"""

import unittest
from pathlib import Path

from fastapi import HTTPException
from fastapi.testclient import TestClient

from app import (
    INSUFFICIENT_MESSAGE,
    MAX_QUESTION_LENGTH,
    RATE_LIMIT_REQUESTS,
    UNRELATED_MESSAGE,
    check_rate_limit,
    demo_classify,
    normalize_question,
    request_history,
    run_pipeline,
    search_faq,
    app,
)
from faq_data import FAQ_DATA


class KnowledgeBaseTests(unittest.TestCase):
    def test_faq_has_at_least_fifty_items(self):
        self.assertGreaterEqual(len(FAQ_DATA), 50)
        for faq in FAQ_DATA:
            self.assertTrue({"category", "title", "keywords", "aliases", "answer"} <= faq.keys())

    def test_exact_faq_match(self):
        classification = demo_classify("印表機紅燈")
        result = search_faq("印表機紅燈", classification)
        self.assertEqual(result.results[0].title, "印表機紅燈")

    def test_alias_match(self):
        classification = demo_classify("網路怪怪的")
        result = search_faq("網路怪怪的", classification)
        self.assertEqual(result.results[0].title, "網路無法連線")

    def test_synonym_match(self):
        classification = demo_classify("我的電池掉很快")
        result = search_faq("我的電池掉很快", classification)
        self.assertEqual(result.results[0].title, "手機耗電太快")

    def test_typo_and_partial_text_match(self):
        classification = demo_classify("印表機不能烈印")
        result = search_faq("印表機不能烈印", classification)
        self.assertEqual(result.results[0].title, "印表機無法列印")

    def test_top_three_search(self):
        classification = demo_classify("我的印表機突然不能印而且一直亮紅燈")
        result = search_faq("我的印表機突然不能印而且一直亮紅燈", classification)
        self.assertEqual(result.matched_count, 3)
        self.assertEqual(result.results[0].title, "印表機紅燈")
        self.assertGreaterEqual(result.results[0].score, result.results[1].score)


class PipelineTests(unittest.IsolatedAsyncioTestCase):
    async def test_demo_mode_answer(self):
        result = await run_pipeline("WiFi連不上")
        self.assertEqual(result.mode, "demo")
        self.assertTrue(result.needs_follow_up)
        self.assertIn("Wi-Fi", result.answer)

    async def test_vague_support_question_asks_follow_up(self):
        result = await run_pipeline("我的設備不能用了")
        self.assertTrue(result.needs_follow_up)
        self.assertTrue(result.conversation_context)
        self.assertIn("哪一種設備", result.answer)

    async def test_follow_up_uses_previous_context(self):
        first = await run_pipeline("我的設備不能用了")
        second = await run_pipeline("是印表機，而且一直亮紅燈", first.conversation_context or "")
        self.assertTrue(second.needs_follow_up)
        self.assertEqual(second.search.results[0].title, "印表機紅燈")

    async def test_low_relevance_after_context_uses_insufficient_message(self):
        result = await run_pipeline("還是不能用", "一台掃描器發生未知問題")
        self.assertFalse(result.needs_follow_up)
        self.assertEqual(result.answer, INSUFFICIENT_MESSAGE)

    async def test_unrelated_question_is_rejected(self):
        result = await run_pipeline("今天天氣如何")
        self.assertEqual(result.answer, UNRELATED_MESSAGE)
        self.assertEqual(result.search.matched_count, 0)

    async def test_unknown_customer_issue_does_not_force_faq(self):
        result = await run_pipeline("有個設備出現從沒看過的狀況")
        self.assertTrue(result.needs_follow_up)
        self.assertLess(result.search.matched_count, 2)

    async def test_vague_network_question_gives_common_steps_and_choice(self):
        result = await run_pipeline("網路怪怪的")
        self.assertTrue(result.needs_follow_up)
        self.assertIn("完全無法連線", result.answer)
        self.assertNotIn("網路速度很慢」有關", result.answer)

    async def test_vague_printer_question_does_not_combine_three_answers(self):
        result = await run_pipeline("印表機有問題")
        self.assertTrue(result.needs_follow_up)
        self.assertIn("無法列印", result.answer)
        self.assertLessEqual(result.answer.count("\n1."), 1)

    async def test_computer_no_sound_uses_only_best_answer(self):
        result = await run_pipeline("電腦沒聲音")
        self.assertTrue(result.needs_follow_up)
        self.assertEqual(result.search.results[0].title, "喇叭沒有聲音")
        self.assertIn("看起來是「喇叭沒有聲音」", result.answer)
        self.assertNotIn(result.search.results[1].answer, result.answer)

    async def test_phone_cannot_charge_uses_only_best_answer(self):
        result = await run_pipeline("手機充不了電")
        self.assertTrue(result.needs_follow_up)
        self.assertEqual(result.search.results[0].title, "設備無法充電")
        self.assertLessEqual(result.answer.count("\n") + 1, 9)


class DiagnosticFollowUpTests(unittest.IsolatedAsyncioTestCase):
    async def assert_follow_up(self, question: str, title: str, expected: str):
        result = await run_pipeline(question)
        self.assertEqual(result.search.results[0].title, title)
        self.assertTrue(result.needs_follow_up)
        self.assertIn(expected, result.answer)

    async def test_01_slow_network(self):
        await self.assert_follow_up("網路速度很慢", "網路速度很慢", "其他設備是否也有相同情況")

    async def test_02_network_cannot_connect(self):
        await self.assert_follow_up("網路無法連線", "網路無法連線", "其他設備能不能正常上網")

    async def test_03_network_disconnects(self):
        await self.assert_follow_up("網路經常斷線", "網路經常斷線", "其他設備是否也會一起斷線")

    async def test_04_printer_cannot_print(self):
        await self.assert_follow_up("印表機無法列印", "印表機無法列印", "面板是否有亮燈")

    async def test_05_printer_red_light(self):
        await self.assert_follow_up("印表機紅燈", "印表機紅燈", "持續亮著還是閃爍")

    async def test_06_computer_no_sound(self):
        await self.assert_follow_up("電腦沒有聲音", "喇叭沒有聲音", "耳機是否有聲音")

    async def test_07_microphone_no_sound(self):
        await self.assert_follow_up("麥克風沒有聲音", "麥克風沒有聲音", "其他程式是否也無法使用麥克風")

    async def test_08_device_cannot_charge(self):
        await self.assert_follow_up("設備無法充電", "設備無法充電", "是否已經換過充電線")

    async def test_09_bluetooth_cannot_connect(self):
        await self.assert_follow_up("藍牙無法連線", "藍牙無法配對", "是否能被其他手機或電腦搜尋到")

    async def test_10_account_cannot_login(self):
        await self.assert_follow_up("帳號無法登入", "帳號無法登入", "登入錯誤訊息")

    async def test_11_second_turn_keeps_slow_network_context(self):
        first = await run_pipeline("網路速度很慢")
        second = await run_pipeline("其他設備也很慢", first.conversation_context or "")
        self.assertEqual(second.search.results[0].title, "網路速度很慢")
        self.assertIn("請重新啟動路由器", second.answer)

    async def test_12_faq_without_follow_up_uses_category_fallback(self):
        result = await run_pipeline("磁碟空間不足")
        self.assertEqual(result.search.results[0].title, "磁碟空間不足")
        self.assertIn("整台電腦都受影響", result.answer)


class MultiTurnDiagnosticStateTests(unittest.IsolatedAsyncioTestCase):
    async def test_slow_network_four_turn_flow_has_no_repeated_steps(self):
        first = await run_pipeline("網路速度很慢")
        self.assertIn("其他設備", first.answer)

        second = await run_pipeline("其他設備也很慢", first.conversation_context)
        self.assertIn("請重新啟動路由器", second.answer)
        self.assertNotIn("確認其他設備", second.answer)

        third = await run_pipeline("重新啟動沒有改善", second.conversation_context)
        self.assertIn("靠近路由器", third.answer)
        self.assertNotIn("請重新啟動路由器", third.answer)
        self.assertNotIn("確認其他設備", third.answer)

        fourth = await run_pipeline("靠近路由器還是很慢", third.conversation_context)
        self.assertTrue(fourth.diagnosis_complete)
        self.assertFalse(fourth.needs_follow_up)
        self.assertIn("網路服務商", fourth.answer)
        self.assertNotIn("請重新啟動路由器", fourth.answer)

        self.assertEqual(second.conversation_context.stage, 2)
        self.assertEqual(third.conversation_context.stage, 3)
        self.assertEqual(len(third.conversation_context.asked_questions), 3)
        self.assertEqual(len(set(third.conversation_context.asked_questions)), 3)

    async def assert_three_turn_flow(self, issue: str, reply: str, next_step: str):
        first = await run_pipeline(issue)
        second = await run_pipeline(reply, first.conversation_context)
        self.assertEqual(second.search.results[0].title, first.search.results[0].title)
        self.assertIn(next_step, second.answer)
        self.assertNotIn(first.conversation_context.asked_questions[0], second.answer)
        third = await run_pipeline("處理後還是不行", second.conversation_context)
        self.assertTrue(third.diagnosis_complete)
        self.assertFalse(third.needs_follow_up)

    async def test_printer_progresses_without_repeating_panel_question(self):
        await self.assert_three_turn_flow("印表機無法列印", "面板沒有錯誤", "重新連接 USB")

    async def test_no_sound_progresses_without_repeating_headphone_question(self):
        await self.assert_three_turn_flow("電腦沒有聲音", "耳機也沒有聲音", "正確輸出裝置")

    async def test_charging_progresses_without_repeating_cable_question(self):
        await self.assert_three_turn_flow("設備無法充電", "已經換過線和插座", "檢查充電孔")

    async def test_bluetooth_progresses_without_repeating_search_question(self):
        await self.assert_three_turn_flow("藍牙無法連線", "其他手機也找不到", "刪除舊配對紀錄")

    async def test_login_progresses_without_repeating_error_question(self):
        await self.assert_three_turn_flow("帳號無法登入", "顯示登入失敗", "鍵盤大小寫")


class FrontendRegressionTests(unittest.TestCase):
    def test_clear_chat_resets_conversation_state(self):
        script = Path("script.js").read_text(encoding="utf-8")
        self.assertIn("conversationContext = null;", script)

    def test_theme_and_responsive_styles_remain(self):
        script = Path("script.js").read_text(encoding="utf-8")
        styles = Path("style.css").read_text(encoding="utf-8")
        self.assertIn("localStorage.setItem(\"ai-service-theme\"", script)
        self.assertIn("@media", styles)


class ApiConversationStateTests(unittest.TestCase):
    def test_structured_context_round_trips_as_json(self):
        request_history.clear()
        with TestClient(app) as client:
            first = client.post("/api/chat", json={"question": "網路速度很慢", "context": None}).json()
            second = client.post(
                "/api/chat",
                json={"question": "其他設備也很慢", "context": first["conversation_context"]},
            ).json()
        self.assertEqual(first["conversation_context"]["stage"], 1)
        self.assertEqual(second["conversation_context"]["stage"], 2)
        self.assertIn("重新啟動路由器", second["answer"])


class SafetyTests(unittest.TestCase):
    def test_blank_input(self):
        with self.assertRaises(HTTPException):
            normalize_question("   ")

    def test_three_hundred_character_limit(self):
        self.assertEqual(len(normalize_question("測" * MAX_QUESTION_LENGTH)), MAX_QUESTION_LENGTH)
        with self.assertRaises(HTTPException):
            normalize_question("測" * (MAX_QUESTION_LENGTH + 1))

    def test_rate_limit(self):
        client = "unit-test-client"
        request_history.pop(client, None)
        for _ in range(RATE_LIMIT_REQUESTS):
            check_rate_limit(client)
        with self.assertRaises(HTTPException) as caught:
            check_rate_limit(client)
        self.assertEqual(caught.exception.status_code, 429)
        request_history.pop(client, None)


if __name__ == "__main__":
    unittest.main()
