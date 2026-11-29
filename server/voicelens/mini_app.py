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
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Space+Mono:wght@400;700&family=Inter:wght@400;500;600;700&display=swap" rel="stylesheet">
<style>
*{box-sizing:border-box;margin:0;padding:0;-webkit-tap-highlight-color:transparent}
:root{
  --bg:#000;
  --surface:#0F0F0F;
  --surface2:#1A1A1A;
  --border:rgba(255,255,255,0.08);
  --border2:rgba(255,255,255,0.14);
  --text:#FFFFFF;
  --text2:#888;
  --text3:#444;
  --red:#FF0000;
  --red-dim:rgba(255,0,0,0.1);
  --r:12px;
}
html,body{
  background:var(--bg);
  color:var(--text);
  font-family:'Inter',system-ui,sans-serif;
  min-height:100vh;
  font-size:15px;
  -webkit-font-smoothing:antialiased;
}

/* ── Views ───────────────────────────────────────────────── */
.view{padding-bottom:48px}
.view.hidden{display:none}

/* ── Header ─────────────────────────────────────────────── */
.top-bar{
  padding:24px 20px 20px;
  border-bottom:1px solid var(--border);
}
.top-wordmark{
  font-family:'Space Mono',monospace;
  font-size:22px;font-weight:700;letter-spacing:-.5px;
  line-height:1;
}
.top-wordmark span{color:var(--red)}
.top-sub{font-size:12px;color:var(--text2);margin-top:5px;letter-spacing:.02em}

/* ── Detail bar ──────────────────────────────────────────── */
.detail-bar{
  padding:16px 20px;
  display:flex;align-items:center;gap:14px;
  border-bottom:1px solid var(--border);
}
.back-btn{
  width:32px;height:32px;border-radius:50%;
  background:var(--surface2);border:1px solid var(--border2);
  cursor:pointer;display:flex;align-items:center;justify-content:center;
  color:var(--text);transition:opacity .15s;flex-shrink:0;
}
.back-btn:active{opacity:.5}
.back-btn svg{width:14px;height:14px;fill:none;stroke:currentColor;stroke-width:2.5;stroke-linecap:round;stroke-linejoin:round}
.detail-title{font-size:16px;font-weight:600;letter-spacing:-.2px}
.detail-sub{font-size:12px;color:var(--text2);margin-top:1px}

/* ── Section ─────────────────────────────────────────────── */
.section{padding:24px 20px 0}
.section-label{
  font-family:'Space Mono',monospace;
  font-size:10px;font-weight:700;color:var(--text2);
  text-transform:uppercase;letter-spacing:.12em;margin-bottom:14px;
}

