import sqlite3
from datetime import datetime

import pandas as pd
import streamlit as st
import folium
from streamlit_folium import st_folium
from groq import Groq

st.set_page_config(page_title="Karachi Traffic Mate", page_icon="🚦", layout="wide")

DB = "traffic_reports.db"
DEFAULT_MODEL = "openai/gpt-oss-120b"

AREAS = {
    "Saddar": (24.8615, 67.0099),
    "Shahrah-e-Faisal": (24.8730, 67.0822),
    "Gulshan-e-Iqbal": (24.9230, 67.0920),
    "Gulistan-e-Johar": (24.9130, 67.1330),
    "North Nazimabad": (24.9367, 67.0350),
    "Nazimabad": (24.9056, 67.0348),
    "Clifton": (24.8138, 67.0305),
    "DHA": (24.8000, 67.0600),
    "Korangi": (24.8300, 67.1500),
    "Malir": (24.8930, 67.1980),
    "Landhi": (24.8430, 67.1930),
    "Lyari": (24.8740, 66.9980),
    "SITE Area": (24.9000, 67.0000),
    "Airport": (24.9065, 67.1608),
    "Other": (24.8607, 67.0011),
}


def connect():
    return sqlite3.connect(DB, check_same_thread=False)


def init_db():
    with connect() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS reports (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL,
                area TEXT NOT NULL,
                report_type TEXT NOT NULL,
                severity TEXT NOT NULL,
                details TEXT
            )
        """)
        conn.commit()


def get_reports():
    with connect() as conn:
        return pd.read_sql_query(
            "SELECT * FROM reports ORDER BY id DESC", conn
        )


def save_report(area, report_type, severity, details):
    with connect() as conn:
        conn.execute(
            """INSERT INTO reports
            (created_at, area, report_type, severity, details)
            VALUES (?, ?, ?, ?, ?)""",
            (datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
             area, report_type, severity, details.strip())
        )
        conn.commit()


init_db()

st.sidebar.title("🚦 Karachi Traffic Mate")
st.sidebar.caption("Free community-powered traffic reporting")

# Each visitor enters their own key. Do not save it in SQLite or source code.
api_key = st.sidebar.text_input(
    "Your Groq API key",
    type="password",
    help="Each user can enter their own key. It is used only for AI requests in this session."
)
model = st.sidebar.text_input("Groq model ID", value=DEFAULT_MODEL)
language = st.sidebar.selectbox("Language", ["English", "Urdu"])

st.title("🚦 Karachi Traffic Mate")
st.caption("Your City. Your Routes. Community Updates.")
st.info(
    "This free starter uses community-submitted reports. It does not provide "
    "verified live traffic feeds, emergency dispatch, or guaranteed fastest routes."
)

reports = get_reports()
today = datetime.now().strftime("%Y-%m-%d")
today_reports = reports[reports["created_at"].str.startswith(today)] if not reports.empty else reports

m1, m2, m3, m4 = st.columns(4)
m1.metric("Reports today", len(today_reports))
m2.metric("Accidents", int((today_reports["report_type"] == "Accident").sum()) if not today_reports.empty else 0)
m3.metric("Road closures", int((today_reports["report_type"] == "Road Closure").sum()) if not today_reports.empty else 0)
m4.metric("Heavy traffic", int((today_reports["severity"] == "Heavy").sum()) if not today_reports.empty else 0)

map_tab, report_tab, route_tab, ai_tab = st.tabs(
    ["🗺️ Traffic Map", "📢 Report Traffic", "🧭 Route Check", "🤖 AI Assistant"]
)

with map_tab:
    st.subheader("Karachi Community Traffic Map")
    traffic_map = folium.Map(location=[24.8607, 67.0011], zoom_start=11, tiles="OpenStreetMap")

    colors = {"Light": "green", "Moderate": "orange", "Heavy": "red"}
    for _, row in reports.iterrows():
        location = AREAS.get(row["area"], AREAS["Other"])
        popup = (
            f"<b>{row['report_type']}</b><br>"
            f"Area: {row['area']}<br>"
            f"Traffic: {row['severity']}<br>"
            f"Time: {row['created_at']}<br>"
            f"Details: {row['details'] or 'No details'}"
        )
        folium.Marker(
            location=location,
            tooltip=f"{row['area']} - {row['severity']}",
            popup=folium.Popup(popup, max_width=300),
            icon=folium.Icon(color=colors.get(row["severity"], "blue"), icon="info-sign")
        ).add_to(traffic_map)

    st_folium(traffic_map, height=520, use_container_width=True, returned_objects=[])

with report_tab:
    st.subheader("Submit a Traffic Report")
    with st.form("report_form", clear_on_submit=True):
        area = st.selectbox("Select area", list(AREAS.keys()))
        report_type = st.selectbox(
            "Report type",
            ["Traffic Jam", "Accident", "Road Closure", "Road Work", "Other"]
        )
        severity = st.select_slider(
            "Traffic level", options=["Light", "Moderate", "Heavy"], value="Moderate"
        )
        details = st.text_area("Details (optional)", max_chars=500)
        submit = st.form_submit_button("Submit Report", use_container_width=True)

    if submit:
        save_report(area, report_type, severity, details)
        st.success("Your report has been submitted.")
        st.rerun()

with route_tab:
    st.subheader("Community Route Check")
    st.write("This checks reports near your selected start and destination. It does not calculate live road directions.")
    col1, col2 = st.columns(2)
    with col1:
        start = st.selectbox("Starting area", list(AREAS.keys()))
    with col2:
        end = st.selectbox("Destination", [a for a in AREAS if a != start])

    if st.button("Check Reports", use_container_width=True):
        if reports.empty:
            st.warning("No community reports yet. This does not mean roads are clear.")
        else:
            matching = reports[reports["area"].isin([start, end])]
            if matching.empty:
                st.success("No reports submitted for these selected areas.")
            else:
                st.dataframe(
                    matching[["created_at", "area", "report_type", "severity", "details"]],
                    use_container_width=True,
                    hide_index=True
                )
        st.caption("For navigation, check a dedicated navigation app for current conditions.")

with ai_tab:
    st.subheader("Groq AI Traffic Assistant")
    st.write("Enter your own Groq API key in the sidebar to use this optional assistant.")

    if "messages" not in st.session_state:
        st.session_state.messages = []

    for message in st.session_state.messages:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])

    question = st.chat_input("Ask about Karachi traffic...")
    if question:
        st.session_state.messages.append({"role": "user", "content": question})
        with st.chat_message("user"):
            st.markdown(question)

        if not api_key:
            answer = "Please enter your own Groq API key in the sidebar. Reports and map work without an API key."
        else:
            try:
                client = Groq(api_key=api_key)
                context = reports.head(30).to_string(index=False) if not reports.empty else "No community reports."
                system = (
                    "You are Karachi Traffic Mate. Reply in the user's language where possible. "
                    "Use only the supplied community reports for incident claims. "
                    "Do not claim to have live traffic data or invent accidents, closures, ETAs, or routes. "
                    "Explain that reports can be outdated or unverified.\n\n"
                    f"Community reports:\n{context}"
                )
                chat_messages = [{"role": "system", "content": system}]
                chat_messages.extend(st.session_state.messages[-8:])
                result = client.chat.completions.create(
                    model=model.strip() or DEFAULT_MODEL,
                    messages=chat_messages,
                    temperature=0.3,
                    max_tokens=700
                )
                answer = result.choices[0].message.content or "No response returned."
            except Exception:
                answer = (
                    "Groq request failed. Please check your API key, model ID, "
                    "internet connection, and Groq account limits."
                )

        st.session_state.messages.append({"role": "assistant", "content": answer})
        with st.chat_message("assistant"):
            st.markdown(answer)

st.divider()
st.subheader("Recent Community Reports")
if reports.empty:
    st.info("No reports submitted yet.")
else:
    st.dataframe(
        reports[["created_at", "area", "report_type", "severity", "details"]],
        use_container_width=True,
        hide_index=True
    )

st.caption(
    "Free starter version. Reports are stored in a local SQLite file. "
    "For reliable shared reports and persistence on cloud hosting, configure a hosted database."
)
