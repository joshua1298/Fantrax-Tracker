import os
import pickle
import time

import streamlit as st
from requests import Session
from selenium import webdriver
from selenium.webdriver import Keys
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions
from selenium.webdriver.support.ui import WebDriverWait
from webdriver_manager.chrome import ChromeDriverManager

from fantraxapi import League, NotLoggedIn, api
from fantraxapi.api import Method

COOKIE_FILEPATH = "fantraxloggedin.cookie"
_PATCHED = False

old_request = api.request


def _get_secret(key: str) -> str:
    if key in st.secrets:
        return str(st.secrets[key])
    value = os.getenv(key)
    if value:
        return value
    raise RuntimeError(f"Missing '{key}' in st.secrets or environment variables.")


def _add_cookie_to_session(session: Session, ignore_cookie: bool = False) -> None:
    if not ignore_cookie and os.path.exists(COOKIE_FILEPATH):
        with open(COOKIE_FILEPATH, "rb") as f:
            for cookie in pickle.load(f):
                session.cookies.set(cookie["name"], cookie["value"])
        return

    username = _get_secret("FANTRAX_USERNAME")
    password = _get_secret("FANTRAX_PASSWORD")

    service = Service(ChromeDriverManager().install())
    options = Options()
    options.binary_location=r"C:\Users\jstev\AppData\Local\BraveSoftware\Brave-Browser\Application\brave.exe"
    options.add_argument("--headless")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--window-size=1920,1600")
    options.add_argument(
        "user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    )

    with webdriver.Chrome(service=service, options=options) as driver:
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
        with open(COOKIE_FILEPATH, "wb") as cookie_file:
            pickle.dump(cookies, cookie_file)

        for cookie in cookies:
            session.cookies.set(cookie["name"], cookie["value"])


def _new_request(league: "League", methods: list[Method] | Method) -> dict:
    try:
        if not league.logged_in:
            _add_cookie_to_session(league.session)
        return old_request(league, methods)
    except NotLoggedIn:
        _add_cookie_to_session(league.session, ignore_cookie=True)
        return _new_request(league, methods)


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