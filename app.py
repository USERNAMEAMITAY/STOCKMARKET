import streamlit as st
import yfinance as yf
import feedparser
import pandas as pd
from urllib.parse import quote

st.set_page_config(page_title="US Stock Research", layout="wide")

st.markdown("""
<style>
.stApp { background-color: #0e1117; color: #f0f2f6; }
</style>
""", unsafe_allow_html=True)

st.title("בורסה אמריקאית — חדשות, 90 יום לפני דוחות וסטטיסטיקות")

col1, col2, col3 = st.columns([1, 2, 1])
with col1:
    ticker = st.text_input("טיקר (למשל NVDA, AAPL)", value="NVDA").strip().upper()
with col2:
    topics_raw = st.text_input("נושאי חדשות (מופרדים בפסיק)", value="Federal Reserve, Inflation, AI Chips")
with col3:
    period = st.selectbox("טווח היסטורי", options=["1y", "3y", "5y", "max"], index=0)

RED_FLAGS = ["miss", "cut", "cuts", "delay", "delays", "lawsuit", "downgrade", "downgrades", "fall", "drop", "warning", "investigation", "recall"]
GREEN_FLAGS = ["beat", "beats", "raise", "raises", "upgrade", "upgrades", "surge", "record", "contract", "partnership", "approval", "growth"]

def tag_title(title):
    low = title.lower()
    if any(w in low for w in RED_FLAGS):
        return "⚠️ אזהרה"
    if any(w in low for w in GREEN_FLAGS):
        return "✅ חיובי"
    return "• מידע"

def get_news(query, limit=6, flag_mode=False):
    url = f"https://news.google.com/rss/search?q={quote(query)}&hl=en-US&gl=US&ceid=US:en"
    feed = feedparser.parse(url)
    seen = set()
    rows = []
    for entry in feed.entries:
        if entry.title in seen:
            continue
        seen.add(entry.title)
        badge = f"**{tag_title(entry.title)}** — " if flag_mode else ""
        pub = entry.published[:16] if hasattr(entry, "published") else ""
        rows.append(f"- {badge}[{entry.title}]({entry.link}) *({pub})*")
        if len(rows) >= limit:
            break
    return rows if rows else ["- לא נמצאו כותרות כרגע."]

if ticker:
    tab1, tab2, tab3 = st.tabs(["פיד חדשות לפי נושאים", "רנטגן 90 יום לפני דוחות", "סטטיסטיקות היסטוריות"])

    with tab1:
        topics = [t.strip() for t in topics_raw.split(",") if t.strip()]
        for topic in topics:
            st.subheader(topic)
            for item in get_news(f"{topic} when:7d", limit=5, flag_mode=False):
                st.markdown(item)

    with tab2:
        st.subheader(f"חדשות 90 יום אחורה על {ticker} (סינון אזהרות וזרזים)")
        for item in get_news(f"{ticker} stock when:90d", limit=10, flag_mode=True):
            st.markdown(item)

        stock = yf.Ticker(ticker)
        st.subheader("היסטוריית הפתעות בדוחות")
        earnings = stock.earnings_dates
        if earnings is not None and not earnings.empty:
            st.dataframe(earnings.dropna().head(8), use_container_width=True)
        else:
            st.info("אין כרגע נתוני הפתעות דוחות זמינים לטיקר זה.")

        st.subheader("שינויי המלצות אנליסטים")
        upgrades = stock.upgrades_downgrades
        if upgrades is not None and not upgrades.empty:
            st.dataframe(upgrades.head(8), use_container_width=True)
        else:
            st.info("אין כרגע נתוני המלצות אנליסטים זמינים.")

    with tab3:
        stock = yf.Ticker(ticker)
        hist = stock.history(period=period)
        if not hist.empty:
            st.line_chart(hist["Close"])
            hist["Return_%"] = hist["Close"].pct_change() * 100
            rets = hist["Return_%"].dropna()
            c1, c2, c3, c4 = st.columns(4)
            c1.metric("מחיר אחרון", f"${hist['Close'].iloc[-1]:.2f}")
            c2.metric("תשואה ממוצעת יומית", f"{rets.mean():.2f}%")
            c3.metric("סטיית תקן יומית", f"{rets.std():.2f}%")
            c4.metric("אחוז ימים ירוקים", f"{(rets > 0).mean() * 100:.1f}%")
        else:
            st.warning("לא התקבלו נתוני מחירים עבור הטיקר שנבחר.")
