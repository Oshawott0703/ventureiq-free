from __future__ import annotations

import html
import base64
import hashlib
import importlib
import io
import json
import math
import re
import zipfile
import logging
import time
from datetime import date, datetime, timezone
from typing import Dict, List
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from product_builder import (
    build_blank_product_pack, build_calendar, build_captions, build_hooks,
    build_pack_markdown, build_starter_pack_pdf, csv_bytes,
)
try:
    from product_builder import pdf_changes_text
except ImportError:   # an older product_builder.py without this helper
    def pdf_changes_text(pack) -> bool:
        return False
from auth_flow import PendingFlows, SessionStorage, flow_redirect_url

try:
    import legal_pages
except Exception:   # the app still runs if legal_pages.py has not been uploaded yet
    legal_pages = None

import streamlit as st
from supabase import create_client

st.set_page_config(
    page_title="VentureIQ",
    page_icon="🚀",
    layout="wide",
    initial_sidebar_state="expanded",
)

logging.basicConfig(level=logging.INFO)

SUPABASE_URL = st.secrets.get("SUPABASE_URL", "")
SUPABASE_KEY = st.secrets.get("SUPABASE_KEY", "")
# Where visitors are sent back to after signing in. Override with APP_URL in
# Streamlit secrets if the app ever moves (or to test locally).
APP_URL = st.secrets.get("APP_URL", "https://ventureiq-free-epcyw9t6vgynvkwyejerhi.streamlit.app/")

OAUTH_PROVIDERS = [("google", "Google"), ("github", "GitHub"), ("discord", "Discord")]

# Starter Pack pricing. The real free-pack limit is enforced inside Supabase (see
# starter_pack_limit.sql); FREE_STARTER_PACKS is only used for the message shown to
# visitors who aren't signed in. The Stripe Payment Links go in Streamlit secrets:
# PAYMENT_LINK (Starter Pack, $10) and CUSTOM_PAYMENT_LINK (Custom Content Pack, $12).
FREE_STARTER_PACKS = 2
STARTER_PACK_PRICE_AUD = 10
FREE_CUSTOM_PACKS = 2
CUSTOM_PACK_PRICE_AUD = 12

# Sales Tracker: the amount box fills in with the product's price (read from the prices above,
# so it can never drift). "Other" has no set price, so it starts at 0 for the person to fill in.
SALES_PRODUCTS = {
    "Social Media Starter Pack": float(STARTER_PACK_PRICE_AUD),
    "Custom Content Pack": float(CUSTOM_PACK_PRICE_AUD),
    "Other": 0.0,
}

# Terms of Service and Privacy Policy (text lives in legal_pages.py). Set CONTACT_EMAIL (and
# optionally OPERATOR_NAME) in Streamlit secrets so the pages show who to contact.
LEGAL_UPDATED = "2 December 2026"
NAV_PAGES = [
    "Dashboard", "Create a Starter Pack", "Custom Content Pack", "Products & Pricing", "Sales Tracker",
    "Privacy Policy", "Terms of Service",
]
LEGAL_DEEP_LINKS = {"privacy": "Privacy Policy", "terms": "Terms of Service"}   # ?page=privacy / ?page=terms

# "Stay signed in after a refresh": the browser keeps a cookie holding only the
# Supabase refresh token, and signing out deletes it.
LOGIN_COOKIE = "viq_session"
LOGIN_COOKIE_DAYS = 14

APP_BUILD = "chat-v1 (2026-12-04)"   # shown at the bottom of the sidebar

# Logos for the sign-in buttons (inline SVG, so no image files are needed).
# GitHub uses currentColor so it stays readable on light and dark themes.
OAUTH_ICONS = {
    "google": '<svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true"><path fill="#4285F4" d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z"/><path fill="#34A853" d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z"/><path fill="#FBBC05" d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.07H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.93l2.85-2.22.81-.62z"/><path fill="#EA4335" d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.07l3.66 2.84c.87-2.6 3.3-4.53 6.16-4.53z"/></svg>',
    "github": '<svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true"><path fill="currentColor" d="M12 .297c-6.63 0-12 5.373-12 12 0 5.303 3.438 9.8 8.205 11.385.6.113.82-.258.82-.577 0-.285-.01-1.04-.015-2.04-3.338.724-4.042-1.61-4.042-1.61C4.422 18.07 3.633 17.7 3.633 17.7c-1.087-.744.084-.729.084-.729 1.205.084 1.838 1.236 1.838 1.236 1.07 1.835 2.809 1.305 3.495.998.108-.776.417-1.305.76-1.605-2.665-.3-5.466-1.332-5.466-5.93 0-1.31.465-2.38 1.235-3.22-.135-.303-.54-1.523.105-3.176 0 0 1.005-.322 3.3 1.23.96-.267 1.98-.399 3-.405 1.02.006 2.04.138 3 .405 2.28-1.552 3.285-1.23 3.285-1.23.645 1.653.24 2.873.12 3.176.765.84 1.23 1.91 1.23 3.22 0 4.61-2.805 5.625-5.475 5.92.42.36.81 1.096.81 2.22 0 1.606-.015 2.896-.015 3.286 0 .315.21.69.825.57C20.565 22.092 24 17.592 24 12.297c0-6.627-5.373-12-12-12"/></svg>',
    "discord": '<svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true"><path fill="#5865F2" d="M20.317 4.3698a19.7913 19.7913 0 00-4.8851-1.5152.0741.0741 0 00-.0785.0371c-.211.3753-.4447.8648-.6083 1.2495-1.8447-.2762-3.68-.2762-5.4868 0-.1636-.3933-.4058-.8742-.6177-1.2495a.077.077 0 00-.0785-.037 19.7363 19.7363 0 00-4.8852 1.515.0699.0699 0 00-.0321.0277C.5334 9.0458-.319 13.5799.0992 18.0578a.0824.0824 0 00.0312.0561c2.0528 1.5076 4.0413 2.4228 5.9929 3.0294a.0777.0777 0 00.0842-.0276c.4616-.6304.8731-1.2952 1.226-1.9942a.076.076 0 00-.0416-.1057c-.6528-.2476-1.2743-.5495-1.8722-.8923a.077.077 0 01-.0076-.1277c.1258-.0943.2517-.1923.3718-.2914a.0743.0743 0 01.0776-.0105c3.9278 1.7933 8.18 1.7933 12.0614 0a.0739.0739 0 01.0785.0095c.1202.099.246.1981.3728.2924a.077.077 0 01-.0066.1276 12.2986 12.2986 0 01-1.873.8914.0766.0766 0 00-.0407.1067c.3604.698.7719 1.3628 1.225 1.9932a.076.076 0 00.0842.0286c1.961-.6067 3.9495-1.5219 6.0023-3.0294a.077.077 0 00.0313-.0552c.5004-5.177-.8382-9.6739-3.5485-13.6604a.061.061 0 00-.0312-.0286zM8.02 15.3312c-1.1825 0-2.1569-1.0857-2.1569-2.419 0-1.3332.9555-2.4189 2.157-2.4189 1.2108 0 2.1757 1.0952 2.1568 2.419 0 1.3332-.9555 2.4189-2.1569 2.4189zm7.9748 0c-1.1825 0-2.1569-1.0857-2.1569-2.419 0-1.3332.9554-2.4189 2.1569-2.4189 1.2108 0 2.1757 1.0952 2.1568 2.419 0 1.3332-.946 2.4189-2.1568 2.4189Z"/></svg>',
}


# -----------------------------
# Styling
# -----------------------------
st.markdown(
    """
    <style>
    .stApp {
        background:
          radial-gradient(circle at 10% 0%, rgba(94, 60, 180, .22), transparent 34%),
          radial-gradient(circle at 95% 10%, rgba(24, 125, 190, .16), transparent 30%),
          #090d18;
        color: #edf2ff;
    }
    [data-testid="stSidebar"] {
        background: #0d1424;
        border-right: 1px solid rgba(150, 170, 220, .15);
    }
    .hero {
        padding: 1.35rem 1.5rem;
        border: 1px solid rgba(150, 170, 220, .22);
        border-radius: 20px;
        background: linear-gradient(120deg, rgba(63, 47, 125, .45), rgba(17, 89, 132, .25));
        margin-bottom: 1rem;
    }
    .eyebrow {
        color: #a9b5d7;
        text-transform: uppercase;
        letter-spacing: .16em;
        font-size: .72rem;
        font-weight: 700;
    }
    .muted { color: #a9b5d7; }
    .metric-card {
        background: rgba(19, 28, 48, .88);
        border: 1px solid rgba(150, 170, 220, .18);
        border-radius: 16px;
        padding: 1rem;
        min-height: 110px;
    }
    .metric-label { color: #a9b5d7; font-size: .82rem; }
    .metric-value { font-size: 1.7rem; font-weight: 800; color: #f1f4ff; }
    div[data-testid="stForm"] {
        border: 1px solid rgba(150, 170, 220, .18);
        border-radius: 16px;
        padding: 1rem;
        background: rgba(14, 21, 38, .55);
    }
    .small-note { color: #a9b5d7; font-size: .85rem; }
    a.oauth-btn {
        display: flex;
        align-items: center;
        justify-content: flex-start;
        gap: .75rem;
        width: 100%;
        box-sizing: border-box;
        padding: .6rem 1rem;
        margin: 0 0 .5rem 0;
        border: 1px solid rgba(150, 170, 220, .35);
        border-radius: .5rem;
        background: rgba(150, 170, 220, .08);
        color: inherit !important;
        text-decoration: none !important;
        font-weight: 500;
        transition: border-color .15s, background .15s;
    }
    a.oauth-btn:hover {
        border-color: #8b7cff;
        background: rgba(139, 124, 255, .16);
    }
    a.oauth-btn.disabled { opacity: .45; pointer-events: none; }
    a.oauth-btn svg { width: 20px; height: 20px; flex: none; }
    </style>
    """,
    unsafe_allow_html=True,
)


# -----------------------------
# Session state
# -----------------------------
if "latest_pack" not in st.session_state:
    st.session_state.latest_pack = None
if "latest_client_pack" not in st.session_state:
    st.session_state.latest_client_pack = None
if "sales" not in st.session_state:
    st.session_state.sales = []


# -----------------------------
# VentureIQ authentication
# -----------------------------
@st.cache_resource
def get_pending_flows() -> PendingFlows:
    """Server-side memory of sign-ins in progress (shared, but each entry is single-use)."""
    return PendingFlows()


def _client_options(storage):
    """Build Supabase client options, tolerating different supabase-py versions."""
    options_class = None
    for module_name, class_name in (
        ("supabase", "SyncClientOptions"),
        ("supabase.lib.client_options", "SyncClientOptions"),
        ("supabase", "ClientOptions"),
        ("supabase.lib.client_options", "ClientOptions"),
    ):
        try:
            options_class = getattr(importlib.import_module(module_name), class_name)
            break
        except (ImportError, AttributeError):
            continue
    if options_class is None:
        raise ImportError("Could not find the Supabase ClientOptions class.")
    try:
        return options_class(storage=storage, flow_type="pkce", auto_refresh_token=False)
    except TypeError:
        return options_class(storage=storage)


