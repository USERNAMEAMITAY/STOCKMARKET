import streamlit as st
import yfinance as yf
import feedparser
import pandas as pd
import re
from urllib.parse import quote

st.set_page_config(page_title="US Stock Research", layout="wide")

st.markdown("""
<style>
.stApp { background-color: #0e1117; color: #f0f2f6; }
.news-card {
    background: #161b22;
    border: 1px solid #262d38;
    border-radius: 10px;
    padding: 12px 14px;
    margin-bottom: 10px;
}
.news-summary {
    color: #b8c2d1;
    font-size: 0.92rem;
    margin-top: 6px;
    line-height: 1.45;
}
</style>
""", unsafe_allow_html=True)

if "active_ticker" not in st.session_state:
    st.session_state.active_ticker = "NVDA"
if "active_topics" not in st.session_state:
    st.session_state.active_topics = "Federal Reserve, Inflation, AI Chips"
if "active_period" not in st.session_state:
    st.session_state.active_period = "1y"

st.title("בורסה אמריקאית — חדשות, 90 יום לפני דוחות וסטטיסטיקות")

# בחירה מהירה של טיקר פופולרי
st.caption("בחירה מהירה:")
quick_cols = st.columns(6)
for idx, sym in enumerate(["NVDA", "AAPL", "TSLA", "MSFT", "AMZN", "SPY"]):
    if quick_cols[idx].button(sym, key=f"quick_{sym}"):
        st.session_state.active_ticker = sym

# טופס מסודר שמונע רענון באמצע הקלדה
with st.form("search_form"):
    c1, c2, c3, c4 = st.columns([1.2, 2.3, 1.1, 1.1])
    with c1:
        ticker_input = st.text_input("הקלד כל טיקר (למשל PLTR, AMD)", value=st.session_state.active_ticker)
    with c2:
        topics_input = st.text_input("נושאי חדשות (מופרדים בפסיק)", value=st.session_state.active_topics)
    with c3:
        period_input = st.selectbox(
            "טווח היסטורי",
            options=["1y", "3y", "5y", "max"],
            index=["1y", "3y", "5y", "max"].index(st.session_state.active_period)
        )
    with c4:
        st.write("")
        st.write("")
        submitted = st.form_submit_button("הפעל חיפוש", use_container_width=True)

if submitted:
    cleaned_ticker = re.sub(r"[^A-Za-z.\-]", "", ticker_input.strip().upper())
    if cleaned_ticker:
        st.session_state.active_ticker = cleaned_ticker
    st.session_state.active_topics = topics_input.strip()
    st.session_state.active_period = period_input

ticker = st.session_state.active_ticker
topics_raw = st.session_state.active_topics
period = st.session_state.active_period

RED_FLAGS = ["miss", "misses", "cut", "cuts", "delay", "delays", "lawsuit", "downgrade", "downgrades", "fall", "drop", "warning", "investigation", "recall", "slump", "plunge"]
GREEN_FLAGS = ["beat", "beats", "raise", "raises", "upgrade", "upgrades", "surge", "record", "contract", "partnership", "approval", "growth", "rally", "soar"]
FILING_NOISE = ["form 8-k", "form 10-q", "form 10-k", "sec filing", "edgar", "schedule 13g", "schedule 13d", "filing"]

def clean_html(text):
    txt = re.sub(r"<[^>]+>", " ", text or "")
    return re.sub(r"\s+", " ", txt).strip()

def is_filing_only(title, summary):
    blob = f"{title} {summary}".lower()
    return any(k in blob for k in FILING_NOISE)

def tag_title(title):
    low = title.lower()
    if any(w in low for w in RED_FLAGS):
        return "⚠️ אזהרה / לחץ"
    if any(w in low for w in GREEN_FLAGS):
        return "✅ חיובי / זרז"
    return "📰 כתבה"

