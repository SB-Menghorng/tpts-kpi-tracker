"""Single-admin password authentication page."""

from __future__ import annotations

import streamlit as st

from src.application.auth_service import AdminAuthService
from src.core.session import (
    get_lockout_remaining_seconds,
    record_failed_attempt,
    set_authenticated_session,
)


def render_login_page(auth_service: AdminAuthService, app_title: str) -> None:
    """Render the single-admin sign-in page with brute-force lockout protection."""
    st.title("Admin Sign In")
    st.caption(f"{app_title} — Single-Admin Access")

    if not auth_service.is_configured:
        st.warning(
            "Admin password is not configured. Set `TPTS_ADMIN_PASSWORD_HASH` in "
            "`.streamlit/secrets.toml` (or `.env`) before signing in."
        )

    lockout_remaining = get_lockout_remaining_seconds(st.session_state)
    if lockout_remaining > 0:
        st.error(
            f"Too many failed sign-in attempts. Please wait {lockout_remaining} second(s) "
            "before trying again."
        )

    with st.form("admin_login_form", clear_on_submit=True):
        st.markdown("**Account:** `admin`")
        password = st.text_input(
            "Admin Password",
            type="password",
            placeholder="Enter admin password",
            key="admin_password_input",
            disabled=lockout_remaining > 0,
        )
        submitted = st.form_submit_button(
            "Sign In",
            type="primary",
            use_container_width=True,
            disabled=lockout_remaining > 0,
        )

    if submitted and lockout_remaining == 0:
        result = auth_service.authenticate(password)
        if result.authenticated:
            set_authenticated_session(st.session_state, result)
            st.rerun()
        else:
            if password:
                record_failed_attempt(st.session_state)
            st.error(result.error or "Authentication failed.")
