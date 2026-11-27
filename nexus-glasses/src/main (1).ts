import {
  waitForEvenAppBridge,
  TextContainerProperty,
  TextContainerUpgrade,
  CreateStartUpPageContainer,
  OsEventTypeList,
} from '@evenrealities/even_hub_sdk'

const BACKEND = 'http://127.0.0.1:8000'

type Msg = { from: string; text: string; scam: boolean; chat_id: number }
type Mode = 'read' | 'reply'

let mode: Mode = 'read'
let messages: Msg[] = []
let index = 0
let options: string[] = []
let optionIndex = 0
let notice = ''

// ---------- screen layout: header / body / footer ----------
// ID 1 = header, ID 2 = body (this one receives taps and swipes), ID 3 = footer

const header = new TextContainerProperty({
  xPosition: 0, yPosition: 0, width: 576, height: 40,
  borderWidth: 0, borderColor: 5, paddingLength: 6,
  containerID: 1, containerName: 'header',
  content: 'EVEN NEXUS',
  textColor: 4,
  isEventCapture: 0,
})

const body = new TextContainerProperty({
  xPosition: 0, yPosition: 44, width: 576, height: 176,
  borderWidth: 2, borderColor: 8, borderRadius: 8, paddingLength: 10,
  containerID: 2, containerName: 'body',
  content: 'Loading...',
  textColor: 4,
  isEventCapture: 1,
})

const footer = new TextContainerProperty({
  xPosition: 0, yPosition: 226, width: 576, height: 62,
  borderWidth: 0, borderColor: 5, paddingLength: 6,
  containerID: 3, containerName: 'footer',
  content: '',
  textColor: 2,
  isEventCapture: 0,
})

const bridge = await waitForEvenAppBridge()

const result = await bridge.createStartUpPageContainer(
  new CreateStartUpPageContainer({
    containerTotalNum: 3,
    textObject: [header, body, footer],
  }),
)
if (result !== 0) console.error('createStartUpPageContainer failed:', result)

function setText(id: number, name: string, content: string) {
  bridge.textContainerUpgrade(new TextContainerUpgrade({ containerID: id, containerName: name, content }))
}

function draw(h: string, b: string, f: string) {
  setText(1, 'header', h)
  setText(2, 'body', b)
  setText(3, 'footer', f)
}

function shorten(text: string, max = 120): string {
  return text.length > max ? text.slice(0, max - 3) + '...' : text
}

// ---------- screens ----------

function showRead() {
  if (messages.length === 0) {
    draw('EVEN NEXUS', 'No new messages', 'Tap: refresh')
    return
  }
  const m = messages[index]
  const pos = `${index + 1}/${messages.length}`
  if (m.scam) {
    draw(
      `!! SCAM RISK !!   ${pos}`,
      `From: ${m.from}\n\n${shorten(m.text)}`,
      `Tap: next   Reply disabled${notice ? '   ' + notice : ''}`,
    )
  } else {
    draw(
      `${m.from}   ${pos}`,
      shorten(m.text),
      `Tap: next   Swipe down: reply${notice ? '   ' + notice : ''}`,
    )
  }
}

function showReply() {
  const m = messages[index]
  const lines = options.map((o, i) => `${i === optionIndex ? '> ' : '  '}${o}`).join('\n')
  draw(`Reply to ${m.from}`, lines, 'Swipe: choose   Tap: SEND   Double-tap: cancel')
}

// ---------- talking to the backend ----------

async function loadMessages() {
  try {
    const res = await fetch(`${BACKEND}/messages`)
    messages = await res.json()
    index = 0
    mode = 'read'
    showRead()
  } catch (err) {
    console.error('backend error:', err)
    messages = []
    draw('EVEN NEXUS', 'Backend offline', 'Tap: retry')
  }
}

async function openReply() {
  const m = messages[index]
  if (!m || m.scam) return
  try {
    const res = await fetch(`${BACKEND}/draft?text=${encodeURIComponent(m.text)}`)
    const data = await res.json()
    options = data.options
    if (options.length === 0) return
    optionIndex = 0
    mode = 'reply'
    showReply()
  } catch (err) {
    console.error('draft error:', err)
    notice = 'Draft failed'
    showRead()
  }
}

async function sendReply() {
  const m = messages[index]
  draw(`Reply to ${m.from}`, 'Sending...', '')
  try {
    const res = await fetch(`${BACKEND}/reply`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ chat_id: m.chat_id, text: options[optionIndex] }),
    })
    notice = res.ok ? 'Sent!' : 'Send failed'
  } catch (err) {
    console.error('send error:', err)
    notice = 'Send failed'
  }
  mode = 'read'
  showRead()
}

await loadMessages()

// ---------- taps and swipes ----------

bridge.onEvenHubEvent((event) => {
  const textEvent = event.textEvent
  if (!textEvent || textEvent.containerID !== 2) return

  switch (textEvent.eventType) {
    case OsEventTypeList.CLICK_EVENT:
    case undefined:
      if (mode === 'reply') {
        sendReply()
      } else if (messages.length === 0) {
        loadMessages()
      } else {
        notice = ''
        index = (index + 1) % messages.length
        if (index === 0) loadMessages()
        else showRead()
      }
      break

    case OsEventTypeList.SCROLL_BOTTOM_EVENT:
      if (mode === 'read') {
        openReply()
      } else {
        optionIndex = (optionIndex + 1) % options.length
        showReply()
      }
      break

    case OsEventTypeList.SCROLL_TOP_EVENT:
      if (mode === 'reply') {
        optionIndex = (optionIndex - 1 + options.length) % options.length
        showReply()
      }
      break

    case OsEventTypeList.DOUBLE_CLICK_EVENT:
      if (mode === 'reply') {
        mode = 'read'
        notice = 'Cancelled'
        showRead()
      } else {
        bridge.shutDownPageContainer(1)
      }
      break
  }
})
