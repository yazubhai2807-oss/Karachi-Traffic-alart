import os
import sqlite3
from datetime import datetime
from typing import Optional

import folium
import pandas as pd
import streamlit as st
from groq import Groq
from streamlit_folium import st_folium

# -------------------- Page setup --------------------
st.set_page_config(
    page_title="Karachi Traffic Mate",
    page_icon="🚦",
    layout="wide",
    initial_sidebar_state="expanded",
)

DB_PATH = "traffic_reports.db"
MODEL_DEFAULT = "openai/gpt-oss-120b"

# Approximate map centres for common Karachi areas (not live GPS locations).
AREA_COORDS = {
    "Saddar": (24.8615, 67.0099),
    "Shahrah-e-Faisal": (24.8730, 67.0822),
    "Gulshan-e-Iqbal": (24.9230, 67.0920),
    "Gulistan-e-Johar": (24.9130, 67.1330),
    "North Nazimabad": (24.9367, 67.0350),
    "Nazimabad": (24.9056, 67.0348),
    "Clifton": (24.8138, 67.0305),
    "Defence (DHA)": (24.8000, 67.0600),
    "Korangi": (24.8300, 67.1500),
    "Malir": (24.8930, 67.1980),
    "Landhi": (24.8430, 67.1930),
    "Lyari": (24.8740, 66.9980),
    "SITE Area": (24.9000, 67.0000),
    "University Road": (24.9230, 67.0900),
    "Jinnah International Airport": (24.9065, 67.1608),
    "Other / exact location in details": (24.8607, 67.0011),
}

TEXT = {
    "English": {
        "tagline": "Your city. Your routes. Community-powered updates.",
        "report": "Submit a traffic report",
        "area": "Area",
        "type": "Report type",
        "severity": "Traffic level",
        "details": "Details (optional)",
        "submit": "Submit report",
        "map": "Karachi traffic map",
        "recent": "Recent community reports",
        "assistant": "AI traffic assistant",
        "origin": "Starting area",
        "destination": "Destination area",
        "route": "Check community reports",
        "no_reports": "No community reports yet.",
        "disclaimer": "Community reports are user-submitted and may be incomplete or outdated. This app does not provide verified live traffic, emergency dispatch, or guaranteed route directions.",
    },
    "Urdu": {
        "tagline": "آپ کا شہر، آپ کے راستے، کمیونٹی کی جانب سے ٹریفک اپڈیٹس۔",
        "report": "ٹریفک رپورٹ جمع کروائیں",
        "area": "علاقہ",
        "type": "رپورٹ کی قسم",
        "severity": "ٹریفک کی صورتحال",
        "details": "تفصیلات (اختیاری)",
        "submit": "رپورٹ جمع کروائیں",
        "map": "کراچی ٹریفک نقشہ",
        "recent": "حالیہ کمیونٹی رپورٹس",
        "assistant": "AI ٹریفک اسسٹنٹ",
        "origin": "شروع کا علاقہ",
        "destination": "منزل کا علاقہ",
        "route": "کمیونٹی رپورٹس چیک کریں",
        "no_reports": "ابھی کوئی کمیونٹی رپورٹ موجود نہیں۔",
        "disclaimer": "کمیونٹی رپورٹس صارفین فراہم کرتے ہیں، اس لیے وہ نامکمل یا پرانی ہو سکتی ہیں۔ یہ ایپ تصدیق شدہ لائیو ٹریفک یا ایمرجنسی سروس فراہم نہیں کرتی۔",
    },
}


# -------------------- Database --------------------
def get_connection():
    return sqlite3.connect(DB_PATH, check_same_thread=False)


