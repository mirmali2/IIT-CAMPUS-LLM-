import sys
import os
import streamlit as st
from datetime import datetime

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), 'app')))

from app.chatbot import answer_question
from app.fetch_menu import get_today_date

st.set_page_config(
    page_title="Campus Assistant",
    layout="centered"
)

st.title("Campus Assistant")
st.markdown("Ask me about **dining menus**, **campus events**, or **academics**!")

if "messages" not in st.session_state:
    st.session_state.messages = []

for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

if prompt := st.chat_input("What events are happening this week?"):
    
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)
        
    with st.chat_message("assistant"):
        with st.spinner("Thinking..."):
            today_date = get_today_date()
            response = answer_question(prompt, today_date)
            
            st.markdown(response)
            
    st.session_state.messages.append({"role": "assistant", "content": response})
