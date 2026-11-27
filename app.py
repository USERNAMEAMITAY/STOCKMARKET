import streamlit as st
import yfinance as yf
import feedparser
import pandas as pd
import numpy as np
import re
import json
import urllib.request
from urllib.parse import quote

st.set_page_config(
    page_title="PulseMarket · US Stocks & Options",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="expanded"
)

# --- עיצוב נקי ואחיד ללא צבעים צועקים ---
st.markdown("""
<style>
.stApp {
    background-color: #0b0f17;
    color: #e5e7eb;
}
section[data-testid="stSidebar"] {
    background-color: #111622;
    border-right: 1px solid #1f2937;
}
header[data-testid="stHeader"] {
    background-color: #0b0f17 !important;
}
.hero-banner {
    background-color: #121826;
    border: 1px solid #263042;
    border-radius: 12px;
    padding: 18px 22px;
    margin-bottom: 16px;
}
.ticker-badge {
    display: inline-block;
    background-color: #1f2937;
    border: 1px solid #374151;
    color: #f9fafb;
    font-weight: 700;
    font-size: 0.88rem;
    padding: 3px 10px;
    border-radius: 6px;
    margin-bottom: 6px;
}
.hero-price {
    font-size: 2rem;
    font-weight: 800;
    color: #ffffff;
}
.news-card {
    background-color: #121826;
    border: 1px solid #1f2937;
    border-left: 3px solid #6b7280;
    border-radius: 10px;
    padding: 13px 16px;
    margin-bottom: 11px;
}
.news-card.warn { border-left-color: #ef4444; }
.news-card.bull { border-left-color: #22c55e; }
.news-summary {
    color: #9ca3af;
    font-size: 0.88rem;
    margin-top: 6px;
}
</style>
""", unsafe_allow_html=True)

if "active_ticker" not in st.session_state:
    st.session_state.active_ticker = "NVDA"
if "active_topics" not in st.session_state:
    st.session_state.active_topics = "Federal Reserve, Inflation, AI Chips"
if "active_period" not in st.session_state:
    st.session_state.active_period = "2y"
if "chat_messages" not in st.session_state:
    st.session_state.chat_messages = [
        {"role": "assistant", "content": "היי! אני העוזר האישי של האתר. אפשר לשאול אותי על המניה שבחרת, על החדשות האחרונות שלה, על האופציות, או איך להתמצא באתר."}
    ]
if "tracked_catalysts" not in st.session_state:
    st.session_state.tracked_catalysts = []

def clean_ticker_symbol(raw_val):
    return re.sub(r"[^A-Za-z.\-]", "", (raw_val or "").strip().upper())

with st.sidebar:
    st.markdown("### PulseMarket")
    st.caption("מחקר מניות ואופציות — ארה\"ב")
    st.divider()

    st.markdown("**בחירה מהירה:**")
    q_cols = st.columns(3)
    for idx, sym in enumerate(["NVDA", "AAPL", "TSLA", "MSFT", "AMZN", "SPY"]):
        if q_cols[idx % 3].button(sym, key=f"quick_{sym}", use_container_width=True):
            st.session_state.active_ticker = sym

    st.divider()
    new_topics = st.text_area("נושאי מאקרו במעקב", value=st.session_state.active_topics, height=80)
    new_period = st.selectbox(
        "טווח היסטורי",
        options=["1y", "2y", "5y", "max"],
        index=["1y", "2y", "5y", "max"].index(st.session_state.active_period)
    )
    if st.button("שמור הגדרות", use_container_width=True):
        st.session_state.active_topics = new_topics.strip()
        st.session_state.active_period = new_period

    st.divider()
    gemini_key = st.text_input("מפתח Gemini API (אופציונלי)", type="password")

