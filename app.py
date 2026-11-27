import streamlit as st
import yfinance as yf
import feedparser
import pandas as pd
import re
import json
import urllib.request
from urllib.parse import quote

st.set_page_config(
    page_title="PulseMarket · US Stocks",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="expanded"
)

st.markdown("""
<style>
.stApp {
    background: radial-gradient(circle at top right, #131c31 0%, #0a0e17 45%, #070a10 100%);
    color: #f1f5f9;
}
section[data-testid="stSidebar"] {
    background-color: #0d1320;
}
.hero-banner {
    background: linear-gradient(135deg, rgba(37, 99, 235, 0.35) 0%, rgba(15, 23, 42, 0.92) 55%, rgba(16, 185, 129, 0.25) 100%);
    border: 1px solid rgba(56, 189, 248, 0.35);
    border-radius: 16px;
    padding: 18px 24px;
    margin-bottom: 16px;
}
.ticker-badge {
    display: inline-block;
    background: linear-gradient(90deg, #3b82f6, #06b6d4);
    color: white;
    font-weight: 800;
    font-size: 0.9rem;
    padding: 4px 12px;
    border-radius: 999px;
    margin-bottom: 6px;
}
.hero-price {
    font-size: 2.1rem;
    font-weight: 800;
    color: #ffffff;
}
.news-card {
    background: rgba(17, 24, 39, 0.9);
    border: 1px solid #1f2937;
    border-left: 4px solid #3b82f6;
    border-radius: 12px;
    padding: 14px 16px;
    margin-bottom: 12px;
}
.news-card.warn { border-left-color: #f43f5e; }
.news-card.bull { border-left-color: #10b981; }
.news-summary {
    color: #94a3b8;
    font-size: 0.9rem;
    margin-top: 6px;
}
</style>
""", unsafe_allow_html=True)

if "active_ticker" not in st.session_state:
    st.session_state.active_ticker = "NVDA"
if "active_topics" not in st.session_state:
    st.session_state.active_topics = "Federal Reserve, Inflation, AI Chips"
if "active_period" not in st.session_state:
    st.session_state.active_period = "1y"
if "chat_messages" not in st.session_state:
    st.session_state.chat_messages = [
        {"role": "assistant", "content": "היי! אני העוזר האישי של האתר. אפשר לשאול אותי על המניה שבחרת, על החדשות האחרונות שלה, או איך להתמצא באתר."}
    ]

def clean_ticker_symbol(raw_val):
    return re.sub(r"[^A-Za-z.\-]", "", (raw_val or "").strip().upper())

with st.sidebar:
    st.markdown("## ⚡ PulseMarket")
    st.caption("מערכת מחקר אישית לבורסה האמריקאית")
    st.divider()

    st.markdown("**בחירה מהירה:**")
    q_cols = st.columns(3)
    for idx, sym in enumerate(["NVDA", "AAPL", "TSLA", "MSFT", "AMZN", "SPY"]):
        if q_cols[idx % 3].button(sym, key=f"quick_{sym}", use_container_width=True):
            st.session_state.active_ticker = sym

    st.divider()
    new_topics = st.text_area("נושאי מאקרו במעקב (מופרדים בפסיק)", value=st.session_state.active_topics, height=80)
    new_period = st.selectbox(
        "טווח היסטורי לסטטיסטיקות",
        options=["1y", "3y", "5y", "max"],
        index=["1y", "3y", "5y", "max"].index(st.session_state.active_period)
    )
    if st.button("💾 שמור הגדרות", use_container_width=True):
        st.session_state.active_topics = new_topics.strip()
        st.session_state.active_period = new_period

    st.divider()
    gemini_key = st.text_input("מפתח Gemini API חינמי (אופציונלי)", type="password")

