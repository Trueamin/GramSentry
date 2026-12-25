"""Core Telegram update processor wiring AntiSpamEngine, ModerationDB, commands, and captcha."""

from __future__ import annotations

import random
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

from .antispam import AntiSpamEngine
from .bot_api import BotAPIError
from .commands import handle_command, parse_command
from .database import ModerationDB


class GroupModerator:
    """Processes incoming Telegram updates with admin caching, anti-spam, and join captchas."""

    def __init__(
        self,
        api: Any,
        db: ModerationDB,
        default_config: Dict[str, Any],
        antispam: Optional[AntiSpamEngine] = None,
        event_cb: Optional[Callable[[Dict[str, Any]], None]] = None,
    ) -> None:
        self.api = api
        self.db = db
        self.default_config = dict(default_config)
        self.antispam = antispam or AntiSpamEngine()
        self.event_cb = event_cb
        self._admin_cache: Dict[int, Tuple[float, set[int]]] = {}

    def _emit(self, event: Dict[str, Any]) -> None:
        if self.event_cb:
            try:
                self.event_cb(event)
            except Exception:
                pass

    def _safe_call(self, fn: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
        try:
            return fn(*args, **kwargs)
        except BotAPIError as exc:
            self._emit({"action": "API_ERROR", "detail": str(exc)})
            return None

    def is_admin(self, chat_id: int, user_id: int, message: Dict[str, Any]) -> bool:
        if not chat_id:
            return False
        # Configured global superadmins
        if user_id and user_id in set(self.default_config.get("admin_ids", [])):
            return True
        # Telegram anonymous group admin sender_chat match
        sender_chat = message.get("sender_chat") if isinstance(message, dict) else None
        if isinstance(sender_chat, dict) and int(sender_chat.get("id", 0)) == int(chat_id):
            return True
        if not user_id:
            return False

        now = time.time()
        cached = self._admin_cache.get(int(chat_id))
        if cached and (now - cached[0]) < 120:
            return int(user_id) in cached[1]
        admins = self._safe_call(self.api.get_chat_administrators, chat_id) or []
        ids = {int(a["user"]["id"]) for a in admins if isinstance(a, dict) and isinstance(a.get("user"), dict)}
        self._admin_cache[int(chat_id)] = (now, ids)
        return int(user_id) in ids

    def _make_captcha_markup(self, chat_id: int, user_id: int) -> Tuple[str, str, Dict[str, Any]]:
        a = random.randint(2, 9)
        b = random.randint(1, 9)
        ans = str(a + b)
        choices = {ans}
        while len(choices) < 4:
            choices.add(str(max(1, (a + b) + random.choice([-3, -2, -1, 1, 2, 3, 4]))))
        ordered = list(choices)
        random.shuffle(ordered)
        row = [
            {"text": c, "callback_data": f"cap:{user_id}:{c}"}
            for c in ordered
        ]
        return f"{a} + {b}", ans, {"inline_keyboard": [row]}

    def _handle_new_members(self, message: Dict[str, Any], policy: Dict[str, Any]) -> None:
        chat = message.get("chat", {})
        chat_id = int(chat.get("id", 0))
        chat_title = str(chat.get("title") or chat_id)
        lang = policy.get("lang", "en")
        fa = lang == "fa"
        members = message.get("new_chat_members") or []
        for m in members:
            uid = int(m.get("id", 0))
            uname = m.get("username", "")
            fname = m.get("first_name", "Member")
            if m.get("is_bot") and uid != getattr(self.api, "bot_id", -1):
                continue
            self.db.upsert_user(uid, uname, fname)
            is_raid, count = self.antispam.record_join(chat_id, policy)
            if is_raid:
                self.db.inc_metric(chat_id, "raid_alerts", 1)
                self.db.log_action(
                    chat_id=chat_id, chat_title=chat_title, user_id=uid, username=uname or fname,
                    action="RAID_ALERT", risk_score=90, reasons=["join_burst"],
                    snippet=f"{count} joins in {policy.get('raid_window_sec', 25)}s",
                )
                alert = (
                    f"هشدار حمله (Raid): {count} عضو جدید در بازه کوتاه وارد شدند!"
                    if fa else
                    f"Raid Alert: {count} members joined rapidly! Consider /mode strict."
                )
                self._safe_call(self.api.send_message, chat_id, alert)
                self._emit({"action": "RAID_ALERT", "chat_id": chat_id, "user": uname or fname, "count": count})

            if policy.get("locks", {}).get("captcha", True):
                expr, ans, markup = self._make_captcha_markup(chat_id, uid)
                self._safe_call(self.api.restrict_member, chat_id, uid, False, 0)
                tpl = policy.get("welcome_fa" if fa else "welcome_en", "")
                welcome = tpl.format(name=fname, group=chat_title)
                prompt = f"{welcome}\n\n{expr} = ?"
                sent = self._safe_call(
                    self.api.send_message, chat_id, prompt,
                    reply_to_message_id=int(message.get("message_id", 0)) or None,
                    reply_markup=markup,
                )
                mid = int(sent["message_id"]) if isinstance(sent, dict) and sent.get("message_id") else 0
                self.db.create_captcha(chat_id, uid, ans, mid, timeout_sec=int(policy.get("captcha_timeout_sec", 120)))
                self.db.log_action(
                    chat_id=chat_id, chat_title=chat_title, user_id=uid, username=uname or fname,
                    action="CAPTCHA_SENT", reasons=["new_member"], snippet=f"{expr} = ?",
                )
                self._emit({"action": "CAPTCHA_SENT", "chat_id": chat_id, "user": uname or fname, "expr": expr})
            else:
                tpl = policy.get("welcome_fa" if fa else "welcome_en", "").split("Please tap")[0].strip()
                if tpl:
                    self._safe_call(self.api.send_message, chat_id, tpl.format(name=fname, group=chat_title))

    def _handle_callback(self, cb: Dict[str, Any]) -> None:
        cb_id = str(cb.get("id", ""))
        data = str(cb.get("data", ""))
        user = cb.get("from", {}) or {}
        uid = int(user.get("id", 0))
        msg = cb.get("message", {}) or {}
        chat_id = int((msg.get("chat") or {}).get("id", 0))
        chat_title = str((msg.get("chat") or {}).get("title") or chat_id)
        policy = self.db.get_policy(chat_id, self.default_config)
        fa = policy.get("lang", "en") == "fa"

        if not data.startswith("cap:"):
            self._safe_call(self.api.answer_callback_query, cb_id, "")
            return
        parts = data.split(":")
        if len(parts) != 3:
            self._safe_call(self.api.answer_callback_query, cb_id, "")
            return
        target_uid = int(parts[1]) if parts[1].isdigit() else -1
        chosen = parts[2]
        if uid != target_uid:
            self._safe_call(
                self.api.answer_callback_query, cb_id,
                "این کپچا متعلق به کاربر دیگری است." if fa else "This check belongs to another user.",
                show_alert=True,
            )
            return
        pending = self.db.get_captcha(chat_id, uid)
        if not pending:
            self._safe_call(self.api.answer_callback_query, cb_id, "Expired." if not fa else "منقضی شده.")
            return
        if chosen == pending["expected_answer"]:
            self.db.delete_captcha(chat_id, uid)
            self._safe_call(self.api.restrict_member, chat_id, uid, True, 0)
            if pending.get("message_id"):
                self._safe_call(self.api.delete_message, chat_id, int(pending["message_id"]))
            self.db.inc_metric(chat_id, "captcha_passed", 1)
            self.db.log_action(
                chat_id=chat_id, chat_title=chat_title, user_id=uid,
                username=user.get("username", user.get("first_name", "")),
                action="CAPTCHA_PASS", reasons=["verified_human"],
            )
            self._safe_call(
                self.api.answer_callback_query, cb_id,
                "تأیید شد! خوش آمدید." if fa else "Verified! Welcome aboard.",
            )
            self._emit({"action": "CAPTCHA_PASS", "chat_id": chat_id, "user": user.get("username") or uid})
        else:
            self._safe_call(
                self.api.answer_callback_query, cb_id,
                "پاسخ اشتباه است؛ دوباره تلاش کنید." if fa else "Wrong answer — try again.",
                show_alert=True,
            )

    def sweep_expired_captchas(self, now: Optional[float] = None) -> int:
        expired = self.db.expired_captchas(now)
        for row in expired:
            cid = int(row["chat_id"])
            uid = int(row["user_id"])
            self.db.delete_captcha(cid, uid)
            self._safe_call(self.api.kick_member, cid, uid)
            if row.get("message_id"):
                self._safe_call(self.api.delete_message, cid, int(row["message_id"]))
            self.db.log_action(chat_id=cid, user_id=uid, action="KICK", reasons=["captcha_timeout"])
            self._emit({"action": "KICK", "chat_id": cid, "user": uid, "reasons": ["captcha_timeout"]})
        return len(expired)

    def process_update(self, update: Dict[str, Any]) -> Dict[str, Any]:
        """Handle a single Telegram update dict and return a structured result summary."""
        if "callback_query" in update:
            self._handle_callback(update["callback_query"])
            return {"kind": "callback_query"}

        msg = update.get("message") or update.get("edited_message")
        if not isinstance(msg, dict):
            return {"kind": "ignored"}

        chat = msg.get("chat", {}) or {}
        chat_id = int(chat.get("id", 0))
        chat_title = str(chat.get("title") or chat_id)
        msg_id = int(msg.get("message_id", 0))
        sender = msg.get("from", {}) or {}
        uid = int(sender.get("id", 0))
        uname = sender.get("username", "")
        fname = sender.get("first_name", "")
        if uid:
            self.db.upsert_user(uid, uname, fname)

        policy = self.db.get_policy(chat_id, self.default_config)

        if msg.get("new_chat_members"):
            self._handle_new_members(msg, policy)
            return {"kind": "new_chat_members"}

        text = str(msg.get("text") or msg.get("caption") or "")
        parsed = parse_command(text)
        if parsed and "message" in update:
            cmd, arg = parsed
            resp = handle_command(
                cmd, arg, msg, self.api, self.db, policy,
                is_admin_fn=self.is_admin,
                safe_call_fn=self._safe_call,
            )
            return {"kind": "command", "command": cmd, "reply": resp}

        # Anti-spam inspection (runs on both new and edited messages!)
        self.db.inc_metric(chat_id, "scanned", 1)
        if self.is_admin(chat_id, uid, msg):
            return {"kind": "admin_exempt", "action": "allow", "score": 0}

        is_fwd = bool(msg.get("forward_date") or msg.get("forward_origin") or msg.get("forward_from"))
        has_media = any(k in msg for k in ("photo", "video", "document", "audio", "voice", "animation"))
        has_sticker = "sticker" in msg

        decision = self.antispam.inspect_message(
            chat_id=chat_id,
            user_id=uid,
            text=text,
            policy=policy,
            is_forwarded=is_fwd,
            has_media=has_media,
            has_sticker=has_sticker,
        )

        if decision.action == "allow":
            return {"kind": "message", **decision.to_dict()}

        label = "@" + uname if uname else (fname or str(uid))
        fa = policy.get("lang", "en") == "fa"
        reason_str = ", ".join(decision.reasons[:3])

        # Enforce graduated actions
        if decision.action in ("delete", "mute", "ban"):
            self._safe_call(self.api.delete_message, chat_id, msg_id)

        if decision.action == "ban":
            self._safe_call(self.api.ban_member, chat_id, uid, 0, True)
            self._safe_call(
                self.api.send_message, chat_id,
                f"کاربر {label} به دلیل اسپم شدید مسدود شد ({reason_str})."
                if fa else
                f"Banned {label} for high-risk spam (score {decision.score}: {reason_str}).",
            )
        elif decision.action == "mute":
            mins = int(policy.get("mute_minutes", 30))
            self._safe_call(self.api.restrict_member, chat_id, uid, False, int(time.time()) + mins * 60)
            self._safe_call(
                self.api.send_message, chat_id,
                f"پیام {label} حذف و کاربر به مدت {mins} دقیقه بی‌صدا شد ({reason_str})."
                if fa else
                f"Removed message from {label} and muted for {mins}m (score {decision.score}: {reason_str}).",
            )
        elif decision.action == "delete":
            wcnt = self.db.add_warning(chat_id, uid, reason_str, issuer_id=0)
            mx = int(policy.get("max_warns", 3))
            if wcnt >= mx:
                mins = int(policy.get("mute_minutes", 30))
                self._safe_call(self.api.restrict_member, chat_id, uid, False, int(time.time()) + mins * 60)
                self.db.clear_warnings(chat_id, uid)
                decision.action = "mute"
            self._safe_call(
                self.api.send_message, chat_id,
                f"پیام {label} به دلیل «{reason_str}» حذف شد (اخطار {min(wcnt, mx)}/{mx})."
                if fa else
                f"Deleted message from {label} ({reason_str}) · warning {min(wcnt, mx)}/{mx}.",
            )
        elif decision.action == "warn":
            wcnt = self.db.add_warning(chat_id, uid, reason_str, issuer_id=0)
            mx = int(policy.get("max_warns", 3))
            self._safe_call(
                self.api.send_message, chat_id,
                f"اخطار ({wcnt}/{mx}) به {label}: {reason_str}"
                if fa else
                f"Warning ({wcnt}/{mx}) to {label}: {reason_str}",
                reply_to_message_id=msg_id,
            )

        self.db.log_action(
            chat_id=chat_id, chat_title=chat_title, user_id=uid, username=uname or fname,
            action=decision.action.upper(), risk_score=decision.score,
            reasons=decision.reasons, snippet=text[:140],
        )
        self._emit({
            "action": decision.action.upper(), "chat_id": chat_id, "user": label,
            "score": decision.score, "reasons": decision.reasons,
        })
        return {"kind": "message", **decision.to_dict()}


def seed_demo_data(db: ModerationDB, default_cfg: Dict[str, Any], force: bool = False) -> Dict[str, Any]:
    """Populate realistic offline community moderation data for --demo and dashboard preview."""
    if not force and db.get_stats()["scanned"] > 0:
        return db.get_stats()

    chat_id = -1002456789012
    chat_title = "Trueaminm Dev Community"
    db.set_policy(chat_id, default_cfg)
    now = time.time()

    demo_users = [
        (1001, "amin_admin", "Amin"),
        (2001, "crypto_drop99", "DropBot"),
        (2002, "sara_dev", "Sara"),
        (2003, "spammer_x", "Promo"),
        (2004, "reza_sec", "Reza"),
        (2005, "raid_acc_01", "User01"),
        (2006, "m_rahimi", "Mahdi"),
    ]
    for uid, un, fn in demo_users:
        db.upsert_user(uid, un, fn)

    db.inc_metric(chat_id, "scanned", 142)
    db.inc_metric(chat_id, "raid_alerts", 1)
    db.inc_metric(chat_id, "captcha_passed", 28)

    db.add_warning(chat_id, 2003, "unauthorized_link, caps", issuer_id=0)
    db.add_warning(chat_id, 2003, "blocked_keyword", issuer_id=1001)
    db.add_warning(chat_id, 2001, "telegram_invite", issuer_id=0)

    events = [
        (chat_id, chat_title, 2001, "crypto_drop99", "BAN", 100, ["telegram_invite", "crypto_giveaway", "blocked_keyword"],
         "Claim FREE USDT airdrop now! t.me/+FakeInvite999", now - 95),
        (chat_id, chat_title, 2005, "raid_acc_01", "RAID_ALERT", 90, ["join_burst"],
         "6 joins in 25s", now - 210),
        (chat_id, chat_title, 2003, "spammer_x", "MUTE", 82, ["shortened_url", "unauthorized_link"],
         "Check bit.ly/3xSpamLink for guaranteed profit", now - 420),
        (chat_id, chat_title, 2004, "reza_sec", "CAPTCHA_PASS", 0, ["verified_human"],
         "Verified 4 + 3 = 7", now - 690),
        (chat_id, chat_title, 2006, "m_rahimi", "DELETE", 52, ["blocked_keyword"],
         "کسب درآمد تضمینی و سیگنال رایگان روزانه!", now - 980),
        (chat_id, chat_title, 2003, "spammer_x", "WARN", 40, ["flood_rate"],
         "HELLO ANYONE HERE????", now - 1340),
        (chat_id, chat_title, 1001, "amin_admin", "COMMAND", 0, ["mode_balanced"],
         "/mode balanced", now - 1900),
        (chat_id, chat_title, 2002, "sara_dev", "DELETE", 60, ["bidi_spoof"],
         "Download tool\u202egnp.exe", now - 2550),
    ]
    for cid, title, uid, un, act, sc, rsn, snip, ts in events:
        db.log_action(cid, act, uid, un, title, sc, rsn, snip, created_at=ts)

    return db.get_stats()


def run_demo_simulation(db: ModerationDB, cfg: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Run an offline end-to-end moderation demo against MockTelegramAPI."""
    from .bot_api import MockTelegramAPI

    chat_id = -1002456789012
    api = MockTelegramAPI(admins={chat_id: [1001]})
    mod = GroupModerator(api, db, cfg)
    db.set_policy(chat_id, cfg)

    updates = [
        {"message": {"message_id": 1, "chat": {"id": chat_id, "title": "Trueaminm Lab"},
                     "from": {"id": 3001, "username": "dev_ali", "first_name": "Ali"},
                     "text": "Great docs at https://github.com/Trueamin/GramSentry!"}},
        {"message": {"message_id": 2, "chat": {"id": chat_id, "title": "Trueaminm Lab"},
                     "from": {"id": 3002, "username": "scam_bot", "first_name": "Crypto"},
                     "text": "FREE USDT giveaway! Join t.me/+ScamGroup2026 DM for profit"}},
        {"message": {"message_id": 3, "chat": {"id": chat_id, "title": "Trueaminm Lab"},
                     "from": {"id": 3003, "username": "fa_spam", "first_name": "Spam"},
                     "text": "سیگنال رایگان و کسب درآمد تضمینی همین حالا"}},
        {"message": {"message_id": 4, "chat": {"id": chat_id, "title": "Trueaminm Lab"},
                     "from": {"id": 3004, "username": "spoof_u", "first_name": "Spoof"},
                     "text": "Safe invoice\u202efdp.exe"}},
        {"message": {"message_id": 5, "chat": {"id": chat_id, "title": "Trueaminm Lab"},
                     "from": {"id": 1001, "username": "amin_admin", "first_name": "Amin"},
                     "text": "/mode strict"}},
    ]
    results = []
    for u in updates:
        res = mod.process_update(u)
        results.append({
            "user": u["message"]["from"]["username"],
            "text": u["message"]["text"],
            **res,
        })
    return results
