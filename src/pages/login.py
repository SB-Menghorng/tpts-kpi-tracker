"""Single-admin password authentication page."""

from __future__ import annotations

import streamlit as st

from src.application.auth_service import AdminAuthService
from src.core.session import set_authenticated_session


def render_login_page(auth_service: AdminAuthService, app_title: str) -> None:
    """Render the single-admin sign-in page."""
    st.title("Admin Sign In")
    st.caption(f"{app_title} — Single-Admin Access")

    if not auth_service.is_configured:
        st.warning(
            "Admin password is not configured. Set `TPTS_ADMIN_PASSWORD_HASH` or "
            "`TPTS_ADMIN_PASSWORD` in `.env` or Streamlit secrets before signing in."
        )

    with st.form("admin_login_form", clear_on_submit=True):
        st.markdown("**Account:** `admin`")
        password = st.text_input(
            "Admin Password",
            type="password",
            placeholder="Enter admin password",
            key="admin_password_input",
        )
        submitted = st.form_submit_button(
            "Sign In",
            type="primary",
            use_container_width=True,
        )

    if submitted:
        result = auth_service.authenticate(password)
        if result.authenticated:
            set_authenticated_session(st.session_state, result)
            st.rerun()
        else:
            st.error(result.error or "Authentication failed.")
