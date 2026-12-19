"""Sign-in, registration, recovery and the Account & privacy page."""
from __future__ import annotations

import hmac
import json
import time

import streamlit as st

from geospatial_screener import accounts as acc

from . import auth, legal
from . import charts as C

SESSION_KEYS_TO_CLEAR_ON_SIGNOUT = ("applicants", "selected", "last_result", "batch", "app_result", "app_profile", "jd", "profile", "rubric",
                                    "criteria_source", "_notices", "nav", "_goto")


def current_user() -> dict | None:
    return st.session_state.get("user")


def sign_in(user: dict) -> None:
    for k in SESSION_KEYS_TO_CLEAR_ON_SIGNOUT:
        st.session_state.pop(k, None)           # never carry one person's data into another's session
    st.session_state["user"] = user
    st.session_state["_seen"] = time.time()


def sign_out(reason: str | None = None) -> None:
    for k in list(st.session_state.keys()):
        del st.session_state[k]
    if reason:
        st.session_state["_auth_notice"] = reason


def _check_idle() -> None:
    seen = st.session_state.get("_seen")
    if current_user() and seen and time.time() - seen > auth.idle_minutes() * 60:
        sign_out(f"You were signed out after {auth.idle_minutes()} minutes of inactivity.")
    elif current_user():
        st.session_state["_seen"] = time.time()


def require_account() -> dict:
    """Return the signed-in user, or show the auth screen and stop the script."""
    _check_idle()
    user = current_user()
    if user:
        return user
    _auth_screen()
    st.stop()


# ---------------------------------------------------------------------------------------------------------------------
def _hero_panel() -> str:
    return ('<div class="gs-auth-hero"><div class="gs-eyebrow">Geospatial talent, matched with evidence</div>'
            '<h1>Hire better.<br>Get hired smarter.</h1>'
            '<ul style="padding-left:1.1rem">'
            '<li><b>Employers</b> - score every resume against the real requirements of your GIS, remote sensing, LiDAR, UAV, web-GIS or data role, with quoted evidence.</li>'
            '<li><b>Job seekers</b> - see exactly where your resume stands for a role, which skills to build, and which tutorials, notebooks and videos to use.</li>'
            '<li><b>Private by design</b> - resume files are never stored; you can export or delete your data anytime.</li>'
            '</ul></div>')


def _brand() -> str:
    return '<div class="gs-brand" style="margin-bottom:.8rem"><div><b>Geo<span>Screen</span></b><small>Geospatial applicant screener</small></div></div>'


def _auth_screen() -> None:
    left, right = st.columns([5, 6], gap="large")
    left.html(_hero_panel())
    with right:
        st.html(_brand())
        notice = st.session_state.pop("_auth_notice", None)
        if notice:
            st.info(notice)
        if st.session_state.get("_recovery"):
            _recovery_screen()
            return
        tabs = st.tabs(["Sign in", "Create account", "Forgot password"])
        with tabs[0]:
            _signin_form()
        with tabs[1]:
            _register_form()
        with tabs[2]:
            _reset_form()
        st.caption("By using this service you accept the Privacy Notice and Terms (see *Account → Legal* after sign-in, or expand below).")
        with st.expander("Read the Privacy Notice and Terms"):
            st.markdown(legal.PRIVACY_NOTICE)
            st.markdown(legal.TERMS)


def _signin_form() -> None:
    with st.form("signin"):
        email = st.text_input("E-mail", autocomplete="email")
        password = st.text_input("Password", type="password", autocomplete="current-password")
        ok = st.form_submit_button("Sign in", type="primary", width="stretch")
    if ok:
        try:
            user = acc.authenticate(email, password)
        except acc.AccountError as e:
            time.sleep(0.8)                                   # slow down scripted guessing
            st.error(str(e))
            return
        sign_in(user)
        st.rerun()


def _register_form() -> None:
    if not auth.signups_open():
        st.info("Registration is currently closed. Ask the administrator for access.")
        return
    role_label = st.radio("I am…", ["Hiring - screen applicants", "A job seeker - check my resume"], key="reg_role", horizontal=True)
    role = "employer" if role_label.startswith("Hiring") else "applicant"
    invite = auth.employer_invite_code()
    with st.form("register"):
        c1, c2 = st.columns(2)
        name = c1.text_input("Full name", autocomplete="name")
        email = c2.text_input("E-mail", autocomplete="email")
        org = ""
        if role == "employer":
            org = st.text_input("Organization")
            if invite:
                code = st.text_input("Invitation code", type="password", help="Provided by the service administrator.")
        p1, p2 = st.columns(2)
        pw = p1.text_input("Password (10+ characters)", type="password", autocomplete="new-password")
        pw2 = p2.text_input("Repeat password", type="password", autocomplete="new-password")
        consent = st.checkbox("I have read and accept the Privacy Notice and Terms of Use.")
        marketing = st.checkbox("Send me product updates (optional).", value=False)
        ok = st.form_submit_button("Create account", type="primary", width="stretch")
    if not ok:
        return
    try:
        if role == "employer" and invite and not hmac.compare_digest((code or "").encode(), invite.encode()):
            raise acc.AccountError("That invitation code is not valid.")
        if pw != pw2:
            raise acc.AccountError("The two passwords do not match.")
        user, recovery = acc.register(email, pw, name, role, organization=org, consent=consent, marketing_ok=marketing)
    except acc.AccountError as e:
        time.sleep(0.5)
        st.error(str(e))
        return
    st.session_state["_recovery"] = {"code": recovery, "user": user}
    st.rerun()