def get_supabase():
    """Return THIS visitor's own Supabase client.

    It is created once per Streamlit session and kept in session_state, so
    (a) one visitor's login can never leak into another visitor's session, and
    (b) the client is not rebuilt on every rerun.
    """
    if not (SUPABASE_URL and SUPABASE_KEY):
        return None
    client = st.session_state.get("_sb_client")
    if client is not None:
        return client
    try:
        storage = SessionStorage()
        client = create_client(SUPABASE_URL, SUPABASE_KEY, options=_client_options(storage))
    except Exception:
        logging.exception("Could not create the Supabase client")
        st.session_state["_sb_failed"] = True
        return None
    st.session_state["_sb_client"] = client
    st.session_state["_sb_storage"] = storage
    st.session_state.pop("_sb_failed", None)
    return client


def is_signed_in() -> bool:
    return bool(st.session_state.get("ventureiq_auth"))


def _session_user_id(session) -> str:
    """The signed-in user's id (Supabase `sub`), from the session or, failing that, the token itself."""
    uid = getattr(getattr(session, "user", None), "id", None)
    if uid:
        return str(uid)
    try:
        payload = session.access_token.split(".")[1]
        payload += "=" * (-len(payload) % 4)
        return str(json.loads(base64.urlsafe_b64decode(payload)).get("sub", ""))
    except Exception:
        return ""


def finish_sign_in(session) -> None:
    user = getattr(session, "user", None)
    st.session_state.ventureiq_auth = {
        "access_token": session.access_token,
        "refresh_token": session.refresh_token,
        "email": getattr(user, "email", "") or "",
        "user_id": _session_user_id(session),
    }


def notify(kind: str, message: str, detail: str | None = None) -> None:
    """Queue a message that is shown once, at the top of the next page render.

    `detail` is the technical reason reported by Supabase / the provider. It is
    shown as plain text (never as Markdown), because it can come from the URL.
    """
    st.session_state.auth_notice = (kind, message, detail)


def remember_verifier(flow_id: str) -> None:
    """Save the PKCE verifier the client just created so it survives the redirect."""
    storage = st.session_state.get("_sb_storage")
    verifier = storage.find_code_verifier() if storage else None
    if verifier:
        get_pending_flows().save(flow_id, verifier)


def redirect_for(flow_id: str) -> str:
    """Where a visitor is sent back to after signing in. Keeps ?debug=1 if it was on."""
    url = flow_redirect_url(APP_URL, flow_id)
    return url + "&debug=1" if st.query_params.get("debug") else url


def start_oauth(provider: str) -> str:
    """Build the provider sign-in link for one provider."""
    client = get_supabase()
    flow_id = get_pending_flows().new_flow_id()
    result = client.auth.sign_in_with_oauth({
        "provider": provider,
        "options": {"redirect_to": redirect_for(flow_id)},
    })
    remember_verifier(flow_id)
    return result.url


def get_oauth_urls() -> dict:
    """Sign-in links for every provider, reused for up to 10 minutes."""
    cached = st.session_state.get("_oauth_urls")
    if cached and time.time() - cached["made"] < 600:
        return cached["urls"]
    urls = {}
    for provider, _label in OAUTH_PROVIDERS:
        try:
            urls[provider] = start_oauth(provider)
        except Exception:
            logging.exception("Could not start %s sign-in", provider)
            urls[provider] = None
    if all(urls.values()):
        st.session_state["_oauth_urls"] = {"made": time.time(), "urls": urls}
    return urls


def handle_auth_callback() -> None:
    """Finish a Google / GitHub / Discord sign-in (or email confirmation) after the redirect back."""
    code = st.query_params.get("code")
    flow_id = st.query_params.get("flow")
    error_name = st.query_params.get("error")
    error_code = st.query_params.get("error_code")
    error_text = st.query_params.get("error_description")
    provider_error = error_text or error_name
    if not (code or provider_error):
        return

    # Clear the address bar FIRST. A code can only be used once, so a failed
    # attempt must never be retried on every rerun. (Keep ?debug=1 if it was on.)
    keep_debug = st.query_params.get("debug")
    st.query_params.clear()
    if keep_debug:
        st.query_params["debug"] = keep_debug

    if provider_error and not code:
        reason = f"{error_code or error_name or 'error'}: {error_text or 'no description given'}"[:300]
        logging.warning("Sign-in came back with an error: %s", reason)
        if error_name == "access_denied" and not error_code:
            notify("error", "Sign-in was cancelled or refused by the provider. Please try again.", reason)
        else:
            notify("error", "Sign-in did not complete. The sign-in service reported a problem.", reason)
        return

    client = get_supabase()
    if client is None:
        notify("error", "Sign-in is temporarily unavailable. Please try again later.")
        return

    verifier = get_pending_flows().take(flow_id) if flow_id else None
    if not verifier:
        notify(
            "info",
            "That sign-in link has expired or was opened in a different browser. "
            "If you just confirmed your email, sign in with your email and password. "
            "Otherwise, please try again.",
        )
        return

    try:
        response = client.auth.exchange_code_for_session({
            "auth_code": code,
            "code_verifier": verifier,
        })
    except Exception as exc:
        logging.exception("Sign-in code exchange failed")
        notify("error", "Sign-in could not be completed. Please try again.", f"{type(exc).__name__}: {exc}"[:300])
        return

    if response.session:
        finish_sign_in(response.session)
        notify("success", "You're signed in. Welcome to VentureIQ!")
        st.rerun()
    else:
        notify("error", "Sign-in could not be completed. Please try again.")


def _make_cookie_controller():
    """Browser-cookie helper (streamlit-cookies-controller). Optional: returns None if missing."""
    try:
        from streamlit_cookies_controller import CookieController
        return CookieController()
    except Exception:
        if not st.session_state.get("_cookie_warned"):
            st.session_state["_cookie_warned"] = True
            logging.warning("streamlit-cookies-controller is not available; sign-in will not survive a page refresh.")
        return None


def _dbg(message: str) -> None:
    """Remember a short note about the sign-in cookie (shown only in diagnostics mode)."""
    events = st.session_state.setdefault("_login_debug", [])
    events.append(f"{time.strftime('%H:%M:%S')} {message}")
    del events[:-15]


def _read_cookie():
    if cookie_controller is None:
        return None
    try:
        return cookie_controller.get(LOGIN_COOKIE)
    except Exception:
        logging.exception("Could not read the sign-in cookie")
        return None


def _js_cookie(token: str | None, attempt: int = 0) -> None:
    """A second, independent way to save (or delete) the cookie: plain JavaScript on the app page.

    Used alongside the cookie package, in case the package's own save does not reach the browser.
    Only plain token characters are allowed, and the value is passed to JavaScript as a JSON string.
    """
    if token is not None and not re.fullmatch(r"[A-Za-z0-9._~-]{4,300}", token):
        return
    try:
        import streamlit.components.v1 as components
        if token:
            cookie = f"{LOGIN_COOKIE}={token}; path=/; max-age={LOGIN_COOKIE_DAYS * 86400}; SameSite=Lax; Secure"
        else:
            cookie = f"{LOGIN_COOKIE}=; path=/; max-age=0; SameSite=Lax; Secure"
        script = (
            f"<script>/* try {attempt} */(function(){{var c={json.dumps(cookie)};"
            "try{window.parent.document.cookie=c;}catch(e){}})();</script>"
        )
        with st.sidebar:
            components.html(script, height=0)
    except Exception:
        logging.exception("JavaScript cookie write failed")


def _cookie_names():
    """Names (never values) of the cookies the browser reports, for diagnostics."""
    if cookie_controller is None:
        return "(no cookie package)"
    try:
        found = cookie_controller.getAll()
    except Exception as exc:
        return f"(could not read: {type(exc).__name__})"
    return sorted(found.keys()) if isinstance(found, dict) else "(unexpected format)"


def _write_cookie(token: str, attempt: int = 1) -> None:
    _js_cookie(token, attempt)
    try:
        cookie_controller.set(
            LOGIN_COOKIE, token,
            max_age=LOGIN_COOKIE_DAYS * 86400, secure=True, same_site="lax",
        )
    except Exception as exc:
        _dbg(f"write with options failed ({type(exc).__name__}); trying a plain write")
        cookie_controller.set(LOGIN_COOKIE, token)


def restore_login_from_cookie() -> None:
    """After a page refresh, sign the visitor back in from the cookie saved in their browser."""
    if cookie_controller is None or is_signed_in() or st.session_state.get("_restore_done"):
        return
    token = _read_cookie()
    if not token:
        # Nothing saved, or the browser has not reported its cookies yet. A rerun
        # happens by itself as soon as it does, so just carry on.
        return
    st.session_state["_restore_done"] = True      # try once per session
    _dbg("found a saved sign-in cookie; trying to restore it")
    client = get_supabase()
    if client is None:
        _dbg("restore stopped: Supabase is not available")
        return
    try:
        response = client.auth.refresh_session(str(token))
    except Exception as exc:
        logging.info("The saved sign-in could not be restored, so it is being cleared.")
        _dbg(f"restore FAILED: {type(exc).__name__}: {exc}"[:200])
        st.session_state["_clear_login_cookie"] = True
        return
    if response.session:
        finish_sign_in(response.session)
        _dbg("restore worked: signed back in")
    else:
        _dbg("restore FAILED: Supabase returned no session")
        st.session_state["_clear_login_cookie"] = True


def sync_login_cookie() -> None:
    """Keep the browser cookie matching this session (runs on every page render).

    The cookie is written, then checked on later renders, and written again if it
    still does not match (a write can be lost if the page reruns very quickly).
    It gives up after 3 tries, so it can never loop.
    """
    if cookie_controller is None:
        return
    try:
        seen = _read_cookie()
        st.session_state["_dbg_seen_len"] = len(str(seen)) if seen else 0
        if is_signed_in():
            token = st.session_state.ventureiq_auth.get("refresh_token")
            if not token:
                return
            state = st.session_state.get("_cookie_state")
            if not state or state["token"] != token:
                state = {"token": token, "attempts": 0, "ok": False}
            if seen and str(seen) == token:
                if not state["ok"]:
                    _dbg("cookie saved and confirmed in the browser")
                state["ok"] = True
            elif not state["ok"] and state["attempts"] < 3:
                _write_cookie(token, state["attempts"] + 1)
                state["attempts"] += 1
                _dbg(f"cookie write attempt {state['attempts']}")
            elif not state["ok"] and state["attempts"] == 3:
                state["attempts"] = 4
                _dbg("gave up: the cookie never showed up in the browser")
            st.session_state["_cookie_state"] = state
        elif st.session_state.pop("_clear_login_cookie", False):
            cookie_controller.remove(LOGIN_COOKIE)
            _js_cookie(None)
            st.session_state.pop("_cookie_state", None)
            _dbg("cookie cleared")
    except Exception:
        logging.exception("Could not update the sign-in cookie")
        _dbg("unexpected error while updating the cookie (see the app logs)")


