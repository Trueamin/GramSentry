"""Configuration model, presets, validation, and atomic JSON persistence for GramSentry."""

from __future__ import annotations

import copy
import json
import os
import tempfile
from typing import Any, Dict, List

DEFAULT_LOCKS: Dict[str, bool] = {
    "links": True,
    "invites": True,
    "forwards": False,
    "media": False,
    "stickers": False,
    "caps": True,
    "emoji_spam": True,
    "raid": True,
    "captcha": True,
    "zalgo": True,
}

DEFAULT_BLOCKED_WORDS: List[str] = [
    "free crypto",
    "free usdt",
    "airdrop claim",
    "seed phrase",
    "guaranteed profit",
    "dm for profit",
    "double your money",
    "verify wallet",
    "کسب درآمد تضمینی",
    "سیگنال رایگان",
    "برداشت آنی رایگان",
]

DEFAULT_ALLOWED_DOMAINS: List[str] = [
    "github.com",
    "wikipedia.org",
    "docs.python.org",
]

PRESETS: Dict[str, Dict[str, Any]] = {
    "strict": {
        "warn_threshold": 30,
        "delete_threshold": 45,
        "mute_threshold": 70,
        "ban_threshold": 95,
        "max_warns": 2,
        "mute_minutes": 120,
        "flood_max_msgs": 4,
        "flood_window_sec": 10,
        "raid_join_count": 5,
        "raid_window_sec": 20,
        "locks": {
            "links": True, "invites": True, "forwards": True, "media": False,
            "stickers": True, "caps": True, "emoji_spam": True, "raid": True,
            "captcha": True, "zalgo": True,
        },
    },
    "balanced": {
        "warn_threshold": 35,
        "delete_threshold": 50,
        "mute_threshold": 75,
        "ban_threshold": 100,
        "max_warns": 3,
        "mute_minutes": 30,
        "flood_max_msgs": 5,
        "flood_window_sec": 10,
        "raid_join_count": 6,
        "raid_window_sec": 25,
        "locks": dict(DEFAULT_LOCKS),
    },
    "relaxed": {
        "warn_threshold": 50,
        "delete_threshold": 65,
        "mute_threshold": 85,
        "ban_threshold": 100,
        "max_warns": 5,
        "mute_minutes": 15,
        "flood_max_msgs": 8,
        "flood_window_sec": 10,
        "raid_join_count": 10,
        "raid_window_sec": 30,
        "locks": {
            "links": False, "invites": True, "forwards": False, "media": False,
            "stickers": False, "caps": False, "emoji_spam": True, "raid": True,
            "captcha": False, "zalgo": True,
        },
    },
}

DEFAULT_CONFIG: Dict[str, Any] = {
    "mode": "balanced",
    "lang": "en",
    "db_path": "gramsentry.db",
    "dashboard_host": "127.0.0.1",
    "dashboard_port": 8780,
    "poll_timeout": 20,
    "captcha_timeout_sec": 120,
    "duplicate_window_sec": 45,
    "warn_threshold": 35,
    "delete_threshold": 50,
    "mute_threshold": 75,
    "ban_threshold": 100,
    "max_warns": 3,
    "mute_minutes": 30,
    "flood_max_msgs": 5,
    "flood_window_sec": 10,
    "raid_join_count": 6,
    "raid_window_sec": 25,
    "caps_min_len": 16,
    "caps_ratio": 0.78,
    "emoji_max": 10,
    "max_mentions": 4,
    "admin_ids": [],
    "welcome_en": "Welcome, {name}! You joined {group}. Please tap the matching number below to verify you are human.",
    "welcome_fa": "خوش آمدید {name}! به گروه {group} پیوستید. برای تأیید هویت انسانی، عدد صحیح زیر را انتخاب کنید.",
    "rules_en": "1. Be respectful.\n2. No spam, phishing, or unsolicited invites.\n3. Follow admin instructions.",
    "rules_fa": "۱. احترام به اعضا الزامی است.\n۲. ارسال اسپم، فیشینگ و لینک دعوت ممنوع است.\n۳. قوانین مدیران گروه را رعایت کنید.",
    "locks": dict(DEFAULT_LOCKS),
    "blocked_words": list(DEFAULT_BLOCKED_WORDS),
    "allowed_domains": list(DEFAULT_ALLOWED_DOMAINS),
}


def default_config() -> Dict[str, Any]:
    return copy.deepcopy(DEFAULT_CONFIG)


