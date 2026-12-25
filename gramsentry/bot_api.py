"""Zero-dependency Telegram Bot API client over stdlib urllib + MockTelegramAPI for testing/demos."""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional


class BotAPIError(RuntimeError):
    """Raised when a Telegram Bot API call fails (token is always redacted)."""


class TelegramBotAPI:
    """Lightweight HTTP wrapper for Telegram Bot API using only Python stdlib."""

    def __init__(
        self,
        token: str,
        api_base: str = "https://api.telegram.org",
        timeout: int = 35,
        max_retries: int = 2,
    ) -> None:
        tok = (token or "").strip()
        if not tok or ":" not in tok:
            raise ValueError("Invalid Telegram bot token format. Expected '<id>:<secret>'.")
        self._token = tok
        self._base = api_base.rstrip("/")
        self.timeout = max(5, int(timeout))
        self.max_retries = max(0, int(max_retries))

    def _redact(self, text: str) -> str:
        return str(text).replace(self._token, "[REDACTED_TOKEN]")

    def call(self, method: str, params: Optional[Dict[str, Any]] = None) -> Any:
        url = f"{self._base}/bot{self._token}/{method}"
        body = json.dumps(params or {}, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=body,
            headers={"Content-Type": "application/json; charset=utf-8"},
            method="POST",
        )
        attempt = 0
        while True:
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    payload = json.loads(resp.read().decode("utf-8"))
                if not payload.get("ok"):
                    desc = payload.get("description") or "Telegram API returned ok=false"
                    raise BotAPIError(f"{method} failed: {self._redact(desc)}")
                return payload.get("result")
            except urllib.error.HTTPError as exc:
                raw = exc.read().decode("utf-8", errors="replace")
                if exc.code == 429 and attempt < self.max_retries:
                    retry_after = 2
                    try:
                        parsed = json.loads(raw)
                        retry_after = int(parsed.get("parameters", {}).get("retry_after", 2))
                    except (ValueError, json.JSONDecodeError):
                        pass
                    attempt += 1
                    time.sleep(max(1, min(30, retry_after)))
                    continue
                raise BotAPIError(f"{method} HTTP {exc.code}: {self._redact(raw[:220])}") from None
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                if attempt < self.max_retries:
                    attempt += 1
                    time.sleep(1.5)
                    continue
                raise BotAPIError(f"{method} network error: {self._redact(str(exc))}") from None

    def get_me(self) -> Dict[str, Any]:
        return self.call("getMe")

    def get_updates(self, offset: int = 0, timeout: int = 20) -> List[Dict[str, Any]]:
        res = self.call("getUpdates", {
            "offset": int(offset),
            "timeout": int(timeout),
            "allowed_updates": ["message", "edited_message", "callback_query"],
        })
        return res if isinstance(res, list) else []

    def send_message(
        self,
        chat_id: int,
        text: str,
        reply_to_message_id: Optional[int] = None,
        reply_markup: Optional[Dict[str, Any]] = None,
        parse_mode: Optional[str] = None,
    ) -> Dict[str, Any]:
        params: Dict[str, Any] = {
            "chat_id": int(chat_id),
            "text": text,
            "disable_web_page_preview": True,
        }
        if reply_to_message_id is not None:
            params["reply_to_message_id"] = int(reply_to_message_id)
        if reply_markup is not None:
            params["reply_markup"] = reply_markup
        if parse_mode:
            params["parse_mode"] = parse_mode
        return self.call("sendMessage", params)

    def delete_message(self, chat_id: int, message_id: int) -> bool:
        return bool(self.call("deleteMessage", {"chat_id": int(chat_id), "message_id": int(message_id)}))

    def restrict_member(
        self,
        chat_id: int,
        user_id: int,
        can_send: bool,
        until_date: int = 0,
    ) -> bool:
        perms = {
            "can_send_messages": can_send,
            "can_send_audios": can_send,
            "can_send_documents": can_send,
            "can_send_photos": can_send,
            "can_send_videos": can_send,
            "can_send_video_notes": can_send,
            "can_send_voice_notes": can_send,
            "can_send_polls": can_send,
            "can_send_other_messages": can_send,
            "can_add_web_page_previews": can_send,
            "can_invite_users": can_send,
        }
        params: Dict[str, Any] = {
            "chat_id": int(chat_id),
            "user_id": int(user_id),
            "permissions": perms,
        }
        if until_date > 0:
            params["until_date"] = int(until_date)
        return bool(self.call("restrictChatMember", params))

    def ban_member(self, chat_id: int, user_id: int, until_date: int = 0, revoke_messages: bool = False) -> bool:
        params: Dict[str, Any] = {
            "chat_id": int(chat_id),
            "user_id": int(user_id),
            "revoke_messages": bool(revoke_messages),
        }
        if until_date > 0:
            params["until_date"] = int(until_date)
        return bool(self.call("banChatMember", params))

    def unban_member(self, chat_id: int, user_id: int) -> bool:
        return bool(self.call("unbanChatMember", {
            "chat_id": int(chat_id),
            "user_id": int(user_id),
            "only_if_banned": True,
        }))

    def kick_member(self, chat_id: int, user_id: int) -> bool:
        self.ban_member(chat_id, user_id, revoke_messages=False)
        return self.unban_member(chat_id, user_id)

    def get_chat_administrators(self, chat_id: int) -> List[Dict[str, Any]]:
        res = self.call("getChatAdministrators", {"chat_id": int(chat_id)})
        return res if isinstance(res, list) else []

    def answer_callback_query(self, callback_query_id: str, text: str = "", show_alert: bool = False) -> bool:
        return bool(self.call("answerCallbackQuery", {
            "callback_query_id": callback_query_id,
            "text": text[:190],
            "show_alert": bool(show_alert),
        }))

    def set_my_commands(self, commands: List[Dict[str, str]]) -> bool:
        return bool(self.call("setMyCommands", {"commands": commands}))