def debug_report() -> str:
    """Plain-text sign-in diagnostics. Never includes the token itself, only its length."""
    state = st.session_state.get("_cookie_state") or {}
    seen_len = st.session_state.get("_dbg_seen_len", 0)
    lines = [
        f"cookie package loaded: {'yes' if cookie_controller is not None else 'NO'}",
        f"signed in: {'yes' if is_signed_in() else 'no'}",
        f"cookie seen by the app: {'yes (%d characters)' % seen_len if seen_len else 'no'}",
        f"cookie confirmed: {'yes' if state.get('ok') else 'no'}",
        f"cookie write attempts: {min(state.get('attempts', 0), 3)}",
        f"cookies the browser reports (names only): {_cookie_names()}",
        f"restore attempted: {'yes' if st.session_state.get('_restore_done') else 'no'}",
        f"legal pages loaded: {'yes' if legal_pages is not None else 'NO (upload legal_pages.py)'}",
        f"contact email set (CONTACT_EMAIL): {'yes' if contact_markdown().startswith('[') else 'NO'}",
        f"saving status: {st.session_state.get('_ws_status', 'not started')}",
        f"saved row exists: {'yes' if st.session_state.get('_ws_row_exists') else 'no'}",
        f"last saving error: {st.session_state.get('_ws_error') or 'none'}",
        *[
            f"{key} balance: " + (
                "unknown" if not (st.session_state.get("_pack_status") or {}).get(key) else
                "free left %s, paid credits %s" % (
                    st.session_state["_pack_status"][key][1].get("free_left"),
                    st.session_state["_pack_status"][key][1].get("paid_credits"),
                )
            )
            for key in PACK_PRODUCTS
        ],
        "recent events:",
    ]
    lines += st.session_state.get("_login_debug") or ["  (none yet)"]
    return "\n".join(lines)


# -----------------------------
# Saving each person's work (Supabase table: ventureiq_workspaces)
# -----------------------------
# One row per user: {user_id, workspace_data (JSON), updated_at}. Row-level security in
# Supabase lets each person read and write only their own row.
WORKSPACE_TABLE = "ventureiq_workspaces"
MAX_CHAT_MESSAGES = 60          # only the latest messages are kept
MAX_WORKSPACE_BYTES = 800_000   # safety cap on how much is saved
PACK_KEYS = ("business", "business_type", "audience", "platform", "offer", "benefit", "topic", "cta",
             "calendar", "captions", "hooks")


def has_session_work() -> bool:
    messages = st.session_state.get("ai_messages", [])
    return bool(
        st.session_state.get("latest_pack")
        or st.session_state.get("latest_client_pack")
        or st.session_state.get("sales")
        or len(messages) > 1
    )


def snapshot_workspace() -> dict:
    """Everything worth saving, as plain data."""
    messages = st.session_state.get("ai_messages") or []
    if len(messages) <= 1:
        messages = []   # just the welcome / "chat cleared" line: nothing to save
    kept = []
    for message in messages[-MAX_CHAT_MESSAGES:]:
        if not isinstance(message, dict):
            continue
        item = {"role": message.get("role"), "content": str(message.get("content", ""))[:8000]}
        results = message.get("results")
        if results:
            item["results"] = [
                {"title": str(r.get("title", ""))[:240], "url": str(r.get("url", ""))[:1000]}
                for r in results if isinstance(r, dict)
            ]
        kept.append(item)
    return {
        "version": 1,
        "latest_pack": st.session_state.get("latest_pack"),
        "latest_client_pack": st.session_state.get("latest_client_pack"),
        "sales": list(st.session_state.get("sales") or []),
        "ai_messages": kept,
    }


def _snapshot_json() -> str:
    data = snapshot_workspace()
    blob = json.dumps(data, sort_keys=True, default=str)
    while len(blob) > MAX_WORKSPACE_BYTES and data["ai_messages"]:
        data["ai_messages"] = data["ai_messages"][10:]
        blob = json.dumps(data, sort_keys=True, default=str)
    return blob


def _snapshot_hash() -> str:
    return hashlib.sha256(_snapshot_json().encode("utf-8")).hexdigest()


def _clean_pack(value):
    ok = (
        isinstance(value, dict)
        and all(key in value for key in PACK_KEYS)
        and isinstance(value["calendar"], list)
        and isinstance(value["captions"], list)
        and isinstance(value["hooks"], list)
    )
    return value if ok else None


def _clean_sale(item):
    if not isinstance(item, dict):
        return None
    try:
        amount = round(float(item.get("Amount (AUD)", 0)), 2)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(amount):
        return None
    return {
        "Date": str(item.get("Date", ""))[:10],
        "Product": str(item.get("Product", ""))[:100],
        "Amount (AUD)": amount,
        "Reference": str(item.get("Reference", ""))[:200],
    }


def _clean_message(item):
    if not isinstance(item, dict) or item.get("role") not in ("user", "assistant"):
        return None
    if not isinstance(item.get("content"), str):
        return None
    cleaned = {"role": item["role"], "content": item["content"][:8000]}
    sources = [
        {"title": str(r.get("title", ""))[:240], "url": str(r.get("url", ""))}
        for r in (item.get("results") or [])
        if isinstance(r, dict) and str(r.get("url", "")).startswith(("https://", "http://"))
    ]
    if sources:
        cleaned["results"] = sources
    return cleaned


def apply_workspace(data) -> None:
    """Put saved work back into this session, ignoring anything that doesn't look right."""
    if not isinstance(data, dict):
        return
    st.session_state.latest_pack = _clean_pack(data.get("latest_pack"))
    client_pack = data.get("latest_client_pack")
    st.session_state.latest_client_pack = client_pack if isinstance(client_pack, str) else None
    sales = data.get("sales")
    st.session_state.sales = [c for c in (_clean_sale(x) for x in sales) if c] if isinstance(sales, list) else []
    messages = data.get("ai_messages")
    if isinstance(messages, list):
        cleaned = [c for c in (_clean_message(x) for x in messages) if c]
        if len(cleaned) > 1:
            st.session_state.ai_messages = cleaned[-MAX_CHAT_MESSAGES:]


def get_db_client():
    """This visitor's Supabase client with a valid sign-in token attached (refreshing it if needed)."""
    client = get_supabase()
    if client is None or not is_signed_in():
        return None
    auth = st.session_state.ventureiq_auth
    session = client.auth.get_session()
    if session is None:
        session = client.auth.refresh_session(auth.get("refresh_token")).session
    if session is None:
        return None
    if session.access_token != auth.get("access_token") or session.refresh_token != auth.get("refresh_token"):
        finish_sign_in(session)   # keep our copy (and the saved cookie) up to date after a refresh
    try:
        client.postgrest.auth(session.access_token)
    except Exception:
        pass
    return client


def load_workspace_once() -> None:
    """After signing in, bring back this person's saved work (once per session)."""
    if not is_signed_in():
        return
    status = st.session_state.get("_ws_status")
    if status == "ok":
        return
    if status == "load_failed":
        # Retry a few times, but ONLY while nothing has been created in this session, so
        # loading can never overwrite work made meanwhile.
        if (st.session_state.get("_ws_load_attempts", 0) >= 3
                or time.time() < st.session_state.get("_ws_load_retry_at", 0)
                or has_session_work()):
            return
    try:
        client = get_db_client()
        user_id = st.session_state.ventureiq_auth.get("user_id")
        if client is None or not user_id:
            raise RuntimeError("Could not identify the signed-in user.")
        result = (
            client.table(WORKSPACE_TABLE).select("workspace_data")
            .eq("user_id", user_id).order("updated_at", desc=True).limit(1).execute()
        )
        rows = result.data or []
        st.session_state["_ws_row_exists"] = bool(rows)
        if rows:
            apply_workspace(rows[0].get("workspace_data"))
        st.session_state["_ws_hash"] = _snapshot_hash()
        st.session_state["_ws_status"] = "ok"
        st.session_state["_ws_error"] = None
        _dbg("saved work loaded" if rows else "no saved work yet (new workspace)")
    except Exception as exc:
        logging.exception("Could not load the saved workspace")
        st.session_state["_ws_status"] = "load_failed"
        st.session_state["_ws_load_attempts"] = st.session_state.get("_ws_load_attempts", 0) + 1
        st.session_state["_ws_load_retry_at"] = time.time() + 20
        st.session_state["_ws_error"] = f"{type(exc).__name__}: {exc}"[:200]
        _dbg("could not load saved work; saving is paused")


def _save_rows(client, user_id: str, payload: dict) -> None:
    """Write the workspace row: update if we know it exists, otherwise create it."""
    table = client.table(WORKSPACE_TABLE)
    if st.session_state.get("_ws_row_exists"):
        result = table.update(payload).eq("user_id", user_id).execute()
        if getattr(result, "data", None):
            return
        # Nothing was updated (the row may have been removed): fall through and create it.
    try:
        client.table(WORKSPACE_TABLE).insert({"user_id": user_id, **payload}).execute()
    except Exception as exc:
        if "duplicate" not in str(exc).lower() and "23505" not in str(exc):
            raise
        # The row already exists (for example another tab created it): update it instead.
        client.table(WORKSPACE_TABLE).update(payload).eq("user_id", user_id).execute()
    st.session_state["_ws_row_exists"] = True


def autosave_workspace() -> None:
    """Save this person's work if it changed since the last save. Never raises."""
    if not is_signed_in() or st.session_state.get("_ws_status") != "ok":
        return    # not signed in, or the saved copy could not be loaded: never overwrite it
    try:
        blob = _snapshot_json()
        digest = hashlib.sha256(blob.encode("utf-8")).hexdigest()
        if digest == st.session_state.get("_ws_hash"):
            return
        if time.time() < st.session_state.get("_ws_save_retry_at", 0):
            return
        client = get_db_client()
        user_id = st.session_state.ventureiq_auth.get("user_id")
        if client is None or not user_id:
            raise RuntimeError("Could not identify the signed-in user.")
        payload = {"workspace_data": json.loads(blob), "updated_at": datetime.now(timezone.utc).isoformat()}
        _save_rows(client, user_id, payload)
    except Exception as exc:
        logging.exception("Could not save the workspace")
        st.session_state["_ws_error"] = f"{type(exc).__name__}: {exc}"[:200]
        st.session_state["_ws_save_retry_at"] = time.time() + 15
        _dbg("save FAILED; will retry")
        return
    st.session_state["_ws_hash"] = digest
    st.session_state["_ws_error"] = None
    st.session_state.pop("_ws_save_retry_at", None)


def is_work_saved() -> bool:
    try:
        return (
            st.session_state.get("_ws_status") == "ok"
            and not st.session_state.get("_ws_error")
            and _snapshot_hash() == st.session_state.get("_ws_hash")
        )
    except Exception:
        return False


def save_status_text() -> str:
    status = st.session_state.get("_ws_status")
    if status == "load_failed":
        return "⚠️ Couldn't load your saved work, so saving is paused. Refresh to try again."
    if status == "ok":
        return "✓ Saved to your account" if is_work_saved() else "⚠️ Couldn't save just now. Retrying."
    return ""


def legal_url(which: str) -> str:
    """Public web address of the Terms ('terms') or Privacy Policy ('privacy') page."""
    return f"{APP_URL.rstrip('/')}/?page={which}"


def contact_markdown() -> str:
    email = str(st.secrets.get("CONTACT_EMAIL", "") or "").strip()
    if re.fullmatch(r"[^@\s()\[\]<>]+@[^@\s()\[\]<>]+\.[^@\s()\[\]<>]+", email):
        return f"[{email}](mailto:{email})"
    return "our contact email (which hasn't been set up yet)"


