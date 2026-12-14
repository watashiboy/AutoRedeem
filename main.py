import asyncio
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
import sys

from config import load_config
from database import EventStore
from instance_lock import InstanceLock
from notifier import TelegramNotifier
from telegram_listener import run_listener
from truemoney_api import TrueMoneyRedeemer

log = logging.getLogger(__name__)


def configure_logging(level: str) -> None:
    Path("logs").mkdir(exist_ok=True)
    # Thai text in API responses must not crash the console handler on legacy codepages.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(errors="replace")
            except Exception:
                pass
    # HTTPX request logs include the Bot API URL, which embeds the bot token.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    logging.basicConfig(level=getattr(logging, level, logging.INFO),
                        format="%(asctime)s %(levelname)s %(name)s %(message)s",
                        handlers=[logging.StreamHandler(), RotatingFileHandler("logs/monitor.log", maxBytes=2_000_000, backupCount=3, encoding="utf-8")])


async def main() -> None:
    config = load_config()
    configure_logging(config.log_level)
    Path("sessions").mkdir(exist_ok=True)
    lock = InstanceLock(Path("sessions/monitor.lock"))
    try:
        lock.acquire()
    except RuntimeError as exc:
        raise SystemExit(f"ERROR: {exc}") from exc
    store = EventStore(config.database_path)
    notifier = TelegramNotifier(config.bot_token, config.bot_chat_id)
    redeemer = (TrueMoneyRedeemer(config.redeem_mobile, timeout=config.redeem_timeout)
                if config.redeem_enabled else None)
    try:
        await store.open()
        delay = 5
        while True:
            try:
                await run_listener(config.tg_api_id, config.tg_api_hash, config.tg_phone,
                                   store, notifier, redeemer)
                log.warning("Telegram listener disconnected; reconnecting in %s seconds", delay)
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("Telegram listener stopped unexpectedly; reconnecting in %s seconds",
                              delay)
            await asyncio.sleep(delay)
            delay = min(delay * 2, 60)
    finally:
        if redeemer is not None:
            await redeemer.close()
        await notifier.close()
        await store.close()
        lock.release()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
