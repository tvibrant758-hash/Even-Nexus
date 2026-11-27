import os
import json
import time
import asyncio
from contextlib import asynccontextmanager

import httpx
import joblib
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

load_dotenv()
TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
API = f"https://api.telegram.org/bot{TOKEN}"

# Files this backend keeps (all private; they are in .gitignore)
INBOX_FILE = "inbox.json"        # saved messages, so restarts never empty the inbox
MUTED_FILE = "muted.json"        # chats you muted
FEEDBACK_FILE = "feedback.jsonl" # your scam / not-scam labels, used to retrain the model
MAX_INBOX = 50

INBOX = []       # newest first
MUTED = set()

# ---------------- scam model ----------------
MODEL = None
THRESHOLD = 0.6
if os.path.exists("scam_model.joblib"):
    bundle = joblib.load("scam_model.joblib")
    MODEL = bundle["pipeline"]
    THRESHOLD = bundle["threshold"]
    print("scam model loaded")
else:
    print("WARNING: scam_model.joblib not found, using keyword rules only")

HARD_RULES = ["seed phrase", "recovery phrase", "private key", "secret recovery"]


def scam_check(text: str) -> bool:
    t = text.lower()
    if any(rule in t for rule in HARD_RULES):
        return True
    if MODEL is None:
        return any(w in t for w in ["urgent", "verify your wallet", "claim your prize"])
    return bool(MODEL.predict_proba([text])[0, 1] >= THRESHOLD)


# ---------------- priority ----------------
URGENT_WORDS = ["urgent", "asap", "immediately", "emergency", "deadline",
                "right now", "call me", "important", "as soon as possible"]


def priority_of(text: str) -> str:
    t = text.lower()
    return "high" if any(w in t for w in URGENT_WORDS) else "normal"


# ---------------- saving and loading ----------------
def load_state():
    global INBOX, MUTED
    try:
        if os.path.exists(INBOX_FILE):
            INBOX = json.load(open(INBOX_FILE))
        if os.path.exists(MUTED_FILE):
            MUTED = set(json.load(open(MUTED_FILE)))
    except Exception as e:
        print("could not read saved state, starting fresh:", e)


def save_inbox():
    with open(INBOX_FILE, "w") as f:
        json.dump(INBOX, f)


def save_muted():
    with open(MUTED_FILE, "w") as f:
        json.dump(sorted(MUTED), f)


def ingest(msg_id: int, sender: str, text: str, chat_id: int, ts: int) -> bool:
    """Add one new message. Returns False if we already have it."""
    if any(m["id"] == msg_id for m in INBOX):
        return False
    INBOX.insert(0, {
        "id": msg_id,
        "from": sender[:20],
        "text": text[:140],
        "chat_id": chat_id,
        "ts": ts,
        "scam": scam_check(text),
    })
    del INBOX[MAX_INBOX:]
    save_inbox()
    return True


# ---------------- Telegram ----------------
async def poll_telegram():
    offset = None
    async with httpx.AsyncClient(timeout=40) as client:
        while True:
            try:
                params = {"timeout": 25}
                if offset:
                    params["offset"] = offset
                r = await client.get(f"{API}/getUpdates", params=params)
                data = r.json()
                if not data.get("ok"):
                    print("telegram rejected request:", data.get("description"))
                    await asyncio.sleep(10)
                    continue
                for upd in data.get("result", []):
                    offset = upd["update_id"] + 1
                    msg = upd.get("message") or upd.get("channel_post")
                    if not msg or not msg.get("text"):
                        continue
                    sender = (
                        msg.get("from", {}).get("first_name")
                        or msg.get("chat", {}).get("title")
                        or "Unknown"
                    )
                    ingest(upd["update_id"], sender, msg["text"],
                           msg["chat"]["id"], msg.get("date", int(time.time())))
            except Exception as e:
                print("telegram error:", e)
                await asyncio.sleep(5)


@asynccontextmanager
async def lifespan(app: FastAPI):
    load_state()
    if TOKEN:
        asyncio.create_task(poll_telegram())
    else:
        print("WARNING: TELEGRAM_BOT_TOKEN missing in .env")
    yield


app = FastAPI(lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------- endpoints the glasses use ----------------
@app.get("/messages")
def messages():
    """Urgent first, then newest, scams last. Muted chats are hidden."""
    visible = [
        {**m, "priority": priority_of(m["text"])}
        for m in INBOX
        if m["chat_id"] not in MUTED
    ]
    visible.sort(key=lambda m: (m["scam"], m["priority"] != "high", -m["ts"]))
    return visible[:15]


def draft_replies(text: str) -> list[str]:
    if scam_check(text):
        return []
    t = text.lower()
    if "?" in t:
        return ["Yes, sounds good", "Can't make it, sorry", "Let me check and get back to you"]
    return ["Got it, thanks", "On it", "Thanks, will do"]


@app.get("/draft")
def draft(text: str):
    return {"options": draft_replies(text)}


@app.get("/scan")
def scan(text: str):
    return {"text": text, "scam": scam_check(text)}


class ReplyBody(BaseModel):
    chat_id: int
    text: str


@app.post("/reply")
async def reply(body: ReplyBody):
    known = {m["chat_id"] for m in INBOX}
    if body.chat_id not in known:
        raise HTTPException(status_code=404, detail="unknown chat")
    text = body.text.strip()[:300]
    if not text:
        raise HTTPException(status_code=400, detail="empty reply")
    async with httpx.AsyncClient(timeout=20) as client:
        r = await client.post(f"{API}/sendMessage", json={"chat_id": body.chat_id, "text": text})
    data = r.json()
    if not data.get("ok"):
        raise HTTPException(status_code=502, detail=data.get("description", "telegram error"))
    return {"sent": True}


class MuteBody(BaseModel):
    chat_id: int


@app.post("/mute")
def mute(body: MuteBody):
    MUTED.add(body.chat_id)
    save_muted()
    return {"muted": True}


class FeedbackBody(BaseModel):
    id: int
    label: str   # "scam" or "ok"


@app.post("/feedback")
def feedback(body: FeedbackBody):
    """Your correction. Saved for retraining, and applied right away."""
    if body.label not in ("scam", "ok"):
        raise HTTPException(status_code=400, detail="label must be scam or ok")
    for m in INBOX:
        if m["id"] == body.id:
            m["scam"] = body.label == "scam"
            save_inbox()
            with open(FEEDBACK_FILE, "a") as f:
                f.write(json.dumps({"text": m["text"], "label": body.label}) + "\n")
            return {"saved": True}
    raise HTTPException(status_code=404, detail="message not found")
