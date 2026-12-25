"""Unit and integration test suite for GramSentry (stdlib-only)."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from unittest import mock

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from gramsentry.antispam import AntiSpamEngine, normalize_text
from gramsentry.bot_api import BotAPIError, MockTelegramAPI, TelegramBotAPI
from gramsentry.config import apply_preset, default_config, load_config, parse_duration_minutes, save_config, validate_policy
from gramsentry.database import ModerationDB
from gramsentry.moderator import GroupModerator, seed_demo_data
from gramsentry.server import create_server


class TestConfig(unittest.TestCase):
    def test_presets_validation_and_atomic_io(self):
        cfg = default_config()
        strict = apply_preset(cfg, "strict")
        self.assertEqual(strict["mode"], "strict")
        self.assertTrue(strict["locks"]["forwards"])
        self.assertEqual(strict["max_warns"], 2)

        clamped = validate_policy({"mute_minutes": 999999, "max_warns": 0, "ban_threshold": 500, "lang": "fa"})
        self.assertEqual(clamped["mute_minutes"], 43200)
        self.assertEqual(clamped["max_warns"], 1)
        self.assertEqual(clamped["ban_threshold"], 100)
        self.assertEqual(clamped["lang"], "fa")

        self.assertEqual(parse_duration_minutes("10m"), 10)
        self.assertEqual(parse_duration_minutes("2h"), 120)
        self.assertEqual(parse_duration_minutes("1d"), 1440)
        self.assertEqual(parse_duration_minutes("bad", 45), 45)

        with tempfile.TemporaryDirectory() as tmpd:
            p = os.path.join(tmpd, "cfg.json")
            save_config(p, strict)
            loaded = load_config(p)
            self.assertEqual(loaded["mode"], "strict")
            self.assertEqual(loaded["max_warns"], 2)


class TestDatabase(unittest.TestCase):
    def test_crud_isolation_and_sql_safety(self):
        db = ModerationDB(":memory:")
        try:
            db.upsert_user(10, "@Alice_Dev", "Alice")
            self.assertEqual(db.find_user_by_username("alice_dev")["user_id"], 10)

            self.assertEqual(db.add_warning(-1001, 10, "spam'; DROP TABLE warnings; --"), 1)
            self.assertEqual(db.add_warning(-1001, 10, "second"), 2)
            self.assertEqual(db.get_warning_count(-1002, 10), 0)  # chat isolation
            self.assertEqual(db.clear_warnings(-1001, 10, only_one=True), 1)
            self.assertEqual(db.clear_warnings(-1001, 10, only_one=False), 0)

            db.create_captcha(-1001, 10, "7", 55, timeout_sec=1)
            self.assertEqual(db.get_captcha(-1001, 10)["expected_answer"], "7")
            self.assertEqual(len(db.expired_captchas(now=time.time() + 20)), 1)
            db.delete_captcha(-1001, 10)
            self.assertIsNone(db.get_captcha(-1001, 10))

            db.log_action(-1001, "BAN", 10, "alice_dev", "TestChat", 100, ["telegram_invite"], "t.me/+abc")
            logs = db.get_logs(action="BAN", search="alice")
            self.assertEqual(len(logs), 1)
            self.assertEqual(logs[0]["reasons"], ["telegram_invite"])
        finally:
            db.close()


class TestAntiSpam(unittest.TestCase):
    def setUp(self):
        self.cfg = default_config()
        self.eng = AntiSpamEngine()

    def test_benign_and_allowed_domain(self):
        d1 = self.eng.inspect_message(1, 1, "Good morning team! How is the build?", self.cfg, stateless=True)
        self.assertEqual(d1.action, "allow")
        self.assertEqual(d1.score, 0)

        d2 = self.eng.inspect_message(1, 1, "Check docs at https://github.com/Trueamin", self.cfg, stateless=True)
        self.assertEqual(d2.action, "allow")

    def test_invite_scam_persian_norm_and_bidi(self):
        # Arabic ي/ك normalization should still match Persian blocked phrases
        arabic_variant = "كسب درآمد تضميني و سيگنال رايگان"
        self.assertIn("کسب درآمد", normalize_text(arabic_variant))
        d_fa = self.eng.inspect_message(1, 2, arabic_variant, self.cfg, stateless=True)
        self.assertIn("persian_scam", d_fa.reasons)
        self.assertIn("blocked_keyword", d_fa.reasons)
        self.assertIn(d_fa.action, ("mute", "ban"))

        d_inv = self.eng.inspect_message(1, 3, "FREE USDT! Join t.me/+Scam999 DM for profit", self.cfg, stateless=True)
        self.assertEqual(d_inv.action, "ban")
        self.assertEqual(d_inv.score, 100)

        d_bidi = self.eng.inspect_message(1, 4, "invoice\u202efdp.exe", self.cfg, stateless=True)
        self.assertIn("bidi_spoof", d_bidi.reasons)
        self.assertGreaterEqual(d_bidi.score, 60)

        d_caps = self.eng.inspect_message(1, 5, "BUY THIS NOW BEFORE IT EXPIRES TODAY", self.cfg, stateless=True)
        self.assertIn("excessive_caps", d_caps.reasons)

    def test_flood_duplicate_and_raid_windows(self):
        t0 = 1000.0
        for i in range(5):
            dec = self.eng.inspect_message(-10, 42, f"ping message {i}", self.cfg, now=t0 + i)
            self.assertEqual(dec.action, "allow")
        flood_dec = self.eng.inspect_message(-10, 42, "ping message 5", self.cfg, now=t0 + 6)
        self.assertIn("flood_rate", flood_dec.reasons)

        eng2 = AntiSpamEngine()
        for i in range(3):
            dup_dec = eng2.inspect_message(-10, 99, "repeat spam text here", self.cfg, now=t0 + i * 2)
        self.assertIn("duplicate_spam", dup_dec.reasons)

        for i in range(5):
            raided, _ = eng2.record_join(-50, self.cfg, now=t0 + i)
            self.assertFalse(raided)
        raided, cnt = eng2.record_join(-50, self.cfg, now=t0 + 6)
        self.assertTrue(raided)
        self.assertEqual(cnt, 6)


class TestBotAPISecurity(unittest.TestCase):
    def test_token_redacted_in_errors_and_429_retry(self):
        secret_tok = "123456:SUPER_SECRET_FAKE_TOKEN"
        api = TelegramBotAPI(secret_tok, max_retries=1)
        err_429 = urllib.error.HTTPError(
            url=f"https://api.telegram.org/bot{secret_tok}/getMe",
            code=429,
            msg="Too Many Requests",
            hdrs={},
            fp=None,
        )
        err_429.read = lambda: b'{"ok":false,"parameters":{"retry_after":1}}'  # type: ignore[method-assign]

        fake_resp = mock.MagicMock()
        fake_resp.read.return_value = b'{"ok":true,"result":{"id":1,"username":"demo"}}'
        fake_resp.__enter__.return_value = fake_resp

        with mock.patch("urllib.request.urlopen", side_effect=[err_429, fake_resp]), mock.patch("time.sleep"):
            res = api.get_me()
            self.assertEqual(res["username"], "demo")

        with mock.patch("urllib.request.urlopen", side_effect=OSError(f"failed on {secret_tok}")), mock.patch("time.sleep"):
            with self.assertRaises(BotAPIError) as ctx:
                api.get_me()
            self.assertNotIn(secret_tok, str(ctx.exception))
            self.assertIn("[REDACTED_TOKEN]", str(ctx.exception))


class TestModeratorAndCommands(unittest.TestCase):
    def setUp(self):
        self.chat_id = -100555
        self.db = ModerationDB(":memory:")
        self.api = MockTelegramAPI(admins={self.chat_id: [101]})
        self.cfg = default_config()
        self.mod = GroupModerator(self.api, self.db, self.cfg)

    def tearDown(self):
        self.db.close()

    def _msg(self, mid, uid, uname, text, reply_to=None):
        m = {
            "message_id": mid,
            "chat": {"id": self.chat_id, "title": "Dev Group"},
            "from": {"id": uid, "username": uname, "first_name": uname},
            "text": text,
        }
        if reply_to:
            m["reply_to_message"] = reply_to
        return {"message": m}

    def test_admin_auth_warn_escalation_and_policy_commands(self):
        # Non-admin blocked from /mode strict
        r_deny = self.mod.process_update(self._msg(1, 202, "member", "/mode strict"))
        self.assertIn("Admin permission required", r_deny["reply"])

        # Admin switches language to FA and warns user until auto-mute
        r_fa = self.mod.process_update(self._msg(2, 101, "boss", "/lang fa"))
        self.assertIn("فارسی", r_fa["reply"])

        target = {"message_id": 50, "from": {"id": 202, "username": "troll", "first_name": "Troll"}}
        self.mod.process_update(self._msg(3, 101, "boss", "/warn spam", reply_to=target))
        self.mod.process_update(self._msg(4, 101, "boss", "/warn again", reply_to=target))
        r_mute = self.mod.process_update(self._msg(5, 101, "boss", "/warn final", reply_to=target))
        self.assertIn("بی‌صدا", r_mute["reply"])
        self.assertTrue(any(a["call"] == "restrictChatMember" and not a["can_send"] for a in self.api.actions))
        self.assertEqual(self.db.get_warning_count(self.chat_id, 202), 0)  # reset after auto-mute

        # Admin lock + allowdomain + blockword + stats
        self.mod.process_update(self._msg(6, 101, "boss", "/lock forwards"))
        self.assertTrue(self.db.get_policy(self.chat_id, self.cfg)["locks"]["forwards"])
        self.mod.process_update(self._msg(7, 101, "boss", "/allowdomain python.org"))
        self.assertIn("python.org", self.db.get_policy(self.chat_id, self.cfg)["allowed_domains"])
        self.mod.process_update(self._msg(8, 101, "boss", "/mute 2h", reply_to=target))
        self.mod.process_update(self._msg(9, 101, "boss", "/stats"))

    def test_edited_message_caught_and_admin_exempt(self):
        # Admin posting invite link is exempt
        r_adm = self.mod.process_update(self._msg(10, 101, "boss", "Join t.me/+AdminInvite"))
        self.assertEqual(r_adm["kind"], "admin_exempt")

        # Regular user editing message to inject spam gets caught
        edited = {"edited_message": self._msg(11, 303, "sneaky", "FREE USDT t.me/+Scam999")["message"]}
        r_ed = self.mod.process_update(edited)
        self.assertEqual(r_ed["action"], "ban")
        self.assertTrue(any(a["call"] == "banChatMember" and a["user_id"] == 303 for a in self.api.actions))

    def test_captcha_join_pass_and_expiry(self):
        join_upd = {
            "message": {
                "message_id": 20,
                "chat": {"id": self.chat_id, "title": "Dev Group"},
                "from": {"id": 404, "username": "newbie", "first_name": "Newbie"},
                "new_chat_members": [{"id": 404, "is_bot": False, "username": "newbie", "first_name": "Newbie"}],
            }
        }
        self.mod.process_update(join_upd)
        cap = self.db.get_captcha(self.chat_id, 404)
        self.assertIsNotNone(cap)

        # Wrong user clicking gets rejected
        self.mod.process_update({
            "callback_query": {
                "id": "cb1", "data": f"cap:404:{cap['expected_answer']}",
                "from": {"id": 999, "username": "other"},
                "message": {"chat": {"id": self.chat_id, "title": "Dev Group"}},
            }
        })
        self.assertIsNotNone(self.db.get_captcha(self.chat_id, 404))

        # Correct user passing unlocks messaging rights
        self.mod.process_update({
            "callback_query": {
                "id": "cb2", "data": f"cap:404:{cap['expected_answer']}",
                "from": {"id": 404, "username": "newbie"},
                "message": {"chat": {"id": self.chat_id, "title": "Dev Group"}},
            }
        })
        self.assertIsNone(self.db.get_captcha(self.chat_id, 404))
        self.assertTrue(any(a["call"] == "restrictChatMember" and a["user_id"] == 404 and a["can_send"] for a in self.api.actions))

        # Expiry sweeper kicks unanswered user
        self.db.create_captcha(self.chat_id, 505, "9", 88, timeout_sec=1)
        swept = self.mod.sweep_expired_captchas(now=time.time() + 20)
        self.assertEqual(swept, 1)
        self.assertTrue(any(a["call"] == "kickMember" and a["user_id"] == 505 for a in self.api.actions))


class TestCLIAndServer(unittest.TestCase):
    def test_cli_demo_simulate_and_export(self):
        script = os.path.join(ROOT_DIR, "gramsentry.py")
        r_demo = subprocess.run([sys.executable, script, "--demo", "--no-color"], capture_output=True, text=True, check=True)
        self.assertNotIn("\033[", r_demo.stdout)
        self.assertIn("GramSentry", r_demo.stdout)
        self.assertIn("BAN", r_demo.stdout)

        r_sim = subprocess.run(
            [sys.executable, script, "--simulate", "FREE USDT t.me/+Scam2026", "--no-color"],
            capture_output=True, text=True, check=True,
        )
        self.assertIn("telegram_invite", r_sim.stdout)

        with tempfile.TemporaryDirectory() as tmpd:
            dbp = os.path.join(tmpd, "audit.db")
            out_csv = os.path.join(tmpd, "audit.csv")
            d = ModerationDB(dbp)
            seed_demo_data(d, default_config())
            d.close()
            subprocess.run([sys.executable, script, "--db", dbp, "--export-logs", out_csv], check=True, capture_output=True)
            with open(out_csv, "r", encoding="utf-8") as fh:
                content = fh.read()
            self.assertIn("crypto_drop99", content)

    def test_dashboard_api_security_and_traversal(self):
        db = ModerationDB(":memory:")
        cfg = default_config()
        seed_demo_data(db, cfg)
        srv = create_server(db, cfg, host="127.0.0.1", port=0)
        port = srv.server_address[1]
        base = f"http://127.0.0.1:{port}"
        th = threading.Thread(target=srv.serve_forever, daemon=True)
        th.start()
        try:
            def req(path, method="GET", body=None):
                data = json.dumps(body).encode("utf-8") if body is not None else None
                hdrs = {"Content-Type": "application/json"} if data is not None else {}
                rq = urllib.request.Request(base + path, data=data, headers=hdrs, method=method)
                try:
                    with urllib.request.urlopen(rq, timeout=5) as resp:
                        return resp.status, dict(resp.headers), resp.read()
                except urllib.error.HTTPError as exc:
                    return exc.code, dict(exc.headers), exc.read()

            st, hdrs, raw = req("/api/health")
            self.assertEqual(st, 200)
            self.assertEqual(json.loads(raw)["service"], "GramSentry")
            self.assertEqual(hdrs.get("X-Content-Type-Options"), "nosniff")
            self.assertEqual(hdrs.get("X-Frame-Options"), "DENY")
            self.assertIn("default-src 'self'", hdrs.get("Content-Security-Policy", ""))

            st_ov, _, raw_ov = req("/api/overview")
            self.assertEqual(st_ov, 200)
            ov = json.loads(raw_ov)
            self.assertEqual(ov["stats"]["scanned"], 142)

            st_s, _, raw_s = req("/api/simulate", "POST", {"text": "FREE USDT t.me/+Fake", "flood_burst": True})
            self.assertEqual(st_s, 200)
            self.assertEqual(json.loads(raw_s)["decision"]["action"], "ban")

            st_r, _, raw_r = req("/api/rules", "POST", {"preset": "strict"})
            self.assertEqual(st_r, 200)
            self.assertEqual(json.loads(raw_r)["policy"]["mode"], "strict")

            st_ex, _, raw_ex = req("/api/export?format=csv")
            self.assertEqual(st_ex, 200)
            self.assertIn(b"crypto_drop99", raw_ex)

            st_idx, _, raw_idx = req("/")
            self.assertEqual(st_idx, 200)
            self.assertIn(b"GramSentry", raw_idx)

            for bad in ("/../gramsentry.py", "/%2e%2e/gramsentry.py", "/..%2fgramsentry.py"):
                st_b, _, _ = req(bad)
                self.assertEqual(st_b, 404, f"Expected 404 for {bad}")
        finally:
            srv.shutdown()
            srv.server_close()
            db.close()


if __name__ == "__main__":
    unittest.main()