class MockTelegramAPI:
    """In-memory Telegram Bot API stand-in used by tests and offline --demo simulations."""

    def __init__(self, bot_id: int = 999000111, admins: Optional[Dict[int, List[int]]] = None) -> None:
        self.bot_id = bot_id
        self.admins: Dict[int, List[int]] = admins or {}
        self.actions: List[Dict[str, Any]] = []
        self._msg_seq = 100
        self.fail_on: set[str] = set()

    def _record(self, kind: str, **data: Any) -> Dict[str, Any]:
        if kind in self.fail_on:
            raise BotAPIError(f"{kind} simulated permission error: not enough rights")
        ev = {"call": kind, **data}
        self.actions.append(ev)
        return ev

    def get_me(self) -> Dict[str, Any]:
        return {"id": self.bot_id, "is_bot": True, "username": "GramSentryBot", "first_name": "GramSentry"}

    def get_updates(self, offset: int = 0, timeout: int = 20) -> List[Dict[str, Any]]:
        return []

    def send_message(
        self,
        chat_id: int,
        text: str,
        reply_to_message_id: Optional[int] = None,
        reply_markup: Optional[Dict[str, Any]] = None,
        parse_mode: Optional[str] = None,
    ) -> Dict[str, Any]:
        self._msg_seq += 1
        self._record(
            "sendMessage",
            chat_id=chat_id,
            text=text,
            reply_to_message_id=reply_to_message_id,
            reply_markup=reply_markup,
        )
        return {"message_id": self._msg_seq, "chat": {"id": chat_id}, "text": text}

    def delete_message(self, chat_id: int, message_id: int) -> bool:
        self._record("deleteMessage", chat_id=chat_id, message_id=message_id)
        return True

    def restrict_member(self, chat_id: int, user_id: int, can_send: bool, until_date: int = 0) -> bool:
        self._record("restrictChatMember", chat_id=chat_id, user_id=user_id, can_send=can_send, until_date=until_date)
        return True

    def ban_member(self, chat_id: int, user_id: int, until_date: int = 0, revoke_messages: bool = False) -> bool:
        self._record("banChatMember", chat_id=chat_id, user_id=user_id, until_date=until_date, revoke_messages=revoke_messages)
        return True

    def unban_member(self, chat_id: int, user_id: int) -> bool:
        self._record("unbanChatMember", chat_id=chat_id, user_id=user_id)
        return True

    def kick_member(self, chat_id: int, user_id: int) -> bool:
        self._record("kickMember", chat_id=chat_id, user_id=user_id)
        return True

    def get_chat_administrators(self, chat_id: int) -> List[Dict[str, Any]]:
        ids = self.admins.get(int(chat_id), [])
        return [{"user": {"id": uid, "is_bot": False}, "status": "administrator"} for uid in ids]

    def answer_callback_query(self, callback_query_id: str, text: str = "", show_alert: bool = False) -> bool:
        self._record("answerCallbackQuery", callback_query_id=callback_query_id, text=text, show_alert=show_alert)
        return True

    def set_my_commands(self, commands: List[Dict[str, str]]) -> bool:
        self._record("setMyCommands", commands=commands)
        return True