with st.form("ticker_search_form"):
    t_col1, t_col2 = st.columns([4, 1])
    with t_col1:
        typed_ticker = st.text_input(
            "הקלד כל טיקר בבורסה האמריקאית (למשל PLTR, RKLB, AMD, META)",
            value=st.session_state.active_ticker
        )
    with t_col2:
        st.write("")
        st.write("")
        submitted = st.form_submit_button("הצג מניה וחדשות", use_container_width=True)

if submitted:
    cleaned = clean_ticker_symbol(typed_ticker)
    if cleaned:
        st.session_state.active_ticker = cleaned

ticker = st.session_state.active_ticker
topics_raw = st.session_state.active_topics
period = st.session_state.active_period

RED_FLAGS = ["miss", "misses", "cut", "cuts", "delay", "delays", "lawsuit", "downgrade", "downgrades", "fall", "drop", "warning", "investigation", "recall", "slump", "plunge", "weak", "cancel", "cancelled", "canceled", "halt", "postpone"]
GREEN_FLAGS = ["beat", "beats", "raise", "raises", "upgrade", "upgrades", "surge", "record", "contract", "partnership", "approval", "growth", "rally", "soar", "strong", "deal", "win"]
FILING_NOISE = ["form 8-k", "form 10-q", "form 10-k", "sec filing", "edgar", "schedule 13g", "schedule 13d"]

def clean_html(text):
    txt = re.sub(r"<[^>]+>", " ", text or "")
    return re.sub(r"\s+", " ", txt).strip()

def classify_news(title):
    low = title.lower()
    if any(w in low for w in RED_FLAGS):
        return "warn", "אזהרה / לחץ"
    if any(w in low for w in GREEN_FLAGS):
        return "bull", "חיובי / זרז"
    return "info", "כתבה"

@st.cache_data(ttl=900, show_spinner=False)
def load_stock_history(sym, per):
    try:
        t = yf.Ticker(sym)
        df = t.history(period=per)
        return df if df is not None else pd.DataFrame()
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
            earn_df = ed.dropna().head(10).copy()
    except Exception:
        pass
    try:
        t = yf.Ticker(sym)
        ud = t.upgrades_downgrades
        if ud is not None and not ud.empty:
            upg_df = ud.head(10).copy()
    except Exception:
        pass
    return earn_df, upg_df

@st.cache_data(ttl=600, show_spinner=False)
def load_option_expirations(sym):
    try:
        t = yf.Ticker(sym)
        return list(t.options) if t.options else []
    except Exception:
        return []

@st.cache_data(ttl=600, show_spinner=False)
def load_option_chain_for_date(sym, exp_date):
    try:
        t = yf.Ticker(sym)
        chain = t.option_chain(exp_date)
        return chain.calls.copy(), chain.puts.copy()
    except Exception:
        return pd.DataFrame(), pd.DataFrame()

@st.cache_data(ttl=600, show_spinner=False)
def fetch_news_cached(query, limit=7, mode="interesting", time_filter="when:14d"):
    try:
        full_q = f"({query}) stock {time_filter}"
        if mode == "interesting":
            full_q += ' ("earnings" OR "guidance" OR "analyst" OR "market" OR "revenue" OR "CEO" OR "shares" OR "deal" OR "contract") -8-K -10-Q'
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

