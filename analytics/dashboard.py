"""
Streamlit analytics dashboard.
Run with: streamlit run analytics/dashboard.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from analytics.logger import get_summary_stats, get_query_logs, get_feedback_logs

st.set_page_config(page_title="IIT RAG Analytics", page_icon="📊", layout="wide")
st.title("📊 Analytics Dashboard")
st.caption("Query volume, user satisfaction, and system performance")

stats = get_summary_stats()

# ---------------------------------------------------------------------------
# KPI row
# ---------------------------------------------------------------------------
c1, c2, c3, c4 = st.columns(4)
c1.metric("Total Queries", stats["total_queries"])
c2.metric("👍 Thumbs Up", stats["thumbs_up"])
c3.metric("👎 Thumbs Down", stats["thumbs_down"])
c4.metric("Avg Latency", f"{stats['avg_latency_ms']} ms")

st.divider()

# ---------------------------------------------------------------------------
# Satisfaction rate
# ---------------------------------------------------------------------------
rate = stats["satisfaction_rate"]
st.subheader("User Satisfaction")
st.progress(rate, text=f"{rate:.0%} positive feedback")

# ---------------------------------------------------------------------------
# Queries by department
# ---------------------------------------------------------------------------
st.subheader("Queries by Department")
dept = stats["dept_counts"]
if dept:
    st.bar_chart(dept)
else:
    st.info("No queries logged yet.")

# ---------------------------------------------------------------------------
# Daily volume
# ---------------------------------------------------------------------------
st.subheader("Daily Query Volume")
daily = stats["daily_counts"]
if daily:
    st.bar_chart(daily)
else:
    st.info("No daily data yet.")

# ---------------------------------------------------------------------------
# Recent queries table
# ---------------------------------------------------------------------------
st.subheader("Recent Queries")
queries = get_query_logs()
if queries:
    display = [
        {
            "Time": q.get("timestamp", "")[:19],
            "Query": q.get("user_query", "")[:80],
            "Program": q.get("detected_program", "-"),
            "Results": q.get("num_results", 0),
            "Latency (ms)": q.get("latency_ms", "-"),
        }
        for q in reversed(queries[-50:])
    ]
    st.dataframe(display, use_container_width=True)
else:
    st.info("No queries logged yet. Start asking questions in the main app!")

# ---------------------------------------------------------------------------
# Feedback table
# ---------------------------------------------------------------------------
st.subheader("User Feedback")
feedback = get_feedback_logs()
if feedback:
    fb_display = [
        {
            "Time": f.get("timestamp", "")[:19],
            "Query ID": f.get("query_id", ""),
            "Feedback": f.get("feedback", ""),
            "Comment": f.get("comment", "") or "",
        }
        for f in reversed(feedback[-50:])
    ]
    st.dataframe(fb_display, use_container_width=True)
else:
    st.info("No feedback collected yet.")