/* ── Platform rows ───────────────────────────────────────── */
.platform-list{border:1px solid var(--border);border-radius:var(--r);overflow:hidden}
.platform-row{
  display:flex;align-items:center;gap:14px;
  padding:16px;cursor:pointer;
  border-bottom:1px solid var(--border);
  transition:background .1s;
  background:var(--surface);
}
.platform-list .platform-row:last-child{border-bottom:none}
.platform-row:active{background:var(--surface2)}
.p-icon{
  width:36px;height:36px;border-radius:8px;
  display:flex;align-items:center;justify-content:center;
  font-family:'Space Mono',monospace;
  font-size:11px;font-weight:700;letter-spacing:.04em;
  flex-shrink:0;border:1px solid var(--border2);
}
.icon-tg{color:#2AABEE;border-color:rgba(42,171,238,.25)}
.icon-wa{color:#25D366;border-color:rgba(37,211,102,.25)}
.icon-dc{color:#7289DA;border-color:rgba(114,137,218,.25)}
.icon-sl{color:#E01E5A;border-color:rgba(224,30,90,.25)}
.p-info{flex:1;min-width:0}
.p-name{font-size:15px;font-weight:600}
.p-meta{font-size:12px;color:var(--text2);margin-top:3px}
.p-chevron{color:var(--text3);flex-shrink:0}
.p-chevron svg{width:14px;height:14px;fill:none;stroke:currentColor;stroke-width:2.5;stroke-linecap:round;stroke-linejoin:round}

/* ── Smart Mode ──────────────────────────────────────────── */
.smart-card{
  border:1px solid var(--border);border-radius:var(--r);
  background:var(--surface);overflow:hidden;
}
.smart-inner{padding:16px}
.smart-row{display:flex;align-items:flex-start;gap:14px}
.smart-info{flex:1}
.smart-name{font-size:15px;font-weight:600;margin-bottom:4px}
.smart-desc{font-size:13px;color:var(--text2);line-height:1.55}
.smart-meta{
  font-size:11px;color:var(--red);margin-top:10px;min-height:14px;
  font-family:'Space Mono',monospace;letter-spacing:.02em;
}
.smart-actions{
  border-top:1px solid var(--border);padding:12px 16px;
}
.rescore-btn{
  width:100%;padding:11px;border-radius:8px;border:1px solid var(--border2);
  background:transparent;color:var(--text2);
  font-size:13px;font-weight:500;cursor:pointer;
  transition:all .15s;letter-spacing:.02em;
}
.rescore-btn:not(:disabled):hover{border-color:var(--red);color:var(--red)}
.rescore-btn:disabled{opacity:.3;cursor:default}

/* iOS toggle */
.toggle-wrap{position:relative;width:48px;height:28px;flex-shrink:0;margin-top:2px}
.toggle-wrap input{opacity:0;width:0;height:0;position:absolute}
.slider{
  position:absolute;inset:0;background:var(--surface2);
  border:1px solid var(--border2);border-radius:34px;
  cursor:pointer;transition:all .2s;
}
.slider::before{
  content:'';position:absolute;width:22px;height:22px;
  left:2px;bottom:2px;background:#fff;border-radius:50%;
  transition:transform .2s;
}
input:checked+.slider{background:var(--red);border-color:var(--red)}
input:checked+.slider::before{transform:translateX(20px)}

/* ── Chat list ───────────────────────────────────────────── */
.chat-list{border:1px solid var(--border);border-radius:var(--r);overflow:hidden}
.chat-row{
  background:var(--surface);padding:16px;
  border-bottom:1px solid var(--border);
}
.chat-list .chat-row:last-child{border-bottom:none}
.chat-row-name{
  font-size:15px;font-weight:500;margin-bottom:12px;
  overflow:hidden;text-overflow:ellipsis;white-space:nowrap;
}

/* Segmented control */
.seg{
  display:flex;background:var(--surface2);
  border-radius:8px;padding:3px;gap:3px;
  border:1px solid var(--border);
}
.seg-btn{
  flex:1;padding:7px 2px;border-radius:6px;border:none;
  background:transparent;color:var(--text2);
  font-size:12px;font-weight:500;cursor:pointer;
  transition:all .12s;letter-spacing:.01em;
}
.seg-btn.active-all,.seg-btn.active-voice,.seg-btn.active-text{
  background:var(--red);color:#fff;font-weight:600;
}
.seg-btn.active-muted{
  background:var(--surface);color:var(--text2);
  border:1px solid var(--border2);
}
.seg-btn:not([class*="active"]):active{color:var(--text)}

/* ── Empty / spinner ─────────────────────────────────────── */
.empty{
  text-align:center;padding:48px 24px;
  color:var(--text2);font-size:13px;line-height:1.6;
}
.empty-title{
  font-family:'Space Mono',monospace;
  font-size:13px;font-weight:700;color:var(--text);
  margin-bottom:8px;letter-spacing:.02em;
}
.spinner{text-align:center;padding:36px;color:var(--text2);font-size:12px;
  font-family:'Space Mono',monospace;letter-spacing:.05em}
</style>
</head>
<body>

<!-- ── Home View ─────────────────────────────────────────── -->
<div id="view-home" class="view">

  <div class="top-bar">
    <div class="top-wordmark">Voice<span>Lens</span></div>
    <div class="top-sub">G2 glasses notification control</div>
  </div>

  <div class="section">
    <div class="section-label">Platforms</div>
    <div class="platform-list">
      <div class="platform-row" onclick="openPlatform('telegram')">
        <div class="p-icon icon-tg">TG</div>
        <div class="p-info">
          <div class="p-name">Telegram</div>
          <div class="p-meta" id="meta-telegram">Loading…</div>
        </div>
        <div class="p-chevron"><svg viewBox="0 0 24 24"><polyline points="9 18 15 12 9 6"/></svg></div>
      </div>
      <div class="platform-row" onclick="openPlatform('whatsapp')">
        <div class="p-icon icon-wa">WA</div>
        <div class="p-info">
          <div class="p-name">WhatsApp</div>
          <div class="p-meta" id="meta-whatsapp">Loading…</div>
        </div>
        <div class="p-chevron"><svg viewBox="0 0 24 24"><polyline points="9 18 15 12 9 6"/></svg></div>
      </div>
      <div class="platform-row" onclick="openPlatform('discord')">
        <div class="p-icon icon-dc">DC</div>
        <div class="p-info">
          <div class="p-name">Discord</div>
          <div class="p-meta" id="meta-discord">Loading…</div>
        </div>
        <div class="p-chevron"><svg viewBox="0 0 24 24"><polyline points="9 18 15 12 9 6"/></svg></div>
      </div>
      <div class="platform-row" onclick="openPlatform('slack')">
        <div class="p-icon icon-sl">SL</div>
        <div class="p-info">
          <div class="p-name">Slack</div>
          <div class="p-meta" id="meta-slack">Loading…</div>
        </div>
        <div class="p-chevron"><svg viewBox="0 0 24 24"><polyline points="9 18 15 12 9 6"/></svg></div>
      </div>
    </div>
  </div>

  <div class="section">
    <div class="section-label">AI Priority</div>
    <div class="smart-card">
      <div class="smart-inner">
        <div class="smart-row">
          <div class="smart-info">
            <div class="smart-name">Smart Inbox</div>
            <div class="smart-desc">Scores messages by urgency and recency. The most important ones surface to the top of your G2 display, ranked by AI.</div>
          </div>
          <label class="toggle-wrap">
            <input type="checkbox" id="smart-toggle" onchange="toggleSmart(this.checked)">
            <span class="slider"></span>
          </label>
        </div>
        <div class="smart-meta" id="smart-meta"></div>
      </div>
      <div class="smart-actions">
        <button class="rescore-btn" id="rescore-btn" onclick="rescore()" disabled>Refresh Scores</button>
      </div>
    </div>
  </div>

</div>

<!-- ── Platform Detail View ───────────────────────────────── -->
<div id="view-platform" class="view hidden">

  <div class="detail-bar">
    <button class="back-btn" onclick="goHome()">
      <svg viewBox="0 0 24 24"><polyline points="15 18 9 12 15 6"/></svg>
    </button>
    <div>
      <div class="detail-title" id="detail-title"></div>
      <div class="detail-sub" id="detail-sub"></div>
    </div>
  </div>

  <div class="section">
    <div class="section-label">Per-Chat Notifications</div>
    <div id="chat-list"><div class="spinner">LOADING...</div></div>
  </div>

</div>

<script>
const tg = window.Telegram?.WebApp;
if (tg) { tg.ready(); tg.expand(); tg.setBackgroundColor('#000000'); }

let _allChats = [];
let _currentPlatform = null;
let _smartEnabled = false;

const PLATFORM_NAMES = {
  telegram:'Telegram', whatsapp:'WhatsApp', discord:'Discord', slack:'Slack',
};
const FILTERS = [
  { key:'all',   label:'All'   },
  { key:'voice', label:'Voice' },
  { key:'text',  label:'Text'  },
  { key:'muted', label:'Mute'  },
];

function esc(s) {
  return String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
}

function openPlatform(source) {
  _currentPlatform = source;
  document.getElementById('detail-title').textContent = PLATFORM_NAMES[source] || source;
  const chats = _allChats.filter(c => c.source === source);
  document.getElementById('detail-sub').textContent =
    chats.length
      ? chats.length + ' chat' + (chats.length !== 1 ? 's' : '') + ' being monitored'
      : 'No chats seen yet';
  renderChatList(chats);
  document.getElementById('view-home').classList.add('hidden');
  document.getElementById('view-platform').classList.remove('hidden');
  window.scrollTo(0,0);
}

function goHome() {
  _currentPlatform = null;
  document.getElementById('view-platform').classList.add('hidden');
  document.getElementById('view-home').classList.remove('hidden');
  window.scrollTo(0,0);
}

function renderChatList(chats) {
  const el = document.getElementById('chat-list');
  if (!chats.length) {
    el.innerHTML = '<div class="empty"><div class="empty-title">NO CHATS YET</div>Messages from this platform will appear here as they arrive on your glasses.</div>';
    return;
  }
  el.innerHTML = '<div class="chat-list">' + chats.map(c => {
    const segs = FILTERS.map(f => {
      const cls = c.filter === f.key ? 'seg-btn active-' + f.key : 'seg-btn';
      return '<button class="' + cls + '" onclick="pick(' + c.chat_id + ',\'' + f.key + '\',this)">' + esc(f.label) + '</button>';
    }).join('');
    return '<div class="chat-row" id="cr' + c.chat_id + '">' +
      '<div class="chat-row-name">' + esc(c.chat_name) + '</div>' +
      '<div class="seg">' + segs + '</div>' +
      '</div>';
  }).join('') + '</div>';
}

function pick(chatId, filter, btn) {
  const row = document.getElementById('cr' + chatId);
  row.querySelectorAll('.seg-btn').forEach((b, i) => {
    b.className = FILTERS[i].key === filter ? 'seg-btn active-' + filter : 'seg-btn';
  });
  _allChats = _allChats.map(c => c.chat_id === chatId ? { ...c, filter } : c);
  updatePlatformMeta();
  fetch('/chats/' + chatId + '/filter', {
    method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify({ filter }),
  }).catch(() => loadChats());
}

function updatePlatformMeta() {
  ['telegram','whatsapp','discord','slack'].forEach(src => {
    const chats = _allChats.filter(c => c.source === src);
    const el = document.getElementById('meta-' + src);
    if (!el) return;
    if (!chats.length) { el.textContent = 'No chats yet'; return; }
    const muted = chats.filter(c => c.filter === 'muted').length;
    const active = chats.length - muted;
    el.textContent = active + ' active' + (muted ? ' · ' + muted + ' muted' : '');
  });
}

function setSmartUi(enabled, msg) {
  _smartEnabled = enabled;
  document.getElementById('smart-toggle').checked = enabled;
  document.getElementById('rescore-btn').disabled = !enabled;
  const m = document.getElementById('smart-meta');
  if (msg !== undefined) m.textContent = msg;
  else m.textContent = enabled ? 'AI ranking active' : '';
}

async function loadSmartMode() {
  try {
    const r = await fetch('/smart-mode');
    const d = await r.json();
    setSmartUi(d.enabled);
  } catch {}
}

async function toggleSmart(on) {
  document.getElementById('rescore-btn').disabled = true;
  document.getElementById('smart-meta').textContent = on ? 'Scoring...' : 'Disabling...';
  try {
    const r = await fetch('/smart-mode', {
      method:'POST', headers:{'Content-Type':'application/json'},
      body: JSON.stringify({ enabled: on }),
    });
    const d = await r.json();
    setSmartUi(d.enabled, d.enabled ? 'AI ranking active' : '');
  } catch {
    document.getElementById('smart-meta').textContent = 'Error — try again';
    document.getElementById('smart-toggle').checked = _smartEnabled;
    document.getElementById('rescore-btn').disabled = !_smartEnabled;
  }
}

async function rescore() {
  const btn = document.getElementById('rescore-btn');
  btn.disabled = true;
  document.getElementById('smart-meta').textContent = 'Re-scoring...';
  try {
    await fetch('/smart-mode/rescore', { method:'POST' });
    document.getElementById('smart-meta').textContent = 'Scores refreshed';
  } catch {
    document.getElementById('smart-meta').textContent = 'Error refreshing';
  }
  btn.disabled = false;
}

async function loadChats() {
  try {
    const r = await fetch('/chats');
    const d = await r.json();
    _allChats = d.chats || [];
    updatePlatformMeta();
    if (_currentPlatform) {
      renderChatList(_allChats.filter(c => c.source === _currentPlatform));
    }
  } catch {
    ['telegram','whatsapp','discord','slack'].forEach(src => {
      const el = document.getElementById('meta-' + src);
      if (el && el.textContent === 'Loading…') el.textContent = 'Could not load';
    });
  }
}

loadChats();
loadSmartMode();
setInterval(loadChats, 5000);
</script>
</body>
</html>"""
