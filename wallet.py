"""Tokens, invitations and the two-day video list.

The server disk is wiped on every restart, so the state lives in Telegram: one JSON document in the
owner's chat with the bot, edited in place. Its file id is kept in a bot command list that only
applies to the owner's chat in a language nobody uses, so a restarted server finds it again; the
message is also pinned, as a second way to find it.
Purchases are additionally checked against Telegram's own list of Stars payments.
"""

import asyncio
import io
import json
import logging
import os
import re
import time

from aiogram.types import (
    BotCommand, BotCommandScopeChat, BufferedInputFile, InputMediaDocument, TransactionPartnerUser,
)

logger = logging.getLogger("gapcut.wallet")


def _number(name, default):
    try:
        return max(0, int(os.getenv(name, "") or default))
    except ValueError:
        return default


def _packs(text):
    """"10:100,30:250" -> [{tokens, stars}]."""
    packs = []
    for part in text.split(","):
        tokens, _, stars = part.strip().partition(":")
        if tokens.isdigit() and stars.isdigit() and 0 < int(tokens) and 0 < int(stars) <= 10000:
            packs.append({"tokens": int(tokens), "stars": int(stars)})
    return packs


VIDEO_COST = _number("VIDEO_COST", 20)
COVER_COST = _number("COVER_COST", 0)  # 0: free for everyone
# Nothing is given for free: a new account starts at zero and buys tokens.
FREE_TOKENS = _number("WELCOME_TOKENS", 0)
INVITE_TOKENS = _number("INVITE_REWARD", 0)
OLD_WELCOME = 4  # what new accounts got before; see take_welcome_back
PACKS = _packs(os.getenv("TOKEN_PACKS", "")) or _packs("20:200,60:500,100:700")
KEEP_SECONDS = 2 * 86400
# Accounts that never pay, besides OWNER_TELEGRAM_ID.
FREE_USERS = {"5475524665", *re.findall(r"\d+", os.getenv("FREE_USER_IDS", ""))}

FILE_NAME = "osoni_data.json"
CAPTION = "⚠️ Ин файлро нест накунед: токенҳои одамон ва рӯйхати видеоҳо дар ин ҷоянд."
POINTER = {"language_code": "aa"}


def payload_for(user_id, pack):
    return f"tok:{user_id}:{pack['tokens']}:{pack['stars']}"


def read_payload(payload, stars):
    """(user id, tokens) of one of our invoices, or None."""
    parts = str(payload or "").split(":")
    if len(parts) != 4 or parts[0] != "tok" or not all(p.isdigit() for p in parts[1:]):
        return None
    return (parts[1], int(parts[2])) if int(parts[3]) == stars else None


