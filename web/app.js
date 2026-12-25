(function () {
  'use strict';

  const I18N = {
    en: {
      subtitle: 'Zero-dependency Telegram Community Moderator & Anti-Spam Engine · Trueaminm',
      tab_overview: 'Overview', tab_simulator: 'Simulator', tab_policy: 'Policy & Locks', tab_audit: 'Audit Log', tab_setup: 'Bot Setup',
      kpi_scanned: 'Messages Scanned', kpi_actions: 'Actions Taken', kpi_warns: 'Active Warnings', kpi_raids: 'Captchas Verified',
      recent_events: 'Recent Moderation Events', btn_refresh: 'Refresh',
      quick_mode: 'Protection Preset', instant_apply: 'instant',
      mode_strict: 'Strict', mode_balanced: 'Balanced', mode_relaxed: 'Relaxed',
      top_warned: 'Top Flagged Users',
      sim_title: 'Anti-Spam Message Tester', sim_input_lbl: 'Sample Telegram Message (English or Persian)',
      sim_fwd: 'Forwarded Message', sim_media: 'Has Media Attachment', sim_sticker: 'Sticker Message', sim_flood: 'Simulate Flood Burst',
      btn_test_msg: 'Run Policy Check', sim_result_title: 'Decision Breakdown', sim_verdict: 'Recommended Action',
      sim_score: 'Risk Score', sim_rules: 'Triggered Rules',
      locks_title: 'Content Locks & Defenses',
      lbl_max_warns: 'Max Warns', lbl_mute_mins: 'Mute (min)', lbl_flood_max: 'Flood Max',
      lbl_del_th: 'Delete Score', lbl_mute_th: 'Mute Score', lbl_ban_th: 'Ban Score',
      lists_title: 'Blocklist, Allowlist & Welcome',
      lbl_blocked: 'Blocked Words / Phrases (one per line)',
      lbl_allowed: 'Allowed Domains (one per line)',
      lbl_welcome: 'Welcome Template ({name}, {group})',
      btn_save_policy: 'Save Policy to SQLite',
      audit_title: 'Persistent Audit Log', btn_csv: 'Export CSV', btn_json: 'Export JSON', btn_filter: 'Filter',
      th_time: 'Time', th_action: 'Action', th_user: 'User', th_score: 'Score', th_reasons: 'Reasons', th_snippet: 'Snippet',
      botfather_title: '@BotFather /setcommands', btn_copy: 'Copy',
      launch_title: 'Launch Commands & Permissions',
      perms_note: 'Required group admin permissions for live moderation: Delete Messages, Ban/Restrict Members, and disabled Privacy Mode in @BotFather to inspect regular messages.',
      footer_note: 'Token never logged · Localhost console · Zero external CDNs',
      no_rules: 'No spam rules triggered — message allowed.',
      no_logs: 'No events match your current filter.',
      saved_ok: 'Policy saved to SQLite.',
      copied_ok: 'Copied to clipboard!'
    },
    fa: {
      subtitle: 'ربات مدیریت گروه تلگرام و ضد اسپم بدون وابستگی · Trueaminm',
      tab_overview: 'نمای کلی', tab_simulator: 'شبیه‌ساز اسپم', tab_policy: 'قوانین و قفل‌ها', tab_audit: 'گزارش رویدادها', tab_setup: 'راه‌اندازی ربات',
      kpi_scanned: 'پیام‌های بررسی‌شده', kpi_actions: 'اقدامات انجام‌شده', kpi_warns: 'اخطارهای فعال', kpi_raids: 'کپچاهای تأییدشده',
      recent_events: 'آخرین رویدادهای مدیریتی', btn_refresh: 'بروزرسانی',
      quick_mode: 'حالت حفاظتی سریع', instant_apply: 'آنی',
      mode_strict: 'سخت‌گیرانه', mode_balanced: 'متعادل', mode_relaxed: 'آزادتر',
      top_warned: 'کاربران دارای اخطار',
      sim_title: 'تست‌کننده زنده ضد اسپم', sim_input_lbl: 'پیام نمونه تلگرام (انگلیسی یا فارسی)',
      sim_fwd: 'پیام فورواردشده', sim_media: 'دارای رسانه / فایل', sim_sticker: 'پیام استیکر', sim_flood: 'شبیه‌سازی رگبار (Flood)',
      btn_test_msg: 'بررسی با قوانین فعلی', sim_result_title: 'نتیجه تحلیل', sim_verdict: 'اقدام پیشنهادی',
      sim_score: 'امتیاز ریسک', sim_rules: 'قوانین فعال‌شده',
      locks_title: 'قفل‌های محتوا و دفاع خودکار',
      lbl_max_warns: 'سقف اخطار', lbl_mute_mins: 'مدت میوت (دقیقه)', lbl_flood_max: 'سقف رگبار',
      lbl_del_th: 'امتیاز حذف', lbl_mute_th: 'امتیاز میوت', lbl_ban_th: 'امتیاز بن',
      lists_title: 'لیست سیاه، دامنه‌های مجاز و خوش‌آمدگویی',
      lbl_blocked: 'عبارات مسدود (هر خط یک مورد)',
      lbl_allowed: 'دامنه‌های مجاز (هر خط یک دامنه)',
      lbl_welcome: 'متن خوش‌آمدگویی ({name}, {group})',
      btn_save_policy: 'ذخیره در پایگاه‌داده SQLite',
      audit_title: 'تاریخچه کامل اقدامات', btn_csv: 'خروجی CSV', btn_json: 'خروجی JSON', btn_filter: 'فیلتر',
      th_time: 'زمان', th_action: 'اقدام', th_user: 'کاربر', th_score: 'ریسک', th_reasons: 'علت‌ها', th_snippet: 'بخشی از پیام',
      botfather_title: 'دستورات آماده @BotFather', btn_copy: 'کپی',
      launch_title: 'دستورات اجرا و دسترسی‌ها',
      perms_note: 'دسترسی‌های مورد نیاز ادمین گروه: حذف پیام‌ها، محدودکردن/مسدودسازی اعضا و غیرفعال‌کردن Privacy Mode در BotFather برای بررسی پیام‌های عادی.',
      footer_note: 'توکن هرگز لاگ نمی‌شود · کنسول محلی · بدون CDN خارجی',
      no_rules: 'هیچ قانون اسپمی فعال نشد — پیام مجاز است.',
      no_logs: 'رویدادی مطابق فیلتر پیدا نشد.',
      saved_ok: 'تنظیمات در SQLite ذخیره شد.',
      copied_ok: 'در کلیپ‌بورد کپی شد!'
    }
  };

  const LOCK_LABELS = {
    links: { en: 'Block Unauthorized Links', fa: 'مسدودسازی لینک‌های غیرمجاز' },
    invites: { en: 'Block Invite Links (t.me/+)', fa: 'مسدودسازی لینک دعوت تلگرام' },
    forwards: { en: 'Lock Forwarded Messages', fa: 'قفل پیام‌های فورواردشده' },
    media: { en: 'Lock Media Attachments', fa: 'قفل فایل و رسانه' },
    stickers: { en: 'Lock Stickers', fa: 'قفل استیکر' },
    caps: { en: 'Excessive CAPS Guard', fa: 'کنترل حروف بزرگ (CAPS)' },
    emoji_spam: { en: 'Emoji Spam Guard', fa: 'کنترل اسپم ایموجی' },
    raid: { en: 'Anti-Raid Join Burst', fa: 'تشخیص حمله ورود گروهی (Raid)' },
    captcha: { en: 'Inline Join Math Captcha', fa: 'کپچای ریاضی ورود اعضا' },
    zalgo: { en: 'Zalgo & Bidi Spoof Guard', fa: 'ضد Zalgo و کاراکترهای پنهان' }
  };

  let state = {
    lang: localStorage.getItem('gs_lang') || 'en',
    theme: localStorage.getItem('gs_theme') || 'matrix',
    policy: null
  };

  const $ = id => document.getElementById(id);
  const t = k => (I18N[state.lang] && I18N[state.lang][k]) || I18N.en[k] || k;

  function toast(msg) {
    const el = $('toast');
    el.textContent = msg;
    el.classList.add('show');
    clearTimeout(toast._tm);
    toast._tm = setTimeout(() => el.classList.remove('show'), 2500);
  }

  function applyTheme(th) {
    state.theme = ['matrix', 'amber', 'cyan', 'dracula'].includes(th) ? th : 'matrix';
    document.documentElement.setAttribute('data-theme', state.theme);
    localStorage.setItem('gs_theme', state.theme);
    document.querySelectorAll('.swatch').forEach(b => b.classList.toggle('active', b.dataset.t === state.theme));
  }

  function applyLang(ln) {
    state.lang = ln === 'fa' ? 'fa' : 'en';
    document.documentElement.lang = state.lang;
    document.documentElement.dir = state.lang === 'fa' ? 'rtl' : 'ltr';
    localStorage.setItem('gs_lang', state.lang);
    $('langBtn').textContent = state.lang === 'fa' ? 'EN' : 'فا';
    document.querySelectorAll('[data-i18n]').forEach(el => {
      const k = el.getAttribute('data-i18n');
      if (k) el.textContent = t(k);
    });
    if (state.policy) renderPolicyForm(state.policy);
  }

  function switchTab(id) {
    document.querySelectorAll('.tab-btn').forEach(b => b.classList.toggle('active', b.dataset.tab === id));
    document.querySelectorAll('.tab-panel').forEach(p => p.classList.toggle('active', p.id === 'panel-' + id));
    if (id === 'audit') fetchLogs();
  }

  function fmtTime(unixSec) {
    if (!unixSec) return '-';
    try {
      return new Date(unixSec * 1000).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' });
    } catch { return '-'; }
  }

  function safeEsc(s) {
    return String(s || '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
  }

  function renderOverview(data) {
    const st = data.stats || {};
    state.policy = data.policy || {};
    $('kpiScanned').textContent = st.scanned || 0;
    $('kpiMode').textContent = 'mode: ' + (state.policy.mode || 'balanced');
    $('kpiFlagged').textContent = st.flagged || 0;
    $('kpiRate').textContent = (st.block_rate || 0) + '% block rate';
    $('kpiWarnings').textContent = st.active_warnings || 0;
    $('kpiCaptchas').textContent = (st.pending_captchas || 0) + ' pending captchas';
    $('kpiVerified').textContent = st.captcha_passed || 0;
    $('kpiRaids').textContent = (st.raid_alerts || 0) + ' raid alerts';
    $('simModeMeta').textContent = state.policy.mode || 'balanced';

    document.querySelectorAll('.preset-btn').forEach(b => {
      b.classList.toggle('active', b.dataset.preset === state.policy.mode);
    });

    // Recent feed
    const feed = $('recentFeed');
    feed.innerHTML = '';
    (data.recent_logs || []).slice(0, 6).forEach(r => {
      const div = document.createElement('div');
      div.className = 'feed-item';
      const rs = (r.reasons || []).join(', ');
      div.innerHTML =
        `<div class="feed-top">` +
          `<span class="feed-user">@${safeEsc(r.username || r.user_id)}</span>` +
          `<span class="badge ${safeEsc(r.action)}">${safeEsc(r.action)}</span>` +
        `</div>` +
        `<div class="feed-snip">${safeEsc((r.snippet || '').replace(/\u202e/g, '[RLO]'))}</div>` +
        `<div class="feed-meta">${fmtTime(r.created_at)} · score=${r.risk_score || 0}${rs ? ' · ' + safeEsc(rs) : ''}</div>`;
      feed.appendChild(div);
    });

    // Action breakdown bars
    const bars = $('actionBars');
    bars.innerHTML = '';
    const map = st.actions_by_type || {};
    const total = Math.max(1, Object.values(map).reduce((a, b) => a + b, 0));
    ['BAN', 'MUTE', 'DELETE', 'WARN', 'RAID_ALERT', 'CAPTCHA_PASS'].forEach(k => {
      const val = map[k] || 0;
      const pct = Math.round((val * 100) / total);
      const cls = ['BAN', 'MUTE', 'RAID_ALERT'].includes(k) ? 'bad' : (['DELETE', 'WARN'].includes(k) ? 'warn' : '');
      const row = document.createElement('div');
      row.className = 'bar-row';
      row.innerHTML =
        `<div class="bar-head"><span>${k}</span><span>${val}</span></div>` +
        `<div class="bar-track"><div class="bar-fill ${cls}" style="width:${pct}%"></div></div>`;
      bars.appendChild(row);
    });

    // Top warned
    const tw = $('topWarnedList');
    tw.innerHTML = '';
    const list = st.top_warned || [];
    if (!list.length) {
      tw.innerHTML = '<div style="font-size:12px;color:var(--muted);">No active warnings.</div>';
    } else {
      list.forEach(u => {
        const d = document.createElement('div');
        d.className = 'feed-item';
        d.innerHTML = `<div class="feed-top"><span class="feed-user">@${safeEsc(u.username || u.user_id)}</span><span class="badge warn">${u.warns} warn</span></div>`;
        tw.appendChild(d);
      });
    }

    // BotFather commands menu
    if (Array.isArray(data.bot_commands)) {
      $('botCommandsBox').textContent = data.bot_commands.map(c => `${c.command} - ${c.description}`).join('\n');
    }

    renderPolicyForm(state.policy);
  }

  function renderPolicyForm(p) {
    const grid = $('locksGrid');
    grid.innerHTML = '';
    const locks = p.locks || {};
    Object.keys(LOCK_LABELS).forEach(k => {
      const lbl = document.createElement('label');
      lbl.className = 'lock-item';
      const sp = document.createElement('span');
      sp.textContent = LOCK_LABELS[k][state.lang] || LOCK_LABELS[k].en;
      const cb = document.createElement('input');
      cb.type = 'checkbox';
      cb.checked = !!locks[k];
      cb.dataset.lock = k;
      lbl.appendChild(sp);
      lbl.appendChild(cb);
      grid.appendChild(lbl);
    });
    $('inpMaxWarns').value = p.max_warns ?? 3;
    $('inpMuteMins').value = p.mute_minutes ?? 30;
    $('inpFloodMax').value = p.flood_max_msgs ?? 5;
    $('inpDelTh').value = p.delete_threshold ?? 50;
    $('inpMuteTh').value = p.mute_threshold ?? 75;
    $('inpBanTh').value = p.ban_threshold ?? 100;
    $('inpBlocked').value = (p.blocked_words || []).join('\n');
    $('inpAllowed').value = (p.allowed_domains || []).join('\n');
    $('inpWelcome').value = state.lang === 'fa' ? (p.welcome_fa || '') : (p.welcome_en || '');
  }

  async function fetchOverview() {
    const res = await fetch('/api/overview');
    if (res.ok) renderOverview(await res.json());
  }

  async function fetchLogs() {
    const q = encodeURIComponent($('logSearch').value.trim());
    const act = encodeURIComponent($('logActionFilter').value);
    const res = await fetch(`/api/logs?limit=100&q=${q}&action=${act}`);
    if (!res.ok) return;
    const data = await res.json();
    const tb = $('auditTableBody');
    tb.innerHTML = '';
    const rows = data.logs || [];
    if (!rows.length) {
      tb.innerHTML = `<tr><td colspan="6" style="color:var(--muted);text-align:center;">${t('no_logs')}</td></tr>`;
      return;
    }
    rows.forEach(r => {
      const tr = document.createElement('tr');
      tr.innerHTML =
        `<td class="mono">${fmtTime(r.created_at)}</td>` +
        `<td><span class="badge ${safeEsc(r.action)}">${safeEsc(r.action)}</span></td>` +
        `<td class="mono">@${safeEsc(r.username || r.user_id)}</td>` +
        `<td class="mono">${r.risk_score || 0}</td>` +
        `<td class="mono">${safeEsc((r.reasons || []).join(', '))}</td>` +
        `<td>${safeEsc((r.snippet || '').replace(/\u202e/g, '[RLO]'))}</td>`;
      tb.appendChild(tr);
    });
  }

  async function runSimulation() {
    const res = await fetch('/api/simulate', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        text: $('simText').value,
        is_forwarded: $('simFwd').checked,
        has_media: $('simMedia').checked,
        has_sticker: $('simSticker').checked,
        flood_burst: $('simFlood').checked
      })
    });
    if (!res.ok) return;
    const d = await res.json();
    const dec = d.decision;
    const act = dec.action.toUpperCase();
    const b = $('simActionBadge');
    b.textContent = act;
    b.className = 'badge ' + act;
    $('simScoreVal').textContent = `${dec.score} / 100`;
    const bar = $('simScoreBar');
    bar.style.width = `${dec.score}%`;
    bar.style.background = dec.score >= 75 ? 'var(--bad)' : (dec.score >= 35 ? 'var(--warn)' : 'var(--accent)');
    $('simModeMeta').textContent = d.policy_mode || 'balanced';

    const ul = $('simHits');
    ul.innerHTML = '';
    const hits = dec.rule_hits || [];
    if (!hits.length) {
      ul.innerHTML = `<li style="color:var(--accent);">${t('no_rules')}</li>`;
    } else {
      hits.forEach(h => {
        const li = document.createElement('li');
        li.innerHTML = `<span>${safeEsc(h.rule)} <small style="color:var(--muted);">(${safeEsc(h.detail)})</small></span><strong style="color:var(--warn);">+${h.points}</strong>`;
        ul.appendChild(li);
      });
    }
  }

  async function savePolicy() {
    const locks = {};
    document.querySelectorAll('#locksGrid input[data-lock]').forEach(cb => {
      locks[cb.dataset.lock] = cb.checked;
    });
    const payload = {
      locks,
      max_warns: Number($('inpMaxWarns').value),
      mute_minutes: Number($('inpMuteMins').value),
      flood_max_msgs: Number($('inpFloodMax').value),
      delete_threshold: Number($('inpDelTh').value),
      mute_threshold: Number($('inpMuteTh').value),
      ban_threshold: Number($('inpBanTh').value),
      blocked_words: $('inpBlocked').value.split(/\r?\n/).map(s => s.trim()).filter(Boolean),
      allowed_domains: $('inpAllowed').value.split(/\r?\n/).map(s => s.trim()).filter(Boolean)
    };
    if (state.lang === 'fa') payload.welcome_fa = $('inpWelcome').value;
    else payload.welcome_en = $('inpWelcome').value;

    const res = await fetch('/api/rules', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    });
    if (res.ok) {
      toast(t('saved_ok'));
      await fetchOverview();
    }
  }

  async function setPreset(name) {
    const res = await fetch('/api/rules', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ preset: name })
    });
    if (res.ok) {
      toast(`Preset: ${name}`);
      await fetchOverview();
    }
  }

  function init() {
    document.querySelectorAll('.swatch').forEach(b => b.addEventListener('click', () => applyTheme(b.dataset.t)));
    $('langBtn').addEventListener('click', () => applyLang(state.lang === 'en' ? 'fa' : 'en'));
    document.querySelectorAll('.tab-btn').forEach(b => b.addEventListener('click', () => switchTab(b.dataset.tab)));
    document.querySelectorAll('.preset-btn').forEach(b => b.addEventListener('click', () => setPreset(b.dataset.preset)));
    document.querySelectorAll('button[data-sample]').forEach(b => b.addEventListener('click', () => {
      $('simText').value = b.dataset.sample;
      runSimulation();
    }));

    $('refreshBtn').onclick = fetchOverview;
    $('runSimBtn').onclick = runSimulation;
    $('savePolicyBtn').onclick = savePolicy;
    $('applyFilterBtn').onclick = fetchLogs;
    $('logActionFilter').onchange = fetchLogs;
    $('copyCmdsBtn').onclick = () => {
      navigator.clipboard?.writeText($('botCommandsBox').textContent);
      toast(t('copied_ok'));
    };

    applyTheme(state.theme);
    applyLang(state.lang);
    fetchOverview().then(runSimulation).catch(() => {
      $('modeText').textContent = 'Start via python3 gramsentry.py';
    });
  }

  document.addEventListener('DOMContentLoaded', init);
})();
