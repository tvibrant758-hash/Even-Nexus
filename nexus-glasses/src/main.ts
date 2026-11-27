import {
  waitForEvenAppBridge,
  TextContainerProperty,
  TextContainerUpgrade,
  CreateStartUpPageContainer,
  OsEventTypeList,
} from '@evenrealities/even_hub_sdk'

const BACKEND = import.meta.env.VITE_BACKEND_URL ?? 'http://127.0.0.1:8000'
const REFRESH_MS = 5000

type Msg = {
  id: number
  from: string
  text: string
  chat_id: number
  ts: number
  scam: boolean
  priority: 'high' | 'normal'
}
type Item = { label: string; run: () => Promise<void> }
type Mode = 'read' | 'menu'

let mode: Mode = 'read'
let messages: Msg[] = []
let index = 0
let items: Item[] = []
let itemIndex = 0
let notice = ''
let lastSignature = ''
let firstLoadDone = false

// ---------- layout: ID 1 header, ID 2 body (gets taps/swipes), ID 3 footer ----------

const header = new TextContainerProperty({
  xPosition: 0, yPosition: 0, width: 576, height: 40,
  borderWidth: 0, borderColor: 5, paddingLength: 6,
  containerID: 1, containerName: 'header',
  content: 'EVEN NEXUS', textColor: 4, isEventCapture: 0,
})
const body = new TextContainerProperty({
  xPosition: 0, yPosition: 44, width: 576, height: 176,
  borderWidth: 2, borderColor: 8, borderRadius: 8, paddingLength: 10,
  containerID: 2, containerName: 'body',
  content: 'Loading...', textColor: 4, isEventCapture: 1,
})
const footer = new TextContainerProperty({
  xPosition: 0, yPosition: 226, width: 576, height: 62,
  borderWidth: 0, borderColor: 5, paddingLength: 6,
  containerID: 3, containerName: 'footer',
  content: '', textColor: 2, isEventCapture: 0,
})

const bridge = await waitForEvenAppBridge()
const result = await bridge.createStartUpPageContainer(
  new CreateStartUpPageContainer({ containerTotalNum: 3, textObject: [header, body, footer] }),
)
if (result !== 0) console.error('createStartUpPageContainer failed:', result)

function setText(id: number, name: string, content: string) {
  bridge.textContainerUpgrade(new TextContainerUpgrade({ containerID: id, containerName: name, content }))
}
let lastDraw = 0
function draw(h: string, b: string, f: string) {
  lastDraw = Date.now()
  setText(1, 'header', h)
  setText(2, 'body', b)
  setText(3, 'footer', f)
}

// ---------- helpers ----------

function shorten(text: string, max = 120): string {
  return text.length > max ? text.slice(0, max - 3) + '...' : text
}

function ago(ts: number): string {
  const s = Math.max(0, Math.floor(Date.now() / 1000 - ts))
  if (s < 60) return 'now'
  if (s < 3600) return `${Math.floor(s / 60)}m`
  if (s < 86400) return `${Math.floor(s / 3600)}h`
  return `${Math.floor(s / 86400)}d`
}

function cur(): Msg | undefined {
  return messages[index]
}

// ---------- screens ----------

function showRead() {
  if (messages.length === 0) {
    draw('EVEN NEXUS', 'No new messages', 'Waiting for messages...')
    return
  }
  const m = messages[index]
  const pos = `${index + 1}/${messages.length}`
  const note = notice ? `   ${notice}` : ''
  if (m.scam) {
    draw(
      `!! SCAM !!  ${m.from}  ${ago(m.ts)}  ${pos}`,
      shorten(m.text),
      `Tap: next  Swipe up: back  Swipe down: options${note}`,
    )
  } else {
    const tag = m.priority === 'high' ? '! ' : ''
    draw(
      `${tag}${m.from}  ${ago(m.ts)}  ${pos}`,
      shorten(m.text),
      `Tap: next  Swipe up: back  Swipe down: reply${note}`,
    )
  }
}

function showMenu() {
  const m = cur()!
  const lines = items.map((it, i) => `${i === itemIndex ? '> ' : '  '}${it.label}`).join('\n')
  draw(m.scam ? `Options: ${m.from}` : `Reply to ${m.from}`, lines, 'Swipe: choose   Tap: select   Double-tap: back')
}

// ---------- backend calls ----------

