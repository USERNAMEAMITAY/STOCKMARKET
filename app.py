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

# --- עיצוב מודרני בסגנון אפליקציית פינטק ---
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;600;700;800&display=swap');

html, body, [class*="css"] {
    font-family: 'Inter', sans-serif;
}

.stApp {
    background: radial-gradient(circle at top right, #131c31 0%, #0a0e17 45%, #070a10 100%);
    color: #f1f5f9;
}

section[data-testid="stSidebar"] {
    background-color: #0d1320;
    border-right: 1px solid #1e293b;
}

.hero-banner {
    background: linear-gradient(135deg, rgba(37, 99, 235, 0.35) 0%, rgba(15, 23, 42, 0.92) 55%, rgba(16, 185, 129, 0.25) 100%);
    border: 1px solid rgba(56, 189, 248, 0.35);
    border-radius: 16px;
    padding: 18px 24px;
    margin-bottom: 16px;
    box-shadow: 0 10px 30px rgba(0, 0, 0, 0.45);
}

.ticker-badge {
    display: inline-block;
    background: linear-gradient(90deg, #3b82f6, #06b6d4);
    color: white;
    font-weight: 800;
    font-size: 0.9rem;
    padding: 4px 12px;
    border-radius: 999px;
    letter-spacing: 0.5px;
    margin-bottom: 6px;
}

.hero-price {
    font-size: 2.1rem;
    font-weight: 800;
    color: #ffffff;
    margin: 2px 0;
}

.change-up {
    color: #10b981;
    background: rgba(16, 185, 129, 0.16);
    padding: 3px 10px;
    border-radius: 8px;
    font-weight: 700;
    font-size: 0.92rem;
}

.change-down {
    color: #f43f5e;
    background: rgba(244, 63, 94, 0.16);
    padding: 3px 10px;
    border-radius: 8px;
    font-weight: 700;
    font-size: 0.92rem;
}

.news-card {
    background: rgba(17, 24, 39, 0.88);
    border: 1px solid #1f2937;
    border-left: 4px solid #3b82f6;
    border-radius: 12px;
    padding: 14px 16px;
    margin-bottom: 12px;
}

.news-card.warn {
    border-left-color: #f43f5e;
    background: linear-gradient(90deg, rgba(244, 63, 94, 0.09) 0%, rgba(17, 24, 39, 0.92) 35%);
}

.news-card.bull {
    border-left-color: #10b981;
    background: linear-gradient(90deg, rgba(16, 185, 129, 0.09) 0%, rgba(17, 24, 39, 0.92) 35%);
}

.pill-warn {
    background: rgba(244, 63, 94, 0.22);
    color: #fda4af;
    padding: 2px 8px;
    border-radius: 6px;
    font-size: 0.78rem;
    font-weight: 700;
}

.pill-bull {
    background: rgba(16, 185, 129, 0.22);
    color: #6ee7b7;
    padding: 2px 8px;
    border-radius: 6px;
    font-size: 0.78rem;
    font-weight: 700;
}

.pill-info {
    background: rgba(59, 130, 246, 0.22);
    color: #93c5fd;
    padding: 2px 8px;
    border-radius: 6px;
    font-size: 0.78rem;
    font-weight: 700;
}

.news-summary {
    color: #94a3b8;
    font-size: 0.9rem;
    margin-top: 7px;
    line-height: 1.45;
}

.stTabs [data-baseweb="tab-list"] {
    gap: 8px;
    background-color: #0f172a;
    padding: 6px;
    border-radius: 12px;
    border: 1px solid #1e293b;
}

.stTabs [data-baseweb="tab"] {
    border-radius: 8px;
    padding: 8px 16px;
    color: #94a3b8;
    font-weight: 600;
}

.stTabs [aria-selected="true"] {
    background: linear-gradient(90deg, #2563eb, #0891b2) !important;
    color: #ffffff !important;
}
</style>
""", unsafe_allow_html=True)

# --- אתחול משתני מצב ---
if "active_ticker" not in st.session_state:
    st.session_state.active_ticker = "NVDA"
if "active_topics" not in st.session_state:
    st.session_state.active_topics = "Federal Reserve, Inflation, AI Chips"
if "active_period" not in st.session_state:
    st.session_state.active_period = "1y"
if "chat_messages" not in st.session_state:
    st.session_state.chat_messages = [
        {"role": "assistant", "content": "היי! אני העוזר האישי של האתר. אפשר לשאול אותי על המניה שבחרת כרגע (מחיר, סטטיסטיקות, חדשות חיוביות/אזהרות, או נתוני דוחות) או איך להשתמש בכל חלק באתר."}
    ]

def set_ticker(raw_val):
    cleaned = re.sub(r"[^A-Za-z.\-]", "", (raw_val or "").strip().upper())
    if cleaned:
        st.session_state.active_ticker = cleaned

# --- סרגל צד ---
with st.sidebar:
    st.markdown("## ⚡ PulseMarket")
    st.caption("מערכת מחקר אישית לבורסה האמריקאית")
    st
