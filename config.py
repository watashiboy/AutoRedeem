"""Environment-backed configuration for the monitor."""
from dataclasses import dataclass
import os
from pathlib import Path

from dotenv import load_dotenv

from truemoney_api import is_valid_mobile, normalize_mobile


@dataclass(frozen=True)
class Config:
    tg_api_id: int
    tg_api_hash: str
    tg_phone: str
    bot_token: str
    bot_chat_id: str
    database_path: Path
    log_level: str
    redeem_enabled: bool = False
    redeem_mobile: str = ""
    redeem_timeout: float = 20.0


def _env_bool(name: str, default: bool) -> bool:
    return os.getenv(name, "true" if default else "false").strip().lower() in {"1", "true", "yes", "on"}


def load_config() -> Config:
    load_dotenv()
    required = ("TG_API_ID", "TG_API_HASH", "TG_PHONE", "BOT_TOKEN", "BOT_CHAT_ID")
    missing = [name for name in required if not os.getenv(name)]
    if missing:
        raise RuntimeError("Missing configuration: " + ", ".join(missing) + ". Copy .env.example to .env and fill it locally.")
    try:
        api_id = int(os.environ["TG_API_ID"])
    except ValueError as exc:
        raise RuntimeError("TG_API_ID must be an integer.") from exc
    try:
        redeem_timeout = float(os.getenv("REDEEM_TIMEOUT", "20"))
    except ValueError as exc:
        raise RuntimeError("REDEEM_TIMEOUT must be a number of seconds.") from exc
    redeem_enabled = _env_bool("REDEEM_ENABLED", False)
    redeem_mobile = normalize_mobile(os.getenv("TRUEMONEY_PHONE")
                                     or os.getenv("REDEEM_MOBILE", ""))
    if redeem_enabled and not is_valid_mobile(redeem_mobile):
        raise RuntimeError("REDEEM_ENABLED=true requires TRUEMONEY_PHONE to be a valid "
                           "10-digit Thai mobile number.")
    return Config(
        tg_api_id=api_id,
        tg_api_hash=os.environ["TG_API_HASH"],
        tg_phone=os.environ["TG_PHONE"],
        bot_token=os.environ["BOT_TOKEN"],
        bot_chat_id=os.environ["BOT_CHAT_ID"],
        database_path=Path(os.getenv("DATABASE_PATH", "data/vouchers.sqlite3")),
        log_level=os.getenv("LOG_LEVEL", "INFO").upper(),
        redeem_enabled=redeem_enabled,
        redeem_mobile=redeem_mobile,
        redeem_timeout=max(1.0, redeem_timeout),
    )
