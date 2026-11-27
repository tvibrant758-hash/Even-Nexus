# EVEN NEXUS

**A glanceable Telegram inbox for Even G2 glasses, with a built-in scam shield.**

Built for the Even Realities x TVM Ventures *Heads Up* hackathon (Nov 23-29, 2026).
Track: **Messaging & News** (Telegram bots). Also entered for **Best Telegram integration**.

## The problem
Messages interrupt you, and so do scams. Crypto and Telegram users get "verify your wallet" and
"claim your airdrop" messages every day, and checking a phone to tell real from fake costs attention
(and sometimes money). EVEN NEXUS puts one message at a time on the glasses, tells you if it looks like
a scam, and lets you act in seconds.

## What it does
- **Read:** shows one Telegram message at a time with sender, age and position (`Toyosi  2m  1/4`).
- **Priority:** messages with urgent wording (ASAP, deadline, call me...) are shown first and tagged `!`.
- **Scam shield:** every message is checked by a trained model plus hard rules (seed phrase, private key).
  Scam messages show `!! SCAM !!` and replying to them is disabled.
- **Write:** swipe down to open a menu with three quick replies; tap to send through the Telegram bot.
- **Control:** mute a chat, or mark a message "scam / not a scam". Your corrections are saved
  (`feedback.jsonl`) so the model can be retrained on reviewed data.
- **Live:** the inbox refreshes every 5 seconds; `N new` appears in the footer.
- **Reliable:** messages survive backend restarts; clear screens for empty inbox and offline backend.

## Controls (glasses touch, R1 ring or simulator buttons)
| Gesture | Reading | Menu |
|---|---|---|
| Tap / Click | Next message | Select |
| Swipe down | Open options / reply | Next item |
| Swipe up | Previous message | Previous item |
| Double-tap | Exit | Back |

## How it works
```
Telegram app --> Telegram Bot API --> Python backend (FastAPI) <--HTTP--> Glasses web app (TypeScript, Even Hub SDK)
                                       |- scam model (scikit-learn)
                                       |- priority rules, mute, feedback, saved inbox
```
- `nexus-glasses/` : the web app that runs in the Even Hub WebView (3 text containers: header, body, footer).
- `nexus-backend/` : holds the bot token, polls Telegram, scores messages, sends replies.
  The glasses app never sees the token.

## Run it locally
Requirements: Node.js 22+, Python 3.10+, a Telegram bot token from @BotFather.

**Backend**
```bash
cd nexus-backend
python3 -m venv venv && source venv/bin/activate
pip install fastapi uvicorn httpx python-dotenv scikit-learn pandas joblib
echo "TELEGRAM_BOT_TOKEN=your-token-here" > .env     # never commit this file
python train_scam.py                                   # trains scam_model.joblib
uvicorn main:app --port 8000
```

**Glasses app + simulator**
```bash
cd nexus-glasses
npm install
npm run dev -- --host 0.0.0.0 --port 5173
# in another terminal:
npm install -g @evenrealities/evenhub-simulator
evenhub-simulator http://127.0.0.1:5173
```
Then send a message to your bot in Telegram. To package: `npm run build` then
`evenhub pack app.json dist -o nexus.ehpk`.

## The scam model
- Trained with TF-IDF (word and character n-grams) + logistic regression.
- Data: the public SMS Spam Collection (UCI) plus about 60 hand-written crypto/Telegram scam and
  normal messages. The SMS data dates from around 2005 and has no crypto scams, which is why the
  hand-written examples exist.
- On a held-out SMS test set the model reached about 99% precision on scam messages.
  The crypto test set is tiny (18 messages) and is **not** strong evidence; a larger reviewed set is the
  main improvement planned.
- A threshold slightly stricter than 0.5 is used on purpose: wrongly flagging a real message is worse than
  missing a scam.

## Honest limits
- A Telegram **bot** only sees messages sent to it or to groups it was added to. It cannot read your
  personal chats. (Reading personal chats would need a Telegram account login, which we did not do.)
- Tested in the Even Hub simulator. Not yet tested on physical G2 glasses.
- Quick replies are rule-based today.
- On a real phone the backend must be reachable at a public HTTPS address listed in `app.json`
  (network whitelist). The current `app.json` contains a placeholder domain.

## Safety and privacy
- No API keys or tokens in the app; the bot token lives only in the backend `.env` (git-ignored).
- The backend only replies to chats that already messaged the bot.
- Saved messages (`inbox.json`), mutes and feedback stay on the machine running the backend and are git-ignored.
- No financial features: nothing here holds funds or gives financial advice.

## What existed before Nov 23
Open-source libraries (FastAPI, scikit-learn, pandas, httpx, Vite, TypeScript), the Even Hub SDK and
simulator, the Telegram Bot API, and the public SMS Spam Collection dataset (UCI). Everything else in this
repository was written during the hackathon.

## Roadmap
- Voice replies (speech-to-text from the SDK microphone audio)
- AI-drafted replies and AI priority labels
- Hosted backend with an access key, Mini App login