def compute_event_reaction_stats(close_series, event_dates, horizons=(1, 5, 10, 20)):
    if close_series is None or close_series.empty or not event_dates:
        return pd.DataFrame(), 0

    idx = close_series.index
    idx_naive = idx.tz_localize(None) if getattr(idx, "tz", None) is not None else idx

    rows = []
    valid_events = 0
    for raw_dt in event_dates:
        try:
            dt = pd.to_datetime(raw_dt)
            if getattr(dt, "tzinfo", None) is not None:
                dt = dt.tz_localize(None)
            pos = idx_naive.searchsorted(dt)
            if pos >= len(close_series):
                continue
            valid_events += 1
            base_price = float(close_series.iloc[pos])
            row = {"תאריך אירוע": str(idx_naive[pos].date()), "מחיר בסיס ($)": round(base_price, 2)}
            for h in horizons:
                if pos + h < len(close_series):
                    fut_price = float(close_series.iloc[pos + h])
                    pct = ((fut_price / base_price) - 1) * 100
                    row[f"+{h} ימים (%)"] = round(pct, 2)
                else:
                    row[f"+{h} ימים (%)"] = np.nan
            rows.append(row)
        except Exception:
            continue

    return pd.DataFrame(rows), valid_events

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
    color_txt = "#22c55e" if day_change >= 0 else "#ef4444"
    sector_tag = f" • {sector_name}" if sector_name else ""

    st.markdown(f"""
    <div class="hero-banner">
        <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:12px;">
            <div>
                <span class="ticker-badge">{ticker}</span><span style="color:#9ca3af; font-size:0.85rem; margin-left:8px;">{sector_tag}</span>
                <div style="font-size:1.35rem; font-weight:700; color:#f9fafb;">{company_name}</div>
            </div>
            <div style="text-align:right;">
                <div class="hero-price">${last_price:,.2f}</div>
                <span style="color:{color_txt}; font-weight:700;">{arrow} {day_change:+.2f}% היום</span>
                <span style="color:#9ca3af; font-size:0.88rem; margin-left:10px;">תשואת טווח ({period}): <b>{period_change:+.1f}%</b></span>
            </div>
        </div>
    </div>
    """, unsafe_allow_html=True)
else:
    st.warning(f"לא התקבלו נתוני מחירים עבור '{ticker}'. בדוק את הסימול או נסה טיקר אחר כמו NVDA או AAPL.")

ticker_news_list = fetch_news_cached(news_search_term, limit=8, mode="interesting", time_filter="when:14d")

def render_card(item, show_badge=True):
    badge_html = f"<strong>{item['badge']}</strong> · " if show_badge else "<strong>עדכון שוק</strong> · "
    summary_html = f'<div class="news-summary">{item["summary"]}</div>' if item["summary"] else ""
    st.markdown(f"""
    <div class="news-card {item['type']}">
        <div style="font-size:0.8rem; color:#9ca3af; margin-bottom:5px;">{badge_html}{item['source']} · {item['pub']}</div>
        <a href="{item['link']}" target="_blank" style="color:#f3f4f6; text-decoration:none; font-weight:700; font-size:1.02rem;">{item['title']} ↗</a>
        {summary_html}
    </div>
    """, unsafe_allow_html=True)

tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs([
    f"חדשות על {ticker}",
    "רנטגן 90 יום",
    "תגובת מחיר וזרזים",
    "מעבדת אופציות",
    "סטטיסטיקות",
    "צ'אט עוזר"
])

with tab1:
    news_filter = st.radio(
        "סינון כתבות:",
        options=["interesting", "all", "filings"],
        format_func=lambda x: {"interesting": "כתבות מעניינות וניתוחים", "all": "כל הכותרות", "filings": "דיווחים ו-SEC בלבד"}[x],
        horizontal=True
    )
    items_to_show = ticker_news_list if news_filter == "interesting" else fetch_news_cached(news_search_term, limit=8, mode=news_filter, time_filter="when:14d")

    col_left, col_right = st.columns([1.2, 1])
    with col_left:
        st.markdown(f"### חדשות עדכניות על **{company_name} ({ticker})**")
        if items_to_show:
            for it in items_to_show:
                render_card(it, show_badge=True)
        else:
            st.info(f"לא נמצאו כתבות עדכניות על {ticker} בסינון זה.")

    with col_right:
        st.markdown("### חדשות מאקרו ונושאים במעקב")
        topics = [t.strip() for t in topics_raw.split(",") if t.strip()]
        for topic in topics:
            st.markdown(f"#### {topic}")
            t_items = fetch_news_cached(f'"{topic}"', limit=3, mode=news_filter, time_filter="when:7d")
            if t_items:
                for it in t_items:
                    render_card(it, show_badge=False)
            else:
                st.caption("אין עדכונים חדשים בנושא זה.")

