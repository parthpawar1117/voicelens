import {
  waitForEvenAppBridge,
  AudioInputSource,
  TextContainerProperty,
  CreateStartUpPageContainer,
  TextContainerUpgrade,
  MenuContainerProperty,
  MenuItemProperty,
  RebuildPageContainer,
} from '@evenrealities/even_hub_sdk'
import { cancelReply, fetchInbox, prepareReply, reportUiState, sendReply, suggestReply, SERVER_URL } from './api'
import { classifyGesture, type Gesture } from './gestures'
import { initialNav, reduce, render, type AppEvent, type Nav } from './nav'
import type { Item } from './screens'
import { mountUi, setStatus, setTranscript } from './ui'

// Inbox + replies. nav.ts decides what happens; this file performs the side
// effects when the screen changes: microphone, upload, countdown, send.
// In the simulator the "G2 microphone" is your computer's microphone.

const POLL_MS = 700 // new messages show within about a second
const MENU_SMART = 1
const MENU_VOICE = 2

mountUi()
const bridge = await waitForEvenAppBridge()

let items: Item[] = []
let nav: Nav = initialNav(items)
let shown = ''
let online = false
let smart = false
let voiceOnly = false
let chunks: Uint8Array[] = []
let ticker: number | null = null
let drawing = false
let pendingDraw = false

function buildMenu(): MenuContainerProperty {
  return new MenuContainerProperty({
    menuItems: [
      new MenuItemProperty({ itemID: MENU_SMART, itemName: smart ? 'Smart: ON' : 'Smart: OFF' }),
      new MenuItemProperty({ itemID: MENU_VOICE, itemName: voiceOnly ? 'Filter: Voice' : 'Filter: All' }),
    ],
  })
}

function visibleItems(): Item[] {
  return voiceOnly ? items.filter(i => i.kind === 'voice') : items
}

function makeTextContainer(content: string): TextContainerProperty {
  return new TextContainerProperty({
    xPosition: 0,
    yPosition: 0,
    width: 576,
    height: 288,
    borderWidth: 0,
    borderColor: 5,
    paddingLength: 8,
    containerID: 1,
    containerName: 'main',
    content,
    isEventCapture: 1,
  })
}

const created = await bridge.createStartUpPageContainer(
  new CreateStartUpPageContainer({ containerTotalNum: 1, textObject: [makeTextContainer('VoiceLens\n\nConnecting...')] }),
)
if (created !== 0) setStatus('error', `createStartUpPageContainer failed: ${created}`)

// Register the menu via rebuild immediately after create — the SDK requires this
await bridge.rebuildPageContainer(
  new RebuildPageContainer({ containerTotalNum: 1, textObject: [makeTextContainer('VoiceLens\n\nConnecting...')], menuObject: buildMenu() }),
)

async function draw() {
  if (drawing) { pendingDraw = true; return }
  drawing = true
  // Safety: if the bridge call hangs, unstick after 2.5 s so pending draws aren't lost.
  const safetyTimer = window.setTimeout(() => { drawing = false; if (pendingDraw) { pendingDraw = false; void draw() } }, 2500)
  try {
    void reportUiState(SERVER_URL, nav)
    const content = online ? render(nav, visibleItems(), smart) : `VoiceLens\n\nCan't reach the VoiceLens server\n${SERVER_URL}\n\nStart it: server/run.py`
    if (content !== shown) {
      shown = content
      setTranscript(content, '')
      await bridge.textContainerUpgrade(new TextContainerUpgrade({ containerID: 1, containerName: 'main', content }))
    }
  } finally {
    window.clearTimeout(safetyTimer)
    drawing = false
    if (pendingDraw) { pendingDraw = false; void draw() }
  }
}

function stopTicker() {
  if (ticker !== null) { window.clearInterval(ticker); ticker = null }
}