def _recovery_screen() -> None:
    info = st.session_state["_recovery"]
    st.success("Account created.")
    st.markdown("#### Save your recovery code")
    st.write("If you forget your password this code is the **only** way to get back in (we do not send e-mail). "
             "It is shown **once**; we keep only a scrambled copy.")
    st.html(f'<div class="gs-recovery">{C.esc(info["code"])}</div>')
    saved = st.checkbox("I have saved my recovery code somewhere safe.")
    if st.button("Continue to the app", type="primary", disabled=not saved):
        user = info["user"]
        st.session_state.pop("_recovery")
        sign_in(user)
        st.rerun()


def _reset_form() -> None:
    st.caption("Enter your e-mail, the recovery code you saved at sign-up, and a new password.")
    with st.form("reset"):
        email = st.text_input("E-mail", key="reset_email")
        code = st.text_input("Recovery code", placeholder="XXXX-XXXX-XXXX")
        new = st.text_input("New password", type="password")
        ok = st.form_submit_button("Reset password", width="stretch")
    if ok:
        try:
            new_code = acc.reset_password(email, code, new)
        except acc.AccountError as e:
            time.sleep(0.8)
            st.error(str(e))
            return
        st.success("Password changed. Your old recovery code no longer works; save the new one below.")
        st.html(f'<div class="gs-recovery">{C.esc(new_code)}</div>')


# ---------------------------------------------------------------------------------------------------------------------
def account_page(user: dict) -> None:
    st.html('<div class="gs-eyebrow">Account</div><div class="gs-title">Account &amp; privacy</div>'
            f'<div class="gs-sub" style="margin-bottom:1rem">{C.esc(user["name"])} · {C.esc(user["email"])} · '
            f'{"Employer" if user["role"] == "employer" else "Job seeker"}</div>')
    tabs = st.tabs(["Profile", "Password", "Privacy & data", "Legal", "Security tips"])
    with tabs[0]:
        with st.form("profile"):
            name = st.text_input("Full name", user["name"])
            org = st.text_input("Organization", user["organization"]) if user["role"] == "employer" else ""
            mk = st.checkbox("Send me product updates", value=user["marketing_ok"])
            if st.form_submit_button("Save profile", type="primary"):
                try:
                    st.session_state["user"] = acc.update_profile(user["id"], name=name, organization=org, marketing_ok=mk)
                    st.success("Saved.")
                except acc.AccountError as e:
                    st.error(str(e))
        st.caption(f"Member since {user['created_at'][:10]} · accepted policy version {user['consent_version']} on {user['consent_at'][:10]}")
    with tabs[1]:
        with st.form("pw"):
            cur = st.text_input("Current password", type="password")
            new = st.text_input("New password", type="password")
            if st.form_submit_button("Change password", type="primary"):
                try:
                    acc.change_password(user["id"], cur, new)
                    st.success("Password changed.")
                except acc.AccountError as e:
                    st.error(str(e))
    with tabs[2]:
        _privacy_tab(user)
    with tabs[3]:
        st.markdown(legal.PRIVACY_NOTICE)
        st.markdown(legal.TERMS)
    with tabs[4]:
        for t in legal.SECURITY_TIPS:
            st.markdown(f"- {t}")


def _privacy_tab(user: dict) -> None:
    st.markdown("##### What we hold about you")
    st.write("Your account details" + (", your saved scores and learning progress" if user["role"] == "applicant" else "") +
             ". **Resume files and their text are never stored.**")
    data = acc.export_data(user["id"])
    st.download_button("⬇ Download all my data (JSON)", json.dumps(data, indent=2).encode("utf-8"), "my_data.json", mime="application/json")
    if user["role"] == "employer":
        st.markdown("##### Notice to applicants")
        st.caption("Tell applicants a screening tool is used. Copy this into your job posting or application form, then adapt it.")
        st.code(legal.APPLICANT_NOTICE.strip(), language=None)
        st.download_button("⬇ Download applicant notice (.txt)", legal.APPLICANT_NOTICE.strip().encode("utf-8"), "applicant_notice.txt")
    st.markdown("##### Delete my account")
    st.warning("This permanently deletes your account, saved scores and learning progress. It cannot be undone.")
    with st.form("delete"):
        pw = st.text_input("Confirm with your password", type="password")
        sure = st.checkbox("I understand this is permanent.")
        if st.form_submit_button("Delete my account"):
            if not sure:
                st.error("Tick the box to confirm.")
            else:
                try:
                    acc.delete_account(user["id"], pw)
                except acc.AccountError as e:
                    st.error(str(e))
                else:
                    sign_out("Your account and data were deleted.")
                    st.rerun()
