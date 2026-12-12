from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class Detection:
    voucher_url: str
    detected_at: datetime
    chat_id: int
    chat_title: str
    sender_id: int | None
    message_id: int