def init_db():
    with get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS reports (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL,
                area TEXT NOT NULL,
                report_type TEXT NOT NULL,
                severity TEXT NOT NULL,
                details TEXT
            )
            """
        )
        conn.commit()


def add_report(area: str, report_type: str, severity: str, details: str):
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO reports (created_at, area, report_type, severity, details)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                area,
                report_type,
                severity,
                details.strip(),
            ),
        )
        conn.commit()


def load_reports() -> pd.DataFrame:
    with get_connection() as conn:
        return pd.read_sql_query(
            "SELECT id, created_at, area, report_type, severity, details "
            "FROM reports ORDER BY id DESC",
            conn,
        )


init_db()

# -------------------- Sidebar --------------------
st.sidebar.title("🚦 Karachi Traffic Mate")
language = st.sidebar.selectbox("Language / زبان", ["English", "Urdu"])
t = TEXT[language]

st.sidebar.markdown("---")
st.sidebar.subheader("🤖 Groq AI settings")
api_key = st.sidebar.text_input(
    "Groq API key",
    type="password",
    help="Enter your own API key. It is used for this app session and is not written to the database.",
)
model = st.sidebar.text_input("Model ID", value=MODEL_DEFAULT)
st.sidebar.caption("AI assistant is optional. Traffic reports and map work without an API key.")

st.title("🚦 Karachi Traffic Mate")
st.caption(t["tagline"])
st.info(t["disclaimer"])

reports = load_reports()

# -------------------- Summary cards --------------------
now_date = datetime.now().strftime("%Y-%m-%d")
today_reports = reports[reports["created_at"].str.startswith(now_date)] if not reports.empty else reports
accident_count = int((today_reports["report_type"] == "Accident").sum()) if not today_reports.empty else 0
closure_count = int((today_reports["report_type"] == "Road Closure").sum()) if not today_reports.empty else 0
heavy_count = int((today_reports["severity"] == "Heavy").sum()) if not today_reports.empty else 0

c1, c2, c3, c4 = st.columns(4)
c1.metric("Reports today", len(today_reports))
c2.metric("Accident reports", accident_count)
c3.metric("Road closures", closure_count)
c4.metric("Heavy traffic", heavy_count)

# -------------------- Main tabs --------------------
tab_map, tab_report, tab_routes, tab_ai = st.tabs(
    ["🗺️ Traffic Map", "📢 Report Traffic", "🧭 Route Check", "🤖 AI Assistant"]
)

with tab_map:
    st.subheader(t["map"])
    if reports.empty:
        st.write(t["no_reports"])
    else:
        st.caption("Markers show community-submitted reports, not verified live traffic.")
    karachi_map = folium.Map(
        location=[24.8607, 67.0011],
        zoom_start=11,
        tiles="OpenStreetMap",
    )

    marker_colours = {
        "Light": "green",
        "Moderate": "orange",
        "Heavy": "red",
    }
    for _, report in reports.iterrows():
        coords = AREA_COORDS.get(report["area"], AREA_COORDS["Other / exact location in details"])
        popup_text = (
            f"<b>{report['report_type']}</b><br>"
            f"Area: {report['area']}<br>"
            f"Level: {report['severity']}<br>"
            f"Time: {report['created_at']}<br>"
            f"Details: {report['details'] or 'No extra details'}"
        )
        folium.Marker(
            location=coords,
            tooltip=f"{report['area']} — {report['severity']}",
            popup=folium.Popup(popup_text, max_width=300),
            icon=folium.Icon(
                color=marker_colours.get(report["severity"], "blue"),
                icon="info-sign",
            ),
        ).add_to(karachi_map)

    st_folium(karachi_map, width=None, height=520, returned_objects=[])

    with st.expander("Map legend"):
        st.markdown("🟢 Light &nbsp;&nbsp; 🟠 Moderate &nbsp;&nbsp; 🔴 Heavy", unsafe_allow_html=True)

with tab_report:
    st.subheader(t["report"])
    with st.form("traffic_report_form", clear_on_submit=True):
        area = st.selectbox(t["area"], list(AREA_COORDS.keys()))
        report_type = st.selectbox(
            t["type"],
            ["Traffic Jam", "Accident", "Road Closure", "Road Work", "Other"],
        )
        severity = st.select_slider(
            t["severity"],
            options=["Light", "Moderate", "Heavy"],
            value="Moderate",
        )
        details = st.text_area(
            t["details"],
            placeholder="Example: Traffic is moving slowly near the main intersection.",
            max_chars=500,
        )
        submitted = st.form_submit_button(t["submit"], use_container_width=True)

        if submitted:
            add_report(area, report_type, severity, details)
            st.success("Report submitted successfully.")
            st.rerun()

with tab_routes:
    st.subheader("🧭 Community-based route check")
    st.write(
        "Choose your start and destination. The app checks reports near those areas. "
        "It does not calculate road-by-road directions or guarantee the fastest route."
    )
    col_a, col_b = st.columns(2)
    with col_a:
        origin = st.selectbox(t["origin"], list(AREA_COORDS.keys()), key="origin")
    with col_b:
        destination = st.selectbox(
            t["destination"],
            [a for a in AREA_COORDS.keys() if a != origin],
            key="destination",
        )

    if st.button(t["route"], use_container_width=True):
        if reports.empty:
            st.warning("No community reports are available yet. Check a navigation app for current conditions.")
        else:
            relevant = reports[reports["area"].isin([origin, destination])]
            if relevant.empty:
                st.success("No submitted reports for these selected areas. This does not mean the roads are clear.")
            else:
                st.warning("Reports found near your selected areas:")
                st.dataframe(
                    relevant[["created_at", "area", "report_type", "severity", "details"]],
                    use_container_width=True,
                    hide_index=True,
                )
        st.caption("For actual navigation and live conditions, use a dedicated navigation service.")

with tab_ai:
    st.subheader(t["assistant"])
    st.write("Ask for general travel-planning help or a summary of reports submitted by the community.")
    if "chat_history" not in st.session_state:
        st.session_state.chat_history = []

    for msg in st.session_state.chat_history:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])

    prompt = st.chat_input("Ask about Karachi traffic...")
    if prompt:
        st.session_state.chat_history.append({"role": "user", "content": prompt})
        with st.chat_message("user"):
            st.markdown(prompt)

        if not api_key:
            answer = "Please enter your Groq API key in the sidebar to use the AI assistant. You can still use the map and community reports without it."
        else:
            try:
                client = Groq(api_key=api_key)
                recent_context = (
                    reports.head(25).to_string(index=False)
                    if not reports.empty
                    else "No community reports have been submitted."
                )
                system_prompt = (
                    "You are Karachi Traffic Mate, a cautious travel information assistant. "
                    "Answer in the same language as the user when possible. "
                    "Use only the community report context supplied below for claims about reported incidents. "
                    "Never claim to have live traffic data, verified an incident, or know current road conditions. "
                    "Clearly say reports may be outdated or unverified. Do not invent road closures, accidents, ETAs, or routes. "
                    "For emergencies, advise the user to contact the appropriate local emergency service."
                    f"\n\nCommunity report context:\n{recent_context}"
                )
                messages = [{"role": "system", "content": system_prompt}]
                messages.extend(st.session_state.chat_history[-8:])
                completion = client.chat.completions.create(
                    model=model.strip() or MODEL_DEFAULT,
                    messages=messages,
                    temperature=0.4,
                    max_tokens=700,
                )
                answer = completion.choices[0].message.content or "I couldn't generate a response."
            except Exception as exc:
                answer = (
                    "The AI request failed. Check that your API key and model ID are valid. "
                    f"Technical detail: {exc}"
                )

        st.session_state.chat_history.append({"role": "assistant", "content": answer})
        with st.chat_message("assistant"):
            st.markdown(answer)

# -------------------- Recent reports --------------------
st.markdown("---")
st.subheader(t["recent"])
if reports.empty:
    st.info(t["no_reports"])
else:
    display_reports = reports.copy()
    display_reports = display_reports.rename(
        columns={
            "created_at": "Reported at",
            "area": "Area",
            "report_type": "Type",
            "severity": "Traffic level",
            "details": "Details",
        }
    )
    st.dataframe(
        display_reports[["Reported at", "Area", "Type", "Traffic level", "Details"]],
        use_container_width=True,
        hide_index=True,
    )

st.caption(
    "Starter project: reports are stored in a local SQLite database. "
    "For a multi-user public deployment, connect a hosted database such as Supabase; "
    "local files on hosted app services may not be permanent."
)
