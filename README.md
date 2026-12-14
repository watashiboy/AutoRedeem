# TrueMoney Telegram Voucher Monitor & Auto Redeem

Windows monitor for TrueMoney Gift campaign links in Telegram groups and channels that your own account can access. It stores detections locally, sends a private bot notification, and then redeems each new voucher for one configured Thai mobile number with a single call to the campaign's own `redeem` endpoint.

> **Private data:** a gift link is a bearer token. Keep this folder, `.env`, the Telethon session, the database, and the bot chat private. Use the tool only on vouchers you are entitled to receive.

## Setup

Requires Python 3.12 or newer (Python 3.13.7 is present on the current machine).

1. Create Telegram API credentials at [my.telegram.org](https://my.telegram.org) and a private notification bot with `@BotFather`. Start a private chat with the bot.
2. In PowerShell, run `python -m venv .venv`, then `\.venv\Scripts\Activate.ps1` and `python -m pip install -r requirements.txt`.
3. Copy `.env.example` to `.env` and fill it locally. Set `BOT_CHAT_ID` to the private chat ID, `TRUEMONEY_PHONE` to the wallet's 10-digit mobile number, and `REDEEM_ENABLED=true` when you are ready for automatic redemption. Keep all values private.
4. Run `python main.py`. On first start, Telethon asks for your phone login code and, if enabled, your 2FA password in the terminal. Never share these values.

The Telethon session is stored under `sessions/`; the SQLite database and rotating logs are under `data/` and `logs/`. Keep this folder private and back it up securely. Stop with Ctrl+C.

If Telegram disconnects or listener startup fails, the monitor now retries automatically after 5 seconds, then backs off to a maximum 60-second interval. The process must remain running; this does not restart the app if Windows or Python exits.

## Behavior and limitations

The app monitors only dialogs accessible to the logged-in account. It logs chat metadata, not full message contents. Each normalized URL is stored once, but every time that link is posted again a new notification is sent and labelled `(ลิงก์ซ้ำ)`; the database keeps a single row per URL. Voucher query strings are preserved for the actual URL key but excluded from the notification text. A failed bot delivery leaves the event in `detected` state and is retried the next time the same link is posted.

## Automatic redemption

When `REDEEM_ENABLED=true`, every newly detected voucher (or a previous attempt marked `retryable`) is claimed with one request:

1. `POST https://gift.truemoney.com/campaign/vouchers/<id>/redeem` with `{"mobile":"<TRUEMONEY_PHONE>"}`

There is no preceding `verify` request, so the app never contacts the campaign twice for the same voucher. Nothing is opened in a browser; the result is only reported in the Telegram chat.

The campaign often returns HTTP 200 even for rejections, so the JSON status code is authoritative. Each attempt stores its outcome in the `redemptions` table and sends a Thai result notification with the voucher amount when available.

Outcome handling:

- `redeemed` / `already_redeemed` — finished; the link is not attempted again.
- `verify_failed` / `redeem_failed` — definitive rejection (expired, already used, phone not eligible, …); not retried automatically.
- `CANNOT_GET_OWN_VOUCHER` means the voucher was created by the same wallet that is trying to receive it; use a different recipient number.
- `retryable` — the verify check in `--check` mode never got a decision (network error, HTTP 429/5xx); the next time the same link is posted, one new attempt is allowed.
- `ambiguous` — the redeem request was sent but no clear answer arrived (timeout, HTTP 403/5xx). It is never retried automatically; check the wallet first.

Relevant settings:

- `REDEEM_ENABLED=true|false` — default `false`; when true, `TRUEMONEY_PHONE` is required.
- `TRUEMONEY_PHONE` — 10-digit Thai mobile number (`08xxxxxxxx`; `+66` and `66` forms are normalized).
- `REDEEM_TIMEOUT` — HTTP timeout in seconds for each campaign request (default `20`).

If the API reports `http_403` with a Cloudflare message, the request was blocked by the network before reaching TrueMoney. Open the campaign page in a normal browser on the same machine to confirm; use a network that TrueMoney allows (for example a Thai mobile hotspot) or set `HTTPS_PROXY` in `.env` to route through an allowed HTTP proxy. A `403` is stored as `retryable`, so reposting the link tries again later.

Use `python reset_voucher.py list` to see detection and redemption status. Deleting a stored voucher with `reset_voucher.py` also clears its redemption record, so it will be attempted again if the link is posted.

To check a link without redeeming it:

```powershell
python redeem_now.py --check "https://gift.truemoney.com/campaign/?v=<voucher-id>"
```

Without `--check`, `redeem_now.py` calls the redeem endpoint directly (no verify request) with `TRUEMONEY_PHONE` and prints the status, code, message, and amount.

The TrueMoney client uses `curl_cffi` with a Chrome TLS/HTTP2 fingerprint, because the campaign site's Cloudflare rejects ordinary Python HTTP clients with HTTP 403. If you still see `http_403` with a Cloudflare message, the network/IP itself is blocked before reaching TrueMoney: test the campaign page in a normal browser on the same machine, then switch to an allowed network (for example a Thai mobile hotspot) or set `HTTPS_PROXY` in `.env` to route through an allowed HTTP proxy. A `403` is stored as `retryable`, so reposting the link tries again later.

The real voucher URL is sent only to your own private bot chat, because the button cannot work without it. Logs and the notification text still use the masked reference.

See [REDEEM_FEASIBILITY.md](REDEEM_FEASIBILITY.md) for the review of this flow and its safeguards.