def render_legal_page(which: str) -> None:
    title = "Privacy Policy" if which == "privacy" else "Terms of Service"
    st.title(title)
    if legal_pages is None:
        st.info("This page isn't available right now. Please check back soon.")
        return
    operator = str(st.secrets.get("OPERATOR_NAME", "") or "").strip() or "the VentureIQ team"
    if which == "privacy":
        text = legal_pages.privacy_markdown(
            operator=operator, contact=contact_markdown(), updated=LEGAL_UPDATED,
            cookie_name=LOGIN_COOKIE, cookie_days=LOGIN_COOKIE_DAYS, max_chat_messages=MAX_CHAT_MESSAGES,
        )
    else:
        text = legal_pages.terms_markdown(
            operator=operator, contact=contact_markdown(), updated=LEGAL_UPDATED,
            free_starter=FREE_STARTER_PACKS, starter_price=STARTER_PACK_PRICE_AUD,
            free_custom=FREE_CUSTOM_PACKS, custom_price=CUSTOM_PACK_PRICE_AUD,
        )
    st.markdown(text)


def has_unsaved_work() -> bool:
    """True if signing out would lose something (there is work that is not safely saved)."""
    return has_session_work() and not is_work_saved()


# -----------------------------
# Free packs, then paid (limits are enforced in Supabase, not here)
# -----------------------------
# Each product has its own balance in Supabase (starter_pack_limit.sql and
# custom_pack_limit.sql) and its own Stripe Payment Link in Streamlit secrets
# (a Payment Link has one fixed price, so each product needs its own link).
PACK_PRODUCTS = {
    "starter": {
        "name": "Starter Pack", "plural": "Starter Packs",
        "price": STARTER_PACK_PRICE_AUD, "free": FREE_STARTER_PACKS,
        "status_rpc": "starter_pack_status", "use_rpc": "use_starter_pack", "link_secret": "PAYMENT_LINK",
    },
    "custom": {
        "name": "Custom Content Pack", "plural": "Custom Content Packs",
        "price": CUSTOM_PACK_PRICE_AUD, "free": FREE_CUSTOM_PACKS,
        "status_rpc": "custom_pack_status", "use_rpc": "use_custom_pack", "link_secret": "CUSTOM_PAYMENT_LINK",
    },
}


def payment_url(product: str) -> str | None:
    """This product's Stripe Payment Link with the person's id and email attached, or None if not set up."""
    base = str(st.secrets.get(PACK_PRODUCTS[product]["link_secret"], "") or "").strip()
    if not base.startswith("https://"):
        return None
    parts = urlparse(base)
    query = dict(parse_qsl(parts.query))
    auth = st.session_state.get("ventureiq_auth") or {}
    if auth.get("user_id"):
        query["client_reference_id"] = auth["user_id"]
    if auth.get("email"):
        query["prefilled_email"] = auth["email"]
    return urlunparse(parts._replace(query=urlencode(query)))


def pack_status(product: str, force: bool = False) -> dict | None:
    """This person's free / paid balance for a product (cached for 30 seconds). None if unknown."""
    if not is_signed_in():
        return None
    cache = st.session_state.setdefault("_pack_status", {})
    cached = cache.get(product)
    if cached and not force and time.time() - cached[0] < 30:
        return cached[1]
    try:
        client = get_db_client()
        if client is None:
            return None
        data = client.rpc(PACK_PRODUCTS[product]["status_rpc"], {}).execute().data
        if not isinstance(data, dict) or not data.get("signed_in"):
            return None
        cache[product] = (time.time(), data)
        return data
    except Exception as exc:
        logging.warning("Could not read the %s balance: %s", product, exc)
        _dbg(f"{product} balance check unavailable: {type(exc).__name__}")
        return None


def consume_pack(product: str) -> str | None:
    """Use up one free (or paid) pack. Returns 'free', 'paid', 'blocked', or None if the check
    could not be made (in which case the pack is allowed, so a hiccup never breaks the app)."""
    try:
        client = get_db_client()
        if client is None:
            return None
        data = client.rpc(PACK_PRODUCTS[product]["use_rpc"], {}).execute().data
        st.session_state.setdefault("_pack_status", {}).pop(product, None)
        result = data.get("result") if isinstance(data, dict) else None
        return result if result in ("free", "paid", "blocked") else None
    except Exception as exc:
        logging.warning("%s limit check failed: %s", product, exc)
        _dbg(f"{product} limit check unavailable: {type(exc).__name__}")
        return None


def pack_blocked_notice(product: str) -> str:
    return f"You've used your free {PACK_PRODUCTS[product]['plural']}, so this one wasn't created."


def render_pack_paywall(product: str) -> None:
    info = PACK_PRODUCTS[product]
    with st.container(border=True):
        st.markdown(f"### You've used your free {info['plural']}")
        st.write(f"Each extra {info['name']} is **${info['price']} AUD**.")
        url = payment_url(product)
        if url:
            st.link_button(f"Pay ${info['price']} for another pack", url, use_container_width=True)
            st.caption("After you pay, your pack credit is added to your account. This can take a little while. When it's done, press **Check my balance**.")
            st.caption(f"By paying you agree to the [Terms of Service]({legal_url('terms')}).")
            if st.button("Check my balance", key=f"check_balance_{product}"):
                st.session_state.setdefault("_pack_status", {}).pop(product, None)
                st.rerun()
        else:
            st.info("Paid packs aren't available yet. Please check back soon.")


def render_pack_status(product: str) -> None:
    """The 'you have N free packs left' note, or the paywall when there are none."""
    info = PACK_PRODUCTS[product]
    if not is_signed_in():
        st.info(f"🎁 Your first {info['free']} {info['plural']} are free. After that, each pack is ${info['price']}.")
        return
    status = pack_status(product)
    if not status:
        return
    free_left = int(status.get("free_left", 0))
    paid = int(status.get("paid_credits", 0))
    if not status.get("can_generate"):
        render_pack_paywall(product)
    elif free_left > 0:
        label = info["name"] if free_left == 1 else info["plural"]
        extra = f" and {paid} paid credit{'s' if paid != 1 else ''}" if paid else ""
        st.info(f"🎁 You have {free_left} free {label} left{extra}.")
    else:
        label = info["name"] if paid == 1 else info["plural"]
        st.info(f"You have {paid} paid {info['name']} credit{'s' if paid != 1 else ''}.")


def sign_out_and_clear() -> None:
    """Sign out, drop this visitor's client, and clear the work held in this session."""
    client = st.session_state.get("_sb_client")
    if client is not None:
        try:
            client.auth.sign_out({"scope": "local"})
        except Exception:
            logging.exception("Supabase sign-out failed")
    for key in ("ventureiq_auth", "_sb_client", "_sb_storage", "_oauth_urls", "ai_messages", "pending_chat_prompt", "_cookie_state",
                "_pack_status", "_pack_notice_starter", "_pack_notice_custom", "_ws_status", "_ws_hash", "_ws_row_exists", "_ws_error", "_ws_load_attempts", "_ws_load_retry_at", "_ws_save_retry_at"):
        st.session_state.pop(key, None)
    # Stop a leftover cookie from signing the visitor straight back in, and delete it.
    st.session_state["_restore_done"] = True
    st.session_state["_clear_login_cookie"] = True
    st.session_state.latest_pack = None
    st.session_state.latest_client_pack = None
    st.session_state.sales = []


def require_login() -> bool:
    """For a signed-out visitor, ask them to log in first (Login / Cancel)."""
    if is_signed_in():
        return True
    st.session_state.auth_prompt = "gate"
    st.rerun()
    return False


@st.dialog("Login required")
def login_required_dialog():
    st.write("you need to be logged in to do this action")
    login_col, cancel_col = st.columns(2)
    with login_col:
        if st.button("Login", key="gate_login", type="primary", use_container_width=True):
            st.session_state.auth_prompt = "login"
            st.rerun()
    with cancel_col:
        if st.button("Cancel", key="gate_cancel", use_container_width=True):
            st.rerun()


@st.dialog("Sign out?")
def sign_out_dialog():
    st.write(
        "Your latest work isn't saved to your account, so signing out will clear it: your "
        "Starter Pack, Custom Content Pack, sales entries and chat. Download anything you want to keep first."
    )
    confirm_col, stay_col = st.columns(2)
    with confirm_col:
        if st.button("Sign out and clear", key="signout_confirm", type="primary", use_container_width=True):
            sign_out_and_clear()
            st.rerun()
    with stay_col:
        if st.button("Stay signed in", key="signout_cancel", use_container_width=True):
            st.rerun()


@st.dialog("Sign in to VentureIQ")
def login_dialog():
    st.write("Sign in to create and manage your VentureIQ work.")
    st.caption(f"By continuing you agree to our [Terms of Service]({legal_url('terms')}) and [Privacy Policy]({legal_url('privacy')}).")
    if st.session_state.get("pending_chat_prompt"):
        st.caption("Your chat message is saved and will be sent once you sign in with email.")
    client = get_supabase()
    if client is None:
        st.error("Sign-in is temporarily unavailable. Please check the Supabase connection.")
        return

    st.markdown("**Continue with**")
    oauth_urls = get_oauth_urls()
    # One line of HTML with no blank lines or indentation, so Markdown keeps it as HTML.
    buttons_html = "".join(
        (
            f'<a class="oauth-btn" href="{html.escape(oauth_urls[provider], quote=True)}" '
            f'target="_blank" rel="noopener noreferrer">{OAUTH_ICONS[provider]}<span>{label}</span></a>'
        )
        if oauth_urls.get(provider)
        else f'<a class="oauth-btn disabled" aria-disabled="true">{OAUTH_ICONS[provider]}<span>{label}</span></a>'
        for provider, label in OAUTH_PROVIDERS
    )
    st.markdown(f'<div class="oauth-stack">{buttons_html}</div>', unsafe_allow_html=True)
    st.caption("The provider opens in a new tab. You'll be signed in to VentureIQ in that tab.")

    with st.expander("✉️ Continue with email"):
        email_login_tab, email_signup_tab = st.tabs(["Sign in", "Create account"])

        with email_login_tab:
            with st.form("ventureiq_login"):
                login_email = st.text_input("Email address", key="login_email")
                login_password = st.text_input("Password", type="password", key="login_password")
                login_submitted = st.form_submit_button("Sign in", use_container_width=True)
            if login_submitted:
                try:
                    response = client.auth.sign_in_with_password({
                        "email": login_email.strip(),
                        "password": login_password,
                    })
                    if response.session:
                        finish_sign_in(response.session)
                        st.rerun()
                    else:
                        st.error("Sign-in did not return a session.")
                except Exception as exc:
                    if "not confirmed" in str(exc).lower():
                        st.error("Please confirm your email address first. Check your inbox for the confirmation link.")
                    else:
                        st.error("Sign-in failed. Check your email and password.")

        with email_signup_tab:
            with st.form("ventureiq_signup"):
                signup_email = st.text_input("Email address", key="signup_email")
                signup_password = st.text_input("Create password", type="password", key="signup_password")
                confirm_password = st.text_input("Confirm password", type="password", key="confirm_password")
                signup_submitted = st.form_submit_button("Create account", use_container_width=True)
            if signup_submitted:
                if not signup_email.strip() or not signup_password:
                    st.error("Please enter an email address and password.")
                elif len(signup_password) < 8:
                    st.error("Your password must be at least 8 characters.")
                elif signup_password != confirm_password:
                    st.error("Your passwords do not match.")
                else:
                    try:
                        flow_id = get_pending_flows().new_flow_id()
                        response = client.auth.sign_up({
                            "email": signup_email.strip(),
                            "password": signup_password,
                            "options": {"email_redirect_to": redirect_for(flow_id)},
                        })
                        remember_verifier(flow_id)
                        if response.session:
                            finish_sign_in(response.session)
                            st.rerun()
                        else:
                            st.success("Account created! Check your email to confirm your address, then sign in.")
                    except Exception as exc:
                        st.error(f"Account creation failed: {exc}")


