import json
import unittest

from curl_cffi.requests.errors import RequestsError

from truemoney_api import (TrueMoneyRedeemer, _body_of, extract_voucher_id,
                           is_valid_mobile, normalize_mobile)

VOUCHER_ID = "01fakevoucher12345678908s"
QUERY_URL = f"https://gift.truemoney.com/campaign/?v={VOUCHER_ID}"
PATH_URL = f"https://gift.truemoney.com/campaign/{VOUCHER_ID}"
MOBILE = "0812345678"


class FakeResponse:
    def __init__(self, status_code: int, payload: dict | None = None, text: str = ""):
        self.status_code = status_code
        self._payload = payload
        self.text = text or (json.dumps(payload, ensure_ascii=False) if payload else "")

    def json(self):
        if self._payload is None:
            raise ValueError("response is not JSON")
        return self._payload


class FakeSession:
    def __init__(self, handler):
        self.handler = handler
        self.requests: list[tuple[str, str, dict]] = []
        self.closed = False

    def get(self, url: str, **kwargs):
        self.requests.append(("GET", url, kwargs))
        return self.handler("GET", url, kwargs)

    def post(self, url: str, **kwargs):
        self.requests.append(("POST", url, kwargs))
        return self.handler("POST", url, kwargs)

    def close(self):
        self.closed = True


class HelperTests(unittest.TestCase):
    def test_prints_json_body_pretty(self):
        body = _body_of(FakeResponse(200, {"status": {"code": "SUCCESS"}}))
        self.assertIn('\n  "status": {', body)
        self.assertIn('\n    "code": "SUCCESS"', body)

    def test_keeps_non_json_body_raw(self):
        self.assertEqual(_body_of(FakeResponse(403, text="<html>blocked</html>")),
                         "<html>blocked</html>")

    def test_truncates_long_body(self):
        body = _body_of(FakeResponse(200, text="x" * 20), limit=10)
        self.assertTrue(body.startswith("x" * 10))
        self.assertIn("+10 chars", body)

    def test_extracts_voucher_id_from_query_form(self):
        self.assertEqual(extract_voucher_id(QUERY_URL), VOUCHER_ID)

    def test_extracts_voucher_id_from_path_form(self):
        self.assertEqual(extract_voucher_id(PATH_URL), VOUCHER_ID)

    def test_rejects_url_without_voucher_id(self):
        self.assertIsNone(extract_voucher_id("https://gift.truemoney.com/campaign/"))

    def test_rejects_unsafe_voucher_id(self):
        self.assertIsNone(extract_voucher_id("https://gift.truemoney.com/campaign/../../etc"))

    def test_normalizes_thai_mobile_forms(self):
        self.assertEqual(normalize_mobile("+66 81-234-5678"), MOBILE)
        self.assertEqual(normalize_mobile("66812345678"), MOBILE)
        self.assertEqual(normalize_mobile("081 234 5678"), MOBILE)

    def test_validates_thai_mobile(self):
        self.assertTrue(is_valid_mobile(MOBILE))
        self.assertFalse(is_valid_mobile("12345"))
        self.assertFalse(is_valid_mobile("08123456789"))


