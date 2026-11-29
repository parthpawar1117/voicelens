// Screens for the 576x288 G2 display, as plain text for one text container.
// The firmware has one proportional font and drops characters it lacks, so
// screens use plain ASCII (no emoji, no "·" or "…"). Sizes are conservative:
// the simulator fit ~60 chars x 11 lines; we use 48 x 10.

export const LINE_CHARS = 48
export const SCREEN_LINES = 10
const BODY_LINES = SCREEN_LINES - 2 // header + footer
const ITEMS_PER_SCREEN = 8 // single-line rows; 1 header + 8 items + 1 footer = SCREEN_LINES

export interface Item {
  id: number
  chat_name: string
  kind: 'voice' | 'text'
  text: string
  summary: string | null
  duration: number | null
  received_at: string
  source: string | null
}

export function wrap(text: string, width: number): string[] {
  const out: string[] = []
  for (const paragraph of text.split('\n')) {
    let line = ''
    for (let word of paragraph.split(/\s+/).filter(Boolean)) {
      while (word.length > width) {
        if (line) { out.push(line); line = '' }
        out.push(word.slice(0, width))
        word = word.slice(width)
      }
      if (!line) line = word
      else if (line.length + 1 + word.length <= width) line += ' ' + word
      else { out.push(line); line = word }
    }
    out.push(line)
  }
  return out
}

const clip = (s: string, n: number) => (s.length <= n ? s : s.slice(0, n - 3) + '...')

const withIndicator = (line: string, indicator: string) =>
  clip(line, LINE_CHARS - 1).padEnd(LINE_CHARS - 1) + indicator

function sourceBadge(item: Item): string {
  if (item.source === 'telegram') return '[TG]'
  if (item.source === 'whatsapp') return '[WA]'
  if (item.source === 'discord') return '[DC]'
  if (item.source === 'slack') return '[SL]'
  return '    '
}

function kindLabel(item: Item): string {
  if (item.kind === 'text') return 'text'
  const d = Math.round(item.duration ?? 0)
  return `voice ${Math.floor(d / 60)}:${String(d % 60).padStart(2, '0')}`
}

function kindMark(item: Item): string {
  if (item.kind === 'text') return 'txt'
  const d = Math.round(item.duration ?? 0)
  return `(v) ${Math.floor(d / 60)}:${String(d % 60).padStart(2, '0')}`
}

export function inboxScreen(items: Item[], selectedId: number | null, smart = false): string {
  if (items.length === 0) {
    return ['VoiceLens', '', 'No messages yet.', 'Texts and voice notes from your', 'picked chats will appear here.'].join('\n')
  }
  const selected = Math.max(0, items.findIndex(i => i.id === selectedId))
  const start = Math.min(Math.max(0, selected - (ITEMS_PER_SCREEN - 1)), Math.max(0, items.length - ITEMS_PER_SCREEN))
  const tag = smart ? ' SMART' : ''
  const canUp = start > 0
  const canDown = start + ITEMS_PER_SCREEN < items.length
  const headerBase = `VoiceLens${tag} | ${items.length} message${items.length === 1 ? '' : 's'}`
  const lines = [canUp ? withIndicator(headerBase, '▲') : clip(headerBase, LINE_CHARS)]
  for (const [offset, item] of items.slice(start, start + ITEMS_PER_SCREEN).entries()) {
    const mark = start + offset === selected ? '>' : ' '
    const name = clip(item.chat_name, 10)
    const km = kindMark(item)
    const snippet = (item.summary || item.text).replace(/\s+/g, ' ')
    const prefix = `${mark} ${sourceBadge(item)} ${item.received_at}  ${name}  ${km}  `
    lines.push(clip(prefix + snippet, LINE_CHARS))
  }
  const footerBase = 'swipe to move | tap to open'
  lines.push(canDown ? withIndicator(footerBase, '▼') : footerBase)
  return lines.join('\n')
}

const bodyLines = (item: Item) => wrap(item.text, LINE_CHARS)

export function messagePages(item: Item): number {
  return Math.max(1, Math.ceil(bodyLines(item).length / BODY_LINES))
}

export function messageScreen(item: Item, page: number, suggestion: string | null = null): string {
  const pages = messagePages(item)
  const p = Math.min(Math.max(0, page), pages - 1)
  const badge = sourceBadge(item).trim()
  const prefix = badge ? `${badge} ` : ''
  const canUp = p > 0
  const canDown = p < pages - 1
  const headerRaw = `${prefix}${clip(item.chat_name, 18)} | ${kindLabel(item)} | ${item.received_at}`
  const header = canUp ? withIndicator(headerRaw, '▲') : clip(headerRaw, LINE_CHARS)

  // Page 0 with a summary: show summary block before the full text
  if (p === 0 && item.summary) {
    const summaryLines = [`AI: ${item.summary}`, '---']
    const bodyBudget = BODY_LINES - summaryLines.length
    const body = bodyLines(item).slice(0, bodyBudget)
    const hintBase = suggestion
      ? `tap to send | hold to record | dbl-tap back`
      : pages > 1 ? `1/${pages} | swipe | dbl-tap back` : 'hold to reply | dbl-tap back'
    const hint = canDown ? withIndicator(hintBase, '▼') : hintBase
    const aiLine = suggestion ? clip(`reply: ${suggestion}`, LINE_CHARS) : null
    const lines = [header, ...summaryLines, ...body]
    if (aiLine) lines.push(aiLine)
    lines.push(hint)
    return lines.join('\n')
  }

  if (suggestion) {
    const body = bodyLines(item).slice(p * BODY_LINES, (p + 1) * (BODY_LINES - 1))
    const hintBase = `tap to send | hold to record | dbl-tap back`
    const hint = canDown ? withIndicator(hintBase, '▼') : hintBase
    return [header, ...body, clip(`reply: ${suggestion}`, LINE_CHARS), hint].join('\n')
  }
  const body = bodyLines(item).slice(p * BODY_LINES, (p + 1) * BODY_LINES)
  const hintBase = pages > 1 ? `${p + 1}/${pages} | swipe | dbl-tap back` : 'hold to reply | dbl-tap back'
  const hint = canDown ? withIndicator(hintBase, '▼') : hintBase
  return [header, ...body, hint].join('\n')
}
