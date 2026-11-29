"""HTML for the VoiceLens Telegram Mini App."""

MINI_APP_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1,user-scalable=no">
<title>VoiceLens</title>
<script src="https://telegram.org/js/telegram-web-app.js"></script>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700;800;900&display=swap" rel="stylesheet">
<style>
*{box-sizing:border-box;margin:0;padding:0;-webkit-tap-highlight-color:transparent}
:root{
  --bg:#E8E8E8;
  --card:#fff;
  --dark:#111;
  --text:#111;
  --text2:#888;
  --text3:#C0C0C0;
  --stroke:rgba(0,0,0,0.1);
  --r:18px;
}
html,body{background:var(--bg);color:var(--text);font-family:'Inter',system-ui,sans-serif;min-height:100vh;-webkit-font-smoothing:antialiased}
.view{padding-bottom:56px}
.view.hidden{display:none}

/* ── Header ─────────────────────── */
.header{padding:28px 20px 0}
.wordmark{font-size:28px;font-weight:900;letter-spacing:-1px;line-height:1}
.wordmark span{font-weight:300;color:var(--text2)}
.subtitle{font-size:12px;color:var(--text3);margin-top:5px;letter-spacing:.02em}

/* ── Section ─────────────────────── */
.section{padding:22px 20px 0}
.section-label{font-size:10px;font-weight:700;text-transform:uppercase;letter-spacing:.14em;color:var(--text3);margin-bottom:12px}

