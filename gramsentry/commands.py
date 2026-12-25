"""Admin & member slash-command dispatcher for GramSentry (bilingual EN/FA)."""

from __future__ import annotations

import time
from typing import Any, Callable, Dict, List, Optional, Tuple

from .config import DEFAULT_LOCKS, PRESETS, apply_preset, parse_duration_minutes
from .database import ModerationDB

BOT_COMMANDS_MENU: List[Dict[str, str]] = [
    {"command": "help", "description": "Show moderation commands"},
    {"command": "rules", "description": "Display group rules"},
    {"command": "warn", "description": "Warn a user (reply or @user)"},
    {"command": "warns", "description": "Check user warning count"},
    {"command": "unwarn", "description": "Remove warning(s) from a user"},
    {"command": "mute", "description": "Mute user (e.g. /mute 30m)"},
    {"command": "unmute", "description": "Restore messaging rights"},
    {"command": "kick", "description": "Kick user (allow rejoin)"},
    {"command": "ban", "description": "Ban user from group"},
    {"command": "unban", "description": "Unban user by ID or @user"},
    {"command": "lock", "description": "Lock links, invites, forwards, caps, etc."},
    {"command": "unlock", "description": "Unlock a content rule"},
    {"command": "mode", "description": "Preset: strict, balanced, relaxed"},
    {"command": "filters", "description": "Show active locks & blocklist"},
    {"command": "blockword", "description": "Add word/phrase to blocklist"},
    {"command": "unblockword", "description": "Remove word/phrase from blocklist"},
    {"command": "allowdomain", "description": "Whitelist domain for links"},
    {"command": "lang", "description": "Switch language: en or fa"},
    {"command": "stats", "description": "Moderation summary & counters"},
]

ADMIN_COMMANDS = {
    "warn", "unwarn", "mute", "unmute", "ban", "unban", "kick", "del",
    "lock", "unlock", "blockword", "unblockword", "allowdomain",
    "welcome", "captcha", "lang", "setrules", "mode", "stats", "audit",
}

LOCK_ALIASES = {
    "link": "links", "links": "links",
    "invite": "invites", "invites": "invites",
    "forward": "forwards", "forwards": "forwards",
    "media": "media",
    "sticker": "stickers", "stickers": "stickers",
    "cap": "caps", "caps": "caps",
    "emoji": "emoji_spam", "emoji_spam": "emoji_spam",
    "raid": "raid",
    "captcha": "captcha",
    "zalgo": "zalgo",
}

HELP_EN = (
    "GramSentry — Group Moderation Commands\n"
    "Member:\n"
    "  /rules · /warns · /filters · /help\n"
    "Admin (reply or pass @user / ID):\n"
    "  /warn [reason] · /unwarn [all] · /mute [10m|2h|1d] · /unmute\n"
    "  /kick · /ban [reason] · /unban · /del\n"
    "Policy & Anti-Spam:\n"
    "  /mode strict|balanced|relaxed\n"
    "  /lock|/unlock <links|invites|forwards|media|stickers|caps|emoji|raid|captcha|zalgo>\n"
    "  /blockword <phrase> · /unblockword <phrase> · /allowdomain <domain>\n"
    "  /welcome <text> · /captcha on|off · /setrules <text> · /lang en|fa\n"
    "  /stats · /audit"
)

HELP_FA = (
    "GramSentry — راهنمای دستورات مدیریت گروه\n"
    "اعضا:\n"
    "  /rules · /warns · /filters · /help\n"
    "مدیران (با ریپلای یا @user / آی‌دی):\n"
    "  /warn [دلیل] · /unwarn [all] · /mute [10m|2h|1d] · /unmute\n"
    "  /kick · /ban [دلیل] · /unban · /del\n"
    "سیاست و ضد اسپم:\n"
    "  /mode strict|balanced|relaxed\n"
    "  /lock|/unlock <links|invites|forwards|media|stickers|caps|emoji|raid|captcha|zalgo>\n"
    "  /blockword <عبارت> · /unblockword <عبارت> · /allowdomain <دامنه>\n"
    "  /welcome <متن> · /captcha on|off · /setrules <متن> · /lang en|fa\n"
    "  /stats · /audit"
)


