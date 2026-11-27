import os
import json
import time
import threading
import urllib.request
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import quote
import feedparser

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "").strip()
PORT = int(os.getenv("PORT", "8080"))

GENERAL_QUERIES = [
    '(stock OR shares) (contract OR deal OR partnership OR FDA OR approval OR surge OR beats) when:1d',
    '(US stock market OR Nasdaq OR NYSE) (breaking OR guidance OR revenue OR acquisition) when:1d',
]

seen_links = set()
sent_timestamps = []
MAX_ALERTS_PER_HOUR = 12

class HealthHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"OK")
    def log_message(self, format, *args):
        return

def start_health_server():
    server = HTTPServer(("0.0.0.0", PORT), HealthHandler)
    threading.Thread(target=server.serve_forever, daemon=True).start()

def can_send_alert():
    now = time.time()
    global sent_timestamps
    sent_timestamps = [t for t in sent_timestamps if now - t < 3600]
    return len(sent_timestamps) < MAX_ALERTS_PER_HOUR

def send_telegram(text):
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID or not can_send_alert():
        return
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = json.dumps({
        "chat_id": TELEGRAM_CHAT_ID,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": True
    }).encode("utf-8")
    req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"})
    urllib.request.urlopen(req, timeout=10).read()
    sent_timestamps.append(time.time())

def analyze_general_headline(title):
    if not GEMINI_API_KEY:
        return {"score": 0, "bullish": False, "ticker": "", "hebrew": ""}
    prompt = (
        f"Headline: '{title}'. "
        "Does this describe an immediate, strong BULLISH catalyst for a specific publicly traded US stock "
        "(e.g., major contract/deal, regulatory/FDA approval, raised guidance, major earnings beat, big surge)? "
        "Ignore broad macro commentary, opinion pieces, podcasts, or bearish/routine news. "
        "Return JSON only: {\"score\": <1-10>, \"bullish\": <true/false>, \"ticker\": \"<TICKER or company name>\", \"hebrew\": \"<1 short Hebrew sentence>\"}"
    )
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={GEMINI_API_KEY}"
    body = json.dumps({
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"responseMimeType": "application/json"}
    }).encode("utf-8")
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=12) as resp:
        data = json.loads(resp.read().decode("utf-8"))
        return json.loads(data["candidates"][0]["content"]["parts"][0]["text"])

if __name__ == "__main__":
    start_health_server()
    send_telegram("✅ <b>הבוט עלה לאוויר!</b> סורק חדשות מניות כלליות כל 60 שניות.")
    print("סורק חדשות מניות כלליות בענן (כל 60 שניות)...")
    while True:
        for q in GENERAL_QUERIES:
            try:
                url = f"https://news.google.com/rss/search?q={quote(q)}&hl=en-US&gl=US&ceid=US:en"
                feed = feedparser.parse(url)
                for entry in (getattr(feed, "entries", []) or [])[:8]:
                    link = getattr(entry, "link", "")
                    title = getattr(entry, "title", "")
                    if not link or not title or link in seen_links:
                        continue
                    seen_links.add(link)
                    res = analyze_general_headline(title)
                    score = int(res.get("score", 0))
                    if res.get("bullish") and score >= 8:
                        sym = res.get("ticker") or "מניה"
                        msg = (
                            f"🚀 <b>זרז בשוק: {sym}</b> (ציון {score}/10)\n"
                            f"{res.get('hebrew', '')}\n\n"
                            f"{title}\n{link}"
                        )
                        send_telegram(msg)
                        time.sleep(0.5)
            except Exception as e:
                print(f"Error on query: {e}")
        time.sleep(60)