// Run the side effects that belong to a screen change.
async function onTransition(prev: Nav, next: Nav) {
  if (prev.screen === next.screen) return

  if (next.screen === 'recording') {
    chunks = []
    await bridge.audioControl(true, AudioInputSource.Glasses)
  }
  if (prev.screen === 'recording') {
    await bridge.audioControl(false)
  }
  if (prev.screen === 'recording' && next.screen === 'thinking' && next.selectedId !== null) {
    const result = await prepareReply(SERVER_URL, next.selectedId, chunks)
    chunks = []
    dispatch(result.ok ? { type: 'draft', draft: result.draft } : { type: 'error', message: result.message })
  }
  if (next.screen === 'confirm') {
    stopTicker()
    ticker = window.setInterval(() => dispatch({ type: 'tick' }), 1000)
  }
  if (prev.screen === 'confirm') stopTicker()
  if (prev.screen === 'confirm' && next.screen === 'message' && prev.reply) {
    void cancelReply(SERVER_URL, prev.reply.draftId) // double tap during the countdown
  }
  if (next.screen === 'message' && prev.screen !== 'message') {
    if (next.selectedId !== null) {
      void suggestReply(SERVER_URL, next.selectedId).then(result => {
        dispatch({ type: 'suggest', suggestion: result.ok ? result.draft : null })
      })
    }
  }
  if (next.screen === 'sending' && next.reply) {
    const ok = await sendReply(SERVER_URL, next.reply.draftId, next.reply.format)
    dispatch(ok ? { type: 'sent' } : { type: 'error', message: 'Sending failed. Nothing was sent.' })
  }
  if (next.screen === 'sent') {
    window.setTimeout(() => dispatch({ type: 'done' }), 1200)
  }
}

let tapTimer: ReturnType<typeof window.setTimeout> | null = null

function dispatch(input: Gesture | AppEvent) {
  // Debounce single tap: hold 180ms in case a double-tap follows.
  // The simulator fires CLICK_EVENT immediately before DOUBLE_CLICK_EVENT,
  // causing an unwanted intermediate screen transition on every double-tap.
  if (input === 'tap') {
    if (tapTimer !== null) return // already waiting, ignore extra taps
    tapTimer = window.setTimeout(() => {
      tapTimer = null
      _commit('tap')
    }, 180)
    return
  }
  if (input === 'double_tap') {
    if (tapTimer !== null) { window.clearTimeout(tapTimer); tapTimer = null }
  }
  _commit(input)
}

function _commit(input: Gesture | AppEvent) {
  const prev = nav
  nav = reduce(nav, input, visibleItems())
  if (nav.screen === 'exit') {
    bridge.shutDownPageContainer(1)
    nav = { ...nav, screen: 'inbox' }
  }
  void draw()
  void onTransition(prev, nav)
}

async function handleMenuClick(itemID: number) {
  if (itemID === MENU_SMART) {
    const next = !smart
    await fetch(`${SERVER_URL}/smart-mode`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ enabled: next }) })
    smart = next
  } else if (itemID === MENU_VOICE) {
    voiceOnly = !voiceOnly
    nav = initialNav(visibleItems())
  }
  // Rebuild with updated menu labels; pass current content so display doesn't flicker
  await bridge.rebuildPageContainer(
    new RebuildPageContainer({ containerTotalNum: 1, textObject: [makeTextContainer(shown)], menuObject: buildMenu() }),
  )
  shown = '' // force draw() to push the latest render
  await draw()
}

async function poll() {
  const latest = await fetchInbox(SERVER_URL)
  online = latest !== null
  setStatus(online ? 'listening' : 'error', online ? `Connected · ${latest!.items.length} messages` : `Server offline: ${SERVER_URL}`)
  if (latest) {
    const wasEmpty = items.length === 0
    items = latest.items
    smart = latest.smart
    if (wasEmpty && nav.selectedId === null) nav = initialNav(visibleItems())
  }
  // Only push a draw from the poll loop on the inbox screen.
  // On message/recording/thinking/confirm screens the user is interacting;
  // a background bridge call would block their taps for 1–2 s.
  if (nav.screen === 'inbox') await draw()
}

const unsubscribe = bridge.onEvenHubEvent(event => {
  const pcm = event.audioEvent?.audioPcm
  if (pcm) {
    if (nav.screen === 'recording') chunks.push(new Uint8Array(pcm))
    return
  }
  const menuId = event.menuItemClickEvent?.itemID
  if (menuId) { void handleMenuClick(menuId); return }
  const gesture = classifyGesture(event)
  if (gesture === null) return
  if (gesture === 'exit') { void bridge.audioControl(false); unsubscribe(); return }
  dispatch(gesture)
})

await poll()
const timer = window.setInterval(() => void poll(), POLL_MS)
window.addEventListener('beforeunload', () => { window.clearInterval(timer); stopTicker(); unsubscribe() })
