import httpx

from truemoney_api import RedeemResult


class TelegramNotifier:
    def __init__(self, token: str, chat_id: str,
                 transport: httpx.AsyncBaseTransport | None = None):
        self.chat_id = chat_id
        self.client = httpx.AsyncClient(base_url=f"https://api.telegram.org/bot{token}/",
                                        timeout=15, transport=transport)

    async def _send(self, text: str, voucher_url: str) -> None:
        # The URL button lets the user open the official campaign page with one tap.
        keyboard = {"inline_keyboard": [[{"text": "เปิดลิงก์รับสิทธิ์", "url": voucher_url}]]}
        response = await self.client.post("sendMessage", json={
            "chat_id": self.chat_id,
            "text": text,
            "disable_web_page_preview": True,
            "reply_markup": keyboard,
        })
        try:
            response.raise_for_status()
        except httpx.HTTPError:
            # Do not propagate exceptions whose string contains the tokenized request URL.
            raise RuntimeError("Telegram Bot API request failed") from None
        result = response.json()
        if not result.get("ok"):
            raise RuntimeError("Telegram Bot API rejected the notification")

    async def send_detection(self, chat_title: str, detected_at: str, masked_ref: str,
                             voucher_url: str, repeated: bool = False) -> None:
        heading = "พบ TrueMoney Gift link (ลิงก์ซ้ำ)" if repeated else "พบ TrueMoney Gift link"
        await self._send(
            f"{heading}\nกลุ่ม: {chat_title}\nเวลา: {detected_at}\nรหัสอ้างอิง: {masked_ref}",
            voucher_url,
        )

    async def send_redeem_result(self, chat_title: str, masked_ref: str,
                                 voucher_url: str, result: RedeemResult) -> None:
        if result.status == "redeemed":
            heading = "✅ รับสิทธิ์อัตโนมัติสำเร็จ"
        elif result.status == "already_redeemed":
            heading = "ℹ️ ซองนี้ถูกรับสิทธิ์ไปแล้ว"
        else:
            heading = "⚠️ รับสิทธิ์อัตโนมัติไม่สำเร็จ"
        lines = [heading, f"กลุ่ม: {chat_title}", f"รหัสอ้างอิง: {masked_ref}"]
        if result.amount is not None:
            lines.append(f"ยอดเงิน: {result.amount:,.2f} บาท")
        if result.terminal:
            if result.message:
                lines.append(f"ข้อความจากระบบ: {result.message}")
        else:
            lines.append(f"สาเหตุ: {result.message} ({result.code})")
            lines.append("กรุณาเปิดลิงก์เพื่อรับสิทธิ์ด้วยตนเอง")
        await self._send("\n".join(lines), voucher_url)

    async def close(self) -> None:
        await self.client.aclose()