with st.form("ticker_search_form"):
    t_col1, t_col2 = st.columns([4, 1])
    with t_col1:
        typed_ticker = st.text_input(
            "הקלד כל טיקר שנסחר בבורסה האמריקאית (למשל PLTR, AMD, META, SOFI)",
            value=st.session_state.active_ticker
        )
    with t_col2:
        st.write("")
        st.write("")
        submitted = st.form_submit_button("🔍 הצג מניה וחדשות", use_container_width=True)

if submitted:
    cleaned = clean_ticker_symbol(typed_ticker)
    if cleaned:
        st.session_state.active_ticker = cleaned

ticker = st.session_state.active_ticker
topics_raw = st.session_state.active_topics
period = st.session_state.active_period

RED_FLAGS = ["miss", "misses", "cut", "cuts", "delay", "delays", "lawsuit", "downgrade", "downgrades", "fall", "drop", "warning", "investigation", "recall", "slump", "plunge", "weak"]
GREEN_FLAGS = ["beat", "beats", "raise", "raises", "upgrade", "upgrades", "surge", "record", "contract", "partnership", "approval", "growth", "rally", "soar", "strong"]
FILING_NOISE = ["form 8-k", "form 10-q", "form 10-k", "sec filing", "edgar", "schedule 13g", "schedule 13d"]

def clean_html(text):
    txt = re.sub(r"<[^>]+>", " ", text or "")
    return re.sub(r"\s+", " ", txt).strip()

def classify_news(title):
    low = title.lower()
    if any(w in low for w in RED_FLAGS):
        return "warn", "⚠️ אזהרה / לחץ"
    if any(w in low for w in GREEN_FLAGS):
        return "bull", "✅ חיובי / זרז"
    return "info", "📰 כתבה"

@st.cache_data(ttl=900, show_spinner=False)
def load_stock_history(sym, per):
    try:
        t = yf.Ticker(sym)
        df = t.history(period=per)
        if df is None:
            return pd.DataFrame()
        return df
    except Exception:
        return pd.DataFrame()

@st.cache_data(ttl=1800, show_spinner=False)
def load_company_name(sym):
    try:
        t = yf.Ticker(sym)
        info = t.info or {}
        name = info.get("shortName") or info.get("longName") or sym
        sector = info.get("sector") or ""
        return str(name), str(sector)
    except Exception:
        return sym, ""

@st.cache_data(ttl=900, show_spinner=False)
def load_earnings_and_upgrades(sym):
    earn_df = pd.DataFrame()
    upg_df = pd.DataFrame()
    try:
        t = yf.Ticker(sym)
        ed = t.earnings_dates
        if ed is not None and not ed.empty:
            earn_df = ed.dropna().head(8).copy()
    except Exception:
        pass
    try:
        t = yf.Ticker(sym)
        ud = t.upgrades_downgrades
        if ud is not None and not ud.empty:
            upg_df = ud.head(8).copy()
    except Exception:
        pass
    return earn_df, upg_df

@st.cache_data(ttl=600, show_spinner=False)
def fetch_news_cached(query, limit=7, mode="interesting", time_filter="when:14d"):
    try:
        full_q = f"({query}) stock {time_filter}"
        if mode == "interesting":
            full_q += ' ("earnings" OR "guidance" OR "analyst" OR "market" OR "revenue" OR "CEO" OR "shares") -8-K -10-Q'
        url = f"https://news.google.com/rss/search?q={quote(full_q)}&hl=en-US&gl=US&ceid=US:en"
        feed = feedparser.parse(url)
        entries = getattr(feed, "entries", []) or []

        seen = set()
        items = []
        for entry in entries:
            title = clean_html(getattr(entry, "title", ""))
            summary = clean_html(getattr(entry, "summary", ""))
            link = getattr(entry, "link", "")
            if not title or not link or title in seen:
                continue

            is_filing = any(k in f"{title} {summary}".lower() for k in FILING_NOISE)
            if mode == "interesting" and is_filing:
                continue
            if mode == "filings" and not is_filing:
                continue

            seen.add(title)
            card_type, badge_text = classify_news(title)
            source_obj = getattr(entry, "source", None)
            source_name = getattr(source_obj, "title", "News") if source_obj else "News"
            pub_raw = getattr(entry, "published", "")
            pub = pub_raw[:16] if pub_raw else ""

            short_summary = summary if (summary and summary.lower() != title.lower() and len(summary) > 25) else ""
            if len(short_summary) > 200:
                short_summary = short_summary[:197] + "..."

            items.append({
                "title": title,
                "link": link,
                "source": source_name,
                "pub": pub,
                "summary": short_summary,
                "type": card_type,
                "badge": badge_text
            })
            if len(items) >= limit:
                break
        return items
    except Exception:
        return []