# Finish any sign-in that is returning from Google / GitHub / Discord / email.
supabase = get_supabase()
handle_auth_callback()

# Stay signed in after a refresh (needs the streamlit-cookies-controller package).
with st.sidebar:
    cookie_controller = _make_cookie_controller()
restore_login_from_cookie()
sync_login_cookie()
load_workspace_once()

# Show a one-time message (for example "You're signed in") at the top of the page.
_notice = st.session_state.pop("auth_notice", None)
if _notice:
    _kind, _message, _detail = _notice
    {"success": st.success, "error": st.error}.get(_kind, st.info)(_message)
    if _detail:
        st.code(_detail, language=None)

# Open whichever sign-in prompt was requested. Popping the flag means a prompt
# closed with the X button does not pop back up on the next click.
_prompt = st.session_state.pop("auth_prompt", None)
# A saved chat message is only kept while the visitor is in the middle of signing in.
if _prompt not in ("gate", "login") and not is_signed_in():
    st.session_state.pop("pending_chat_prompt", None)
if _prompt == "gate":
    login_required_dialog()
elif _prompt == "login":
    login_dialog()
elif _prompt == "signout":
    sign_out_dialog()

# -----------------------------
# Pack helpers
# -----------------------------
def clean(value: str, fallback: str) -> str:
    value = (value or "").strip()
    return value if value else fallback


def safe_pack_pdf(pack: Dict) -> bytes | None:
    """The PDF, or None if it could not be built (so one odd pack can never crash the page)."""
    try:
        return build_starter_pack_pdf(pack)
    except Exception:
        logging.exception("Could not build the Starter Pack PDF")
        return None


def build_pack_zip(pack: Dict) -> bytes:
    """Bundle the polished PDF, editable CSV and Markdown source."""
    memory_file = io.BytesIO()
    with zipfile.ZipFile(memory_file, mode="w", compression=zipfile.ZIP_DEFLATED) as archive:
        pdf = safe_pack_pdf(pack)
        if pdf is not None:
            archive.writestr("VentureIQ_30_Day_Social_Media_Starter_Pack.pdf", pdf)
        else:
            archive.writestr("PDF_NOT_AVAILABLE.txt", "The PDF could not be built for this pack. The CSV and notes files are included.\n")
        archive.writestr("30_day_content_calendar.csv", csv_bytes(pack["calendar"]))
        archive.writestr("starter_pack_editable_notes.md", build_pack_markdown(pack))
        archive.writestr(
            "START_HERE.txt",
            "VentureIQ Social Media Starter Pack\n\n"
            "This pack uses original built-in templates, not live trend data or AI-generated research.\n"
            "Edit the drafts, verify all business details and get permission before using customer content.\n"
            "The PDF is ready to review; the CSV is editable in a spreadsheet app.\n",
        )
    memory_file.seek(0)
    return memory_file.getvalue()


def build_service_proposal(
    business: str,
    business_type: str,
    goal: str,
    audience: str,
    offer: str,
    platforms: List[str],
    tone: str,
) -> str:
    if not platforms:
        platform_text = "the platform agreed with the client"
    elif len(platforms) == 1:
        platform_text = platforms[0]
    else:
        platform_text = ", ".join(platforms[:-1]) + " and " + platforms[-1]
    topics = [
        "Introduce the business and its offer",
        "Explain a problem the target customer may have",
        "Share a practical tip related to the business",
        "Show the process or people behind the business",
        "Answer a common customer question",
        "Explain one benefit of the offer",
        "Invite customers to ask a question",
        "Summarise the offer and explain the next step",
    ]
    captions = [
        f"{business} helps {audience} with {offer}. This post will introduce the offer and explain how it relates to the customer's needs. Next step: {goal.lower()}.",
        f"Thinking about {business_type}? This post will share one practical consideration for {audience}, using a {tone.lower()} tone.",
        f"Here's a closer look at {offer}. We'll explain what is included, who it may suit and where customers can find accurate details.",
    ]
    lines = [
        f"# Custom Content Pack — {business}",
        "",
        "## Project summary",
        f"- **Business type:** {business_type}",
        f"- **Primary goal:** {goal}",
        f"- **Target audience:** {audience}",
        f"- **Offer to promote:** {offer}",
        f"- **Platforms:** {platform_text}",
        f"- **Tone:** {tone}",
        "",
        "## Suggested two-week content schedule",
        "",
    ]
    for i, topic in enumerate(topics, start=1):
        lines.append(f"{i}. **{topic}** — Prepare one post for {platform_text}.")
    lines.extend(["", "## Draft caption concepts", ""])
    for i, caption in enumerate(captions, start=1):
        lines.extend([f"### Draft {i}", caption, ""])
    lines.extend(
        [
            "## Delivery checklist",
            "- Confirm the business name, contact details and offer terms with the client.",
            "- Confirm platform dimensions and any brand guidelines.",
            "- Get approval before publishing anything on the client's behalf.",
            "- Get permission before using customer content or testimonials.",
            "- Include one agreed revision round.",
            "",
            "## Scope note",
            "This is a starter proposal, not a guarantee of sales, followers or business results. "
            "Agree on the final deliverables, price, deadlines and approval process with the client before work begins.",
        ]
    )
    return "\n".join(lines)


# -----------------------------
# Sidebar navigation
# -----------------------------
save_status_slot = None   # filled in at the very end of each run, once saving has been attempted
with st.sidebar:
    st.markdown("## 🚀 VentureIQ")
    st.caption("Think smarter. Build bigger.")
    if not (SUPABASE_URL and SUPABASE_KEY):
        st.warning("Supabase credentials missing.")
    elif st.session_state.get("_sb_failed"):
        st.error("Supabase connection failed. Check your configuration.")
    if is_signed_in():
        _email = st.session_state.ventureiq_auth.get("email")
        st.success(f"Signed in as {_email}" if _email else "Signed in")
        if cookie_controller is None:
            st.caption("Staying signed in after a refresh is turned off.")
        save_status_slot = st.empty()
        if st.button("Sign out", use_container_width=True):
            autosave_workspace()   # one last try to save before deciding whether to warn
            if has_unsaved_work():
                st.session_state.auth_prompt = "signout"
            else:
                sign_out_and_clear()
            st.rerun()
    else:
        if st.button("✉️ Email / Sign in", use_container_width=True):
            st.session_state.auth_prompt = "login"
            st.rerun()
    if st.query_params.get("debug"):
        with st.expander("Sign-in diagnostics", expanded=True):
            st.code(debug_report(), language=None)
    if "_nav_index" not in st.session_state:   # decided once per visit, so the menu keeps the same identity
        _wanted = LEGAL_DEEP_LINKS.get(str(st.query_params.get("page", "")).lower())
        st.session_state["_nav_index"] = NAV_PAGES.index(_wanted) if _wanted else 0
    page = st.radio(
        "Workspace",
        NAV_PAGES,
        index=st.session_state["_nav_index"],
        label_visibility="collapsed",
    )
    st.divider()
    st.markdown("**Free edition**")
    st.caption("Built-in templates plus optional free public web search. No OpenAI API key is required.")
    if is_signed_in() and st.session_state.get("_ws_status") == "ok":
        st.caption("Your work is saved to your account. You can also download packs to keep a copy.")
    else:
        st.caption("Download generated packs to keep your work. Session data may reset.")
    st.caption(f"Build {APP_BUILD}")


# -----------------------------
# Free built-in VentureIQ assistant
# -----------------------------
_GREETING_ANCHORS = {"hi", "hello", "hey", "heya", "hiya", "yo", "gday", "howdy", "sup", "morning", "afternoon", "evening", "whats", "how"}
_GREETING_WORDS = _GREETING_ANCHORS | {"there", "everyone", "all", "mate", "ventureiq", "good", "are", "you", "up", "is", "going", "it", "doing"}
_THANKS_ANCHORS = {"thanks", "thank", "thx", "cheers", "ta"}
_THANKS_WORDS = _THANKS_ANCHORS | {"you", "so", "much", "very", "a", "lot", "heaps", "ventureiq"}
_BYE_ANCHORS = {"bye", "goodbye", "cya", "later"}
_BYE_WORDS = _BYE_ANCHORS | {"see", "you", "ya", "soon", "ventureiq"}
_OKAY_ANCHORS = {"ok", "okay", "cool", "great", "nice", "awesome", "perfect", "alright"}
_OKAY_WORDS = _OKAY_ANCHORS | {"thanks", "got", "it", "sure", "ventureiq"}


def small_talk_reply(prompt: str) -> str | None:
    """Reply to a bare greeting, thanks or goodbye. Returns None for real questions.

    Only messages made up *entirely* of small-talk words count, so "hi, write me a
    caption" is still treated as a real question and is never swallowed here.
    """
    cleaned = prompt.lower().replace("'", "").replace("\u2019", "")
    words = re.sub(r"[^a-z ]", " ", cleaned).split()
    if not words or len(words) > 5:
        return None
    word_set = set(words)
    if word_set & _THANKS_ANCHORS and word_set <= _THANKS_WORDS:
        return "You're welcome! Let me know if you'd like help with anything else."
    if word_set & _BYE_ANCHORS and word_set <= _BYE_WORDS:
        return "See you later! Download anything you want to keep, because work in this session can reset."
    if word_set & _GREETING_ANCHORS and word_set <= _GREETING_WORDS:
        return (
            "Hi there! 👋 I'm the VentureIQ assistant. I can help with business ideas, marketing plans, "
            "captions, hooks, hashtags, bios, content calendars and pricing basics. What would you like to work on?"
        )
    if word_set & _OKAY_ANCHORS and word_set <= _OKAY_WORDS:
        return "Great! Ask me anything else about business ideas, captions, content plans or pricing."
    return None


def _asks_about(question: str, *terms: str) -> bool:
    """True if the question contains any term as a whole word (a plural -s/-es is fine).

    This stops "plan" matching "plant", or "cost" matching "costume".
    """
    return any(re.search(rf"\b{re.escape(term)}(?:s|es)?\b", question) for term in terms)


def _sentence(text) -> str:
    """Text finished with a full stop, unless it already ends with . ! or ?"""
    text = str(text or "").strip()
    return text if not text or text[-1] in ".!?" else text + "."


def _first_position(question: str, *terms: str):
    """Where the earliest of these whole-word terms appears in the question, or None if none do."""
    spots = []
    for term in terms:
        match = re.search(rf"\b{re.escape(term)}(?:s|es)?\b", question)
        if match:
            spots.append(match.start())
    return min(spots) if spots else None


