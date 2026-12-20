import json
import os
import shutil
import sys
import time

import streamlit as st
from fantraxapi import League, NotLoggedIn, api
from fantraxapi.api import Method
from requests import Session
from selenium import webdriver
from selenium.webdriver import Keys
from selenium.webdriver.chrome.options import Options as ChromeOptions
from selenium.webdriver.chrome.service import Service as ChromeService
from selenium.webdriver.common.by import By
from selenium.webdriver.edge.options import Options as EdgeOptions
from selenium.webdriver.edge.service import Service as EdgeService
from selenium.webdriver.support import expected_conditions
from selenium.webdriver.support.ui import WebDriverWait
from webdriver_manager.chrome import ChromeDriverManager
from webdriver_manager.microsoft import EdgeChromiumDriverManager

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
COOKIE_FILEPATH = os.path.join(BASE_DIR, "fantraxloggedin.cookie")
_PATCHED = False

old_request = api.request


def _get_secret(key: str) -> str:
    if key in st.secrets:
        return str(st.secrets[key])
    value = os.getenv(key)
    if value:
        return value
    raise RuntimeError(f"Missing '{key}' in st.secrets or environment variables.")


def _load_cookies_from_secrets() -> list[dict] | None:
    raw = st.secrets.get("FANTRAX_COOKIES_JSON") or os.getenv("FANTRAX_COOKIES_JSON")
    if not raw:
        return None
    data = json.loads(raw) if isinstance(raw, str) else raw
    return data if isinstance(data, list) else None


def _browser_login_allowed() -> bool:
    return os.getenv("ALLOW_BROWSER_LOGIN") == "1"


def _find_browser_candidates() -> list[tuple[str, str]]:
    """Returns ordered (browser_kind, exe_path) candidates for installed browsers."""
    override = os.getenv("FANTRAX_BROWSER_PATH")
    if override and os.path.exists(override):
        lower = override.lower()
        kind = "edge" if "edge" in lower else "chrome"
        return [(kind, override)]

    candidates: list[tuple[str, str]] = []
    seen: set[str] = set()

    def add(kind: str, path: str | None) -> None:
        if not path:
            return
        norm = os.path.normpath(path)
        if norm not in seen and os.path.exists(norm):
            seen.add(norm)
            candidates.append((kind, norm))

    if sys.platform.startswith("win"):
        local = os.environ.get("LOCALAPPDATA", "")
        prog = os.environ.get("PROGRAMFILES", r"C:\Program Files")
        prog_x86 = os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)")

        for cmd in ("chrome", "google-chrome"):
            add("chrome", shutil.which(cmd))
        add("chrome", os.path.join(prog, r"Google\Chrome\Application\chrome.exe"))
        add("chrome", os.path.join(prog_x86, r"Google\Chrome\Application\chrome.exe"))
        add("chrome", os.path.join(local, r"Google\Chrome\Application\chrome.exe"))

        for cmd in ("msedge",):
            add("edge", shutil.which(cmd))
        add("edge", os.path.join(prog_x86, r"Microsoft\Edge\Application\msedge.exe"))
        add("edge", os.path.join(prog, r"Microsoft\Edge\Application\msedge.exe"))

        add("chrome", shutil.which("brave"))
        add("chrome", os.path.join(local, r"BraveSoftware\Brave-Browser\Application\brave.exe"))
        add("chrome", os.path.join(prog, r"BraveSoftware\Brave-Browser\Application\brave.exe"))
    else:
        for cmd in ("google-chrome", "chromium", "chromium-browser"):
            add("chrome", shutil.which(cmd))
        for cmd in ("microsoft-edge", "microsoft-edge-stable"):
            add("edge", shutil.which(cmd))
        add("chrome", shutil.which("brave-browser"))

    return candidates


