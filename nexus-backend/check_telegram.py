import os
import httpx
from dotenv import load_dotenv

load_dotenv()
token = os.getenv("TELEGRAM_BOT_TOKEN")
print("token found in .env:", bool(token))

api = f"https://api.telegram.org/bot{token}"

me = httpx.get(f"{api}/getMe", timeout=20).json()
print("getMe ok:", me.get("ok"))
if me.get("ok"):
    print("this token belongs to bot:", me["result"]["username"])
else:
    print("telegram says:", me.get("description"))

up = httpx.get(f"{api}/getUpdates", timeout=20).json()
print("getUpdates ok:", up.get("ok"))
if not up.get("ok"):
    print("telegram says:", up.get("description"))
else:
    items = up["result"]
    print("waiting messages:", len(items))
    for u in items:
        m = u.get("message") or u.get("channel_post") or {}
        print(" -", m.get("from", {}).get("first_name"), ":", m.get("text"))
