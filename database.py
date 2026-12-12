from datetime import datetime, timezone
from pathlib import Path
import aiosqlite

SCHEMA = """
CREATE TABLE IF NOT EXISTS vouchers (
    id INTEGER PRIMARY KEY,
    voucher_url TEXT NOT NULL UNIQUE,
    status TEXT NOT NULL DEFAULT 'detected',
    detected_at TEXT NOT NULL,
    notified_at TEXT,
    chat_id INTEGER NOT NULL,
    chat_title TEXT NOT NULL,
    sender_id INTEGER,
    message_id INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_vouchers_detected_at ON vouchers(detected_at);
CREATE TABLE IF NOT EXISTS redemptions (
    voucher_url TEXT PRIMARY KEY,
    status TEXT NOT NULL,
    code TEXT NOT NULL DEFAULT '',
    message TEXT NOT NULL DEFAULT '',
    amount REAL,
    updated_at TEXT NOT NULL
);
"""


class EventStore:
    def __init__(self, path: Path):
        self.path = path
        self.db: aiosqlite.Connection | None = None

    async def open(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.db = await aiosqlite.connect(self.path)
        self.db.row_factory = aiosqlite.Row
        async with self.db.execute("PRAGMA journal_mode=WAL"):
            pass
        await self.db.executescript(SCHEMA)
        await self.db.commit()

    async def close(self) -> None:
        if self.db:
            await self.db.close()
            self.db = None

    async def record_detection(self, url: str, chat_id: int, chat_title: str,
                               sender_id: int | None, message_id: int,
                               detected_at: datetime | None = None) -> bool:
        assert self.db is not None
        stamp = (detected_at or datetime.now(timezone.utc)).astimezone(timezone.utc).isoformat()
        async with self.db.execute(
            "INSERT OR IGNORE INTO vouchers(voucher_url,detected_at,chat_id,chat_title,sender_id,message_id) VALUES(?,?,?,?,?,?)",
            (url, stamp, chat_id, chat_title, sender_id, message_id),
        ) as cursor:
            inserted = cursor.rowcount == 1
        await self.db.commit()
        return inserted

    async def mark_notified(self, url: str) -> None:
        assert self.db is not None
        await self.db.execute("UPDATE vouchers SET status='notified', notified_at=? WHERE voucher_url=?",
                              (datetime.now(timezone.utc).isoformat(), url))
        await self.db.commit()

    async def claim_redemption(self, url: str) -> bool:
        """Atomically reserve a voucher for one redeem attempt.

        New vouchers are claimed once. A previous ``retryable`` outcome may be
        claimed again; every other outcome (including ``ambiguous``) is final.
        """
        assert self.db is not None
        now = datetime.now(timezone.utc).isoformat()
        async with self.db.execute(
            """INSERT INTO redemptions(voucher_url,status,code,message,updated_at)
               VALUES(?, 'pending', '', '', ?)
               ON CONFLICT(voucher_url) DO UPDATE SET
                   status='pending', code='', message='', amount=NULL,
                   updated_at=excluded.updated_at
               WHERE redemptions.status='retryable'""",
            (url, now),
        ) as cursor:
            claimed = cursor.rowcount == 1
        await self.db.commit()
        return claimed

    async def record_redemption(self, url: str, status: str, code: str, message: str,
                                amount: float | None = None) -> None:
        assert self.db is not None
        await self.db.execute(
            """INSERT INTO redemptions(voucher_url,status,code,message,amount,updated_at)
               VALUES(?,?,?,?,?,?)
               ON CONFLICT(voucher_url) DO UPDATE SET
                   status=excluded.status, code=excluded.code, message=excluded.message,
                   amount=excluded.amount, updated_at=excluded.updated_at""",
            (url, status, code, message, amount,
             datetime.now(timezone.utc).isoformat()),
        )
        await self.db.commit()

    async def get_redemption(self, url: str) -> dict | None:
        assert self.db is not None
        async with self.db.execute(
            "SELECT status, code, message, amount, updated_at FROM redemptions WHERE voucher_url=?",
            (url,),
        ) as cursor:
            row = await cursor.fetchone()
        return dict(row) if row else None
