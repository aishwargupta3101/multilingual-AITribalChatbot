
import streamlit as st
from backend.config.settings import settings
from backend.auth.token_service import create_dev_access_token
from styles import apply_custom_css
from components.sidebar import show_sidebar

from views.home import show_home
from views.chat import show_chat_page
from views.documents import show_documents_page
from views.translate import show_translate_page
from views.voice import show_voice_page
from views.history import show_history_page
from views.settings import show_settings_page

from utils.session import initialize_session
from utils.professional_ui import apply_professional_ui

from views.video_learning import show_video_learning_page
from views.education import show_education_page
from views.presentation_generator import show_presentation_generator_page
from views.chapter_learning import show_chapter_learning_page
from views.website_builder import show_website_builder

from components.auth_ui import require_authentication, show_user_logout


st.set_page_config(
    page_title="Tribal AI Chatbot",
    page_icon="🌿",
    layout="wide",
    initial_sidebar_state="expanded",
)

initialize_session()
# Authentication gate - local development support
if settings.TRIBAL_DEV_MODE:
    if not st.session_state.get("auth_token"):
        st.session_state["auth_token"] = create_dev_access_token()

    st.session_state["auth_user"] = {
        "id": "local-dev-user",
        "name": "Local Developer",
        "email": "developer@localhost",
        "auth_provider": "development",
    }

    st.session_state["authenticated"] = True

    st.warning(
        "LOCAL DEVELOPMENT MODE — Authentication bypass is active.",
        icon="⚠️",
    )

else:
    if not require_authentication():
        st.stop()
VALID_PAGES = {
    "🏠 Home",
    "💬 Chat",
    "📄 Documents",
    "🌐 Language Studio",
    "🎤 Voice",
    "📜 History",
    "⚙ Settings",
    "🎓 Video Learning",
    "🌿 Education Assistant",
    "📊 Presentation Generator",
    "📘 Chapter Learning",
    "🛠 AI Website Builder",
}
if st.session_state.get("selected_page") in (None, "", "Home"):
    st.session_state.selected_page = "🏠 Home"

elif st.session_state.get("selected_page") not in VALID_PAGES:
    st.session_state.selected_page = "🏠 Home"
PRIMARY_PAGES = {
    "🏠 Home",
    "💬 Chat",
    "🎤 Voice",
    "📜 History",
    "⚙ Settings",
}
if st.session_state.get("sidebar_navigation") not in PRIMARY_PAGES:
    st.session_state.sidebar_navigation = (
        st.session_state.selected_page
        if st.session_state.selected_page in PRIMARY_PAGES
        else "💬 Chat"
    )
if "messages" not in st.session_state:
    st.session_state.messages = []

apply_professional_ui()
apply_custom_css()

show_sidebar()

if not settings.TRIBAL_DEV_MODE:
    show_user_logout()
page = st.session_state.get("selected_page", "💬 Chat")

if page == "🏠 Home":
    show_home()

elif page == "💬 Chat":
    show_chat_page()

elif page == "📄 Documents":
    show_documents_page()

elif page == "🌐 Language Studio":
    show_translate_page()

elif page == "🎤 Voice":
    show_voice_page()

elif page == "📜 History":
    show_history_page()

elif page == "⚙ Settings":
    show_settings_page()

elif page == "🎓 Video Learning":
    show_video_learning_page()

elif page == "🌿 Education Assistant":
    show_education_page()

elif page == "📊 Presentation Generator":
    show_presentation_generator_page()

elif page == "📘 Chapter Learning":
    show_chapter_learning_page()

elif page == "🛠 AI Website Builder":
    show_website_builder()