def parse_command(text: str) -> Optional[Tuple[str, str]]:
    s = (text or "").strip()
    if not s.startswith("/"):
        return None
    parts = s.split(None, 1)
    head = parts[0][1:]
    if "@" in head:
        head = head.split("@", 1)[0]
    cmd = head.lower().strip()
    if not cmd:
        return None
    arg = parts[1].strip() if len(parts) > 1 else ""
    return cmd, arg


def resolve_target(message: Dict[str, Any], arg: str, db: ModerationDB) -> Tuple[Optional[int], str, str]:
    """Return (target_user_id, target_label, remaining_arg_text)."""
    reply = message.get("reply_to_message")
    if isinstance(reply, dict) and isinstance(reply.get("from"), dict):
        u = reply["from"]
        label = "@" + u["username"] if u.get("username") else u.get("first_name") or str(u["id"])
        return int(u["id"]), label, arg.strip()

    tokens = arg.split(None, 1)
    if tokens:
        first = tokens[0]
        rest = tokens[1].strip() if len(tokens) > 1 else ""
        if first.startswith("@"):
            found = db.find_user_by_username(first)
            if found:
                return int(found["user_id"]), "@" + found["username"], rest
        elif first.isdigit():
            return int(first), first, rest
    return None, "", arg.strip()


