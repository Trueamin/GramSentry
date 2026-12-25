"""ANSI-themed CLI formatting and audit log exporter for GramSentry."""

from __future__ import annotations

import csv
import io
import json
import sys
from datetime import datetime, timezone
from typing import Any, Dict, List

THEMES = {
    "matrix": ("\033[38;2;71;255;153m", "\033[38;2;77;223;250m"),
    "amber": ("\033[38;2;255;191;86m", "\033[38;2;255;140;99m"),
    "cyan": ("\033[38;2;87;231;255m", "\033[38;2;169;154;255m"),
    "dracula": ("\033[38;2;196;160;255m", "\033[38;2;255;134;197m"),
}
RESET = "\033[0m"
DIM = "\033[38;2;146;167;182m"
BOLD = "\033[1m"
WARN = "\033[38;2;255;191;86m"
BAD = "\033[38;2;255;107;122m"


def _palette(theme: str, use_color: bool):
    if not use_color or not sys.stdout.isatty():
        return "", "", "", "", "", "", ""
    p, s = THEMES.get(theme, THEMES["matrix"])
    return p, s, RESET, DIM, BOLD, WARN, BAD


def format_banner(version: str, theme: str = "matrix", use_color: bool = True) -> str:
    p, s, rst, dm, bd, _, _ = _palette(theme, use_color)
    return "\n".join([
        f"{p}{bd}GramSentry v{version}{rst} {dm}· Telegram Community Moderator · Trueaminm{rst}",
        f"{dm}{'─' * 64}{rst}",
    ])


def format_demo_report(results: List[Dict[str, Any]], theme: str = "matrix", use_color: bool = True) -> str:
    p, s, rst, dm, bd, wn, bd_c = _palette(theme, use_color)
    lines = [format_banner("1.0.0", theme=theme, use_color=use_color)]
    for r in results:
        act = str(r.get("action") or r.get("kind") or "info").upper()
        if act in ("BAN", "MUTE"):
            col = bd_c
        elif act in ("DELETE", "WARN"):
            col = wn
        else:
            col = p
        score = r.get("score", 0)
        rsn = ", ".join(r.get("reasons") or []) or r.get("reply") or "-"
        txt = str(r.get("text") or "").replace("\u202e", "[RLO]").replace("\n", " ")
        lines.append(f"  {col}[{act:<7}]{rst} {s}@{r['user']:<11}{rst} score={score:<3}  {txt[:46]}")
        if rsn != "-":
            lines.append(f"            {dm}-> {rsn[:72]}{rst}")
    return "\n".join(lines)


def format_simulation(text: str, decision: Dict[str, Any], theme: str = "matrix", use_color: bool = True) -> str:
    p, s, rst, dm, bd, wn, bd_c = _palette(theme, use_color)
    act = decision["action"].upper()
    col = bd_c if act in ("BAN", "MUTE") else (wn if act in ("DELETE", "WARN") else p)
    lines = [
        format_banner("1.0.0", theme=theme, use_color=use_color),
        f"  {s}Action{rst}  : {col}{bd}{act}{rst}",
        f"  {s}Score{rst}   : {decision['score']}/100",
        f"  {s}Reasons{rst} : {', '.join(decision['reasons']) or 'none'}",
    ]
    for h in decision.get("rule_hits", []):
        lines.append(f"    {dm}- +{h['points']:<2} {h['rule']} ({h['detail']}){rst}")
    return "\n".join(lines)


def export_logs_content(logs: List[Dict[str, Any]], fmt: str = "csv") -> tuple[bytes, str]:
    f = (fmt or "csv").lower()
    if f == "json":
        return json.dumps(logs, indent=2, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8"

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["id", "timestamp_utc", "chat_id", "chat_title", "user_id", "username", "action", "risk_score", "reasons", "snippet"])
    for r in logs:
        ts = datetime.fromtimestamp(float(r.get("created_at", 0)), tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
        writer.writerow([
            r.get("id", ""),
            ts,
            r.get("chat_id", ""),
            r.get("chat_title", ""),
            r.get("user_id", ""),
            r.get("username", ""),
            r.get("action", ""),
            r.get("risk_score", 0),
            ";".join(r.get("reasons") or []),
            str(r.get("snippet", "")).replace("\u202e", "[RLO]"),
        ])
    return buf.getvalue().encode("utf-8"), "text/csv; charset=utf-8"