async function post(path: string, data: object): Promise<boolean> {
  try {
    const res = await fetch(`${BACKEND}${path}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    })
    return res.ok
  } catch (err) {
    console.error(`${path} error:`, err)
    return false
  }
}

function signature(list: Msg[]): string {
  return list.map((m) => `${m.id}:${m.scam ? 1 : 0}`).join(',')
}

// Fetch messages. Keeps you on the same message if it is still in the list.
async function refresh(reset = false) {
  try {
    const res = await fetch(`${BACKEND}/messages`)
    const fresh: Msg[] = await res.json()
    const sig = signature(fresh)
    if (!reset && sig === lastSignature) return // nothing changed, no redraw

    const currentId = reset ? undefined : cur()?.id
    const known = new Set(messages.map((m) => m.id))
    const newCount = fresh.filter((m) => !known.has(m.id)).length

    messages = fresh
    lastSignature = sig
    const found = currentId === undefined ? -1 : messages.findIndex((m) => m.id === currentId)
    index = found >= 0 ? found : 0

    if (firstLoadDone && !reset && newCount > 0) notice = `${newCount} new`
    firstLoadDone = true
    if (mode === 'read') showRead()
  } catch (err) {
    console.error('backend error:', err)
    if (messages.length === 0) draw('EVEN NEXUS', 'Backend offline', 'Retrying...')
  }
}

// ---------- the options menu ----------

async function openMenu() {
  const m = cur()
  if (!m) return
  items = []

  if (m.scam) {
    items.push({
      label: 'Not a scam',
      run: async () => {
        notice = (await post('/feedback', { id: m.id, label: 'ok' })) ? 'Marked safe' : 'Failed'
        await refresh(true)
      },
    })
  } else {
    let options: string[] = []
    try {
      const res = await fetch(`${BACKEND}/draft?text=${encodeURIComponent(m.text)}`)
      options = (await res.json()).options
    } catch (err) {
      console.error('draft error:', err)
    }
    for (const text of options) {
      items.push({
        label: text,
        run: async () => {
          draw(`Reply to ${m.from}`, 'Sending...', '')
          notice = (await post('/reply', { chat_id: m.chat_id, text })) ? 'Sent!' : 'Send failed'
        },
      })
    }
    items.push({
      label: 'Report as scam',
      run: async () => {
        notice = (await post('/feedback', { id: m.id, label: 'scam' })) ? 'Reported' : 'Failed'
        await refresh(true)
      },
    })
  }

  items.push({
    label: 'Mute this chat',
    run: async () => {
      notice = (await post('/mute', { chat_id: m.chat_id })) ? 'Muted' : 'Failed'
      await refresh(true)
    },
  })

  itemIndex = 0
  mode = 'menu'
  showMenu()
}

async function runSelected() {
  const it = items[itemIndex]
  mode = 'read'
  await it.run()
  showRead()
}

await refresh(true)
setInterval(() => {
  if (mode === 'read') refresh()
}, REFRESH_MS)

// ---------- taps and swipes ----------

bridge.onEvenHubEvent((event) => {
  const textEvent = event.textEvent
  if (!textEvent || textEvent.containerID !== 2) return

  switch (textEvent.eventType) {
    case OsEventTypeList.CLICK_EVENT:
    case undefined:
      if (mode === 'menu') {
        runSelected()
      } else if (messages.length === 0) {
        refresh(true)
      } else {
        notice = ''
        index = (index + 1) % messages.length
        showRead()
      }
      break

    case OsEventTypeList.SCROLL_BOTTOM_EVENT: // swipe down
      if (Date.now() - lastDraw < 250) break // the glasses can send a stray scroll right after a redraw
      if (mode === 'read') {
        openMenu()
      } else {
        itemIndex = (itemIndex + 1) % items.length
        showMenu()
      }
      break

    case OsEventTypeList.SCROLL_TOP_EVENT: // swipe up
      if (Date.now() - lastDraw < 250) break
      if (mode === 'menu') {
        itemIndex = (itemIndex - 1 + items.length) % items.length
        showMenu()
      } else if (messages.length > 0) {
        notice = ''
        index = (index - 1 + messages.length) % messages.length
        showRead()
      }
      break

    case OsEventTypeList.DOUBLE_CLICK_EVENT:
      if (mode === 'menu') {
        mode = 'read'
        showRead()
      } else {
        bridge.shutDownPageContainer(1)
      }
      break
  }
})