hist = load_stock_history(ticker, period)
company_name, sector_name = load_company_name(ticker)
clean_comp = re.sub(r"\b(Inc|Corp|Corporation|Ltd|PLC|Holdings|Group|Co)\b\.?", "", company_name, flags=re.I).strip(" ,.")
news_search_term = f'"{ticker}" OR "{clean_comp}"' if (clean_comp and clean_comp.upper() != ticker) else f'"{ticker}"'

stats_summary = {}
if not hist.empty and "Close" in hist.columns and len(hist) >= 2:
    last_price = float(hist["Close"].iloc[-1])
    prev_price = float(hist["Close"].iloc[-2])
    first_price = float(hist["Close"].iloc[0])
    day_change = ((last_price / prev_price) - 1) * 100 if prev_price else 0.0
    period_change = ((last_price / first_price) - 1) * 100 if first_price else 0.0

    rets = (hist["Close"].pct_change() * 100).dropna()
    stats_summary = {
        "price": round(last_price, 2),
        "day_change": round(day_change, 2),
        "period_change": round(period_change, 2),
        "mean_ret": round(float(rets.mean()), 3) if not rets.empty else 0.0,
        "std_ret": round(float(rets.std()), 3) if not rets.empty else 0.0,
        "win_rate": round(float((rets > 0).mean() * 100), 1) if not rets.empty else 0.0,
        "max_day": round(float(rets.max()), 2) if not rets.empty else 0.0,
        "min_day": round(float(rets.min()), 2) if not rets.empty else 0.0,
    }

    arrow = "▲" if day_change >= 0 else "▼"
    color_txt = "#10b981" if day_change >= 0 else "#f43f5e"
    sector_tag = f" • {sector_name}" if sector_name else ""

    st.markdown(f"""
    <div class="hero-banner">
        <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:12px;">
            <div>
                <span class="ticker-badge">{ticker}</span><span style="color:#94a3b8; font-size:0.85rem; margin-left:8px;">{sector_tag}</span>
                <div style="font-size:1.35rem; font-weight:700; color:#e2e8f0;">{company_name}</div>
            </div>
            <div style="text-align:right;">
                <div class="hero-price">${last_price:,.2f}</div>
                <span style="color:{color_txt}; font-weight:700;">{arrow} {day_change:+.2f}% היום</span>
                <span style="color:#94a3b8; font-size:0.88rem; margin-left:10px;">תשואת טווח ({period}): <b>{period_change:+.1f}%</b></span>
            </div>
        </div>
    </div>
    """, unsafe_allow_html=True)
else:
    st.warning(f"לא התקבלו נתוני מחירים עבור '{ticker}'. בדוק את הסימול או נסה טיקר אחר כמו NVDA או AAPL.")

ticker_news_list = fetch_news_cached(news_search_term, limit=8, mode="interesting", time_filter="when:14d")

def render_card(item, show_badge=True):
    badge_html = f"<strong>{item['badge']}</strong> · " if show_badge else "<strong>🌐 עדכון שוק</strong> · "
    summary_html = f'<div class="news-summary">{item["summary"]}</div>' if item["summary"] else ""
    st.markdown(f"""
    <div class="news