with tab2:
    st.markdown(f"### סריקת 90 ימים אחרונים על **{ticker}**")
    items_90d = fetch_news_cached(news_search_term, limit=10, mode="interesting", time_filter="when:90d")
    if items_90d:
        for it in items_90d:
            render_card(it, show_badge=True)
    else:
        st.info("לא נמצאו כתבות ב-90 הימים האחרונים.")

    earn_df, upg_df = load_earnings_and_upgrades(ticker)
    c_earn, c_upg = st.columns(2)
    with c_earn:
        st.markdown("#### היסטוריית הפתעות בדוחות (EPS)")
        if not earn_df.empty:
            st.dataframe(earn_df, use_container_width=True)
        else:
            st.info("אין נתוני הפתעות דוחות זמינים כרגע לטיקר זה.")

    with c_upg:
        st.markdown("#### שינויי המלצות אנליסטים")
        if not upg_df.empty:
            st.dataframe(upg_df, use_container_width=True)
        else:
            st.info("אין נתוני המלצות אנליסטים זמינים כרגע.")

with tab3:
    st.markdown(f"### סטטיסטיקת תגובת מחיר אחרי אירועים — **{ticker}**")
    earn_df, _ = load_earnings_and_upgrades(ticker)
    mode_choice = st.radio(
        "בחר סוג אירוע לבדיקה סטטיסטית:",
        options=["earnings", "sharp_drop"],
        format_func=lambda x: {
            "earnings": "ימי פרסום דוחות היסטוריים",
            "sharp_drop": "ימים של ירידה יומית חדה"
        }[x],
        horizontal=True
    )

    event_dates = []
    if mode_choice == "earnings":
        if not earn_df.empty:
            event_dates = list(earn_df.index)
    else:
        if not hist.empty and "Close" in hist.columns:
            daily_pct = hist["Close"].pct_change() * 100
            threshold = st.slider("סף ירידה יומית לבדיקה (%)", min_value=-15.0, max_value=-1.0, value=-3.0, step=0.5)
            event_dates = list(daily_pct[daily_pct <= threshold].index)

    if not hist.empty and "Close" in hist.columns and event_dates:
        ev_df, ev_count = compute_event_reaction_stats(hist["Close"], event_dates, horizons=(1, 5, 10, 20))
        if not ev_df.empty:
            st.markdown(f"**נמצאו {ev_count} אירועים היסטוריים בטווח ({period}):**")
            summary_rows = []
            for col_name in ["+1 ימים (%)", "+5 ימים (%)", "+10 ימים (%)", "+20 ימים (%)"]:
                s = ev_df[col_name].dropna()
                if not s.empty:
                    summary_rows.append({
                        "חלון זמן": col_name,
                        "תשואה ממוצעת (%)": round(float(s.mean()), 2),
                        "חציון (%)": round(float(s.median()), 2),
                        "אחוז מקרים חיוביים (%)": round(float((s > 0).mean() * 100), 1),
                        "אחוז מקרים שליליים (%)": round(float((s < 0).mean() * 100), 1)
                    })
            if summary_rows:
                st.dataframe(pd.DataFrame(summary_rows), use_container_width=True)
            with st.expander("הצג פירוט כל אירוע בנפרד"):
                st.dataframe(ev_df, use_container_width=True)
    else:
        st.info("אין מספיק אירועים היסטוריים להצגת טבלת תגובות עבור בחירה זו.")

    st.divider()
    st.markdown("### יומן ידיעות / זרזים אישי")
    with st.form("catalyst_form"):
        c_a, c_b, c_c = st.columns([1.2, 2.5, 1.2])
        with c_a:
            ev_date = st.date_input("תאריך הידיעה")
        with c_b:
            ev_note = st.text_input("תיאור קצר", placeholder="למשל: ביטול עסקה / עיכוב אספקה")
        with c_c:
            ev_type = st.selectbox("כיוון השערה", ["שלילי (צפי לירידה)", "חיובי (זרז חיובי)"])
        add_ev = st.form_submit_button("הוסף ליומן המעקב")

    if add_ev and ev_note.strip():
        st.session_state.tracked_catalysts.append({
            "טיקר": ticker,
            "תאריך אירוע": str(ev_date),
            "כיוון": ev_type,
            "תיאור": ev_note.strip(),
            "מחיר נוכחי ($)": stats_summary.get("price")
        })

    if st.session_state.tracked_catalysts:
        st.dataframe(pd.DataFrame(st.session_state.tracked_catalysts), use_container_width=True)

