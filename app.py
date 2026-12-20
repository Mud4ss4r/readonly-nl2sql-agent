"""Minimal Streamlit UI for the Read-Only NL-to-SQL Safety Agent."""
import streamlit as st
from src.agent import ReadOnlySQLAgent

st.set_page_config(page_title="Read-Only NL-to-SQL Agent", layout="centered")
st.title("Read-Only NL-to-SQL Safety Agent")
st.caption("Ask analytical questions safely. Enforces SELECT-only validation, schema pruning, and a 3-retry cap.")

if "agent" not in st.session_state:
    st.session_state.agent = ReadOnlySQLAgent()

question = st.text_input("Question", placeholder="Show total revenue by city for completed orders")
if st.button("Run Query") and question:
    resp = st.session_state.agent.ask(question)
    st.write(f"**Status:** `{resp.status}` | **Retries:** `{resp.retries}`")
    st.write(resp.answer)
    if resp.sql:
        st.code(resp.sql, language="sql")
    if resp.rows:
        st.dataframe([dict(zip(resp.columns, row)) for row in resp.rows])
    if resp.error_trace:
        with st.expander("Error / retry trace"):
            st.write(resp.error_trace)