def _hashtag_ideas(pack: dict) -> list:
    """Starting-point hashtags built from a pack's business details (letters and numbers only)."""

    def make(text, brand=False):
        words = re.findall(r"[A-Za-z0-9]+", str(text or ""))
        if not words or len(words) > (4 if brand else 2):
            return None
        joined = "".join(w[:1].upper() + w[1:] for w in words) if brand else "".join(words).lower()
        if not (3 <= len(joined) <= 30) or not re.search(r"[A-Za-z]", joined):
            return None
        return "#" + joined

    pieces = [(pack.get("business"), True), (pack.get("business_type"), False)]
    pieces += [(part, False) for part in re.split(r",|&|\band\b", str(pack.get("offer") or ""), flags=re.I)]
    tags, seen = [], set()
    for text, brand in pieces:
        tag = make(text, brand)
        if tag and tag.lower() not in seen:
            seen.add(tag.lower())
            tags.append(tag)
    return tags[:6]


def ventureiq_reply(prompt: str) -> str:
    """Create guided replies locally using rules and the user's latest starter pack."""
    question = prompt.lower().strip()
    pack = st.session_state.get("latest_pack")

    # Hooks, hashtags, bios and captions can come up together ("write a caption with hashtags"),
    # so whichever one the person mentions first decides which answer they get.
    spots = {
        "hook": _first_position(question, "hook"),
        "hashtag": _first_position(question, "hashtag", "hash tag"),
        "bio": _first_position(question, "bio", "profile description", "about section"),
        "caption": _first_position(question, "caption", "write a post", "instagram post", "facebook post"),
    }
    found = {name: spot for name, spot in spots.items() if spot is not None}
    topic = min(found, key=found.get) if found else None

    if topic == "hook":
        intro = (
            "A **hook** is the first line of a post, or the first couple of seconds of a video. "
            "It's what makes someone stop and keep reading or watching, so it should be clear and honest."
        )
        hooks = []
        if pack and isinstance(pack.get("hooks"), list):
            hooks = [str(h) for h in pack["hooks"][:5] if str(h).strip()]
        if hooks:
            return (
                f"{intro}\n\nHere are five hooks from your **{pack['business']}** starter pack:\n\n"
                + "\n".join(f"- {hook}" for hook in hooks)
                + f"\n\nYour full list of {len(pack['hooks'])} hooks is in **Create a Starter Pack**. After the hook, "
                "deliver what it promised, and avoid clickbait or claims you can't support."
            )
        return (
            f"{intro}\n\n**Easy hook styles to try:**\n\n"
            "- **A question:** \"Not sure where to begin with [your topic]?\"\n"
            "- **A useful promise:** \"Three things to check before choosing [your offer]\"\n"
            "- **Myth versus fact:** \"Myth versus fact: [your topic]\"\n"
            "- **Behind the scenes:** \"Behind the scenes at [your business]\"\n"
            "- **A checklist:** \"Save this simple checklist for later\"\n\n"
            "After the hook, deliver what it promised, and avoid clickbait or claims you can't support. "
            "Create a Starter Pack to get 15 hooks written around your business."
        )

    if topic == "hashtag":
        tags = _hashtag_ideas(pack) if pack else []
        text = ""
        if tags:
            text += (
                f"Here are some starting-point hashtags for **{pack['business']}**:\n\n"
                + " ".join(f"`{tag}`" for tag in tags)
                + "\n\nAdd one that names your suburb or town, and check each tag before you use it.\n\n"
            )
        text += (
            "**How to choose hashtags**\n\n"
            "- **Keep them relevant.** Pick tags that describe the post and the business, not whatever is trending.\n"
            "- **Mix a few kinds.** One broad tag (your industry), one for the specific offer or topic, "
            "one local (your suburb or town) and your own brand tag.\n"
            "- **Use a small number.** A handful of well-chosen tags is easier to keep relevant than a long list, "
            "and each platform's advice changes, so check its current guidance.\n"
            "- **Check before you use one.** Search the tag first to make sure it means what you think and isn't "
            "used for unrelated or inappropriate content.\n"
            "- **Reuse and adjust.** Keep a short list that suits the business instead of pasting the same block on every post.\n\n"
            "Hashtags can help people find a post, but they don't guarantee reach."
        )
        if not tags:
            text += " Create a Starter Pack and ask again, and I'll suggest tags based on your business details."
        return text

    if topic == "bio":
        limit_note = "Bios have short character limits that differ by platform, so check the limit and trim it to fit."
        if pack:
            business = str(pack.get("business") or "").strip()
            who = " for ".join(
                part for part in (str(pack.get("business_type") or "").strip(), str(pack.get("audience") or "").strip()) if part
            )
            sentences = (_sentence(who), _sentence(pack.get("offer")), _sentence(pack.get("cta")))
            rest = " ".join(part[:1].upper() + part[1:] for part in sentences if part)
            draft = f"{business} · {rest}".strip(" ·")
            return (
                f"**A bio draft for {business}**\n\n> {draft}\n\n"
                "Edit it so it's accurate and sounds like the real business. " + limit_note
            )
        return (
            "**A simple bio formula**\n\n"
            "1. **Who it's for:** say who you help, in a few words.\n"
            "2. **What you offer:** one clear line about the product or service.\n"
            "3. **Why it's useful:** one genuine benefit, with no promises you can't keep.\n"
            "4. **Next step:** tell people what to do, such as \"Message us to order\".\n\n"
            "**Fill-in template:** `[Business name] · [what you do] for [who you help] · [next step]`\n\n"
            "Create a Starter Pack and ask again, and I'll draft a bio from your business details. " + limit_note
        )

    if _asks_about(question, "caption", "write a post", "instagram post", "facebook post"):
        if pack and pack.get("captions"):
            captions = pack["captions"][:3]
            lines = [f"Here are three caption drafts from your latest **{pack['business']}** starter pack:"]
            for i, item in enumerate(captions, start=1):
                lines.append(f"\n**{i}. {item.get('Caption type', 'Caption')}**\n{item.get('Draft caption', '')}")
            lines.append("\nEdit the wording so it sounds like the real business, and check every detail before publishing.")
            return "\n".join(lines)
        return (
            "I can help you shape a caption. First, open **Create a Starter Pack** and generate a pack "
            "with the business name, audience, offer and tone. Then ask me for caption ideas here. "
            "For now, use this simple structure:\n\n"
            "1. Start with a customer question or useful observation.\n"
            "2. Explain one clear benefit of the product or service.\n"
            "3. Finish with one action, such as asking a question or inviting people to learn more."
        )

    if _asks_about(question, "calendar", "content plan", "post idea", "content idea", "what should i post"):
        if pack and pack.get("calendar"):
            rows = pack["calendar"][:5]
            lines = [f"Here are the first five ideas from your **{pack['business']}** content calendar:"]
            for row in rows:
                day = row.get("Day", "")
                topic = row.get("Content idea", row.get("Post idea", row.get("Topic", "")))
                platform = row.get("Platform", pack.get("platform", "your platform"))
                lines.append(f"- **Day {day}** ({platform}): {topic}")
            lines.append("\nYour full 30-day calendar is in **Create a Starter Pack**.")
            return "\n".join(lines)
        return (
            "A balanced weekly content plan could look like this:\n\n"
            "- **Monday — Helpful tip:** answer one common customer question.\n"
            "- **Tuesday — Product or service:** explain one feature and its practical benefit.\n"
            "- **Wednesday — Behind the scenes:** show how the business prepares or works.\n"
            "- **Thursday — Customer FAQ:** clarify a common misconception.\n"
            "- **Friday — Community:** ask a question or share a local connection.\n"
            "- **Weekend — Reminder:** explain how people can find out more.\n\n"
            "Create a Starter Pack to generate a tailored 30-day calendar."
        )

    if _asks_about(question, "business idea", "ideas for a business", "start a business", "what business"):
        return (
            "**A simple way to choose a business idea**\n\n"
            "1. Start with a problem people regularly need help solving.\n"
            "2. Identify a group of people who experience that problem.\n"
            "3. Think of a small product or service that could help.\n"
            "4. Ask a few trusted people for feedback before spending money.\n"
            "5. Make a basic sample and improve it using the feedback.\n\n"
            "**Ideas to explore:** a social media content service for local businesses, printable study planners, "
            "custom digital invitations, or simple event-planning checklists. Check platform age rules and get "
            "a parent or guardian involved before taking orders or payments."
        )

    if _asks_about(question, "marketing", "promote", "promoting", "promotion", "more customers", "reach", "grow my", "growing my", "follower"):
        return (
            "**A practical marketing starting plan**\n\n"
            "- **Choose one audience:** describe who is most likely to need the offer.\n"
            "- **Explain one benefit:** focus on what the customer can do or understand after using it.\n"
            "- **Be consistent:** choose a realistic posting schedule you can maintain.\n"
            "- **Use a mix of posts:** helpful tips, product explanations, FAQs and behind-the-scenes content.\n"
            "- **Review feedback:** note which topics lead to genuine questions or enquiries.\n\n"
            "Avoid promising results. Track what actually happens and adjust your next posts."
        )

    if _asks_about(question, "price", "pricing", "charge", "charging", "cost", "how much"):
        return (
            "**A sensible way to think about pricing**\n\n"
            "1. List the time and work required to create the product.\n"
            "2. Include any genuine costs, such as software or materials.\n"
            "3. Compare similar offers, without assuming their prices guarantee demand.\n"
            "4. Explain exactly what the buyer receives and how many revisions are included.\n"
            "5. Test the offer with feedback before treating a price as final.\n\n"
            "VentureIQ's displayed prices are example test prices, not researched market rates. "
            "Have a parent or guardian help review payment arrangements and any business obligations."
        )

    if _asks_about(question, "product description", "describe my product", "describe my digital product", "explain my product", "explain my digital product", "description"):
        if pack:
            return (
                f"**Draft product description — {pack['business']}**\n\n"
                f"Explore {pack['offer']} from {pack['business']}, a {pack['business_type']} serving "
                f"{pack['audience']}. The offer is designed around {pack['benefit']}. "
                f"Find out more by contacting the business.\n\n"
                "This is a starting draft. Confirm the details and replace the general wording with accurate "
                "features, inclusions and terms before using it."
            )
        return (
            "A clear product description should explain **what it is, who it is for, what is included, "
            "and what the customer can do next**. Generate a Starter Pack first so I can use its business "
            "details to create a draft description."
        )

    if _asks_about(question, "strategy", "strategies", "plan", "planning", "next step", "where do i start", "help me"):
        return (
            "**Your next-step checklist**\n\n"
            "1. Choose one specific audience.\n"
            "2. Write down the problem your product or service helps with.\n"
            "3. Create one small sample using VentureIQ's Starter Pack tool.\n"
            "4. Ask trusted people what is clear and what needs improving.\n"
            "5. Update the sample before sharing it more widely.\n\n"
            "Keep the first version small. You do not need to build every feature at once."
        )

    return (
        "I can help with **business ideas, marketing plans, captions, hooks, hashtags, bios, content calendars, "
        "product descriptions and pricing basics**.\n\n"
        "Try asking something specific, such as:\n"
        "- What should I post this week?\n"
        "- Help me write an Instagram caption.\n"
        "- What is a hook?\n"
        "- Suggest hashtags for my business.\n"
        "- Help me write an Instagram bio.\n"
        "- Write a product description for my digital product.\n"
        "- Give me a simple marketing plan for a new business.\n\n"
        "This built-in assistant uses local rules and templates. Turn on web search in the chat panel to retrieve current public search results."
    )