with tab4:
    st.markdown(f"### מעבדת אופציות ותנועה צפויה — **{ticker}**")
    st.caption("מציג תנועה צפויה עד הפקיעה (Expected Move), יחס Put/Call, ואת נקודת האיזון של חוזי Call ו-Put.")

    exp_dates = load_option_expirations(ticker)
    if exp_dates and stats_summary:
        selected_exp = st.selectbox("בחר תאריך פקיעה:", options=exp_dates[:10])
        calls_df, puts_df = load_option_chain_for_date(ticker, selected_exp)
        cur_p = stats_summary["price"]

        if not calls_df.empty and not puts_df.empty:
            atm_call = calls_df.iloc[(calls_df["strike"] - cur_p).abs().argsort()[:1]]
            atm_put = puts_df.iloc[(puts_df["strike"] - cur_p).abs().argsort()[:1]]

            call_mid = float(atm_call["lastPrice"].iloc[0])
            put_mid = float(atm_put["lastPrice"].iloc[0])
            atm_iv = float(atm_call["impliedVolatility"].iloc[0]) * 100
            expected_move_usd = call_mid + put_mid
            expected_move_pct = (expected_move_usd / cur_p) * 100 if cur_p else 0

            total_call_vol = float(calls_df["volume"].fillna(0).sum())
            total_put_vol = float(puts_df["volume"].fillna(0).sum())
            pc_ratio = round(total_put_vol / total_call_vol, 2) if total_call_vol > 0 else 0

            oc1, oc2, oc3, oc4 = st.columns(4)
            oc1.metric("תנועה צפויה עד הפקיעה", f"±{expected_move_pct:.2f}%", f"±${expected_move_usd:.2f}")
            oc2.metric("טווח מחיר מתומחר", f"${cur_p - expected_move_usd:.1f} - ${cur_p + expected_move_usd:.1f}")
            oc3.metric("IV גלומה בכסף (ATM)", f"{atm_iv:.1f}%")
            oc4.metric("יחס נפח Put / Call", f"{pc_ratio}")

            st.caption("ב-CALL: נקודת האיזון בפקיעה היא Strike + פרמיה. ערך חיובי ב'נדרש מהמניה (%)' מראה כמה אחוזים המניה צריכה לעלות מעל המחיר הנוכחי כדי להגיע לאיזון בפקיעה.")

            col_c, col_p = st.columns(2)
            with col_c:
                st.markdown("#### חוזי Call (קרובים למחיר הנוכחי)")
                near_calls = calls_df[
                    (calls_df["strike"] >= cur_p * 0.90) &
                    (calls_df["strike"] <= cur_p * 1.15) &
                    (calls_df["lastPrice"] >= 0.05)
                ].copy()
                if not near_calls.empty:
                    near_calls["IV (%)"] = (near_calls["impliedVolatility"] * 100).round(1)
                    near_calls["איזון בפקיעה ($)"] = (near_calls["strike"] + near_calls["lastPrice"]).round(2)
                    near_calls["נדרש מהמחיר הנוכחי (%)"] = (((near_calls["איזון בפקיעה ($)"] / cur_p) - 1) * 100).round(2)
                    st.dataframe(
                        near_calls[["strike", "lastPrice", "IV (%)", "volume", "openInterest", "איזון בפקיעה ($)", "נדרש מהמחיר הנוכחי (%)"]].head(8),
                        use_container_width=True
                    )
                else:
                    st.info("אין חוזי Call סחירים בטווח הסטרייקים הזה.")

            with col_p:
                st.markdown("#### חוזי Put (קרובים למחיר הנוכחי)")
                near_puts = puts_df[
                    (puts_df["strike"] >= cur_p * 0.85) &
                    (puts_df["strike"] <= cur_p * 1.10) &
                    (puts_df["lastPrice"] >= 0.05)
                ].copy()
                if not near_puts.empty:
                    near_puts["IV (%)"] = (near_puts["impliedVolatility"] * 100).round(1)
                    near_puts["איזון בפקיעה ($)"] = (near_puts["strike"] - near_puts["lastPrice"]).round(2)
                    near_puts["נדרש מהמחיר הנוכחי (%)"] = (((near_puts["איזון בפקיעה ($)"] / cur_p) - 1) * 100).round(2)
                    st.dataframe(
                        near_puts[["strike", "lastPrice", "IV (%)", "volume", "openInterest", "איזון בפקיעה ($)", "נדרש מהמחיר הנוכחי (%)"]].head(8),
                        use_container_width=True
                    )
                else:
                    st.info("אין חוזי Put סחירים בטווח הסטרייקים הזה.")
        else:
            st.info("אין נתוני שרשרת אופציות זמינים לתאריך זה.")
    else:
        st.info(f"אין נתוני אופציות סחירות זמינים עבור {ticker} כרגע.")