def handle_command(
    cmd: str,
    arg: str,
    message: Dict[str, Any],
    api: Any,
    db: ModerationDB,
    policy: Dict[str, Any],
    is_admin_fn: Callable[[int, int, Dict[str, Any]], bool],
    safe_call_fn: Callable[..., Any],
) -> Optional[str]:
    """Execute a parsed slash command and return the reply string sent (if any)."""
    chat = message.get("chat", {})
    chat_id = int(chat.get("id", 0))
    chat_title = str(chat.get("title") or chat_id)
    msg_id = int(message.get("message_id", 0))
    sender = message.get("from", {}) or {}
    sender_id = int(sender.get("id", 0))
    lang = policy.get("lang", "en")
    fa = lang == "fa"

    def reply(txt: str) -> str:
        safe_call_fn(api.send_message, chat_id, txt, reply_to_message_id=msg_id)
        return txt

    if cmd in ("start", "help"):
        return reply(HELP_FA if fa else HELP_EN)

    if cmd == "rules":
        rules = policy.get("rules_fa" if fa else "rules_en", "")
        return reply(rules or ("قانونی ثبت نشده است." if fa else "No rules configured yet."))

    if cmd == "filters":
        active_locks = [k for k, v in policy.get("locks", {}).items() if v]
        bw_cnt = len(policy.get("blocked_words", []))
        ad_list = ", ".join(policy.get("allowed_domains", [])) or "-"
        if fa:
            return reply(
                f"وضعیت فعلی ({policy.get('mode', 'balanced')})\n"
                f"قفل‌های فعال: {', '.join(active_locks) or 'هیچ'}\n"
                f"کلمات مسدود: {bw_cnt}\n"
                f"دامنه‌های مجاز: {ad_list}\n"
                f"حداکثر اخطار: {policy.get('max_warns', 3)}"
            )
        return reply(
            f"Active Policy ({policy.get('mode', 'balanced')})\n"
            f"Locks: {', '.join(active_locks) or 'none'}\n"
            f"Blocked words: {bw_cnt}\n"
            f"Allowed domains: {ad_list}\n"
            f"Max warns: {policy.get('max_warns', 3)}"
        )

    if cmd == "warns":
        tid, label, _ = resolve_target(message, arg, db)
        if tid is None:
            tid = sender_id
            label = "@" + sender["username"] if sender.get("username") else str(sender_id)
        cnt = db.get_warning_count(chat_id, tid)
        mx = policy.get("max_warns", 3)
        return reply(
            f"اخطارهای {label}: {cnt}/{mx}" if fa else f"Warnings for {label}: {cnt}/{mx}"
        )

    # Strict admin authorization gate
    if cmd in ADMIN_COMMANDS:
        if not is_admin_fn(chat_id, sender_id, message):
            db.log_action(
                chat_id=chat_id, chat_title=chat_title, user_id=sender_id,
                username=sender.get("username", ""), action="DENIED",
                reasons=["unauthorized_command"], snippet=f"/{cmd}",
            )
            return reply("این دستور فقط برای مدیران گروه مجاز است." if fa else "Admin permission required for this command.")

    if cmd == "del":
        r = message.get("reply_to_message")
        if isinstance(r, dict) and r.get("message_id"):
            safe_call_fn(api.delete_message, chat_id, int(r["message_id"]))
            safe_call_fn(api.delete_message, chat_id, msg_id)
            db.log_action(chat_id=chat_id, chat_title=chat_title, user_id=sender_id,
                          username=sender.get("username", ""), action="DELETE",
                          reasons=["admin_del"], snippet=str(r.get("text", ""))[:120])
            return "deleted"
        return reply("روی پیام موردنظر ریپلای کنید." if fa else "Reply to the message you want to delete.")

    if cmd in ("warn", "unwarn", "mute", "unmute", "ban", "unban", "kick"):
        tid, label, rest = resolve_target(message, arg, db)
        if tid is None:
            return reply("روی پیام کاربر ریپلای کنید یا @username / آی‌دی وارد کنید." if fa else "Reply to a user or provide @username / user_id.")
        if tid == getattr(api, "bot_id", -1):
            return reply("امکان اعمال دستور روی خود ربات وجود ندارد." if fa else "Cannot moderate the bot itself.")

        if cmd == "warn":
            if is_admin_fn(chat_id, tid, {}):
                return reply("مدیران گروه قابل اخطار نیستند." if fa else "Cannot warn a group administrator.")
            reason = rest or ("نقض قوانین گروه" if fa else "Rule violation")
            cnt = db.add_warning(chat_id, tid, reason, issuer_id=sender_id)
            mx = int(policy.get("max_warns", 3))
            db.log_action(chat_id=chat_id, chat_title=chat_title, user_id=tid, username=label,
                          action="WARN", reasons=["admin_warn"], snippet=reason)
            if cnt >= mx:
                until = int(time.time()) + int(policy.get("mute_minutes", 30)) * 60
                safe_call_fn(api.restrict_member, chat_id, tid, False, until)
                db.clear_warnings(chat_id, tid)
                db.log_action(chat_id=chat_id, chat_title=chat_title, user_id=tid, username=label,
                              action="MUTE", reasons=["max_warns_reached"], snippet=f"auto-mute {policy.get('mute_minutes', 30)}m")
                return reply(
                    f"{label} به سقف اخطار ({cnt}/{mx}) رسید و به مدت {policy.get('mute_minutes', 30)} دقیقه بی‌صدا شد."
                    if fa else
                    f"{label} reached {cnt}/{mx} warnings and was muted for {policy.get('mute_minutes', 30)}m."
                )
            return reply(
                f"اخطار ({cnt}/{mx}) برای {label} ثبت شد. دلیل: {reason}"
                if fa else
                f"Warned {label} ({cnt}/{mx}). Reason: {reason}"
            )

        if cmd == "unwarn":
            rem = db.clear_warnings(chat_id, tid, only_one=(rest.lower() != "all"))
            db.log_action(chat_id=chat_id, chat_title=chat_title, user_id=tid, username=label,
                          action="COMMAND", reasons=["unwarn"], snippet=f"remaining={rem}")
            return reply(
                f"اخطار {label} پاک شد. باقیمانده: {rem}" if fa else f"Cleared warning for {label}. Remaining: {rem}"
            )

        if cmd == "mute":
            if is_admin_fn(chat_id, tid, {}):
                return reply("مدیران گروه قابل بی‌صداکردن نیستند." if fa else "Cannot mute a group administrator.")
            mins = parse_duration_minutes(rest.split()[0] if rest else "", default_minutes=int(policy.get("mute_minutes", 30)))
            until = int(time.time()) + mins * 60
            safe_call_fn(api.restrict_member, chat_id, tid, False, until)
            db.log_action(chat_id=chat_id, chat_title=chat_title, user_id=tid, username=label,
                          action="MUTE", reasons=["admin_mute"], snippet=f"{mins}m")
            return reply(
                f"{label} به مدت {mins} دقیقه بی‌صدا شد." if fa else f"Muted {label} for {mins}m."
            )

        if cmd == "unmute":
            safe_call_fn(api.restrict_member, chat_id, tid, True, 0)
            db.log_action(chat_id=chat_id, chat_title=chat_title, user_id=tid, username=label,
                          action="UNMUTE", reasons=["admin_unmute"])
            return reply(f"محدودیت {label} برداشته شد." if fa else f"Unmuted {label}.")

        if cmd == "kick":
            if is_admin_fn(chat_id, tid, {}):
                return reply("مدیران گروه قابل اخراج نیستند." if fa else "Cannot kick a group administrator.")
            safe_call_fn(api.kick_member, chat_id, tid)
            db.log_action(chat_id=chat_id, chat_title=chat_title, user_id=tid, username=label,
                          action="KICK", reasons=["admin_kick"], snippet=rest)
            return reply(f"{label} از گروه اخراج شد." if fa else f"Kicked {label} from the group.")

        if cmd == "ban":
            if is_admin_fn(chat_id, tid, {}):
                return reply("مدیران گروه قابل مسدودسازی نیستند." if fa else "Cannot ban a group administrator.")
            safe_call_fn(api.ban_member, chat_id, tid, 0, True)
            db.log_action(chat_id=chat_id, chat_title=chat_title, user_id=tid, username=label,
                          action="BAN", reasons=["admin_ban"], snippet=rest)
            return reply(f"{label} از گروه مسدود (Ban) شد." if fa else f"Banned {label} from the group.")

        if cmd == "unban":
            safe_call_fn(api.unban_member, chat_id, tid)
            db.log_action(chat_id=chat_id, chat_title=chat_title, user_id=tid, username=label,
                          action="UNBAN", reasons=["admin_unban"])
            return reply(f"مسدودیت {label} لغو شد." if fa else f"Unbanned {label}.")

    if cmd in ("lock", "unlock"):
        key = LOCK_ALIASES.get(arg.lower().strip())
        if not key or key not in DEFAULT_LOCKS:
            return reply(
                f"مورد نامعتبر. گزینه‌ها: {', '.join(DEFAULT_LOCKS)}"
                if fa else
                f"Invalid rule. Options: {', '.join(DEFAULT_LOCKS)}"
            )
        policy["locks"][key] = (cmd == "lock")
        db.set_policy(chat_id, policy)
        db.log_action(chat_id=chat_id, chat_title=chat_title, user_id=sender_id,
                      username=sender.get("username", ""), action="COMMAND",
                      reasons=[f"{cmd}_{key}"])
        if fa:
            return reply(f"قفل «{key}» {'فعال' if cmd == 'lock' else 'غیرفعال'} شد.")
        return reply(f"Rule '{key}' is now {'LOCKED' if cmd == 'lock' else 'UNLOCKED'}.")

    if cmd == "mode":
        name = arg.lower().strip()
        if name not in PRESETS:
            return reply(f"حالت‌های مجاز: {', '.join(PRESETS)}" if fa else f"Modes: {', '.join(PRESETS)}")
        updated = apply_preset(policy, name)
        db.set_policy(chat_id, updated)
        db.log_action(chat_id=chat_id, chat_title=chat_title, user_id=sender_id,
                      username=sender.get("username", ""), action="COMMAND", reasons=[f"mode_{name}"])
        return reply(f"حالت ضداسپم روی «{name}» تنظیم شد." if fa else f"Anti-spam mode set to '{name}'.")

    if cmd == "blockword":
        word = arg.strip().lower()
        if not word:
            return reply("عبارت موردنظر را وارد کنید." if fa else "Usage: /blockword <phrase>")
        if word not in policy["blocked_words"]:
            policy["blocked_words"].append(word)
            db.set_policy(chat_id, policy)
        return reply(f"«{word}» به لیست سیاه اضافه شد." if fa else f"Added '{word}' to blocklist.")

    if cmd == "unblockword":
        word = arg.strip().lower()
        policy["blocked_words"] = [w for w in policy["blocked_words"] if w.lower() != word]
        db.set_policy(chat_id, policy)
        return reply(f"«{word}» از لیست سیاه حذف شد." if fa else f"Removed '{word}' from blocklist.")

    if cmd == "allowdomain":
        dom = arg.strip().lower().removeprefix("https://").removeprefix("http://").removeprefix("www.").split("/")[0]
        if not dom:
            return reply("دامنه معتبر وارد کنید." if fa else "Usage: /allowdomain example.com")
        if dom not in policy["allowed_domains"]:
            policy["allowed_domains"].append(dom)
            db.set_policy(chat_id, policy)
        return reply(f"دامنه «{dom}» مجاز شد." if fa else f"Domain '{dom}' added to allowlist.")

    if cmd == "captcha":
        val = arg.lower().strip()
        if val not in ("on", "off"):
            return reply("Usage: /captcha on|off")
        policy["locks"]["captcha"] = (val == "on")
        db.set_policy(chat_id, policy)
        return reply(f"کپچای ورود {'فعال' if val == 'on' else 'غیرفعال'} شد." if fa else f"Join captcha turned {val.upper()}.")

    if cmd == "welcome":
        if not arg.strip():
            return reply("متن خوش‌آمدگویی را وارد کنید ({name}, {group})." if fa else "Usage: /welcome <text with {name} and {group}>")
        policy["welcome_fa" if fa else "welcome_en"] = arg.strip()
        db.set_policy(chat_id, policy)
        return reply("پیام خوش‌آمدگویی ذخیره شد." if fa else "Welcome message updated.")

    if cmd == "setrules":
        if not arg.strip():
            return reply("متن قوانین را وارد کنید." if fa else "Usage: /setrules <text>")
        policy["rules_fa" if fa else "rules_en"] = arg.strip()
        db.set_policy(chat_id, policy)
        return reply("قوانین گروه به‌روزرسانی شد." if fa else "Group rules updated.")

    if cmd == "lang":
        ln = arg.lower().strip()
        if ln not in ("en", "fa"):
            return reply("Usage: /lang en|fa")
        policy["lang"] = ln
        db.set_policy(chat_id, policy)
        return reply("زبان ربات روی فارسی تنظیم شد." if ln == "fa" else "Bot language switched to English.")

    if cmd == "stats":
        st = db.get_stats(chat_id)
        if fa:
            return reply(
                f"آمار مدیریت گروه\n"
                f"پیام‌های بررسی‌شده: {st['scanned']}\n"
                f"موارد مسدود/مدیریت‌شده: {st['flagged']} ({st['block_rate']}%)\n"
                f"اخطارهای فعال: {st['active_warnings']} | کپچاهای در انتظار: {st['pending_captchas']}\n"
                f"هشدارهای Raid: {st['raid_alerts']} | کپچاهای موفق: {st['captcha_passed']}"
            )
        return reply(
            f"Moderation Stats\n"
            f"Scanned: {st['scanned']}\n"
            f"Actions taken: {st['flagged']} ({st['block_rate']}%)\n"
            f"Active warnings: {st['active_warnings']} | Pending captchas: {st['pending_captchas']}\n"
            f"Raid alerts: {st['raid_alerts']} | Captchas passed: {st['captcha_passed']}"
        )

    if cmd == "audit":
        rows = db.get_logs(limit=6, chat_id=chat_id)
        if not rows:
            return reply("هنوز رویدادی ثبت نشده." if fa else "No moderation events logged yet.")
        lines = ["آخرین رویدادها:" if fa else "Recent moderation actions:"]
        for r in rows:
            rs = ",".join(r["reasons"][:2])
            lines.append(f"• {r['action']} | {r['username'] or r['user_id']} | score={r['risk_score']} | {rs}")
        return reply("\n".join(lines))

    return None