class RedeemerTests(unittest.IsolatedAsyncioTestCase):
    def make_redeemer(self, handler):
        session = FakeSession(handler)
        return TrueMoneyRedeemer(MOBILE, session=session, timeout=5), session

    async def test_redeem_success_uses_one_post_request(self):
        def handler(method, url, kwargs):
            return FakeResponse(200, {
                "status": {"code": "SUCCESS", "message": "รับสิทธิ์สำเร็จ"},
                "data": {"my_ticket": {"amount": 50}},
            })

        redeemer, session = self.make_redeemer(handler)
        try:
            result = await redeemer.verify_and_redeem(QUERY_URL)
        finally:
            await redeemer.close()

        self.assertEqual(result.status, "redeemed")
        self.assertTrue(result.redeemed)
        self.assertEqual(result.amount, 50.0)
        self.assertEqual([method for method, _, _ in session.requests], ["POST"])
        _, redeem_url, redeem_kwargs = session.requests[0]
        self.assertEqual(redeem_url, f"https://gift.truemoney.com/campaign/vouchers/{VOUCHER_ID}/redeem")
        self.assertEqual(redeem_kwargs["json"], {"mobile": MOBILE})
        self.assertTrue(session.closed)

    async def test_verify_only_does_not_redeem(self):
        def handler(method, url, kwargs):
            return FakeResponse(200, {
                "status": {"code": "SUCCESS", "message": "ok"},
                "data": {"voucher": {"amount": 30}},
            })

        redeemer, session = self.make_redeemer(handler)
        try:
            result = await redeemer.verify(QUERY_URL)
        finally:
            await redeemer.close()

        self.assertEqual(result.status, "verified")
        self.assertEqual(result.amount, 30.0)
        self.assertEqual([method for method, _, _ in session.requests], ["GET"])
        _, verify_url, verify_kwargs = session.requests[0]
        self.assertEqual(verify_url, f"https://gift.truemoney.com/campaign/vouchers/{VOUCHER_ID}/verify")
        self.assertEqual(verify_kwargs["params"]["mobile"], MOBILE)

    async def test_already_received_voucher_is_terminal(self):
        def handler(method, url, kwargs):
            return FakeResponse(200, {
                "status": {"code": "VOUCHER_RECEIVED", "message": "ซองนี้ถูกรับสิทธิ์แล้ว"},
            })

        redeemer, session = self.make_redeemer(handler)
        try:
            result = await redeemer.verify_and_redeem(PATH_URL)
        finally:
            await redeemer.close()

        self.assertEqual(result.status, "already_redeemed")
        self.assertTrue(result.terminal)
        self.assertEqual([method for method, _, _ in session.requests], ["POST"])

    async def test_own_voucher_rejection_is_definitive(self):
        def handler(method, url, kwargs):
            return FakeResponse(400, {
                "status": {"code": "CANNOT_GET_OWN_VOUCHER",
                           "message": "Cannot redeem your voucher by yourself."},
                "data": {"voucher": {"status": "active"}},
            })

        redeemer, session = self.make_redeemer(handler)
        try:
            result = await redeemer.verify_and_redeem(QUERY_URL)
        finally:
            await redeemer.close()

        self.assertEqual(result.status, "redeem_failed")
        self.assertEqual(result.code, "CANNOT_GET_OWN_VOUCHER")
        self.assertEqual([method for method, _, _ in session.requests], ["POST"])

    async def test_expired_voucher_is_definitive(self):
        def handler(method, url, kwargs):
            return FakeResponse(200, {
                "status": {"code": "VOUCHER_EXPIRED", "message": "ซองหมดอายุ"},
            })

        redeemer, session = self.make_redeemer(handler)
        try:
            result = await redeemer.verify_and_redeem(QUERY_URL)
        finally:
            await redeemer.close()

        self.assertEqual(result.status, "redeem_failed")
        self.assertEqual(result.code, "VOUCHER_EXPIRED")
        self.assertEqual(len(session.requests), 1)

    async def test_redeem_server_error_is_ambiguous(self):
        def handler(method, url, kwargs):
            return FakeResponse(503, text="unavailable")

        redeemer, _ = self.make_redeemer(handler)
        try:
            result = await redeemer.verify_and_redeem(QUERY_URL)
        finally:
            await redeemer.close()

        self.assertEqual(result.status, "ambiguous")
        self.assertEqual(result.code, "http_503")

    async def test_cloudflare_403_on_redeem_is_ambiguous(self):
        def handler(method, url, kwargs):
            return FakeResponse(403, text="<title>Attention Required! | Cloudflare</title>")

        redeemer, _ = self.make_redeemer(handler)
        try:
            result = await redeemer.verify_and_redeem(QUERY_URL)
        finally:
            await redeemer.close()

        self.assertEqual(result.status, "ambiguous")
        self.assertEqual(result.code, "http_403")

    async def test_redeem_network_error_is_ambiguous(self):
        def handler(method, url, kwargs):
            raise RequestsError("boom")

        redeemer, _ = self.make_redeemer(handler)
        try:
            result = await redeemer.verify_and_redeem(QUERY_URL)
        finally:
            await redeemer.close()

        self.assertEqual(result.status, "ambiguous")
        self.assertEqual(result.code, "network_error")

    async def test_verify_server_error_is_retryable(self):
        def handler(method, url, kwargs):
            return FakeResponse(503, text="unavailable")

        redeemer, _ = self.make_redeemer(handler)
        try:
            result = await redeemer.verify(QUERY_URL)
        finally:
            await redeemer.close()

        self.assertEqual(result.status, "retryable")
        self.assertEqual(result.code, "http_503")

    async def test_verify_network_error_is_retryable(self):
        def handler(method, url, kwargs):
            raise RequestsError("boom")

        redeemer, _ = self.make_redeemer(handler)
        try:
            result = await redeemer.verify(QUERY_URL)
        finally:
            await redeemer.close()

        self.assertEqual(result.status, "retryable")
        self.assertEqual(result.code, "network_error")

    async def test_redeem_definitive_rejection(self):
        def handler(method, url, kwargs):
            return FakeResponse(200, {
                "status": {"code": "TARGET_USER_NOT_FOUND", "message": "ไม่พบเบอร์มือถือ"},
            })

        redeemer, _ = self.make_redeemer(handler)
        try:
            result = await redeemer.verify_and_redeem(QUERY_URL)
        finally:
            await redeemer.close()

        self.assertEqual(result.status, "redeem_failed")
        self.assertEqual(result.code, "TARGET_USER_NOT_FOUND")

    async def test_invalid_url_is_not_sent(self):
        def handler(method, url, kwargs):
            return FakeResponse(200, {"status": {"code": "SUCCESS"}})

        redeemer, session = self.make_redeemer(handler)
        try:
            result = await redeemer.verify_and_redeem("https://gift.truemoney.com/campaign/")
        finally:
            await redeemer.close()

        self.assertEqual(result.status, "invalid_url")
        self.assertEqual(session.requests, [])

    def test_rejects_invalid_mobile(self):
        with self.assertRaises(ValueError):
            TrueMoneyRedeemer("12345")


if __name__ == "__main__":
    unittest.main()
