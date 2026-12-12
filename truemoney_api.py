"""TrueMoney Gift campaign client.

The redeem endpoint used by the official gift page is:

``POST /campaign/vouchers/<id>/redeem`` with ``{"mobile": "<mobile>"}``.

It is called directly, without the preceding ``GET .../verify`` request, so one
voucher costs exactly one API call. :meth:`TrueMoneyRedeemer.verify` remains
available for the read-only ``redeem_now.py --check`` mode.

TrueMoney sits behind Cloudflare, which rejects plain Python HTTP clients with
HTTP 403. Requests therefore use ``curl_cffi`` with a Chrome TLS/HTTP2
fingerprint, executed in a worker thread from the async listener.

The campaign responds with HTTP 200 for many rejections, so the JSON
``status.code`` is treated as authoritative. API and network failures are
reported as a :class:`RedeemResult`; this module never raises for them.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
import json
import logging
import re
from urllib.parse import parse_qs, quote, urlsplit

from curl_cffi.requests import Session
from curl_cffi.requests.errors import RequestsError

from voucher_detector import masked_reference

log = logging.getLogger(__name__)

BASE_URL = "https://gift.truemoney.com/campaign/"
VOUCHER_ID_RE = re.compile(r"^[A-Za-z0-9_-]{8,128}$")
THAI_MOBILE_RE = re.compile(r"^0\d{9}$")
STATUS_SUCCESS = "SUCCESS"
ALREADY_RECEIVED_CODES = {"VOUCHER_RECEIVED", "VOUCHER_ALREADY_RECEIVED", "TARGET_USER_RECEIVED"}
DEFAULT_HEADERS = {
    "Accept": "application/json, text/plain, */*",
    "Origin": "https://gift.truemoney.com",
}


def normalize_mobile(raw: str) -> str:
    """Return a Thai mobile number in local ``0XXXXXXXXX`` form."""
    digits = re.sub(r"[\s\-()]", "", (raw or "").strip())
    if digits.startswith("+66"):
        digits = "0" + digits[3:]
    elif digits.startswith("66") and len(digits) == 11:
        digits = "0" + digits[2:]
    return digits


def is_valid_mobile(raw: str) -> bool:
    return bool(THAI_MOBILE_RE.fullmatch(normalize_mobile(raw)))


def extract_voucher_id(url: str) -> str | None:
    """Extract the voucher id from ``/campaign/<id>`` or ``/campaign/?v=<id>``."""
    try:
        parts = urlsplit(url)
    except ValueError:
        return None
    token = parts.path.rstrip("/").rsplit("/", 1)[-1]
    if token in {"", "campaign"}:
        values = parse_qs(parts.query).get("v") or []
        token = values[0] if values else ""
    token = token.strip()
    if not VOUCHER_ID_RE.fullmatch(token):
        return None
    return token


@dataclass(frozen=True)
class RedeemResult:
    """Outcome of one redeem attempt.

    Status values:
    ``verified``          verify succeeded (returned by :meth:`TrueMoneyRedeemer.verify`);
    ``redeemed``          money was accepted;
    ``already_redeemed``  voucher had already been received;
    ``verify_failed``     the voucher/phone was rejected before redeeming;
    ``redeem_failed``     the redeem call was rejected with a definitive code;
    ``retryable``         no request reached a decision, safe to try again later;
    ``ambiguous``         the redeem request may or may not have been accepted;
    ``invalid_url``       the link has no usable voucher id.
    """

    status: str
    code: str = ""
    message: str = ""
    amount: float | None = None

    @property
    def redeemed(self) -> bool:
        return self.status == "redeemed"

    @property
    def terminal(self) -> bool:
        return self.status in {"redeemed", "already_redeemed"}


def _payload_of(response) -> dict | None:
    try:
        payload = response.json()
    except ValueError:
        return None
    return payload if isinstance(payload, dict) else None


def _body_of(response, limit: int = 6000) -> str:
    """Return the response body, pretty-printed when it is JSON."""
    try:
        text = response.text or ""
    except Exception:  # pragma: no cover - defensive for exotic responses
        return "<unreadable body>"
    stripped = text.strip()
    if stripped:
        try:
            parsed = json.loads(stripped)
        except ValueError:
            parsed = None
        if parsed is not None:
            text = json.dumps(parsed, indent=2, ensure_ascii=False)
    if len(text) > limit:
        return text[:limit] + f"... (+{len(text) - limit} chars)"
    return text


def _status_of(payload: dict | None) -> tuple[str, str]:
    if not isinstance(payload, dict):
        return "", ""
    status = payload.get("status")
    if not isinstance(status, dict):
        return "", ""
    return str(status.get("code") or ""), str(status.get("message") or "")


def _amount_of(payload: dict | None) -> float | None:
    if not isinstance(payload, dict):
        return None
    data = payload.get("data")
    if not isinstance(data, dict):
        return None
    candidates: list[object] = [data.get("amount")]
    for key in ("voucher", "my_ticket"):
        block = data.get(key)
        if isinstance(block, dict):
            candidates.append(block.get("amount"))
    for value in candidates:
        try:
            return float(value)
        except (TypeError, ValueError):
            continue
    return None


class TrueMoneyRedeemer:
    """Verifies then redeems vouchers for one configured mobile number."""

    def __init__(self, mobile: str, *, session: Session | None = None,
                 timeout: float = 20.0):
        normalized = normalize_mobile(mobile)
        if not is_valid_mobile(normalized):
            raise ValueError("A valid 10-digit Thai mobile number is required.")
        self.mobile = normalized
        # Serialize attempts so concurrent Telegram messages cannot race.
        self._lock = asyncio.Lock()
        self._session = session or Session(impersonate="chrome", timeout=timeout,
                                           headers=DEFAULT_HEADERS)

    async def close(self) -> None:
        await asyncio.to_thread(self._session.close)

    async def verify(self, voucher_url: str) -> RedeemResult:
        """Check the voucher without redeeming it."""
        voucher_id = extract_voucher_id(voucher_url)
        if voucher_id is None:
            return RedeemResult("invalid_url", "invalid_url", "ลิงก์ซองไม่ถูกต้อง")
        async with self._lock:
            return await self._verify(voucher_id, voucher_url)

    async def verify_and_redeem(self, voucher_url: str) -> RedeemResult:
        """Redeem in a single request, without the read-only verify call."""
        voucher_id = extract_voucher_id(voucher_url)
        if voucher_id is None:
            return RedeemResult("invalid_url", "invalid_url", "ลิงก์ซองไม่ถูกต้อง")
        async with self._lock:
            return await self._redeem(voucher_id, voucher_url, None)

    async def _verify(self, voucher_id: str, voucher_url: str) -> RedeemResult:
        ref = masked_reference(voucher_url)
        voucher_path = quote(voucher_id, safe="")
        referer = f"https://gift.truemoney.com/campaign/?v={voucher_path}"
        headers = {"Referer": referer}

        log.info("Verify request GET %s params=%s",
                 f"{BASE_URL}vouchers/{voucher_path}/verify", {"mobile": self.mobile})
        try:
            verify = await asyncio.to_thread(
                self._session.get,
                f"{BASE_URL}vouchers/{voucher_path}/verify",
                params={"mobile": self.mobile},
                headers=headers,
            )
        except RequestsError as exc:
            log.warning("Verify request failed for %s (%s)", ref, type(exc).__name__)
            return RedeemResult("retryable", "network_error", "เชื่อมต่อ TrueMoney ไม่สำเร็จ")

        log.info("Verify response for %s: HTTP %s body=%s", ref, verify.status_code,
                 _body_of(verify))
        payload = _payload_of(verify)
        code, message = _status_of(payload)
        if verify.status_code in {403, 408, 429} or verify.status_code >= 500:
            log.warning("Verify HTTP %s for %s", verify.status_code, ref)
            if verify.status_code == 403:
                fallback = ("Cloudflare ปฏิเสธการเชื่อมต่อ (403) "
                            "กรุณาตรวจสอบเครือข่าย/IP")
            elif verify.status_code == 408:
                fallback = "การเชื่อมต่อ TrueMoney หมดเวลา"
            else:
                fallback = "เซิร์ฟเวอร์ TrueMoney ไม่พร้อมใช้งาน"
            return RedeemResult("retryable", f"http_{verify.status_code}",
                                message or fallback)
        if verify.status_code != 200 or code.upper() != STATUS_SUCCESS:
            log.info("Verify rejected %s: %s", ref, code or f"http_{verify.status_code}")
            if code.upper() in ALREADY_RECEIVED_CODES:
                return RedeemResult("already_redeemed", code, message or "ซองนี้ถูกรับสิทธิ์แล้ว")
            return RedeemResult("verify_failed", code or f"http_{verify.status_code}",
                                message or "ลิงก์ไม่ผ่านการตรวจสอบ")

        log.info("Verified voucher %s", ref)
        return RedeemResult("verified", code, message, _amount_of(payload))

    async def _redeem(self, voucher_id: str, voucher_url: str,
                      amount: float | None) -> RedeemResult:
        ref = masked_reference(voucher_url)
        voucher_path = quote(voucher_id, safe="")
        referer = f"https://gift.truemoney.com/campaign/?v={voucher_path}"
        headers = {"Referer": referer}

        log.info("Redeem request POST %s body=%s",
                 f"{BASE_URL}vouchers/{voucher_path}/redeem", {"mobile": self.mobile})
        try:
            redeem = await asyncio.to_thread(
                self._session.post,
                f"{BASE_URL}vouchers/{voucher_path}/redeem",
                json={"mobile": self.mobile},
                headers=headers,
            )
        except RequestsError as exc:
            log.warning("Redeem request got no response for %s (%s)", ref, type(exc).__name__)
            return RedeemResult("ambiguous", "network_error",
                                "ส่งคำขอรับสิทธิ์แล้วแต่ไม่ได้รับคำตอบ กรุณาตรวจสอบกระเป๋าเงิน",
                                amount)

        log.info("Redeem response for %s: HTTP %s body=%s", ref, redeem.status_code,
                 _body_of(redeem))
        redeem_payload = _payload_of(redeem)
        redeem_code, redeem_message = _status_of(redeem_payload)
        if redeem.status_code in {403, 408, 429} or redeem.status_code >= 500:
            log.warning("Redeem HTTP %s for %s", redeem.status_code, ref)
            return RedeemResult("ambiguous", f"http_{redeem.status_code}",
                                redeem_message
                                or "ไม่ได้รับคำตอบจากการรับสิทธิ์ กรุณาตรวจสอบกระเป๋าเงิน",
                                amount)
        if redeem.status_code == 200 and redeem_code.upper() == STATUS_SUCCESS:
            log.info("Redeemed voucher %s", ref)
            return RedeemResult("redeemed", redeem_code, redeem_message,
                                _amount_of(redeem_payload) or amount)
        log.info("Redeem rejected %s: %s", ref, redeem_code or f"http_{redeem.status_code}")
        if redeem_code.upper() in ALREADY_RECEIVED_CODES:
            return RedeemResult("already_redeemed", redeem_code,
                                redeem_message or "ซองนี้ถูกรับสิทธิ์แล้ว", amount)
        return RedeemResult("redeem_failed", redeem_code or f"http_{redeem.status_code}",
                            redeem_message or "ระบบปฏิเสธการรับสิทธิ์", amount)
