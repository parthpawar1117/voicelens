"""HTML for the VoiceLens Telegram Mini App.

Served at GET /app — same FastAPI server as the inbox API, so all fetch()
calls use relative URLs (same-origin, no CORS). Works in both Telegram's
WebView and a standalone browser for testing.
"""

MINI_APP_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1, user-scalable=no">
<title>VoiceLens</title>
<script src="https://telegram.org/js/telegram-web-app.js"></script>
<style>
*{box-sizing:border-box;margin:0;padding:0}
:root{
  --bg:var(--tg-theme-bg-color,#1c1c1e);
  --text:var(--tg-theme-text-color,#ffffff);
  --hint:var(--tg-theme-hint-color,#8e8e93);
  --link:var(--tg-theme-link-color,#2ea6ff);
  --btn:var(--tg-theme-button-color,#2ea6ff);
  --btn-text:var(--tg-theme-button-text-color,#ffffff);
  --card:var(--tg-theme-secondary-bg-color,#2c2c2e);
}
html,body{background:var(--bg);color:var(--text);font-family:-apple-system,system-ui,'Helvetica Neue',sans-serif;min-height:100vh;padding-bottom:32px}
/* header */
.header{padding:24px 16px 8px;display:flex;align-items:center;gap:12px}
.logo{width:40px;height:40px;border-radius:12px;background:var(--btn);display:flex;align-items:center;justify-content:center;font-size:20px;flex-shrink:0}
.header-text h1{font-size:20px;font-weight:700;line-height:1.1}
.header-text p{font-size:13px;color:var(--hint);margin-top:3px}
/* section */
.section{padding:20px 16px 0}
.section-label{font-size:12px;font-weight:600;color:var(--hint);text-transform:uppercase;letter-spacing:.06em;margin-bottom:10px}
/* platform grid */
.platforms{display:grid;grid-template-columns:1fr 1fr;gap:10px}
.pcard{background:var(--card);border-radius:16px;padding:14px 14px 12px}
.pcard-name{font-size:14px;font-weight:600;margin-bottom:6px}
.pcard-status{font-size:12px;color:var(--hint);display:flex;align-items:center;gap:5px}
.dot{width:7px;height:7px;border-radius:50%;flex-shrink:0}
.dot-on{background:#34c759}
.dot-off{background:#636366}
/* chat cards */
.chat-card{background:var(--card);border-radius:16px;padding:14px;margin-bottom:10px}
.chat-top{display:flex;align-items:center;gap:8px;margin-bottom:11px}
.badge{font-size:10px;font-weight:800;padding:2px 7px;border-radius:7px;letter-spacing:.04em;flex-shrink:0}
.badge-tg{background:#2ea6ff22;color:#2ea6ff}
.badge-wa{background:#25d36622;color:#25d366}
.badge-dc{background:#5865f222;color:#7289da}
.badge-sl{background:#e01e5a22;color:#e01e5a}
.badge-mx{background:#ffffff15;color:#aaa}
.chat-name{font-size:14px;font-weight:500;flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
/* filter chips */
.chips{display:flex;gap:6px}
.chip{flex:1;padding:8px 2px;border-radius:10px;font-size:12px;font-weight:500;border:1.5px solid #3a3a3c;background:transparent;color:var(--hint);cursor:pointer;text-align:center;transition:background .12s,color .12s,border-color .12s;-webkit-tap-highlight-color:transparent}
.chip.on{background:var(--btn);color:var(--btn-text);border-color:var(--btn)}
.chip.on-muted{background:#ff453a18;color:#ff453a;border-color:#ff453a44}
/* states */
.empty{text-align:center;padding:40px 20px;color:var(--hint);font-size:14px;line-height:1.5}
.spinner{text-align:center;padding:28px;color:var(--hint);font-size:14px}
</style>
</head>
<body>

<div class="header">
  <div class="logo">&#x1F453;</div>
  <div class="header-text">
    <h1>VoiceLens</h1>
    <p>Control your G2 glasses notifications</p>
  </div>
</div>

<div class="section">
  <div class="section-label">Connected Platforms</div>
  <div class="platforms" id="platforms">
    <div class="pcard"><div class="pcard-name">Telegram</div><div class="pcard-status"><div class="dot dot-on"></div>Connected</div></div>
    <div class="pcard"><div class="pcard-name">WhatsApp</div><div class="pcard-status"><div class="dot dot-on"></div>Connected</div></div>
    <div class="pcard"><div class="pcard-name">Discord</div><div class="pcard-status"><div class="dot dot-on"></div>Connected</div></div>
    <div class="pcard"><div class="pcard-name">Slack</div><div class="pcard-status"><div class="dot dot-on"></div>Connected</div></div>
  </div>
</div>

<div class="section">
  <div class="section-label">Notification Settings</div>
  <div id="chats"><div class="spinner">Loading…</div></div>
</div>

<script>
const tg = window.Telegram?.WebApp;
if (tg) { tg.ready(); tg.expand(); }

const CHIPS = [
  { key: 'all',   label: 'All' },
  { key: 'voice', label: '🎙 Voice' },
  { key: 'text',  label: '💬 Text' },
  { key: 'muted', label: '🔕 Mute' },
];

const BADGE = { telegram:'TG', whatsapp:'WA', discord:'DC', slack:'SL' };
const BADGE_CLS = { telegram:'tg', whatsapp:'wa', discord:'dc', slack:'sl' };

function esc(s){ return String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;') }

function renderChats(chats) {
  const el = document.getElementById('chats');
  if (!chats.length) {
    el.innerHTML = '<div class="empty">No chats yet.<br>Messages from your connected apps will appear here as they arrive.</div>';
    return;
  }
  el.innerHTML = chats.map(c => {
    const src = c.source || 'matrix';
    const bcls = 'badge badge-' + (BADGE_CLS[src] || 'mx');
    const blbl = BADGE[src] || 'MX';
    const chips = CHIPS.map((f,i) => {
      const active = c.filter === f.key;
      const cls = active ? (f.key === 'muted' ? 'chip on-muted' : 'chip on') : 'chip';
      return `<button class="${cls}" onclick="pick(${c.chat_id},'${f.key}',this)">${esc(f.label)}</button>`;
    }).join('');
    return `<div class="chat-card" id="cc${c.chat_id}">
      <div class="chat-top"><span class="${bcls}">${blbl}</span><span class="chat-name">${esc(c.chat_name)}</span></div>
      <div class="chips">${chips}</div>
    </div>`;
  }).join('');
}

function pick(chatId, filter, btn) {
  // Optimistic update
  const card = document.getElementById('cc' + chatId);
  card.querySelectorAll('.chip').forEach((c, i) => {
    const active = CHIPS[i].key === filter;
    c.className = active ? (filter === 'muted' ? 'chip on-muted' : 'chip on') : 'chip';
  });
  fetch('/chats/' + chatId + '/filter', {
    method: 'POST',
    headers: {'Content-Type':'application/json'},
    body: JSON.stringify({ filter }),
  }).catch(() => loadChats());
}

async function loadChats() {
  try {
    const r = await fetch('/chats');
    const d = await r.json();
    renderChats(d.chats || []);
  } catch {
    document.getElementById('chats').innerHTML =
      '<div class="empty">Could not reach VoiceLens server.</div>';
  }
}

loadChats();
setInterval(loadChats, 5000);
</script>
</body>
</html>"""
