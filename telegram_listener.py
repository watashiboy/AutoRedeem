import logging
from datetime import timezone

from telethon import TelegramClient, events
from telethon.errors import FloodWaitError
from telethon.tl.types import MessageEntityTextUrl

from database import EventStore
from notifier import TelegramNotifier
from truemoney_api import TrueMoneyRedeemer
from voucher_detector import extract_voucher_urls, masked_reference

log = logging.getLogger(__name__)


async def run_listener(api_id: int, api_hash: str, phone: str, store: EventStore,
                       notifier: TelegramNotifier,
                       redeemer: TrueMoneyRedeemer | None = None) -> None:
    client = TelegramClient("sessions/monitor", api_id, api_hash)
    await client.start(phone=phone)
    dialogs = await client.get_dialogs()
    log.info("Connected; accessible dialogs: %d", len(dialogs))
    for dialog in dialogs:
        if dialog.is_group or dialog.is_channel:
            log.info("Monitoring accessible chat id=%s title=%s", dialog.id, dialog.name)

    async def notify_detection(title: str, created, url: str, inserted: bool) -> None:
        try:
            await notifier.send_detection(title, created.isoformat(), masked_reference(url),
                                          url, repeated=not inserted)
            if inserted:
                await store.mark_notified(url)
            log.info("Notified voucher %s from chat %s", masked_reference(url), title)
        except FloodWaitError as exc:
            log.warning("Telegram flood wait (%s seconds); notification remains detected", exc.seconds)
        except Exception:
            log.exception("Notification failed for voucher reference %s", masked_reference(url))

    async def redeem_if_claimed(title: str, url: str) -> None:
        if not await store.claim_redemption(url):
            prior = await store.get_redemption(url)
            if prior is None or prior["status"] not in {"redeemed", "already_redeemed"}:
                log.info("Voucher %s was already claimed; skipping redeem",
                         masked_reference(url))
            return
        result = await redeemer.verify_and_redeem(url)
        await store.record_redemption(url, result.status, result.code, result.message,
                                      result.amount)
        log.info("Redeem outcome for %s: %s %s", masked_reference(url), result.status,
                 result.code)
        try:
            await notifier.send_redeem_result(title, masked_reference(url), url, result)
        except FloodWaitError as exc:
            log.warning("Telegram flood wait (%s seconds); redemption result not sent", exc.seconds)
        except Exception:
            log.exception("Could not send redemption result for %s", masked_reference(url))

    @client.on(events.NewMessage)
    async def on_new_message(event):
        message = event.message
        message_text = message.message or ""
        entity_urls = [entity.url for entity in (message.entities or [])
                       if isinstance(entity, MessageEntityTextUrl)]
        urls = list(dict.fromkeys(extract_voucher_urls(message_text) + [
            url for entity_url in entity_urls for url in extract_voucher_urls(entity_url)
        ]))
        chat = await event.get_chat()
        title = getattr(chat, "title", None) or getattr(chat, "username", None) or str(event.chat_id)
        if not urls and "gift.truemoney.com" in message_text.lower():
            log.warning("Gift link text seen but no voucher URL matched in chat %s", title)
        for url in urls:
            sender_id = getattr(message, "sender_id", None)
            created = message.date.astimezone(timezone.utc)
            inserted = await store.record_detection(url, event.chat_id or 0, title, sender_id,
                                                    message.id, created)
            if inserted:
                log.info("New voucher %s in chat %s", masked_reference(url), title)
            else:
                log.info("Duplicate voucher %s in chat %s; notifying again", masked_reference(url), title)
            await notify_detection(title, created, url, inserted)

            if redeemer is not None:
                try:
                    await redeem_if_claimed(title, url)
                except Exception:
                    log.exception("Redemption flow failed for %s", masked_reference(url))

    try:
        await client.run_until_disconnected()
    finally:
        await client.disconnect()
