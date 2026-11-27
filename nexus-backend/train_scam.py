"""Train the EVEN NEXUS scam detector.
Run once:  python train_scam.py   ->  creates scam_model.joblib
"""
import os, urllib.request
import joblib
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import classification_report
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline, FeatureUnion

URL = "https://raw.githubusercontent.com/justmarkham/pycon-2016-tutorial/master/data/sms.tsv"
if not os.path.exists("sms.tsv"):
    print("downloading SMS spam dataset...")
    urllib.request.urlretrieve(URL, "sms.tsv")

# 1. Load + clean the public SMS dataset (label: ham/spam)
df = pd.read_csv("sms.tsv", sep="\t", header=None, names=["label", "text"])
df["text"] = df.text.astype(str).str.replace(r"\s+", " ", regex=True).str.strip()
df = df.drop_duplicates(subset=["text"])
df["y"] = (df.label == "spam").astype(int)

# 2. Hand-written crypto / Telegram examples (the SMS data is from ~2005 and has none)
crypto_scam = [
    "URGENT: your wallet is suspended. Verify your seed phrase to restore access",
    "Enter your 12 word recovery phrase to claim your airdrop now",
    "Congratulations! You won 5 ETH. Connect your wallet to claim: http://bit.ly/claim-eth",
    "Your Binance account is locked. Confirm your password at http://binance-verify.xyz",
    "Free USDT giveaway! Send 100 USDT and receive 1000 back instantly",
    "Admin here. Send me your private key so I can fix your wallet",
    "Limited airdrop for early holders. Validate your wallet to receive tokens",
    "Security alert: unusual login on your Trust Wallet. Verify your seed phrase now",
    "Double your Bitcoin in 24 hours guaranteed. Send BTC to this address",
    "Telegram support: your account will be banned. Click here to verify http://t-support.top",
    "Your Coinbase withdrawal is pending. Login here to confirm http://coinbase-secure.click",
    "Exclusive presale! 100x guaranteed returns. Send ETH to join before it closes",
    "You have been selected for a token airdrop. Connect wallet to claim your reward",
    "Metamask update required. Import your secret recovery phrase to continue",
    "Congratulations winner! Claim your free NFT, wallet connect required",
    "Act fast! Your crypto will be lost unless you verify your wallet today",
    "Investment manager here. Guaranteed daily profit, just deposit USDT to start",
    "Your Hyperliquid account has been flagged. Confirm your keys at http://hl-verify.xyz",
    "Claim 2 BTC bonus now. Reply with your wallet password to receive",
    "Dear user, KYC expired. Submit your seed words to avoid account closure",
    "Hurry! Last chance to claim your free tokens, connect your wallet immediately",
    "Send 0.1 ETH to unlock your 5 ETH prize. Limited time",
    "Official support: share your recovery phrase to restore your funds",
    "Your OKX account is restricted. Verify identity at http://okx-help.link now",
    "Pump group alert! Buy now and double your money in an hour, send funds to join",
    "Win 1000 USDT. Click the link and approve the wallet connection",
    "Warning: your Telegram wallet is compromised. Enter your seed phrase to secure it",
    "Free crypto for you! Claim here http://free-airdrop.top before midnight",
    "Your Bybit funds are frozen. Contact our agent and send your private key",
    "Verify your wallet to avoid suspension. Urgent action required",
]
crypto_ham = [
    "Did you see ETH is up today?",
    "I bought some BTC last week, thinking of holding",
    "Can you send me the wallet address for the team lunch split?",
    "Standup moved to 10am tomorrow",
    "The Binance fees are lower on the weekend I think",
    "Are you coming to the Dubai meetup on Thursday?",
    "I'll send the USDT after the invoice is approved",
    "Check out this article about Solana staking",
    "My Trust Wallet app updated and looks different now",
    "Remember never to share your seed phrase with anyone",
    "What time does the hackathon demo start?",
    "Can you review my pull request when you get a chance?",
    "Lunch at 1? The new place near the office is good",
    "I moved some funds to cold storage yesterday",
    "The Telegram group chat is getting noisy again",
    "Happy birthday! Hope you have a great day",
    "Mum says dinner is at 7 tonight",
    "Can you share the Notion doc for the project plan?",
    "Price alert: BTC crossed 100k on the chart I follow",
    "I'll call you after the meeting ends",
    "Did the Polymarket odds change after the news?",
    "Please confirm the meeting time for Friday",
    "Thanks for the update, I'll look at it tonight",
    "Coinbase support replied to my ticket, all sorted",
    "Can you pick up milk on the way home?",
    "The testnet faucet is slow today, try again later",
    "Reminder: team call at 3pm on Google Meet",
    "I think the exchange had maintenance last night",
    "Sending you the slides now, let me know your thoughts",
    "How was your trip? Send some photos when you can",
]
extra = pd.DataFrame({"text": crypto_scam + crypto_ham,
                      "y": [1]*len(crypto_scam) + [0]*len(crypto_ham)})

# 3. Split ONLY the SMS data; crypto examples are used for training and for a separate check
tr, tmp = train_test_split(df[["text", "y"]], test_size=0.30, stratify=df.y, random_state=42)
va, te = train_test_split(tmp, test_size=0.50, stratify=tmp.y, random_state=42)

# hold out some crypto examples to honestly test the crypto side
ex_tr, ex_te = train_test_split(extra, test_size=0.30, stratify=extra.y, random_state=7)
train = pd.concat([tr, ex_tr, ex_tr, ex_tr])   # repeat crypto rows so they carry weight

feats = FeatureUnion([
    ("word", TfidfVectorizer(ngram_range=(1, 2), min_df=1, sublinear_tf=True)),
    ("char", TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), min_df=2, sublinear_tf=True)),
])
pipe = Pipeline([("f", feats), ("clf", LogisticRegression(C=10, class_weight="balanced", max_iter=3000))])
pipe.fit(train.text, train.y)

THRESHOLD = 0.6   # slightly strict: a false alarm on a real message is worse than a miss

def evaluate(name, d):
    p = (pipe.predict_proba(d.text)[:, 1] >= THRESHOLD).astype(int)
    print(f"\n--- {name} ({len(d)} messages) ---")
    print(classification_report(d.y, p, target_names=["ok", "scam"], digits=3, zero_division=0))

evaluate("SMS test set", te)
evaluate("Crypto holdout", ex_te)

joblib.dump({"pipeline": pipe, "threshold": THRESHOLD}, "scam_model.joblib")
print("saved scam_model.joblib")

for s in ["Hey are we still on for lunch at 1?",
          "Your wallet is suspended. Verify seed phrase to restore access",
          "Can you send me the wallet address?",
          "URGENT! You won a FREE prize, claim now"]:
    sc = pipe.predict_proba([s])[0, 1]
    print(f"{sc:.2f} {'SCAM' if sc >= THRESHOLD else 'ok  '} | {s}")
