![GramSentry — Zero-dependency Telegram Community Moderator & Anti-Spam Bot by Trueaminm](docs/images/banner.png)

# GramSentry — Telegram Community Moderator & Anti-Spam Bot

[توضیحات فارسی](#persian)

GramSentry is a zero-dependency, bilingual Telegram group moderation and anti-spam bot built with a dark Linux terminal aesthetic. Running exclusively on Python's standard library (**3.8+**) and built-in **SQLite3** (WAL mode), it pairs a hardened Telegram Bot API polling engine with a localhost management console (`127.0.0.1:8780`) and an ANSI-themed CLI. Defend groups against phishing, invite-link spam, floods, duplicate bursts, bidi spoofing, Zalgo text, and coordinated raids — with first-class **English & Persian** normalization and inline math join captchas.

## Gallery

Preview illustrations rendered with bundled **Vazir 16.1.0** using live output from GramSentry's `AntiSpamEngine` and seeded SQLite audit events. Select any image to view it at full size.

| Matrix · Overview & Live Event Feed | Dracula · Persian RTL Policy & Locks |
| --- | --- |
| [![Matrix overview dashboard](docs/images/matrix.png)](docs/images/matrix.png) | [![Persian RTL policy editor in Dracula theme](docs/images/persian.png)](docs/images/persian.png) |
| **Amber · Anti-Spam Message Simulator** | **Cyan · Persistent Audit Log & Bot Setup** |
| [![Amber anti-spam rule simulator](docs/images/amber.png)](docs/images/amber.png) | [![Cyan audit log and BotFather setup](docs/images/cyan.png)](docs/images/cyan.png) |

## Features

- **Zero-Dependency Bot Engine & Client** — Talks directly to the Telegram Bot API via Python's `urllib.request`, featuring automatic HTTP `429` (`retry_after`) backoff and token redaction (`[REDACTED_TOKEN]`) on every error path. Includes a built-in `MockTelegramAPI` for offline demos and unit testing.
- **Multi-Layer Anti-Spam Scoring (0–100)** — Combines sliding-window flood detection, SHA-256 duplicate-spam tracking, `t.me/+` invite blocking, domain allowlisting, URL shortener flags, mass-mention limits, Latin CAPS and emoji guards, Unicode bidi override (`RLO` / `‮`) and Zalgo/zero-width checks, plus graduated actions (`allow` → `warn` → `delete` → `mute` → `ban`).
- **Persian & English Text Normalization** — Normalizes Arabic/Persian character variants (`ي/ى` → `ی`, `ك` → `ک`) and ZWNJ (`‌`) before evaluating blocklists and built-in scam/phishing heuristics across both languages.
- **Inline Join Math Captcha & Anti-Raid Shield** — Restricts newly joined members until they tap the matching inline button (verifying the callback sender matches the challenged user), sweeps expired captchas automatically, and emits `RAID_ALERT` warnings on rapid join bursts.
- **Edited-Message Inspection & Admin Protection** — Scans both `message` and `edited_message` updates so spammers cannot edit clean posts into phishing links later, while exempting verified group administrators and anonymous `sender_chat` admins (cached for 120s).
- **Per-Chat Policy Presets & SQLite WAL Persistence** — Stores users, isolated per-chat warnings, pending captchas, policies, counters, and full audit logs using parameterized SQLite queries across **3 instant presets**: `strict`, `balanced`, and `relaxed`.
- **Local Dark Console & Audit Export** — Manage rules, test sample messages (including simulated flood bursts), inspect/filter SQLite history, export **CSV** or **JSON** reports, and copy `@BotFather` command definitions across **4 dark themes** (**Matrix**, **Amber**, **Cyan**, **Dracula**) in **English (`LTR`)** or **Persian (`RTL`)**.

## Quick Start

Requires **Python 3.8+**. No virtual environment or third-party installation is needed.

### 1. Run an Offline Anti-Spam Demo

```bash
python3 gramsentry.py --demo --no-color
```

### 2. Score a Single Message Against Your Policy

```bash
python3 gramsentry.py --simulate "FREE USDT! Join t.me/+Scam2026" --no-color
```

### 3. Launch the Local Management Console

```bash
python3 gramsentry.py --dashboard --seed-demo --open
```

Opens the console at `http://127.0.0.1:8780` with seeded sample events if the database is empty.

### 4. Connect a Live Telegram Bot

1. Create a bot via `@BotFather`, copy the token, and disable **Privacy Mode** (`/setprivacy` → `Disable`) so the bot can inspect regular group messages.
2. Add the bot to your group as an administrator with **Delete Messages** and **Ban / Restrict Users** permissions.
3. Export your token in an environment variable (do **not** commit tokens to Git) and start polling:

```bash
# Optional: generate a starter config.json
python3 gramsentry.py --init-config

# Start live polling + local console
export TELEGRAM_BOT_TOKEN="123456:YOUR_BOT_TOKEN"
python3 gramsentry.py --run --dashboard --open
```

On launch, GramSentry automatically syncs its **19** slash commands to Telegram via `setMyCommands`.

### 5. Run the Test Suite

```bash
python3 -m unittest discover -s tests -v
```

## Bot Slash Commands

| Scope | Commands |
| --- | --- |
| **Members** | `/help` · `/rules` · `/warns` · `/filters` |
| **Moderation (Admin)** | `/warn [reason]` · `/unwarn [all]` · `/mute [10m\|2h\|1d]` · `/unmute` · `/kick` · `/ban [reason]` · `/unban` · `/del` |
| **Policy & Anti-Spam (Admin)** | `/mode strict\|balanced\|relaxed` · `/lock\|/unlock <links\|invites\|forwards\|media\|stickers\|caps\|emoji\|raid\|captcha\|zalgo>` · `/blockword <phrase>` · `/unblockword <phrase>` · `/allowdomain <domain>` · `/captcha on\|off` · `/welcome <text>` · `/setrules <text>` · `/lang en\|fa` · `/stats` · `/audit` |

> Admin commands work by replying to a user's message or passing `@username` (for users seen in SQLite) or a numeric `user_id`.

## CLI Reference

| Flag | Description | Default |
| --- | --- | --- |
| `--run` | Start live Telegram long-polling bot | off |
| `--token` | Bot token (prefer `TELEGRAM_BOT_TOKEN` env var) | env var |
| `--dashboard` | Launch local web console alongside or without `--run` | default if no action |
| `--seed-demo` | Seed sample moderation records if DB is empty | auto if empty |
| `--demo` | Run offline anti-spam simulation against `MockTelegramAPI` | off |
| `--simulate TEXT` | Evaluate a single message offline against active policy | — |
| `--export-logs FILE` | Export SQLite audit logs to `.csv` or `.json` | — |
| `--init-config` | Write a starter `config.json` file atomically | off |
| `--config FILE` | Load custom JSON config file | `config.json` |
| `--db FILE` | Override SQLite database path | `gramsentry.db` |
| `--mode` | Override preset: `strict`, `balanced`, `relaxed` | `balanced` |
| `--lang` | Override language: `en`, `fa` | `en` |
| `--host`, `--port`, `--open` | Console bind address, port, and auto-open browser | `127.0.0.1:8780` |
| `--theme`, `--no-color` | ANSI theme (`matrix`, `amber`, `cyan`, `dracula`) or plain output | `matrix` |

## REST API (Local Console)

| Method & Path | Purpose |
| --- | --- |
| `GET /api/health` | Service status and version metadata |
| `GET /api/overview` | Stats, active policy, recent logs, presets, and BotFather command list |
| `GET /api/logs?action=&q=&limit=` | Filtered, searchable audit log rows |
| `GET /api/rules` | Current chat policy and preset definitions |
| `POST /api/rules` | Apply a preset or update locks, thresholds, lists, and welcome templates |
| `POST /api/simulate` | Score a message (optionally with `forwarded`, `media`, `sticker`, or `flood_burst`) |
| `GET /api/export?format=csv\|json` | Download full audit log export |
| `POST /api/seed-demo` | Re-populate sample demo records |

## Architecture

```text
GramSentry/
├── gramsentry.py             # CLI, live polling & localhost dashboard entrypoint
├── gramsentry/
│   ├── __init__.py           # Package metadata & version
│   ├── config.py             # Presets, policy validation & atomic JSON config I/O
│   ├── database.py           # Thread-safe SQLite3 WAL store (users, warns, audit, captcha)
│   ├── antispam.py           # EN/FA normalizer, scoring engine, flood & raid windows
│   ├── bot_api.py            # Stdlib Telegram Bot API client + MockTelegramAPI
│   ├── commands.py           # Bilingual slash-command router & admin auth gate
│   ├── moderator.py          # Update dispatcher, inline captcha & demo seed/runner
│   ├── cli.py                # ANSI-themed CLI reports & CSV/JSON log exporter
│   └── server.py             # Hardened localhost HTTP console & REST API
├── web/
│   ├── index.html            # Bilingual console UI (5 tabs)
│   ├── style.css             # Dark themes, RTL support & local @font-face declarations
│   ├── app.js                # Overview, simulator, policy editor, audit filter & setup
│   ├── assets/icons/
│   │   └── favicon.svg       # Custom bat + radar emblem favicon
│   └── fonts/
│       ├── Vazir-*.woff2     # Bundled Vazir 16.1.0 (Light, Regular, Medium, Bold)
│       └── LICENSE.txt       # Font license notice
├── docs/images/              # README banner and theme gallery previews
├── tests/
│   └── test_gramsentry.py    # Unit & integration tests (config, DB, anti-spam, API, CLI)
└── .gitignore                # Excludes tokens, config.json, SQLite DBs & exports
```

## Security & Privacy

- **Token redaction & secret hygiene** — Prefers `TELEGRAM_BOT_TOKEN` from the environment, masks tokens as `[REDACTED_TOKEN]` in error messages, and excludes `.env`, `config.json`, and `*.db` files in `.gitignore`.
- **Parameterized SQLite** — All database queries use bound parameters to guard against SQL injection, with warnings and policies isolated per `chat_id`.
- **Hardened local HTTP console** — Binds exclusively to `127.0.0.1:8780` with `Content-Security-Policy` (`default-src 'self'`), `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `Cache-Control: no-store`, and static path-traversal validation.
- **Role enforcement** — Checks Telegram admin status (and anonymous `sender_chat` admins) before executing destructive or policy-changing commands, logging denied attempts as `DENIED`.

## Fonts & Credits

Persian typography uses **Vazir 16.1.0** by Saber Rastikerdar, bundled locally as WOFF2 under its original license (`web/fonts/LICENSE.txt`).

## Author

Built by **Trueaminm** — [github.com/Trueamin](https://github.com/Trueamin)

---

<a id="persian"></a>
<div dir="rtl">

## GramSentry — ربات مدیریت گروه تلگرام و ضد اسپم بدون وابستگی

**GramSentry** یک ربات مدیریت گروه تلگرام و سیستم ضد اسپم دوزبانه (فارسی / انگلیسی) است که کاملاً با کتابخانه استاندارد **Python 3.8+** و **SQLite3** (بدون نیاز به نصب پکیج خارجی) پیاده‌سازی شده است. این پروژه شامل موتور اتصال به Telegram Bot API، داشبورد وب محلی (`127.0.0.1:8780`) با ۴ تم تیره (**Matrix**، **Amber**، **Cyan** و **Dracula**) و حالت خط فرمان (CLI) برای تست و گزارش‌گیری است.

### امکانات کلیدی

- **کلاینت خالص Telegram Bot API** — ارسال درخواست‌ها با `urllib.request`، تلاش مجدد خودکار هنگام دریافت خطای `429` (`retry_after`) و حذف خودکار توکن از متن خطاها (`[REDACTED_TOKEN]`). دارای `MockTelegramAPI` برای اجرای دموی آفلاین و تست‌ها.
- **موتور امتیازدهی ضد اسپم (۰ تا ۱۰۰)** — تشخیص رگبار پیام (Flood)، پیام تکراری (هش SHA-256)، لینک دعوت `t.me/+`، لیست سفید دامنه‌ها، لینک‌های کوتاه‌شده، منشن انبوه، حروف بزرگ (CAPS)، اسپم ایموجی، کاراکترهای Bidi Override (`‮`) و Zalgo/صفرعرض همراه با واکنش پلکانی (`allow` ← `warn` ← `delete` ← `mute` ← `ban`).
- **نرمال‌سازی هوشمند فارسی و انگلیسی** — یکسان‌سازی حروف عربی/فارسی (`ي/ى` به `ی`، `ك` به `ک`) و نیم‌فاصله (`‌`) پیش از بررسی لیست سیاه و الگوهای کلاهبرداری/فیشینگ.
- **کپچای ریاضی اینلاین و سپر ضد Raid** — محدودکردن کاربران تازه‌وارد تا زمان انتخاب عدد صحیح (با بررسی تطابق کلیک‌کننده با کاربر هدف)، اخراج خودکار در صورت اتمام مهلت کپچا و صدور هشدار `RAID_ALERT` هنگام ورود گروهی غیرعادی.
- **بررسی پیام‌های ویرایش‌شده و محافظت از ادمین‌ها** — اسکن همزمان `message` و `edited_message` برای جلوگیری از اضافه‌کردن لینک اسپم پس از ارسال، با معافیت ادمین‌های واقعی و ادمین‌های ناشناس (`sender_chat`).
- **تنظیمات مجزا برای هر گروه و پایگاه‌داده SQLite WAL** — سه حالت آماده (`strict`، `balanced`، `relaxed`)، ذخیره امن کاربران، اخطارها، کپچاها و تاریخچه رویدادها همراه با خروجی **CSV** و **JSON**.
- **داشبورد محلی دوزبانه با فونت Vazir** — مدیریت قفل‌ها و آستانه‌ها، شبیه‌ساز زنده پیام‌های اسپم، فیلتر و جستجوی گزارش‌ها و فهرست آماده‌ی دستورات `@BotFather` با فونت محلی **Vazir 16.1.0** بدون هیچ CDN خارجی.

### شروع سریع

```bash
# اجرای دموی آفلاین ضد اسپم بدون کدهای رنگی ANSI
python3 gramsentry.py --demo --no-color

# تست امتیاز ریسک یک پیام دلخواه
python3 gramsentry.py --simulate "سیگنال رایگان و کسب درآمد تضمینی" --no-color

# اجرای داشبورد محلی با داده‌های نمونه
python3 gramsentry.py --dashboard --seed-demo --open

# اتصال واقعی به تلگرام (توکن را در متغیر محیطی بگذارید)
export TELEGRAM_BOT_TOKEN="123456:YOUR_BOT_TOKEN"
python3 gramsentry.py --run --dashboard --open

# اجرای تست‌های خودکار
python3 -m unittest discover -s tests -v
```

### نکات امنیتی

- توکن ربات هرگز در لاگ‌ها یا فایل‌های کامیت‌شده قرار نمی‌گیرد و فایل‌های `.env`، `config.json` و `*.db` داخل `.gitignore` مسدود شده‌اند.
- برای بررسی پیام‌های عادی گروه در حالت واقعی، گزینه **Privacy Mode** را در `@BotFather` غیرفعال کنید و دسترسی‌های **حذف پیام** و **مسدودسازی/محدودکردن اعضا** را به ربات بدهید.
- کنسول وب فقط روی `127.0.0.1:8780` اجرا می‌شود و هدرهای امنیتی `CSP`، `nosniff`، `DENY`، `no-referrer` و مسدودسازی path traversal روی آن فعال است.

### سازنده

طراحی و پیاده‌سازی توسط **Trueaminm** — [github.com/Trueamin](https://github.com/Trueamin)

</div>
