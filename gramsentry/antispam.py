"""Multi-layer anti-spam, Persian/English normalization, flood & raid detector."""

from __future__ import annotations

import hashlib
import re
import threading
import time
import unicodedata
import urllib.parse
from collections import deque
from dataclasses import dataclass, field
from typing import Any, Deque, Dict, List, Optional, Tuple

_URL_RE = re.compile(r"(?:https?://|www\.)[^\s<>()]+|\b(?:t\.me|telegram\.me|bit\.ly|tinyurl\.com|is\.gd|rb\.gy)/[^\s<>()]+", re.IGNORECASE)
_INVITE_RE = re.compile(r"(?:t\.me|telegram\.me)/(?:joinchat/|\+[A-Za-z0-9_-]{6,})", re.IGNORECASE)
_MENTION_RE = re.compile(r"(?<!\w)@[A-Za-z0-9_]{4,}")
_SHORTENER_DOMAINS = {"bit.ly", "tinyurl.com", "is.gd", "rb.gy", "cutt.ly", "shorturl.at", "t.co"}
_BIDI_CONTROLS = set("\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069")
_ZW_CONTROLS = set("\u200b\u200e\u200f\ufeff")

_SCAM_PATTERNS: List[Tuple[str, re.Pattern[str], int]] = [
    ("phishing_seed_phrase", re.compile(r"\b(seed\s*phrase|recovery\s*phrase|private\s*key|12\s*words)\b", re.I), 55),
    ("crypto_giveaway", re.compile(r"\b(free\s*(?:usdt|btc|eth|crypto|ton)|double\s+your\s+\w+|guaranteed\s+(?:profit|return|roi))\b", re.I), 45),
    ("dm_promo", re.compile(r"\b(dm\s*(?:me\s*)?(?:for|to)\s*(?:profit|invest|earn|signal)|whatsapp\s*\+\d{7,})\b", re.I), 38),
    ("persian_scam", re.compile(r"(درآمد\s*تضمینی|سود\s*تضمینی|سیگنال\s*رایگان|ارز\s*رایگان|عبارت\s*بازیابی)"), 45),
]


def normalize_text(text: str) -> str:
    """Normalize English/Arabic/Persian variants (ي->ی, ك->ک, collapse spaces & ZWNJ)."""
    if not text:
        return ""
    s = (
        text.replace("\u064a", "\u06cc")
        .replace("\u0649", "\u06cc")
        .replace("\u0643", "\u06a9")
        .replace("\u200c", " ")
    )
    s = re.sub(r"\s+", " ", s).strip().lower()
    return s


def _extract_domain(raw_url: str) -> str:
    u = raw_url.strip().rstrip(".,;:!?)]}")
    if not u.lower().startswith(("http://", "https://")):
        u = "https://" + u
    try:
        host = urllib.parse.urlparse(u).hostname or ""
    except ValueError:
        return ""
    host = host.lower().strip(".")
    if host.startswith("www."):
        host = host[4:]
    return host


def _is_domain_allowed(domain: str, allowlist: List[str]) -> bool:
    if not domain:
        return False
    for pat in allowlist:
        p = pat.lower().strip().lstrip(".")
        if domain == p or domain.endswith("." + p):
            return True
    return False


def _count_emoji(text: str) -> int:
    count = 0
    for ch in text:
        cp = ord(ch)
        if (
            0x1F300 <= cp <= 0x1FAFF
            or 0x2600 <= cp <= 0x27BF
        ):
            count += 1
    return count


def _count_combining_marks(text: str) -> int:
    return sum(1 for ch in text if unicodedata.category(ch) == "Mn")


@dataclass
class ModerationDecision:
    action: str          # allow | delete | warn | mute | ban
    score: int           # 0..100 composite spam risk score
    reasons: List[str] = field(default_factory=list)
    rule_hits: List[Dict[str, Any]] = field(default_factory=list)
    raid_triggered: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "action": self.action,
            "score": self.score,
            "reasons": self.reasons,
            "rule_hits": self.rule_hits,
            "raid_triggered": self.raid_triggered,
        }