with tab5:
    if stats_summary and not hist.empty and "Close" in hist.columns:
        st.markdown(f"### גרף מחיר וסטטיסטיקות — **{ticker}** ({period})")
        st.area_chart(hist["Close"], color="#60a5fa")

        m1, m2, m3, m4, m5 = st.columns(5)
        m1.metric("תשואה יומית ממוצעת", f"{stats_summary['mean_ret']:+.2f}%")
        m2.metric("סטיית תקן יומית", f"{stats_summary['std_ret']:.2f}%")
        m3.metric("אחוז ימים ירוקים", f"{stats_summary['win_rate']:.1f}%")
        m4.metric("היום הכי חזק", f"{stats_summary['max_day']:+.2f}%")
        m5.metric("היום הכי חלש", f"{stats_summary['min_day']:+.2f}%")
    else:
        st.info("אין נתונים סטטיסטיים להצגה עבור הסימול שנבחר.")

with tab6:
    st.markdown(f"### עוזר מחקר וניווט באתר (ממוקד ב-**{ticker}**)")
    st.caption("שאל כל שאלה על הנתונים של המניה, על החדשות האחרונות שלה, או על איך למצוא מידע באתר.")

    def answer_locally(question):
        q = question.lower()
        warns = [x["title"] for x in ticker_news_list if x["type"] == "warn"]
        bulls = [x["title"] for x in ticker_news_list if x["type"] == "bull"]

        if any(w in q for w in ["עזרה", "איך", "ניווט", "להתמצא", "איפה", "טאב"]):
            return (
                "**איך מתמצאים באתר בקלות:**\n"
                "1. **שורת החיפוש למעלה:** הקלד כל טיקר אמריקאי ולחץ 'הצג מניה וחדשות'.\n"
                "2. **טאב חדשות:** מציג כתבות עדכניות על המניה שבחרת ובצד ימין חדשות מאקרו.\n"
                "3. **טאב תגובת מחיר וזרזים:** בודק סטטיסטית איך המניה זזה אחרי דוחות או ימי ירידה חדים.\n"
                "4. **טאב מעבדת אופציות:** מציג תנועה צפויה (Expected Move) ונקודת איזון בפקיעה לחוזי Call ו-Put."
            )
        if any(w in q for w in ["חדשות", "אזהר", "פספוס", "סיכון", "חיובי", "קרה", "עסקה"]):
            res = f"**סיכום חדשות אחרונות עבור {company_name} ({ticker}):**\n"
            res += f"- נמצאו {len(ticker_news_list)} כתבות עדכניות, מתוכן **{len(warns)} עם סימני אזהרה** ו-**{len(bulls)} עם סנטימנט חיובי**.\n"
            if warns:
                res += "\n**כותרות אזהרה בולטות:**\n" + "\n".join([f"- {t}" for t in warns[:3]])
            if bulls:
                res += "\n\n**זרזים חיוביים בולטים:**\n" + "\n".join([f"- {t}" for t in bulls[:3]])
            return res
        if any(w in q for w in ["סטטיסטיק", "מחיר", "תשואה", "תנודתיות", "סטיית", "מספרים"]):
            if not stats_summary:
                return f"אין כרגע נתוני מחיר זמינים עבור {ticker}."
            return (
                f"**נתוני מפתח עבור {company_name} ({ticker}) בטווח {period}:**\n"
                f"- **מחיר נוכחי:** ${stats_summary['price']} (שינוי יומי: {stats_summary['day_change']:+.2f}%)\n"
                f"- **תשואה כוללת בטווח:** {stats_summary['period_change']:+.2f}%\n"
                f"- **תשואה יומית ממוצעת:** {stats_summary['mean_ret']:+.3f}% | **סטיית תקן יומית:** {stats_summary['std_ret']:.2f}%\n"
                f"- **אחוז ימים ירוקים:** {stats_summary['win_rate']}% (שיא יומי: {stats_summary['max_day']:+.2f}%, שפל יומי: {stats_summary['min_day']:+.2f}%)"
            )
        return (
            f"אני מסתכל כרגע על **{company_name} ({ticker})**.\n"
            f"- מחיר אחרון: **${stats_summary.get('price', 'לא זמין')}** | כתבות עדכניות שנמצאו: **{len(ticker_news_list)}**.\n"
            "אפשר לשאול אותי: *\"מה החדשות והאזהרות על המניה?\"*, *\"מה הסטטיסטיקות שלה?\"*, או *\"איך מתמצאים באתר?\"*."
        )

    def ask_gemini_api(prompt_text, api_key):
        context_headlines = "\n".join([f"- {x['title']}" for x in ticker_news_list[:6]])
        system_context = (
            f"אתה עוזר מחקר שוק ההון ואופציות בעברית בתוך אתר אישי. המניה הפעילה כרגע: {company_name} ({ticker}). "
            f"נתונים סטטיסטיים ({period}): {stats_summary}. "
            f"כותרות חדשות אחרונות:\n{context_headlines}\n"
            f"ענה בעברית ברורה ותמציתית לשאלת המשתמש: {prompt_text}"
        )
        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={api_key}"
        payload = json.dumps({"contents": [{"parts": [{"text": system_context}]}]}).encode("utf-8")
        req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return data["candidates"][0]["content"]["parts"][0]["text"]

    for msg in st.session_state.chat_messages:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])

    user_q = st.chat_input(f"שאל שאלה על {ticker} או על האתר...")
    if user_q:
        st.session_state.chat_messages.append({"role": "user", "content": user_q})
        with st.chat_message("user"):
            st.markdown(user_q)

        with st.chat_message("assistant"):
            if gemini_key.strip():
                try:
                    reply = ask_gemini_api(user_q, gemini_key.strip())
                except Exception:
                    reply = answer_locally(user_q)
            else:
                reply = answer_locally(user_q)
            st.markdown(reply)
            st.session_state.chat_messages.append({"role": "assistant", "content": reply})