def fetch_interesting_news(query, limit=6, mode="interesting", flag_mode=False):
    # מוסיפים מילות מפתח שמקדמות כתבות מעניינות ומונעות דיווחים יבשים
    refined_query = f'{query} ("analysis" OR "earnings" OR "guidance" OR "market" OR "CEO" OR "demand") -filing -8-K -10-Q' if mode == "interesting" else query
    url = f"https://news.google.com/rss/search?q={quote(refined_query)}&hl=en-US&gl=US&ceid=US:en"
    feed = feedparser.parse(url)

    seen_titles = set()
    cards = []

    for entry in feed.entries:
        title = clean_html(getattr(entry, "title", ""))
        summary = clean_html(getattr(entry, "summary", ""))
        if not title or title in seen_titles:
            continue

        if mode == "interesting" and is_filing_only(title, summary):
            continue
        if mode == "filings" and not is_filing_only(title, summary):
            continue

        seen_titles.add(title)
        source_name = ""
        if hasattr(entry, "source") and hasattr(entry.source, "title"):
            source_name = entry.source.title
        pub = entry.published[:16] if hasattr(entry, "published") else ""
        badge = f"<strong>{tag_title(title)}</strong> · " if flag_mode else ""

        # מציגים תקציר קצר אם הוא לא זהה לכותרת
        short_summary = summary if (summary and summary.lower() != title.lower() and len(summary) > 25) else ""
        if len(short_summary) > 210:
            short_summary = short_summary[:207] + "..."

        meta_line = f"{source_name} · {pub}".strip(" ·")
        summary_html = f'<div class="news-summary">{short_summary}</div>' if short_summary else ""

        cards.append(f"""
        <div class="news-card">
            <div>{badge}<a href="{entry.link}" target="_blank" style="color:#58a6ff; text-decoration:none; font-weight:600; font-size:1.02rem;">{title}</a></div>
            <div style="color:#8b949e; font-size:0.82rem; margin-top:4px;">{meta_line}</div>
            {summary_html}
        </div>
        """)
        if len(cards) >= limit:
            break

    return cards

st.markdown(f"### טיקר פעיל: **`{ticker}`**")

tab1, tab2, tab3 = st.tabs(["פיד חדשות לפי נושאים", "רנטגן 90 יום לפני דוחות", "סטטיסטיקות היסטוריות"])

with tab1:
    news_filter = st.radio(
        "מה להציג בפיד החדשות:",
        options=["interesting", "all", "filings"],
        format_func=lambda x: {
            "interesting": "כתבות מעניינות וניתוחים (ללא דיווחים יבשים)",
            "all": "כל הכותרות",
            "filings": "דיווחים ו-SEC בלבד"
        }[x],
        horizontal=True
    )
    topics = [t.strip() for t in topics_raw.split(",") if t.strip()]
    for topic in topics:
        st.subheader(topic)
        cards = fetch_interesting_news(f"{topic} when:14d", limit=5, mode=news_filter, flag_mode=False)
        if cards:
            for c in cards:
                st.markdown(c, unsafe_allow_html=True)
        else:
            st.info("לא נמצאו כתבות מתאימות לנושא זה כרגע.")

with tab2:
    st.subheader(f"חדשות ותקצירים מ-90 הימים האחרונים על {ticker}")
    st.caption("מזהה כותרות שעשויות לרמוז על לחץ/פספוס מול זרזים חיוביים לקראת דוחות.")
    cards_90d = fetch_interesting_news(f"{ticker} stock when:90d", limit=8, mode="interesting", flag_mode=True)
    if cards_90d:
        for c in cards_90d:
            st.markdown(c, unsafe_allow_html=True)
    else:
        st.info("לא נמצאו כתבות חדשותיות ב-90 הימים האחרונים לטיקר זה.")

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
        st.warning("לא התקבלו נתוני מחירים עבור הטיקר שנבחר. בדוק שהסימול תקין.")