class AntiSpamEngine:
    """Stateful sliding-window anti-spam & raid detector safe for concurrent polling/API use."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._user_msgs: Dict[Tuple[int, int], Deque[float]] = {}
        self._user_hashes: Dict[Tuple[int, int], Deque[Tuple[float, str]]] = {}
        self._chat_joins: Dict[int, Deque[float]] = {}

    def reset(self) -> None:
        with self._lock:
            self._user_msgs.clear()
            self._user_hashes.clear()
            self._chat_joins.clear()

    def record_join(self, chat_id: int, policy: Dict[str, Any], now: Optional[float] = None) -> Tuple[bool, int]:
        """Track member join timestamps; return (is_raid, joins_in_window)."""
        ts = float(now if now is not None else time.time())
        win = max(5, int(policy.get("raid_window_sec", 25)))
        threshold = max(2, int(policy.get("raid_join_count", 6)))
        with self._lock:
            dq = self._chat_joins.setdefault(int(chat_id), deque())
            dq.append(ts)
            while dq and (ts - dq[0]) > win:
                dq.popleft()
            count = len(dq)
        is_raid = bool(policy.get("locks", {}).get("raid", True)) and count >= threshold
        return is_raid, count

    def inspect_message(
        self,
        chat_id: int,
        user_id: int,
        text: str,
        policy: Dict[str, Any],
        is_forwarded: bool = False,
        has_media: bool = False,
        has_sticker: bool = False,
        now: Optional[float] = None,
        stateless: bool = False,
    ) -> ModerationDecision:
        """Evaluate a Telegram message against configured locks, heuristics, and flood windows."""
        ts = float(now if now is not None else time.time())
        raw = text or ""
        norm = normalize_text(raw)
        locks = policy.get("locks", {})
        hits: List[Dict[str, Any]] = []
        score = 0

        def hit(code: str, points: int, detail: str = "") -> None:
            nonlocal score
            score += points
            hits.append({"rule": code, "points": points, "detail": detail})

        # 1. Flood / rate limit
        if not stateless:
            f_win = max(5, int(policy.get("flood_window_sec", 10)))
            f_max = max(2, int(policy.get("flood_max_msgs", 5)))
            with self._lock:
                key = (int(chat_id), int(user_id))
                dq = self._user_msgs.setdefault(key, deque())
                dq.append(ts)
                while dq and (ts - dq[0]) > f_win:
                    dq.popleft()
                if len(dq) > f_max:
                    hit("flood_rate", 40, f"{len(dq)} msgs / {f_win}s")

                # 2. Duplicate message spam
                if len(norm) >= 8:
                    d_win = max(10, int(policy.get("duplicate_window_sec", 45)))
                    digest = hashlib.sha256(norm.encode("utf-8")).hexdigest()[:16]
                    hdq = self._user_hashes.setdefault(key, deque())
                    while hdq and (ts - hdq[0][0]) > d_win:
                        hdq.popleft()
                    dup_count = sum(1 for _, h in hdq if h == digest)
                    hdq.append((ts, digest))
                    if dup_count >= 2:
                        hit("duplicate_spam", 35, f"repeated {dup_count + 1}x")

        # 3. Invite links & URLs
        if locks.get("invites", True) and _INVITE_RE.search(raw):
            hit("telegram_invite", 60, "t.me invite link")

        urls = _URL_RE.findall(raw)
        if urls:
            allowlist = policy.get("allowed_domains", [])
            blocked_domains = []
            shorteners = []
            for u in urls:
                dom = _extract_domain(u)
                if dom in _SHORTENER_DOMAINS:
                    shorteners.append(dom)
                if not _is_domain_allowed(dom, allowlist):
                    blocked_domains.append(dom or u[:32])
            if shorteners:
                hit("shortened_url", 30, ", ".join(sorted(set(shorteners))))
            if locks.get("links", True) and blocked_domains:
                hit("unauthorized_link", 50, ", ".join(sorted(set(blocked_domains))[:3]))

        # 4. Mass mentions
        mentions = _MENTION_RE.findall(raw)
        max_m = max(2, int(policy.get("max_mentions", 4)))
        if len(mentions) > max_m:
            hit("mass_mentions", 35, f"{len(mentions)} mentions")

        # 5. Content locks
        if locks.get("forwards", False) and is_forwarded:
            hit("forwarded_locked", 50, "forwarded message")
        if locks.get("media", False) and has_media:
            hit("media_locked", 50, "media attachment")
        if locks.get("stickers", False) and has_sticker:
            hit("stickers_locked", 50, "sticker")

        # 6. Caps lock abuse (Latin letters only)
        if locks.get("caps", True):
            letters = [ch for ch in raw if ch.isascii() and ch.isalpha()]
            min_len = max(6, int(policy.get("caps_min_len", 16)))
            if len(letters) >= min_len:
                ratio = sum(1 for ch in letters if ch.isupper()) / len(letters)
                if ratio >= float(policy.get("caps_ratio", 0.78)):
                    hit("excessive_caps", 25, f"{int(ratio * 100)}% uppercase")

        # 7. Emoji spam
        if locks.get("emoji_spam", True):
            e_cnt = _count_emoji(raw)
            e_max = max(3, int(policy.get("emoji_max", 10)))
            if e_cnt > e_max:
                hit("emoji_spam", 25, f"{e_cnt} emojis")

        # 8. Unicode bidi spoofing / zalgo combining mark abuse / zero-width flood
        if locks.get("zalgo", True):
            if any(ch in _BIDI_CONTROLS for ch in raw):
                hit("bidi_spoof", 60, "unicode bidi override")
            comb = _count_combining_marks(raw)
            zw = sum(1 for ch in raw if ch in _ZW_CONTROLS)
            if comb >= 12 or (len(raw) >= 10 and comb / max(1, len(raw)) > 0.35):
                hit("zalgo_text", 40, f"{comb} combining marks")
            if zw >= 8:
                hit("zero_width_spam", 35, f"{zw} hidden chars")

        # 9. Built-in scam & phishing heuristics (EN + FA)
        for code, pat, pts in _SCAM_PATTERNS:
            if pat.search(norm):
                hit(code, pts, "heuristic match")

        # 10. Custom blocklist (normalized EN + FA)
        for word in policy.get("blocked_words", []):
            nw = normalize_text(word)
            if nw and nw in norm:
                hit("blocked_keyword", 52, word[:32])
                break  # Cap single blocklist hit so one typo doesn't auto-ban unless paired

        final_score = min(100, score)
        ban_th = int(policy.get("ban_threshold", 100))
        mute_th = int(policy.get("mute_threshold", 75))
        del_th = int(policy.get("delete_threshold", 50))
        warn_th = int(policy.get("warn_threshold", 35))

        if final_score >= ban_th:
            action = "ban"
        elif final_score >= mute_th:
            action = "mute"
        elif final_score >= del_th:
            action = "delete"
        elif final_score >= warn_th:
            action = "warn"
        else:
            action = "allow"

        return ModerationDecision(
            action=action,
            score=final_score,
            reasons=[h["rule"] for h in hits],
            rule_hits=hits,
        )
