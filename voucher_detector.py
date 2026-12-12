"""Strict extraction of TrueMoney Gift campaign URLs from message text."""
import re
from urllib.parse import parse_qs, urlsplit, urlunsplit

URL_RE = re.compile(r"(?i)\b(?:https?://)?(?:www\.)?gift\.truemoney\.com/campaign[/?][^\s<>\"']+")
ALLOWED_HOSTS = {"gift.truemoney.com", "www.gift.truemoney.com"}


def extract_voucher_urls(text: str) -> list[str]:
    found: list[str] = []
    seen: set[str] = set()
    for match in URL_RE.finditer(text or ""):
        candidate = match.group(0).rstrip(".,!?;:)]}")
        if not candidate.lower().startswith(("http://", "https://")):
            candidate = "https://" + candidate
        try:
            parts = urlsplit(candidate)
            host = (parts.hostname or "").lower()
            if host not in ALLOWED_HOSTS or parts.username or parts.password:
                continue
            if not (parts.path == "/campaign" or parts.path.startswith("/campaign/")):
                continue
            if parts.query and len(parts.query) > 2048:
                continue
            normalized = urlunsplit(("https", "gift.truemoney.com", parts.path, parts.query, ""))
        except ValueError:
            continue
        if normalized not in seen:
            seen.add(normalized)
            found.append(normalized)
    return found


def masked_reference(url: str) -> str:
    """Return a short masked reference; never include query parameters verbatim."""
    parts = urlsplit(url)
    token = parts.path.rstrip("/").rsplit("/", 1)[-1]
    if token in {"", "campaign"}:
        # Links of the form /campaign/?v=<id> keep the actual id in the query.
        values = parse_qs(parts.query).get("v") or []
        token = values[0] if values else token
    if len(token) <= 4:
        return "••••"
    return f"{token[:2]}…{token[-2:]}"
