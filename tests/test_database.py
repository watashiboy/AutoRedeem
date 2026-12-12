import tempfile
import unittest
from pathlib import Path

from database import EventStore


class EventStoreTests(unittest.IsolatedAsyncioTestCase):
    async def test_duplicate_url_is_stored_once(self):
        with tempfile.TemporaryDirectory() as folder:
            store = EventStore(Path(folder) / "vouchers.sqlite3")
            await store.open()
            try:
                args = ("https://gift.truemoney.com/campaign/demo", -100, "Test group", 7, 99)
                self.assertTrue(await store.record_detection(*args))
                self.assertFalse(await store.record_detection(*args))
                async with store.db.execute("SELECT COUNT(*) FROM vouchers") as cursor:
                    row = await cursor.fetchone()
                self.assertEqual(row[0], 1)
            finally:
                await store.close()

    async def test_redemption_record_is_inserted_without_claim(self):
        with tempfile.TemporaryDirectory() as folder:
            store = EventStore(Path(folder) / "vouchers.sqlite3")
            await store.open()
            try:
                url = "https://gift.truemoney.com/campaign/forced"
                await store.record_redemption(url, "redeem_failed", "VOUCHER_EXPIRED", "หมดอายุ")
                stored = await store.get_redemption(url)
                self.assertEqual(stored["status"], "redeem_failed")
                self.assertEqual(stored["code"], "VOUCHER_EXPIRED")
            finally:
                await store.close()

    async def test_redemption_is_claimed_once_and_retryable_can_be_reclaimed(self):
        with tempfile.TemporaryDirectory() as folder:
            store = EventStore(Path(folder) / "vouchers.sqlite3")
            await store.open()
            try:
                url = "https://gift.truemoney.com/campaign/demo"
                self.assertTrue(await store.claim_redemption(url))
                self.assertFalse(await store.claim_redemption(url))
                await store.record_redemption(url, "retryable", "network_error", "offline")
                self.assertTrue(await store.claim_redemption(url))
                await store.record_redemption(url, "redeemed", "SUCCESS", "ok", 25.5)
                self.assertFalse(await store.claim_redemption(url))
                stored = await store.get_redemption(url)
                self.assertEqual(stored["status"], "redeemed")
                self.assertEqual(stored["amount"], 25.5)
            finally:
                await store.close()


if __name__ == "__main__":
    unittest.main()
