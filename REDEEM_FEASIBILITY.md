# TrueMoney Gift redemption review

**Reviewed:** 2026-12-12  
**Decision:** Automatic redemption is implemented for one configured wallet number as a single `redeem` call, with conservative retry rules. The endpoint remains unofficial.

## Background

Earlier review found no public TrueMoney documentation authorizing automated Gift claims. The account owner has since supplied the exact campaign requests used by the official gift page:

1. `GET https://gift.truemoney.com/campaign/vouchers/<id>/verify?mobile=<mobile>` (read-only check)
2. `POST https://gift.truemoney.com/campaign/vouchers/<id>/redeem` with `{"mobile":"<mobile>"}`

The automatic flow now calls only `redeem` (one request per voucher); `verify` is kept for `redeem_now.py --check`.

No written confirmation from TrueMoney was obtained. These are undocumented campaign endpoints, not part of the published Open API, and may change or be restricted without notice. The integration is therefore treated as best-effort and is entirely opt-in (`REDEEM_ENABLED=true`).

## Current implementation

- `truemoney_api.py` extracts the voucher id from `/campaign/<id>` or `/campaign/?v=<id>` and calls `redeem` directly; `verify` is only used by the `--check` CLI. It validates and normalizes the Thai mobile number and serializes attempts. Requests use `curl_cffi` with a Chrome TLS/HTTP2 fingerprint because Cloudflare returns HTTP 403 to ordinary Python HTTP clients.
- `config.py` enables redemption only through explicit environment settings and requires a valid `TRUEMONEY_PHONE` when enabled.
- `database.py` keeps a `redemptions` table. `claim_redemption()` reserves a voucher atomically, so concurrent Telegram messages cannot redeem the same voucher twice.
- `telegram_listener.py` notifies the detection first (so a bot outage does not block redemption), attempts redemption once, stores the outcome, and sends a result notification. Nothing is opened in a browser.
- `notifier.py` reports success with the amount or failure with the API status code and message.

## Safeguards

- Attempts are serialized, so one voucher is only ever sent to `redeem` once per process.
- Campaign responses often use HTTP 200 for rejections, so the JSON status code is authoritative.
- A voucher is attempted once. Only a `retryable` outcome from the read-only check (network failure, HTTP 429/5xx before a decision) may be attempted again when the link is reposted.
- An `ambiguous` outcome (redeem request sent but no clear answer) is never retried automatically; the user must check the wallet.
- `already_redeemed`, expired, and otherwise rejected vouchers are terminal and do not loop.
- Logs and notification text use a masked reference; the phone number is never logged, and the full URL is sent only to the owner's private bot chat.
- No OTP, captcha solving, or additional authentication is attempted. Any such challenge stops at a failure notification for manual handling.
- The app never redeems vouchers from chats the logged-in account cannot access.

## Remaining risks

- The endpoints are undocumented and could change, rate-limit, or block automated clients at any time.
- Redeeming to the wrong wallet number is irreversible.
- A gift link is a bearer token; leaking it can lose the money.
- Server-side eligibility rules (verification status, wallet limits) can reject a claim even when the link is valid.

## Operating guidance

Keep `REDEEM_ENABLED=false` until the flow has been tested with a small voucher and the wallet number is confirmed. If anything looks wrong, disable automatic redemption, inspect `python reset_voucher.py list`, and complete the claim manually in the official interface. Deleting a voucher with `reset_voucher.py` also clears its redemption record so it can be tested again.
