from pathlib import Path
from time import sleep

import requests
from django.conf import settings
from selenium import webdriver
from selenium.common.exceptions import WebDriverException
from selenium.webdriver.common.by import By
from selenium.webdriver.firefox.options import Options as FirefoxOptions
from selenium.webdriver.firefox.service import Service
from selenium.webdriver.support import expected_conditions
from selenium.webdriver.support.ui import WebDriverWait

from demsausage.util import get_env, get_url_safe_election_name

# Seconds to wait for the map's data to load.
MAP_LOAD_TIMEOUT = 30


def _add_cloudflare_access_cookie(driver: webdriver.Firefox, site_url: str) -> None:
    """
    Let the browser through Cloudflare Access, which guards staging's site (A24, D6).

    Requests the site with the Access service token headers, takes the
    `CF_Authorization` cookie Access sets on that response, and adds it to the
    browser. Redirects aren't followed, so the headers only ever go to the
    site's own URL. Selenium only adds a cookie for the page it's on, so the
    browser first opens `/cdn-cgi/trace`, which Cloudflare serves on the site's
    own hostname.

    Args:
        driver: the browser, before it loads the map.
        site_url: the public site's URL, for example "https://staging.example.org".

    Raises:
        RuntimeError: if the site can't be reached, its response sets no
            `CF_Authorization` cookie, or the browser can't take the cookie.
    """
    try:
        # The headers are passed inline, never kept in a local: Sentry records
        # frame locals, and the client secret must never reach it or the logs.
        response = requests.get(
            site_url,
            headers={
                "CF-Access-Client-Id": settings.CF_ACCESS_CLIENT_ID,
                "CF-Access-Client-Secret": settings.CF_ACCESS_CLIENT_SECRET,
            },
            allow_redirects=False,
            timeout=10,
        )
    except requests.RequestException as err:
        # `from None`: requests' own frames hold the headers.
        raise RuntimeError(
            f"Couldn't reach the site through Cloudflare Access ({type(err).__name__})"
        ) from None

    if "CF_Authorization" not in response.cookies:
        raise RuntimeError(
            "Cloudflare Access set no CF_Authorization cookie "
            f"(HTTP {response.status_code} from {site_url})"
        )

    # The cookie is read inline, never kept in a local, and a browser error is
    # replaced by one without its frames: Selenium's frames hold the cookie.
    try:
        driver.get(f"{site_url}/cdn-cgi/trace")
        driver.add_cookie(
            {
                "name": "CF_Authorization",
                "value": response.cookies["CF_Authorization"],
                "path": "/",
                "secure": True,
            }
        )
    except WebDriverException as err:
        raise RuntimeError(
            f"Couldn't add the Cloudflare Access cookie to the browser ({type(err).__name__})"
        ) from None


def get_map_screenshot(election):
    firefox_options = FirefoxOptions()
    firefox_options.add_argument("--headless")
    # firefox_options.add_argument("--no-sandbox")
    # firefox_options.add_argument("--ignore-certificate-errors")
    firefox_options.add_argument(
        "--kiosk"
    )  # Ensures the window size we set is the actual output size of the screenshot
    # firefox_options.add_argument("--start-fullscreen")
    # firefox_options.add_argument("--start-maximized")
    firefox_options.binary_location = "/usr/lib/firefox-esr/firefox-esr"
    firefox_options.set_preference(
        "general.useragent.override",
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10.15; rv:109.0) Gecko/20100101 Firefox/109.0; Demsausage-Webdriver-Screenshot-Service",
    )

    # Ensure log directory exists (Selenium 4.x will create the log file)
    Path("/app/logs/webdriver/").mkdir(parents=True, exist_ok=True)

    # Use system-installed geckodriver (installed in Dockerfile for correct architecture)
    # Note: Selenium 4.x uses 'log_output' parameter instead of 'log_path'
    driver = webdriver.Firefox(
        service=Service(
            "/usr/local/bin/geckodriver",
            log_output="/app/logs/webdriver/geckodriver.log",
        ),
        options=firefox_options,
    )

    try:
        # driver.maximize_window()

        # https://typito.com/blog/video-resolutions/
        # driver.set_window_size(2560, 1440)
        # driver.set_window_size(1920, 1080)
        driver.set_window_size(1200, 630)

        # Set only on staging, whose site is behind Cloudflare Access (D6).
        site_url = get_env("PUBLIC_SITE_URL")
        if settings.CF_ACCESS_CLIENT_ID and settings.CF_ACCESS_CLIENT_SECRET:
            _add_cloudflare_access_cookie(driver, site_url)

        driver.get(f"{site_url}/{get_url_safe_election_name(election.name)}?embed=1")

        # The site adds `map-loaded` only once the map's data has loaded, so a
        # page showing an error never becomes the map image: this raises, the
        # last good image stays and the job is retried.
        WebDriverWait(driver, MAP_LOAD_TIMEOUT).until(
            expected_conditions.presence_of_element_located(
                (By.CSS_SELECTOR, "div.map-loaded")
            ),
            message=f"The map for {election.name} didn't load",
        )

        # Give the icons and basemap tiles time to draw
        sleep(8)

        # driver.save_screenshot('screenie.png')
        image = driver.get_full_page_screenshot_as_png()

        driver.quit()

        return image

    except Exception as e:
        # In case of exceptions, ensure the browser process (e.g. firefox-esr) dies and doesn't just hang around
        # https://stackoverflow.com/questions/15067107/difference-between-webdriver-dispose-close-and-quit
        # https://stackoverflow.com/questions/54241243/how-to-kill-the-webdriver-instance-keeping-the-web-browser-open
        driver.quit()
        raise e

    # For targeting particular elements
    # https://www.lambdatest.com/blog/python-selenium-screenshots/
    # driver.implicitly_wait(10)

    # General docs
    # https://www.selenium.dev/documentation/webdriver/getting_started/first_script/
    # https://sites.google.com/chromium.org/driver/getting-started
