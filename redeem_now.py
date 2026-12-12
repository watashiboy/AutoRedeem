"""Redeem one TrueMoney Gift link for the configured phone.

Examples:
    python redeem_now.py --check "https://gift.truemoney.com/campaign/?v=<voucher-id>"
    python redeem_now.py "https://gift.truemoney.com/campaign/?v=<voucher-id>"

Uses TRUEMONEY_PHONE (or REDEEM_MOBILE) from .env. --check performs a
read-only verify. Without --check the redeem endpoint is called directly
(no verify request) and money is claimed; it does not ask for confirmation.
"""
from __future__ import annotations

import argparse
import asyncio
import os
import sys

from dotenv import load_dotenv

from truemoney_api import TrueMoneyRedeemer, is_valid_mobile, normalize_mobile
from voucher_detector import extract_voucher_urls, masked_reference


async def _run(url: str, mobile: str, timeout: float, check_only: bool):
    redeemer = TrueMoneyRedeemer(mobile, timeout=timeout)
    try:
        if check_only:
            return await redeemer.verify(url)
        return await redeemer.verify_and_redeem(url)
    finally:
        await redeemer.close()


def main() -> None:
    # Legacy Windows consoles default to a codepage that cannot render the masked "…" character.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("url", help="TrueMoney Gift campaign URL")
    parser.add_argument("--check", action="store_true",
                        help="only verify the voucher; do not redeem")
    args = parser.parse_args()

    load_dotenv()
    mobile = normalize_mobile(os.getenv("TRUEMONEY_PHONE")
                              or os.getenv("REDEEM_MOBILE", ""))
    if not is_valid_mobile(mobile):
        sys.exit("Set TRUEMONEY_PHONE in .env to a valid 10-digit Thai mobile number.")
    urls = extract_voucher_urls(args.url)
    if len(urls) != 1:
        sys.exit("Not a valid TrueMoney Gift campaign URL.")
    try:
        timeout = max(1.0, float(os.getenv("REDEEM_TIMEOUT", "20")))
    except ValueError:
        sys.exit("REDEEM_TIMEOUT must be a number of seconds.")

    result = asyncio.run(_run(urls[0], mobile, timeout, args.check))
    print(f"voucher: {masked_reference(urls[0])}")
    print(f"mode:    {'check only' if args.check else 'redeem only (no verify)'}")
    print(f"status:  {result.status}")
    print(f"code:    {result.code or '-'}")
    print(f"message: {result.message or '-'}")
    if result.amount is not None:
        print(f"amount:  {result.amount:,.2f} THB")
    if args.check:
        sys.exit(0 if result.status == "verified" else 1)
    sys.exit(0 if result.terminal else 1)


if __name__ == "__main__":
    main()