@st.cache_data(ttl=900, show_spinner=False)
def ventureiq_web_search(query: str) -> list:
    """Search public web providers without requiring a paid API key."""
    from ddgs import DDGS

    try:
        raw_results = DDGS(timeout=6).text(
            query,
            region="au-en",
            safesearch="moderate",
            max_results=5,
            backend="auto",
        )

        clean_results = []

        for item in raw_results or []:
            title = str(item.get("title", "Untitled result")).strip()
            snippet = str(item.get("body", "No preview available.")).strip()
            url = str(item.get("href", "")).strip()

            if url.startswith(("https://", "http://")):
                clean_results.append({
                    "title": title[:240],
                    "snippet": snippet[:900],
                    "url": url,
                })

        return clean_results[:5]

    except Exception as exc:
        logging.exception("VentureIQ web search failed")
        raise RuntimeError(
            f"Public web search failed ({type(exc).__name__})."
        ) from exc


@st.cache_data(ttl=3600, show_spinner=False)
def fetch_page_text(url: str) -> str:
    """Fetch readable text from a public webpage; cache successful reads."""
    import requests
    from bs4 import BeautifulSoup

    response = requests.get(
        url,
        timeout=(3, 4),
        headers={"User-Agent": "Mozilla/5.0 (compatible; VentureIQResearch/1.0)"},
    )
    response.raise_for_status()
    if "text/html" not in response.headers.get("Content-Type", "").lower():
        return ""

    soup = BeautifulSoup(response.text, "html.parser")
    for unwanted in soup(["script", "style", "nav", "footer", "header", "aside", "form", "noscript"]):
        unwanted.decompose()

    main = soup.find("article") or soup.find("main") or soup.body or soup
    paragraphs = [
        re.sub(r"\s+", " ", node.get_text(" ", strip=True))
        for node in main.find_all(["p", "h1", "h2", "h3", "li"])
    ]
    paragraphs = [item for item in paragraphs if len(item) >= 45]
    return " ".join(paragraphs)[:12000]


def make_web_overview(query: str, results: list) -> tuple[str, list]:
    """Create a quick extractive overview; fetch a few pages concurrently."""
    from concurrent.futures import ThreadPoolExecutor, as_completed

    query_terms = {
        word for word in re.findall(r"[a-zA-Z0-9']+", query.lower())
        if len(word) > 2 and word not in {"the", "and", "for", "with", "from", "about", "what", "when", "where", "latest"}
    }

    # Fetch only the three strongest results, at the same time. Search snippets
    # from the remaining results still contribute to the overview and sources.
    page_results = results[:3]
    page_texts = {}
    if page_results:
        with ThreadPoolExecutor(max_workers=3) as executor:
            futures = {executor.submit(fetch_page_text, item["url"]): item["url"] for item in page_results}
            for future in as_completed(futures):
                url = futures[future]
                try:
                    page_texts[url] = future.result()
                except Exception:
                    page_texts[url] = ""

    all_sentences = []
    used_source_count = 0
    for result in results[:5]:
        text = page_texts.get(result["url"], "") or result.get("snippet", "")
        if text:
            used_source_count += 1
            sentences = re.split(r"(?<=[.!?])\s+", text)
            for sentence in sentences:
                sentence = sentence.strip()
                if 45 <= len(sentence) <= 420:
                    words = set(re.findall(r"[a-zA-Z0-9']+", sentence.lower()))
                    overlap = len(words & query_terms)
                    if overlap or not query_terms:
                        score = overlap * 3 + min(len(sentence), 240) / 120
                        all_sentences.append((score, sentence, result["title"], result["url"]))

    if not all_sentences:
        return (
            "I found search results, but their previews did not contain enough readable information to create a useful overview. "
            "The sources are listed below.",
            [{"title": item["title"], "url": item["url"]} for item in results[:5]],
        )

    all_sentences.sort(key=lambda item: item[0], reverse=True)
    selected = []
    seen = set()
    used_sources = set()
    for score, sentence, title, url in all_sentences:
        normalised = re.sub(r"[^a-z0-9 ]", "", sentence.lower())
        if normalised in seen or any(normalised[:90] == old[:90] for old in seen):
            continue
        if len(selected) >= 6:
            break
        if url in used_sources and len(used_sources) < min(3, len(results)) and len(selected) < 3:
            continue
        selected.append(sentence)
        seen.add(normalised)
        used_sources.add(url)

    if not selected:
        selected = [item[1] for item in all_sentences[:4]]

    overview = (
        f"## Overview\n\nI searched for **{query}** and used available page text and search previews "
        f"from up to {used_source_count} result(s). Here are the main points:\n\n"
        + "\n".join(f"- {sentence}" for sentence in selected)
        + "\n\n**Note:** This is an automated summary of accessible webpage text and search previews, "
        "not a live AI analysis. Check the source dates and context before relying on the information."
    )
    return overview, [{"title": item["title"], "url": item["url"]} for item in results[:5]]


def render_chat_message(message: dict) -> None:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])
        sources = message.get("results", [])
        if sources:
            with st.expander(f"Sources ({len(sources)})", expanded=False):
                for index, result in enumerate(sources, start=1):
                    st.markdown(f"{index}. [{result['title']}]({result['url']})")


