"""Inspect or remove stored vouchers so a link can be re-tested.

Examples:
    python reset_voucher.py list
    python reset_voucher.py delete --last
    python reset_voucher.py delete --id 3
    python reset_voucher.py delete --ref "Ab…Ef"
    python reset_voucher.py delete --url "https://gift.truemoney.com/campaign/AbCdEf?x=1"
"""
from __future__ import annotations

import argparse
import os
import sqlite3
import sys
from pathlib import Path

from dotenv import load_dotenv

from voucher_detector import extract_voucher_urls, masked_reference


def database_path() -> Path:
    load_dotenv()
    return Path(os.getenv("DATABASE_PATH", "data/vouchers.sqlite3"))


def has_redemptions_table(connection: sqlite3.Connection) -> bool:
    return connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='redemptions'"
    ).fetchone() is not None


def connect(path: Path) -> sqlite3.Connection:
    if not path.exists():
        sys.exit(f"Database not found: {path}")
    connection = sqlite3.connect(path, timeout=5)
    connection.row_factory = sqlite3.Row
    return connection


def fetch_vouchers(connection: sqlite3.Connection) -> list[sqlite3.Row]:
    if has_redemptions_table(connection):
        return connection.execute(
            "SELECT v.id, v.voucher_url, v.status, v.detected_at, v.chat_title, "
            "r.status AS redeem_status FROM vouchers v "
            "LEFT JOIN redemptions r ON r.voucher_url = v.voucher_url ORDER BY v.id DESC"
        ).fetchall()
    return connection.execute(
        "SELECT id, voucher_url, status, detected_at, chat_title, NULL AS redeem_status "
        "FROM vouchers ORDER BY id DESC"
    ).fetchall()


def select_targets(rows: list[sqlite3.Row], *, row_id: int | None = None,
                   url: str | None = None, ref: str | None = None,
                   last: bool = False) -> list[sqlite3.Row]:
    if row_id is not None:
        return [row for row in rows if row["id"] == row_id]
    if url is not None:
        normalized = extract_voucher_urls(url)
        if len(normalized) != 1:
            sys.exit("Not a valid TrueMoney Gift campaign URL.")
        return [row for row in rows if row["voucher_url"] == normalized[0]]
    if ref is not None:
        return [row for row in rows if masked_reference(row["voucher_url"]) == ref]
    if last:
        return rows[:1]
    sys.exit("Choose a target: --id, --url, --ref, or --last.")


def print_rows(rows: list[sqlite3.Row]) -> None:
    if not rows:
        print("No stored vouchers.")
        return
    print(f"{'id':>4}  {'status':<10}  {'redeem':<16}  {'ref':<8}  {'detected_at':<25}  chat")
    for row in rows:
        print(f"{row['id']:>4}  {row['status']:<10}  {row['redeem_status'] or '-':<16}  "
              f"{masked_reference(row['voucher_url']):<8}  "
              f"{row['detected_at']:<25}  {row['chat_title']}")


def main() -> None:
    # Legacy Windows consoles default to a codepage that cannot render the masked "…" character.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("list", help="show stored vouchers")

    delete = sub.add_parser("delete", help="remove a stored voucher so it notifies again")
    target = delete.add_mutually_exclusive_group(required=True)
    target.add_argument("--id", type=int, help="database id from the list command")
    target.add_argument("--url", help="full (or normalizable) TrueMoney Gift URL")
    target.add_argument("--ref", help="masked reference shown in notifications")
    target.add_argument("--last", action="store_true", help="most recently stored voucher")

    args = parser.parse_args()
    connection = connect(database_path())
    try:
        rows = fetch_vouchers(connection)
        if args.command == "list":
            print_rows(rows)
            return

        targets = select_targets(rows, row_id=args.id, url=args.url, ref=args.ref,
                                 last=args.last)
        if not targets:
            sys.exit("No matching voucher found.")
        connection.executemany("DELETE FROM vouchers WHERE id = ?",
                               [(row["id"],) for row in targets])
        if has_redemptions_table(connection):
            connection.executemany("DELETE FROM redemptions WHERE voucher_url = ?",
                                   [(row["voucher_url"],) for row in targets])
        connection.commit()
        print(f"Removed {len(targets)} voucher(s); they will notify again next time:")
        print_rows(targets)
    finally:
        connection.close()


if __name__ == "__main__":
    main()