def apply_preset(cfg: Dict[str, Any], preset_name: str) -> Dict[str, Any]:
    name = (preset_name or "").strip().lower()
    if name not in PRESETS:
        raise ValueError(f"Unknown preset '{preset_name}'. Choose from: {', '.join(PRESETS)}.")
    updated = copy.deepcopy(cfg)
    p = PRESETS[name]
    for k, v in p.items():
        if k == "locks":
            updated["locks"] = dict(v)
        else:
            updated[k] = v
    updated["mode"] = name
    return updated


def validate_policy(policy: Dict[str, Any]) -> Dict[str, Any]:
    """Clamp and sanitize a policy dict merged on top of DEFAULT_CONFIG."""
    out = default_config()
    for k, v in (policy or {}).items():
        if k == "locks" and isinstance(v, dict):
            for lk in DEFAULT_LOCKS:
                if lk in v:
                    out["locks"][lk] = bool(v[lk])
        elif k in ("blocked_words", "allowed_domains") and isinstance(v, list):
            cleaned = []
            seen = set()
            for item in v:
                s = str(item or "").strip().lower()
                if s and s not in seen:
                    seen.add(s)
                    cleaned.append(s[:80])
            out[k] = cleaned[:300]
        elif k == "admin_ids" and isinstance(v, list):
            out["admin_ids"] = [int(x) for x in v if str(x).lstrip("-").isdigit()]
        elif k == "lang":
            out["lang"] = "fa" if str(v).lower() == "fa" else "en"
        elif k == "mode":
            m = str(v).lower()
            out["mode"] = m if m in PRESETS else "custom"
        elif k in (
            "warn_threshold", "delete_threshold", "mute_threshold", "ban_threshold",
        ):
            out[k] = max(5, min(100, int(v)))
        elif k == "max_warns":
            out[k] = max(1, min(10, int(v)))
        elif k == "mute_minutes":
            out[k] = max(1, min(43200, int(v)))
        elif k in ("flood_max_msgs", "raid_join_count", "emoji_max", "max_mentions", "caps_min_len"):
            out[k] = max(2, min(100, int(v)))
        elif k in ("flood_window_sec", "raid_window_sec", "duplicate_window_sec", "captcha_timeout_sec"):
            out[k] = max(5, min(3600, int(v)))
        elif k == "caps_ratio":
            out[k] = max(0.5, min(1.0, float(v)))
        elif k in ("welcome_en", "welcome_fa", "rules_en", "rules_fa"):
            out[k] = str(v or "")[:1000]
        elif k in ("db_path", "dashboard_host"):
            out[k] = str(v or out[k])
        elif k in ("dashboard_port", "poll_timeout"):
            out[k] = max(1, min(65535, int(v)))
    return out


def load_config(path: str | None = None) -> Dict[str, Any]:
    cfg = default_config()
    if path and os.path.isfile(path):
        with open(path, "r", encoding="utf-8") as fh:
            raw = json.load(fh)
        if isinstance(raw, dict):
            merged = dict(cfg)
            merged.update(raw)
            if isinstance(raw.get("locks"), dict):
                lk = dict(DEFAULT_LOCKS)
                lk.update(raw["locks"])
                merged["locks"] = lk
            cfg = validate_policy(merged)
    return cfg


def save_config(path: str, cfg: Dict[str, Any]) -> None:
    abs_path = os.path.abspath(path)
    parent = os.path.dirname(abs_path) or "."
    os.makedirs(parent, exist_ok=True)
    safe = validate_policy(cfg)
    fd, tmp_path = tempfile.mkstemp(prefix=".gs_cfg_", suffix=".json", dir=parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(safe, fh, indent=2, ensure_ascii=False)
        os.replace(tmp_path, abs_path)
    finally:
        if os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass


def parse_duration_minutes(token: str, default_minutes: int = 30) -> int:
    """Parse durations like '10m', '2h', '1d', '45' into minutes (clamped 1..43200)."""
    s = (token or "").strip().lower()
    if not s:
        return default_minutes
    mult = 1
    if s.endswith("m"):
        s = s[:-1]
        mult = 1
    elif s.endswith("h"):
        s = s[:-1]
        mult = 60
    elif s.endswith("d"):
        s = s[:-1]
        mult = 1440
    elif s.endswith("w"):
        s = s[:-1]
        mult = 10080
    if not s.isdigit():
        return default_minutes
    return max(1, min(43200, int(s) * mult))