/* ── Platform 2×2 grid ──────────── */
.p-grid{display:grid;grid-template-columns:1fr 1fr;gap:10px}
.p-card{
  background:var(--card);
  border-radius:var(--r);
  border:1px solid var(--stroke);
  aspect-ratio:1;
  display:flex;flex-direction:column;
  align-items:center;justify-content:center;
  text-align:center;
  cursor:pointer;position:relative;
  transition:transform .12s;
}
.p-card:active{transform:scale(.95)}
.p-card.live{border-color:#FF6600;border-width:1.5px}

/* status ring — empty when no chats, filled orange when active */
.p-dot{
  position:absolute;top:14px;right:14px;
  width:8px;height:8px;border-radius:50%;
  border:1.5px solid var(--text3);
  background:transparent;transition:all .25s;
}
.p-dot.on{background:#FF6600;border-color:#FF6600}

.p-name{font-size:15px;font-weight:800;letter-spacing:.04em;text-transform:uppercase;color:var(--text)}
.p-meta{font-size:11px;color:var(--text2);margin-top:5px;line-height:1.4}

/* ── Stats card (dark) ──────────── */
.stats-card{
  background:var(--dark);border-radius:var(--r);padding:20px;
}
.stats-head{display:flex;align-items:center;justify-content:space-between;margin-bottom:16px}
.stats-eyebrow{font-size:10px;font-weight:700;text-transform:uppercase;letter-spacing:.14em;color:rgba(255,255,255,.35)}
.stats-period{font-size:10px;color:rgba(255,255,255,.25);letter-spacing:.03em}
.stats-big{margin-bottom:20px}
.stat-num{font-size:48px;font-weight:900;letter-spacing:-3px;line-height:1;color:#fff}
.stat-lbl{font-size:9px;font-weight:700;text-transform:uppercase;letter-spacing:.12em;color:rgba(255,255,255,.35);margin-top:6px}
.graph-area{height:72px;width:100%}
.graph-area svg{width:100%;height:100%;display:block;overflow:visible}

/* ── Smart Mode card ──────────────── */
.smart-card{background:var(--card);border-radius:var(--r);border:1px solid var(--stroke);padding:20px}
.smart-row{display:flex;align-items:flex-start;gap:16px}
.smart-info{flex:1}
.smart-name{font-size:15px;font-weight:700}
.smart-desc{font-size:12px;color:var(--text2);line-height:1.6;margin-top:4px}
.smart-status{font-size:11px;color:var(--text3);margin-top:8px;min-height:14px}

/* iOS toggle — black */
.tog{position:relative;width:50px;height:30px;flex-shrink:0;margin-top:2px}
.tog input{opacity:0;width:0;height:0;position:absolute}
.tog-track{position:absolute;inset:0;background:#DCDCDC;border-radius:15px;cursor:pointer;transition:background .2s}
.tog-track::before{
  content:'';position:absolute;width:26px;height:26px;left:2px;top:2px;
  background:#fff;border-radius:50%;transition:transform .2s;
  box-shadow:0 1px 4px rgba(0,0,0,0.2);
}
input:checked+.tog-track{background:var(--dark)}
input:checked+.tog-track::before{transform:translateX(20px)}

/* ── Detail view ─────────────────── */
.detail-bar{
  padding:14px 20px;display:flex;align-items:center;gap:14px;
  background:var(--bg);position:sticky;top:0;z-index:10;
}
.back{
  width:34px;height:34px;border-radius:50%;background:var(--card);
  border:1px solid var(--stroke);display:flex;align-items:center;justify-content:center;
  cursor:pointer;color:var(--text);transition:opacity .15s;flex-shrink:0;
}
.back:active{opacity:.4}
.back svg{width:14px;height:14px;fill:none;stroke:currentColor;stroke-width:2.5;stroke-linecap:round;stroke-linejoin:round}
.detail-title{font-size:17px;font-weight:700}
.detail-sub{font-size:11px;color:var(--text2);margin-top:1px}

/* ── Chat list ───────────────────── */
.chat-list{background:var(--card);border-radius:var(--r);border:1px solid var(--stroke);overflow:hidden}
.chat-row{padding:14px 16px;border-bottom:1px solid var(--stroke)}
.chat-list .chat-row:last-child{border-bottom:none}
.chat-name{font-size:14px;font-weight:500;margin-bottom:11px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}

/* Segmented */
.seg{display:flex;background:var(--bg);border-radius:9px;padding:3px;gap:2px}
.seg-btn{flex:1;padding:6px 2px;border-radius:7px;border:none;background:transparent;color:var(--text2);font-size:11px;font-weight:500;cursor:pointer;font-family:inherit;transition:all .1s}
.seg-btn.active-all,.seg-btn.active-voice,.seg-btn.active-text{background:#fff;color:var(--text);font-weight:700;box-shadow:0 1px 3px rgba(0,0,0,0.1)}
.seg-btn.active-muted{background:var(--dark);color:#fff;font-weight:700}

/* Misc */
.empty{text-align:center;padding:44px 24px;color:var(--text2);font-size:13px;line-height:1.6}
.empty-title{font-size:14px;font-weight:600;color:var(--text);margin-bottom:8px}
</style>
</head>
<body>

<!-- HOME -->
<div id="view-home" class="view">
  <div class="header">
    <div class="wordmark">Voice<span>Lens</span></div>
    <div class="subtitle">G2 glasses · notification control</div>
  </div>

  <div class="section">
    <div class="section-label">Platforms</div>
    <div class="p-grid">
      <div class="p-card" id="card-telegram" onclick="openPlatform('telegram')">
        <div class="p-dot" id="dot-telegram"></div>
        <div class="p-name">Telegram</div>
        <div class="p-meta" id="meta-telegram"></div>
      </div>
      <div class="p-card" id="card-whatsapp" onclick="openPlatform('whatsapp')">
        <div class="p-dot" id="dot-whatsapp"></div>
        <div class="p-name">WhatsApp</div>
        <div class="p-meta" id="meta-whatsapp"></div>
      </div>
      <div class="p-card" id="card-discord" onclick="openPlatform('discord')">
        <div class="p-dot" id="dot-discord"></div>
        <div class="p-name">Discord</div>
        <div class="p-meta" id="meta-discord"></div>
      </div>
      <div class="p-card" id="card-slack" onclick="openPlatform('slack')">
        <div class="p-dot" id="dot-slack"></div>
        <div class="p-name">Slack</div>
        <div class="p-meta" id="meta-slack"></div>
      </div>
    </div>
  </div>

  <!-- Inbox stats — counts + activity graph from /inbox -->
  <div class="section">
    <div class="section-label">Inbox</div>
    <div class="stats-card">
      <div class="stats-head">
        <div class="stats-eyebrow">All Platforms</div>
        <div class="stats-period">This session</div>
      </div>
      <div class="stats-big">
        <div class="stat-num" id="stat-total">0</div>
        <div class="stat-lbl">Notifications captured</div>
      </div>
      <div class="graph-area">
        <svg id="notify-graph" preserveAspectRatio="none" xmlns="http://www.w3.org/2000/svg"></svg>
      </div>
    </div>
  </div>

  <!-- Smart Mode -->
  <div class="section">
    <div class="section-label">AI</div>
    <div class="smart-card">
      <div class="smart-row">
        <div class="smart-info">
          <div class="smart-name">Smart Inbox</div>
          <div class="smart-desc">Scores messages by urgency. The most important ones float to the top of your G2 display.</div>
          <div class="smart-status" id="smart-status"></div>
        </div>
        <label class="tog">
          <input type="checkbox" id="smart-toggle" onchange="toggleSmart(this.checked)">
          <span class="tog-track"></span>
        </label>
      </div>
    </div>
  </div>
</div>

<!-- DETAIL VIEW -->
<div id="view-platform" class="view hidden">
  <div class="detail-bar">
    <button class="back" onclick="goHome()">
      <svg viewBox="0 0 24 24"><polyline points="15 18 9 12 15 6"/></svg>
    </button>
    <div>
      <div class="detail-title" id="detail-title"></div>
      <div class="detail-sub" id="detail-sub"></div>
    </div>
  </div>
  <div class="section">
    <div class="section-label">Per-Chat Notifications</div>
    <div id="chat-list"><div class="empty"><div class="empty-title">Loading</div></div></div>
  </div>
</div>

<script>
const tg = window.Telegram?.WebApp;
if (tg) { tg.ready(); tg.expand(); tg.setBackgroundColor('#E8E8E8'); }

let _chats = [], _inboxItems = [], _currentPlatform = null, _smartEnabled = false;
const P_NAMES = { telegram:'Telegram', whatsapp:'WhatsApp', discord:'Discord', slack:'Slack' };
const FILTERS = [{key:'all',label:'All'},{key:'voice',label:'Voice'},{key:'text',label:'Text'},{key:'muted',label:'Mute'}];

function esc(s){return String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;')}

function renderGraph(){
  const svg = document.getElementById('notify-graph');
  if (!svg) return;
  const BUCKETS = 16, BUCKET_MS = 15 * 60 * 1000;
  const now = Date.now();
  const counts = Array(BUCKETS).fill(0);
  _inboxItems.forEach(item => {
    if (!item.ts_ms) return;
    const b = Math.floor((now - item.ts_ms) / BUCKET_MS);
    if (b >= 0 && b < BUCKETS) counts[BUCKETS - 1 - b]++;
  });
  const max = Math.max(1, ...counts);
  const W = 280, H = 72, gap = 4;
  const barW = (W - gap * (BUCKETS - 1)) / BUCKETS;
  svg.setAttribute('viewBox', `0 0 ${W} ${H}`);
  svg.innerHTML = counts.map((c, i) => {
    const h = Math.max(3, (c / max) * H);
    const x = i * (barW + gap);
    const y = H - h;
    const op = c > 0 ? '1' : '0.12';
    return `<rect x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${barW.toFixed(1)}" height="${h.toFixed(1)}" rx="3" fill="#FF6600" fill-opacity="${op}"/>`;
  }).join('');
}

function openPlatform(src){
  _currentPlatform = src;
  const chats = _chats.filter(c => c.source === src);
  document.getElementById('detail-title').textContent = P_NAMES[src] || src;
  document.getElementById('detail-sub').textContent = chats.length ? 'Monitoring' : 'No chats yet';
  renderChatList(chats);
  document.getElementById('view-home').classList.add('hidden');
  document.getElementById('view-platform').classList.remove('hidden');
  window.scrollTo(0, 0);
}

function goHome(){
  _currentPlatform = null;
  document.getElementById('view-platform').classList.add('hidden');
  document.getElementById('view-home').classList.remove('hidden');
  window.scrollTo(0, 0);
}

function renderChatList(chats){
  const el = document.getElementById('chat-list');
  if (!chats.length) {
    el.innerHTML = '<div class="empty"><div class="empty-title">No chats yet</div>Messages will appear here as they arrive on your glasses.</div>';
    return;
  }
  el.innerHTML = '<div class="chat-list">' + chats.map(c => {
    const segs = FILTERS.map(f =>
      `<button class="seg-btn${c.filter === f.key ? ' active-' + f.key : ''}" onclick="pick(${c.chat_id},'${f.key}')">${esc(f.label)}</button>`
    ).join('');
    return `<div class="chat-row" id="cr${c.chat_id}"><div class="chat-name">${esc(c.chat_name)}</div><div class="seg">${segs}</div></div>`;
  }).join('') + '</div>';
}

function pick(chatId, filter){
  const row = document.getElementById('cr' + chatId);
  row.querySelectorAll('.seg-btn').forEach((b, i) => {
    b.className = FILTERS[i].key === filter ? 'seg-btn active-' + filter : 'seg-btn';
  });
  _chats = _chats.map(c => c.chat_id === chatId ? { ...c, filter } : c);
  updateMeta();
  fetch('/chats/' + chatId + '/filter', {
    method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({filter}),
  }).catch(() => loadChats());
}

function updateMeta(){
  const srcCount = {};
  _inboxItems.forEach(i => { if (i.source) srcCount[i.source] = (srcCount[i.source] || 0) + 1; });
  ['telegram','whatsapp','discord','slack'].forEach(src => {
    const chats = _chats.filter(c => c.source === src);
    const msgs  = srcCount[src] || 0;
    const dot  = document.getElementById('dot-' + src);
    const meta = document.getElementById('meta-' + src);
    const card = document.getElementById('card-' + src);
    const active = chats.length > 0;
    if (card) card.classList.toggle('live', active);
    if (dot)  dot.className = active ? 'p-dot on' : 'p-dot';
    if (!meta) return;
    meta.textContent = '';
  });
  document.getElementById('stat-total').textContent = _inboxItems.length;
  renderGraph();
}

function setSmartUi(enabled, msg){
  _smartEnabled = enabled;
  document.getElementById('smart-toggle').checked = enabled;
  document.getElementById('smart-status').textContent =
    msg !== undefined ? msg : (enabled ? 'AI ranking active' : '');
}

async function loadSmartMode(){
  try{ const r = await fetch('/smart-mode'); const d = await r.json(); setSmartUi(d.enabled); }catch{}
}

async function toggleSmart(on){
  document.getElementById('smart-status').textContent = on ? 'Enabling…' : 'Disabling…';
  try{
    const r = await fetch('/smart-mode', {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({enabled:on})});
    if (!r.ok) throw new Error('server error');
    const d = await r.json(); setSmartUi(d.enabled, d.enabled ? 'AI ranking active' : '');
  }catch{
    document.getElementById('smart-status').textContent = 'Error — try again';
    document.getElementById('smart-toggle').checked = _smartEnabled;
  }
}

async function loadChats(){
  try{
    const r = await fetch('/chats'); const d = await r.json();
    _chats = d.chats || []; updateMeta();
    if (_currentPlatform) renderChatList(_chats.filter(c => c.source === _currentPlatform));
  }catch{
    ['telegram','whatsapp','discord','slack'].forEach(src => {
      const el = document.getElementById('meta-' + src);
      if (el && !el.textContent) el.textContent = 'No chats';
    });
  }
}

async function loadInbox(){
  try{ const r = await fetch('/inbox'); const d = await r.json(); _inboxItems = d.items || []; updateMeta(); }catch{}
}

// SSE replaces inbox polling — server pushes on every change, no timer throttling
function connectInboxSSE(){
  const es = new EventSource('/inbox/stream');
  es.onmessage = e => {
    try { const d = JSON.parse(e.data); _inboxItems = d.items || []; updateMeta(); } catch{}
  };
  es.onerror = () => { es.close(); setTimeout(connectInboxSSE, 3000); };
}
connectInboxSSE();

loadChats(); loadSmartMode(); loadInbox();
setInterval(loadChats, 4000);

// Refresh chats when user returns; inbox is handled by SSE
function onResume(){ loadChats(); loadInbox(); }
document.addEventListener('visibilitychange', () => { if (!document.hidden) onResume(); });
window.addEventListener('focus', onResume);
if (tg) {
  tg.onEvent('activated', onResume);
  tg.onEvent('viewportChanged', onResume);
}
</script>
</body>
</html>"""