class Wallet:
    def __init__(self, get_bot, owner_id):
        self.get_bot, self.owner = get_bot, str(owner_id or "")
        self.loaded = asyncio.Event()
        self.broken = False
        self.payments_seen = 0
        self.message_id = 0
        self.changes = self.saved = 0
        self.lock = asyncio.Lock()
        self.wake = asyncio.Event()
        self.reset()

    def reset(self):
        self.users, self.charges, self.pending, self.videos = {}, {}, {}, {}
        self.welcome_taken = False

    @property
    def ready(self):
        return self.loaded.is_set()

    async def wait(self, seconds=20):
        """A request often wakes the sleeping server: give the storage a moment to load."""
        try:
            await asyncio.wait_for(self.loaded.wait(), 0.1 if self.broken else seconds)
        except asyncio.TimeoutError:
            pass
        return self.ready

    # ---- storage -------------------------------------------------------

    def dump(self):
        return json.dumps({
            "v": 1, "at": time.time(), "users": self.users, "charges": self.charges,
            "pending": self.pending, "videos": self.videos, "welcome_taken": self.welcome_taken,
        }, ensure_ascii=False, separators=(",", ":")).encode()

    async def load(self):
        """Raises when Telegram does not answer: an unreadable state must never be overwritten."""
        bot = self.get_bot()
        if not self.owner:
            raise RuntimeError("OWNER_TELEGRAM_ID is not set")
        scope = BotCommandScopeChat(chat_id=int(self.owner))
        commands = await bot.get_my_commands(scope=scope, **POINTER)
        pointer = next((c.description for c in commands if c.command == "data"), "")
        message_id, _, file_id = pointer.partition("|")
        if not file_id:
            pinned = getattr(await bot.get_chat(int(self.owner)), "pinned_message", None)
            document = getattr(pinned, "document", None)
            if document and document.file_name == FILE_NAME:
                message_id, file_id = pinned.message_id, document.file_id
        self.reset()
        if file_id:
            file = await bot.get_file(file_id)
            buffer = io.BytesIO()
            await bot.download_file(file.file_path, buffer)
            data = json.loads(buffer.getvalue())
            self.users, self.charges = data["users"], data["charges"]
            self.pending, self.videos = data["pending"], data["videos"]
            self.message_id = int(message_id)
            self.welcome_taken = bool(data.get("welcome_taken"))
        for job_id in list(self.pending):  # jobs that a restart interrupted
            self.refund(job_id)
        self.payments_seen = 0
        await self.check_payments()
        self.take_welcome_back()
        self.loaded.set()
        self.touch()
        await self.save()
        logger.info("Wallet loaded: %s users", len(self.users))

    def take_welcome_back(self):
        """Once: remove the free tokens that accounts got earlier and did not spend.

        Anyone who bought something, or has more than the gift (added by the owner), keeps everything.
        The removed amount stays in the account as "gift", so it can be given back."""
        if self.welcome_taken or FREE_TOKENS:
            return
        buyers = {entry[0] for entry in self.charges.values()}
        for key, account in self.users.items():
            if key not in buyers and 0 < account["t"] <= OLD_WELCOME and not self.unlimited(key):
                account["gift"], account["t"] = account["t"], 0
        self.welcome_taken = True

    def touch(self):
        self.changes += 1
        self.wake.set()

    async def save(self):
        async with self.lock:
            if not self.ready or self.saved == self.changes:
                return
            bot, mark = self.get_bot(), self.changes
            file = BufferedInputFile(self.dump(), FILE_NAME)
            message = None
            if self.message_id:
                try:
                    message = await bot.edit_message_media(
                        chat_id=int(self.owner), message_id=self.message_id,
                        media=InputMediaDocument(media=file, caption=CAPTION),
                    )
                except Exception as error:
                    if "message to edit not found" not in str(error) and "can't be edited" not in str(error):
                        raise
                    logger.warning("The data message is gone, sending a new one")
            if message is None:
                message = await bot.send_document(
                    chat_id=int(self.owner), document=file, caption=CAPTION, disable_notification=True,
                )
                try:
                    await bot.pin_chat_message(int(self.owner), message.message_id, disable_notification=True)
                except Exception:
                    logger.warning("Could not pin the data message", exc_info=True)
            self.message_id = message.message_id
            await bot.set_my_commands(
                [BotCommand(command="data", description=f"{message.message_id}|{message.document.file_id}")],
                scope=BotCommandScopeChat(chat_id=int(self.owner)), **POINTER,
            )
            self.saved = mark

    async def run(self):
        """Background work: load (with retries), save changes, re-check payments."""
        checked = time.monotonic()
        while True:
            try:
                if not self.ready:
                    await self.load()
                self.wake.clear()
                await self.save()
                try:
                    await asyncio.wait_for(self.wake.wait(), 600)
                    await asyncio.sleep(2)  # several changes, one save
                except asyncio.TimeoutError:
                    pass
                self.expire()
                if time.monotonic() - checked > 600:
                    checked = time.monotonic()
                    await self.check_payments()
            except asyncio.CancelledError:
                raise
            except Exception:
                self.broken = not self.ready
                logger.exception("Wallet storage is not available, trying again")
                await asyncio.sleep(60)

    # ---- tokens --------------------------------------------------------

    def user(self, user_id):
        """The account; a new one starts with the free tokens."""
        key = str(user_id)
        if key not in self.users:
            self.users[key] = {"t": FREE_TOKENS}
            self.touch()
        return self.users[key]

    def add(self, user_id, amount):
        account = self.user(user_id)
        account["t"] = max(0, account["t"] + amount)
        self.touch()
        return account["t"]

    def unlimited(self, user_id):
        return str(user_id) == self.owner or str(user_id) in FREE_USERS

    def reserve(self, job_id, user_id, cost):
        """Take the tokens for a job. False when there are not enough or the balance is unknown."""
        if cost <= 0 or self.unlimited(user_id):
            return True
        if not self.ready or self.user(user_id)["t"] < cost:
            return False
        self.add(user_id, -cost)
        self.pending[job_id] = [str(user_id), cost]
        return True

    def refund(self, job_id):
        """Give the tokens of a failed job back."""
        user_id, cost = self.pending.pop(job_id, (None, 0))
        if user_id:
            self.add(user_id, cost)

    def finish(self, job_id, user_id):
        """The job is done. Returns the inviter who earned a reward with it, if any."""
        if self.pending.pop(job_id, None):
            self.touch()
        account = self.users.get(str(user_id)) if self.ready else None
        inviter = account.pop("ref", None) if account else None
        if inviter and INVITE_TOKENS:
            self.add(inviter, INVITE_TOKENS)
            self.users[inviter]["inv"] = self.users[inviter].get("inv", 0) + 1
            return inviter
        return None

    def invited(self, user_id, inviter):
        """Remember who invited a new user; old users and oneself do not count."""
        key, inviter = str(user_id), str(inviter)
        if not self.ready or key in self.users or key == inviter or inviter not in self.users:
            return False
        self.user(key)["ref"] = inviter
        return True

    # ---- purchases -----------------------------------------------------

    def credit(self, charge_id, payload, stars):
        """Add bought tokens once per payment. Returns (user id, tokens) for a new payment."""
        bought = read_payload(payload, stars)
        if not bought or charge_id in self.charges:
            return None
        user_id, tokens = bought
        self.add(user_id, tokens)
        self.charges[charge_id] = [user_id, tokens, stars]
        return bought

    def take_back(self, charge_id):
        """A payment was refunded in Stars."""
        entry = self.charges.get(charge_id)
        if entry and len(entry) == 3:
            self.add(entry[0], -entry[1])
            entry.append("refunded")

    async def check_payments(self):
        """Nobody loses a purchase, even when the server was down at that moment."""
        while True:
            page = (await self.get_bot().get_star_transactions(
                offset=self.payments_seen, limit=100)).transactions
            for item in page:  # oldest first; a refund has the id of its payment
                if isinstance(item.source, TransactionPartnerUser) and item.source.invoice_payload:
                    if self.credit(item.id, item.source.invoice_payload, item.amount):
                        logger.warning("Payment %s was missing and is credited now", item.id)
                elif isinstance(item.receiver, TransactionPartnerUser):
                    self.take_back(item.id)
            self.payments_seen += len(page)
            if len(page) < 100:
                break

    # ---- videos --------------------------------------------------------

    def keep_video(self, job_id, user_id, name, file_id, size, done_at):
        if self.ready:
            self.videos[job_id] = {"u": str(user_id), "n": name, "f": file_id, "s": size, "at": int(done_at)}
            self.touch()

    def expire(self):
        limit = time.time() - KEEP_SECONDS
        for job_id in [k for k, v in self.videos.items() if v["at"] < limit]:
            del self.videos[job_id]
            self.touch()

    def video(self, job_id):
        entry = self.videos.get(job_id)
        return entry if entry and entry["at"] >= time.time() - KEEP_SECONDS else None