def render_personal_ai_chatbot() -> None:
    """Render VentureIQ's local assistant with optional live web search."""
    st.markdown(
        """
        <div class="hero">
          <div class="eyebrow">VentureIQ business assistant</div>
          <h2 style="margin:.35rem 0 0 0;">Ask VentureIQ</h2>
          <p class="muted" style="margin:.45rem 0 0 0;">
            Get built-in business guidance, or search the web for specific and current questions.
          </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if "ai_messages" not in st.session_state:
        st.session_state.ai_messages = [{
            "role": "assistant",
            "content": (
                "Welcome to VentureIQ! I can help with business ideas, marketing plans, captions and content planning. "
                "Turn on **Search the web** when you want an overview of current or specific information, with source links kept at the bottom."
            ),
        }]

    with st.container(border=True):
        top_left, top_right = st.columns([5, 1])
        with top_left:
            st.markdown("**VentureIQ Assistant · Free Edition**")
            st.caption("Built-in guidance plus optional public web search. No OpenAI key or paid AI API required.")
        with top_right:
            if st.button("Clear chat", key="clear_ai_chat", use_container_width=True):
                st.session_state.ai_messages = [{
                    "role": "assistant",
                    "content": "Chat cleared. What would you like help with?",
                }]
                st.rerun()

        web_search_on = st.toggle(
            "Search the web for my next question",
            value=False,
            key="ventureiq_web_search_toggle",
            help="When enabled, VentureIQ searches public web results and displays source links. Search availability and rate limits depend on external services.",
        )
        if web_search_on:
            st.caption("Web search is on. VentureIQ will try to read the pages and create an overview, with source links tucked underneath.")
        else:
            st.caption("Web search is off. VentureIQ will use its built-in business guidance and templates.")

        for message in st.session_state.ai_messages:
            render_chat_message(message)

        prompt = st.chat_input("Ask VentureIQ a question...", key="ventureiq_chat_input")
        if prompt and not is_signed_in():
            # Keep what they typed while they sign in; it is sent once they are signed in.
            st.session_state.pending_chat_prompt = prompt
        elif not prompt and is_signed_in():
            prompt = st.session_state.pop("pending_chat_prompt", None)
        if prompt:
            if not require_login():
                st.stop()
            st.session_state.ai_messages.append({"role": "user", "content": prompt})
            small_talk = small_talk_reply(prompt)
            if small_talk is not None:
                st.session_state.ai_messages.append({"role": "assistant", "content": small_talk})
            elif web_search_on:
                try:
                    with st.spinner("Searching the web..."):
                        results = ventureiq_web_search(prompt)
                    if results:
                        answer, sources = make_web_overview(prompt, results)
                    else:
                        answer = (
                            "The search service returned no usable results for that question. Try rephrasing it, "
                            "or switch web search off to use VentureIQ's built-in guidance."
                        )
                        sources = []
                    st.session_state.ai_messages.append({"role": "assistant", "content": answer, "results": sources})
                except Exception:
                    st.session_state.ai_messages.append({
                        "role": "assistant",
                        "content": (
                            "I couldn't connect to any of the public search providers just now. They may be "
                            "temporarily unavailable, rate-limited, or unreachable from the app host. "
                            "Wait a little and retry, or check the Streamlit app logs if this keeps happening. "
                            "No paid API key is needed."
                        ),
                    })
            else:
                answer = ventureiq_reply(prompt)
                st.session_state.ai_messages.append({"role": "assistant", "content": answer})
            st.rerun()


# -----------------------------
# Dashboard
# -----------------------------
if page == "Dashboard":
    render_personal_ai_chatbot()
    st.divider()
    st.markdown(
        """
        <div class="hero">
          <div class="eyebrow">Your business workspace</div>
          <h1 style="margin:.35rem 0 0 0;">Build something people will buy.</h1>
          <p class="muted" style="margin:.55rem 0 0 0;">
            Create useful content packs, prepare client work and track your first sales.
          </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    sales_total = sum(float(sale["Amount (AUD)"]) for sale in st.session_state.sales)
    col1, col2, col3 = st.columns(3)
    with col1:
        st.markdown(
            f'<div class="metric-card"><div class="metric-label">Sales recorded</div><div class="metric-value">{len(st.session_state.sales)}</div></div>',
            unsafe_allow_html=True,
        )
    with col2:
        st.markdown(
            f'<div class="metric-card"><div class="metric-label">Recorded revenue</div><div class="metric-value">${sales_total:,.2f}</div></div>',
            unsafe_allow_html=True,
        )
    with col3:
        st.markdown(
            f'<div class="metric-card"><div class="metric-label">Latest starter pack</div><div class="metric-value">{"Ready" if st.session_state.latest_pack else "Not yet"}</div></div>',
            unsafe_allow_html=True,
        )

    st.subheader("Your first launch sequence")
    steps = [
        ("01", "Make a sample", "Create a starter pack for one fictional or family-approved example business."),
        ("02", "Get feedback", "Show the sample to a few trusted potential customers and ask what would make it useful."),
        ("03", "Improve it", "Edit the product based on feedback and check all claims and details."),
    ]
    for number, title, description in steps:
        with st.container(border=True):
            st.markdown(f"**{number} · {title}**")
            st.caption(description)

    st.info(
        "VentureIQ Free Edition is template-powered, not an AI model. "
        "It creates editable starting drafts; review and personalise them before selling or publishing."
    )


# -----------------------------
# Starter pack creator
# -----------------------------
elif page == "Create a Starter Pack":
    st.title("Create a Social Media Starter Pack")
    st.write("Create a polished 30-day content workbook with a PDF, editable calendar and caption bank. No API key required.")
    _pack_notice = st.session_state.pop("_pack_notice_starter", None)
    if _pack_notice:
        st.warning(_pack_notice)
    pack_status_slot = st.container()   # filled in below, after any new pack has been counted

    with st.form("starter_pack_form"):
        c1, c2 = st.columns(2)
        with c1:
            business = st.text_input("Business or brand name", "Bright Bean Cafe", max_chars=80)
            business_type = st.text_input("What does the business do?", "local cafe", max_chars=80)
            audience = st.text_input("Who does it serve?", "people who live or work nearby", max_chars=120)
            platform = st.selectbox("Main platform", ["Instagram", "Facebook", "TikTok", "LinkedIn"])
        with c2:
            offer = st.text_input("What is being promoted?", "coffee, brunch and takeaway", max_chars=150)
            benefit = st.text_input("Main customer benefit", "a convenient place to enjoy good coffee", max_chars=150)
            topic = st.text_input("Main content topic", "choosing a great coffee", max_chars=120)
            cta = st.text_input("Call to action", "Send us a message to find out more.", max_chars=150)
        submitted = st.form_submit_button("Generate starter pack", type="primary", use_container_width=True)

    if submitted:
        if not require_login():
            st.stop()
        business = clean(business, "Your Business")
        business_type = clean(business_type, "small business")
        audience = clean(audience, "your local community")
        offer = clean(offer, "our products and services")
        benefit = clean(benefit, "a useful customer experience")
        topic = clean(topic, "getting started")
        cta = clean(cta, "Get in touch to learn more.")
        pack = {
            "business": business,
            "business_type": business_type,
            "audience": audience,
            "platform": platform,
            "offer": offer,
            "benefit": benefit,
            "topic": topic,
            "cta": cta,
            "calendar": build_calendar(business, business_type, audience, offer, benefit, topic, cta),
            "captions": build_captions(business, business_type, audience, offer, benefit, topic, cta),
            "hooks": build_hooks(business, business_type, audience, offer, topic),
        }
        # Count this pack against the person's free / paid balance (the database decides).
        if consume_pack("starter") == "blocked":
            st.session_state["_pack_notice_starter"] = pack_blocked_notice("starter")
            st.rerun()
        st.session_state.latest_pack = pack

    with pack_status_slot:
        render_pack_status("starter")

    if st.session_state.latest_pack:
        pack = st.session_state.latest_pack
        st.divider()
        st.subheader(f"{pack['business']} — your starter pack")
        st.caption(f"{pack['platform']} · {pack['business_type']} · audience: {pack['audience']}")
        st.success("Your 30-day starter pack is ready. Review and personalise every draft before sharing it with a customer.")
        st.markdown("### 30-day content calendar")
        st.dataframe(pack["calendar"], use_container_width=True, hide_index=True)

        st.markdown("### Caption bank")
        for i, caption in enumerate(pack["captions"], start=1):
            with st.expander(f"{i}. {caption['Caption type']}"):
                st.write(caption["Draft caption"])

        with st.expander("15 post hooks"):
            for hook in pack["hooks"]:
                st.write(f"- {hook}")

        st.markdown("### Download your product")
        pack_pdf = safe_pack_pdf(pack)
        if pack_pdf is None:
            st.warning("The PDF couldn't be built for this pack. The calendar and notes downloads still work. Try shorter answers and create the pack again.")
        elif pdf_changes_text(pack):
            st.info("The PDF can't show emoji or some non-Latin letters, so it leaves those out or simplifies them. The calendar (CSV) and notes keep your exact text.")
        d1, d2, d3 = st.columns(3)
        with d1:
            if pack_pdf is not None:
                st.download_button(
                    "Download polished PDF",
                    data=pack_pdf,
                    file_name="ventureiq_30_day_social_media_starter_pack.pdf",
                    mime="application/pdf",
                    type="primary",
                    use_container_width=True,
                )
            else:
                st.button("Download polished PDF", disabled=True, use_container_width=True)
        with d2:
            st.download_button(
                "Download editable calendar",
                data=csv_bytes(pack["calendar"]),
                file_name="ventureiq_30_day_content_calendar.csv",
                mime="text/csv",
                use_container_width=True,
            )
        with d3:
            st.download_button(
                "Download complete ZIP",
                data=build_pack_zip(pack),
                file_name="ventureiq_social_media_starter_pack.zip",
                mime="application/zip",
                use_container_width=True,
            )
        st.caption("The ZIP includes the designed PDF workbook, editable CSV calendar, Markdown notes and a read-me file.")


# -----------------------------
# Custom Content Pack
# -----------------------------
elif page == "Custom Content Pack":
    st.title("Custom Content Pack")
    st.write("Prepare a starter content plan for a customer. Confirm the scope and price with them before starting paid work.")
    _pack_notice = st.session_state.pop("_pack_notice_custom", None)
    if _pack_notice:
        st.warning(_pack_notice)
    pack_status_slot = st.container()   # filled in below, after any new draft has been counted

    with st.form("client_pack_form"):
        c1, c2 = st.columns(2)
        with c1:
            client_business = st.text_input("Client business name", "Northside Plants")
            client_type = st.text_input("Business type", "independent plant shop")
            client_audience = st.text_input("Target customer", "people who want easy-care indoor plants")
            client_goal = st.selectbox(
                "Main goal",
                ["Increase local awareness", "Promote a product or service", "Explain the business offer", "Encourage enquiries"],
            )
        with c2:
            client_offer = st.text_input("Offer to promote", "indoor plants and beginner plant-care advice")
            client_platforms = st.multiselect(
                "Platforms",
                ["Instagram", "Facebook", "TikTok", "LinkedIn"],
                default=["Instagram", "Facebook"],
            )
            client_tone = st.selectbox("Writing tone", ["Friendly", "Professional", "Playful", "Calm and helpful"])
        client_submit = st.form_submit_button("Create Custom Content Pack", type="primary", use_container_width=True)

    if client_submit:
        if not require_login():
            st.stop()
        draft = build_service_proposal(
            clean(client_business, "Client Business"),
            clean(client_type, "small business"),
            client_goal,
            clean(client_audience, "potential customers"),
            clean(client_offer, "the main offer"),
            client_platforms,
            client_tone,
        )
        # Count this draft against the person's free / paid balance (the database decides).
        if consume_pack("custom") == "blocked":
            st.session_state["_pack_notice_custom"] = pack_blocked_notice("custom")
            st.rerun()
        st.session_state.latest_client_pack = draft

    with pack_status_slot:
        render_pack_status("custom")

    if st.session_state.latest_client_pack:
        st.divider()
        st.subheader("Your Custom Content Pack")
        st.markdown(st.session_state.latest_client_pack)
        st.download_button(
            "Download Custom Content Pack (.md)",
            data=st.session_state.latest_client_pack.encode("utf-8"),
            file_name="ventureiq_custom_content_pack.md",
            mime="text/markdown",
            use_container_width=True,
        )


# -----------------------------
# Product catalogue and pricing
# -----------------------------
elif page == "Products & Pricing":
    st.title("Products & Pricing")
    st.write("These are starting offers to test with real customers. They are not guaranteed market prices.")

    p1, p2, p3 = st.columns(3)
    with p1:
        st.markdown("### Social Media Starter Pack")
        st.markdown(f"## ${STARTER_PACK_PRICE_AUD}")
        st.caption(f"First {FREE_STARTER_PACKS} free per account · then ${STARTER_PACK_PRICE_AUD} AUD per pack")
        st.write("- 30-day content calendar")
        st.write("- 12 caption drafts")
        st.write("- 15 post hooks")
        st.write("- Publishing checklist and tracker")
    with p2:
        st.markdown("### Custom Content Pack")
        st.markdown(f"## ${CUSTOM_PACK_PRICE_AUD}")
        st.caption(f"First {FREE_CUSTOM_PACKS} free per account · then ${CUSTOM_PACK_PRICE_AUD} AUD per pack")
        st.write("- Content plan for one client business")
        st.write("- Two-week schedule of 8 post ideas")
        st.write("- 3 draft caption concepts")
        st.write("- Delivery checklist and scope note")
    with p3:
        st.markdown("### Future VentureIQ Plus")
        st.markdown("## Not launched")
        st.caption("Do not charge for this until it exists")
        st.write("- Shared team projects")
        st.write("- Saved projects")
        st.write("- More planning tools")
        st.write("- Optional AI features later")

    st.markdown("### Download the reusable planner template")
    st.write("This generic version is the downloadable workbook concept. Buyers fill in their own business details and adapt the prompts.")
    blank_pack = build_blank_product_pack()
    b1, b2 = st.columns(2)
    with b1:
        st.download_button(
            "Download blank planner PDF",
            data=build_starter_pack_pdf(blank_pack),
            file_name="ventureiq_blank_30_day_social_media_planner.pdf",
            mime="application/pdf",
            type="primary",
            use_container_width=True,
        )
    with b2:
        st.download_button(
            "Download blank planner ZIP",
            data=build_pack_zip(blank_pack),
            file_name="ventureiq_blank_social_media_planner.zip",
            mime="application/zip",
            use_container_width=True,
        )


# -----------------------------
# Sales tracker
# -----------------------------
elif page == "Sales Tracker":
    st.title("Sales Tracker")
    st.write("Prototype tracker for fictional test entries only. Do not enter real customer details, payment details or sensitive financial records here.")
    # The product is chosen OUTSIDE the form, because a form only refreshes when it is submitted.
    # Out here, changing it refreshes the page, and the amount below fills in with that product's price.
    product = st.selectbox("Product or service", list(SALES_PRODUCTS), key="sales_product")
    with st.form("sales_form"):
        sale_date = st.date_input("Sale date", value=date.today())
        # The key includes the product, so each product gets its own amount box starting at its own price.
        amount = st.number_input(
            "Amount received (AUD)", min_value=0.0, value=SALES_PRODUCTS[product], step=1.0,
            key=f"sales_amount_{product}",
            help="Filled in with the product's price. Change it if the sale was for a different amount.",
        )
        reference = st.text_input("Order reference (optional)", "Example order 001")
        add_sale = st.form_submit_button("Add sale", type="primary", use_container_width=True)

    if add_sale:
        if not require_login():
            st.stop()
        st.session_state.sales.append(
            {
                "Date": sale_date.isoformat(),
                "Product": product,
                "Amount (AUD)": round(float(amount), 2),
                "Reference": reference.strip(),
            }
        )
        st.success("Sale added.")

    if st.session_state.sales:
        total = sum(float(item["Amount (AUD)"]) for item in st.session_state.sales)
        st.metric("Total recorded revenue", f"${total:,.2f} AUD")
        st.dataframe(st.session_state.sales, use_container_width=True, hide_index=True)
        st.download_button(
            "Download sales records (.csv)",
            data=csv_bytes(st.session_state.sales),
            file_name="ventureiq_sales_records.csv",
            mime="text/csv",
            use_container_width=True,
        )
        if st.session_state.get("_ws_status") == "ok":
            st.caption("Your sales are saved to your account while you're signed in. You can also download them as a CSV.")
        else:
            st.caption("Download your records before closing or restarting the app; session entries may be cleared.")
    else:
        st.info("No sales recorded yet. Add a test entry above to try out the tracker.")


elif page == "Privacy Policy":
    render_legal_page("privacy")


elif page == "Terms of Service":
    render_legal_page("terms")


# -----------------------------
# Footer
# -----------------------------
st.divider()
st.caption(
    "VentureIQ Free Edition · Template-assisted planning tools · "
    "No paid AI API required. Review all content before sharing it with customers."
)
st.caption(f"[Terms of Service]({legal_url('terms')}) · [Privacy Policy]({legal_url('privacy')})")

# Save anything that changed during this run, then show the saved / not-saved note.
autosave_workspace()
if save_status_slot is not None:
    _status_text = save_status_text()
    if _status_text:
        save_status_slot.caption(_status_text)