def _build_driver(kind: str, binary_path: str):
    if kind == "edge":
        options = EdgeOptions()
        options.binary_location = binary_path
        options.add_argument("--headless=new")
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-dev-shm-usage")
        options.add_argument("--window-size=1920,1600")
        service = EdgeService(EdgeChromiumDriverManager().install())
        return webdriver.Edge(service=service, options=options)

    options = ChromeOptions()
    options.binary_location = binary_path
    options.add_argument("--headless=new")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--window-size=1920,1600")
    options.add_argument(
        "user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    )
    service = ChromeService(ChromeDriverManager().install())
    return webdriver.Chrome(service=service, options=options)


def _login_with_browser_fallback() -> list[dict]:
    username = _get_secret("FANTRAX_USERNAME")
    password = _get_secret("FANTRAX_PASSWORD")
    candidates = _find_browser_candidates()

    if not candidates:
        raise RuntimeError(
            "No supported browser (Chrome, Edge, or Brave) found. "
            "Set FANTRAX_BROWSER_PATH to override."
        )

    last_error: Exception | None = None
    for kind, exe_path in candidates:
        try:
            with _build_driver(kind, exe_path) as driver:
                driver.get("https://www.fantrax.com/login")
                wait = WebDriverWait(driver, 15)

                username_box = wait.until(
                    expected_conditions.presence_of_element_located(
                        (By.XPATH, "//input[@formcontrolname='email']")
                    )
                )
                username_box.clear()
                username_box.send_keys(username)

                password_box = wait.until(
                    expected_conditions.presence_of_element_located(
                        (By.XPATH, "//input[@formcontrolname='password']")
                    )
                )
                password_box.clear()
                password_box.send_keys(password)
                password_box.send_keys(Keys.ENTER)

                time.sleep(5)
                cookies = driver.get_cookies()
                if cookies:
                    return cookies
        except Exception as exc:
            last_error = exc
            print(f"[AUTH] {kind} ({exe_path}) failed: {exc}", flush=True)

    raise RuntimeError(f"Fantrax browser login failed across all detected browsers: {last_error}")


def _apply_cookies(session: Session, cookies: list[dict]) -> None:
    for cookie in cookies:
        kwargs = {}
        if cookie.get("domain"):
            kwargs["domain"] = cookie["domain"]
        if cookie.get("path"):
            kwargs["path"] = cookie["path"]
        session.cookies.set(cookie["name"], cookie["value"], **kwargs)


def _add_cookie_to_session(session: Session, allow_browser_fallback: bool = True) -> None:
    cookies = _load_cookies_from_secrets()
    if cookies:
        _apply_cookies(session, cookies)
        return

    if not allow_browser_fallback or not _browser_login_allowed():
        raise RuntimeError(
            "Fantrax session cookies are missing or expired. "
            "Refresh FANTRAX_COOKIES_JSON in Streamlit Secrets."
        )

    cookies = _login_with_browser_fallback()
    if os.getenv("SAVE_LOCAL_COOKIE") == "1":
        with open(COOKIE_FILEPATH, "w", encoding="utf-8") as cookie_file:
            json.dump(cookies, cookie_file)

    _apply_cookies(session, cookies)


def _new_request(league: "League", methods: list[Method] | Method, retried: bool = False) -> dict:
    try:
        if not league.logged_in:
            _add_cookie_to_session(league.session, allow_browser_fallback=not retried)
        return old_request(league, methods)
    except NotLoggedIn as exc:
        if retried or not _browser_login_allowed():
            raise RuntimeError(
                "Fantrax rejected the session cookie (NotLoggedIn). "
                "Refresh FANTRAX_COOKIES_JSON in Streamlit Secrets."
            ) from exc
        _add_cookie_to_session(league.session, allow_browser_fallback=True)
        return _new_request(league, methods, retried=True)


def enable_fantrax_auth() -> None:
    global _PATCHED
    if not _PATCHED:
        api.request = _new_request
        _PATCHED = True


@st.cache_resource(show_spinner="Logging into Fantrax...")
def get_league(league_id: str | None = None) -> League:
    enable_fantrax_auth()
    resolved_id = league_id or _get_secret("FANTRAX_LEAGUE_ID")
    league = League(resolved_id)
    return league