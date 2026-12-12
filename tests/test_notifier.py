import json
import unittest

import httpx

from notifier import TelegramNotifier
from truemoney_api import RedeemResult

URL = "https://gift.truemoney.com/campaign/AbCdEf?secret=value"


class NotifierTests(unittest.IsolatedAsyncioTestCase):
    async def test_detection_includes_one_tap_button_without_leaking_query_in_text(self):
        captured = {}

        def handler(request: httpx.Request) -> httpx.Response:
            captured.update(json.loads(request.content))
            return httpx.Response(200, json={"ok": True})

        notifier = TelegramNotifier("123:token", "42", transport=httpx.MockTransport(handler))
        try:
            await notifier.send_detection("Test group", "2026-01-01T00:00:00+00:00", "Ab…Ef", URL)
        finally:
            await notifier.close()

        button = captured["reply_markup"]["inline_keyboard"][0][0]
        self.assertEqual(button["url"], URL)
        self.assertNotIn("secret=value", captured["text"])

    async def test_repeated_link_is_labeled(self):
        captured = {}

        def handler(request: httpx.Request) -> httpx.Response:
            captured.update(json.loads(request.content))
            return httpx.Response(200, json={"ok": True})

        notifier = TelegramNotifier("123:token", "42", transport=httpx.MockTransport(handler))
        try:
            await notifier.send_detection("Test group", "2026-01-01T00:00:00+00:00", "Ab…Ef", URL,
                                          repeated=True)
        finally:
            await notifier.close()

        self.assertIn("ลิงก์ซ้ำ", captured["text"])

    async def test_successful_redemption_reports_amount(self):
        captured = {}

        def handler(request: httpx.Request) -> httpx.Response:
            captured.update(json.loads(request.content))
            return httpx.Response(200, json={"ok": True})

        notifier = TelegramNotifier("123:token", "42", transport=httpx.MockTransport(handler))
        try:
            await notifier.send_redeem_result("Test group", "Ab…Ef", URL,
                                              RedeemResult("redeemed", "SUCCESS", "ok", 50.0))
        finally:
            await notifier.close()

        self.assertIn("รับสิทธิ์อัตโนมัติสำเร็จ", captured["text"])
        self.assertIn("50.00 บาท", captured["text"])
        self.assertNotIn("secret=value", captured["text"])

    async def test_failed_redemption_includes_reason_and_code(self):
        captured = {}

        def handler(request: httpx.Request) -> httpx.Response:
            captured.update(json.loads(request.content))
            return httpx.Response(200, json={"ok": True})

        notifier = TelegramNotifier("123:token", "42", transport=httpx.MockTransport(handler))
        try:
            await notifier.send_redeem_result(
                "Test group", "Ab…Ef", URL,
                RedeemResult("redeem_failed", "VOUCHER_EXPIRED", "ซองหมดอายุ"))
        finally:
            await notifier.close()

        self.assertIn("รับสิทธิ์อัตโนมัติไม่สำเร็จ", captured["text"])
        self.assertIn("ซองหมดอายุ", captured["text"])
        self.assertIn("VOUCHER_EXPIRED", captured["text"])


if __name__ == "__main__":
    unittest.main()
