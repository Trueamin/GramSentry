#!/usr/bin/env python3
"""GramSentry — Zero-dependency Telegram Community Moderator & Anti-Spam Bot.

Examples:
  python3 gramsentry.py --demo --no-color
  python3 gramsentry.py --dashboard --seed-demo --open
  python3 gramsentry.py --simulate "FREE USDT! Join t.me/+Scam2026"
  TELEGRAM_BOT_TOKEN="123:abc" python3 gramsentry.py --run
"""

from __future__ import annotations

import argparse
import os
import sys
import threading
import time
import webbrowser
from typing import Any, Dict

from gramsentry import __version__
from gramsentry.antispam import AntiSpamEngine
from gramsentry.bot_api import BotAPIError, TelegramBotAPI
from gramsentry.commands import BOT_COMMANDS_MENU
from gramsentry.cli import export_logs_content, format_banner, format_demo_report, format_simulation
from gramsentry.config import apply_preset, load_config, save_config
from gramsentry.database import ModerationDB
from gramsentry.moderator import GroupModerator, run_demo_simulation, seed_demo_data
from gramsentry.server import create_server


def parse_args(argv=None) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        prog="gramsentry",
        description="Zero-dependency Telegram Community Moderator & Anti-Spam Bot by Trueaminm.",
    )
    p.add_argument("--version", action="version", version=f"GramSentry {__version__}")
    p.add_argument("--config", metavar="FILE", default="config.json", help="Path to JSON config file")
    p.add_argument("--db", metavar="FILE", help="Override SQLite database path")
    p.add_argument("--mode", choices=["strict", "balanced", "relaxed"], help="Override anti-spam preset")
    p.add_argument("--lang", choices=["en", "fa"], help="Override default language (en/fa)")

    act = p.add_argument_group("Actions")
    act.add_argument("--run", action="store_true", help="Start live Telegram long-polling bot")
    act.add_argument("--token", help="Telegram Bot API token (prefer TELEGRAM_BOT_TOKEN env var)")
    act.add_argument("--dashboard", action="store_true", help="Launch local dark web console")
    act.add_argument("--seed-demo", action="store_true", help="Seed sample community events if DB is empty")
    act.add_argument("--demo", action="store_true", help="Run offline anti-spam simulation report")
    act.add_argument("--simulate", metavar="TEXT", help="Score a single message offline against policy")
    act.add_argument("--export-logs", metavar="FILE", help="Export SQLite audit log (.csv or .json)")
    act.add_argument("--init-config", action="store_true", help="Write a starter config.json file")

    p.add_argument("--host", default="127.0.0.1", help="Dashboard bind host (default: 127.0.0.1)")
    p.add_argument("--port", type=int, help="Dashboard port (default: 8780)")
    p.add_argument("--open", action="store_true", help="Open web dashboard in browser")
    p.add_argument("--theme", choices=["matrix", "amber", "cyan", "dracula"], default="matrix", help="ANSI theme")
    p.add_argument("--no-color", action="store_true", help="Disable ANSI colors in CLI output")
    return p.parse_args(argv)


def _run_polling(api: TelegramBotAPI, mod: GroupModerator, cfg: Dict[str, Any], theme: str, use_color: bool) -> int:
    try:
        me = api.get_me()
        api.set_my_commands(BOT_COMMANDS_MENU)
        print(format_banner(__version__, theme=theme, use_color=use_color))
        print(f"Connected as @{me.get('username', 'bot')} (mode={cfg.get('mode')}, lang={cfg.get('lang')}). Press Ctrl+C to stop.")
    except BotAPIError as exc:
        print(f"Failed to connect to Telegram API: {exc}", file=sys.stderr)
        return 1

    offset = 0
    last_sweep = time.time()
    poll_timeout = int(cfg.get("poll_timeout", 20))
    try:
        while True:
            try:
                updates = api.get_updates(offset=offset, timeout=poll_timeout)
                for upd in updates:
                    offset = max(offset, int(upd.get("update_id", 0)) + 1)
                    mod.process_update(upd)
                if time.time() - last_sweep >= 10:
                    mod.sweep_expired_captchas()
                    last_sweep = time.time()
            except BotAPIError as exc:
                print(f"[WARN] {exc}", file=sys.stderr)
                time.sleep(3)
    except KeyboardInterrupt:
        print("\nGramSentry stopped.")
    return 0


def main(argv=None) -> int:
    args = parse_args(argv)
    cfg = load_config(args.config if os.path.isfile(args.config) else None)
    if args.mode:
        cfg = apply_preset(cfg, args.mode)
    if args.lang:
        cfg["lang"] = args.lang
    if args.db:
        cfg["db_path"] = args.db
    if args.port:
        cfg["dashboard_port"] = args.port

    if args.init_config:
        save_config(args.config, cfg)
        print(f"Saved starter config -> {args.config}")
        return 0

    if args.simulate is not None:
        eng = AntiSpamEngine()
        dec = eng.inspect_message(0, 1, args.simulate, cfg, stateless=True)
        print(format_simulation(args.simulate, dec.to_dict(), theme=args.theme, use_color=not args.no_color))
        return 0

    if args.demo:
        db = ModerationDB(":memory:")
        try:
            results = run_demo_simulation(db, cfg)
            print(format_demo_report(results, theme=args.theme, use_color=not args.no_color))
            return 0
        finally:
            db.close()

    db = ModerationDB(cfg["db_path"])
    try:
        if args.export_logs:
            fmt = "json" if args.export_logs.lower().endswith(".json") else "csv"
            logs = db.get_logs(limit=500)
            data, _ = export_logs_content(logs, fmt=fmt)
            with open(os.path.abspath(args.export_logs), "wb") as fh:
                fh.write(data)
            print(f"Exported {len(logs)} audit row(s) -> {args.export_logs}")
            return 0

        if args.run:
            token = args.token or os.environ.get("TELEGRAM_BOT_TOKEN", "")
            if not token:
                print("Missing bot token. Set TELEGRAM_BOT_TOKEN env var or pass --token.", file=sys.stderr)
                return 1
            api = TelegramBotAPI(token)
            mod = GroupModerator(
                api, db, cfg,
                event_cb=lambda ev: print(f"[{ev.get('action')}] {ev.get('user', ev.get('detail', ''))}"),
            )
            if args.dashboard:
                srv = create_server(db, cfg, host=args.host, port=int(cfg["dashboard_port"]))
                t = threading.Thread(target=srv.serve_forever, daemon=True)
                t.start()
                print(f"Dashboard listening on http://{args.host}:{srv.server_address[1]}")
            return _run_polling(api, mod, cfg, theme=args.theme, use_color=not args.no_color)

        # Default action: launch local web console (seed demo data if empty or requested)
        if args.seed_demo or db.get_stats()["scanned"] == 0:
            seed_demo_data(db, cfg)
        srv = create_server(db, cfg, host=args.host, port=int(cfg["dashboard_port"]))
        url = f"http://{args.host}:{srv.server_address[1]}"
        print(format_banner(__version__, theme=args.theme, use_color=not args.no_color))
        print(f"Local console listening on {url}")
        print("Press Ctrl+C to stop.")
        if args.open:
            try:
                webbrowser.open(url)
            except Exception:
                pass
        try:
            srv.serve_forever()
        except KeyboardInterrupt:
            print("\nGramSentry console stopped.")
        finally:
            srv.server_close()
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
