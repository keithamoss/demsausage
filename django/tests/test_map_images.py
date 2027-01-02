"""
A24: map images through the sink.

The screenshot job writes the image, with Selenium mocked out; the publish keeps
the current copy on the primary election.
"""

from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

import pytest
from django.contrib.auth.models import User
from django.core.management import call_command
from rest_framework.test import APIRequestFactory, force_authenticate
from selenium.common.exceptions import NoSuchElementException, TimeoutException

from demsausage.app import webdriver
from demsausage.app.models import Elections
from demsausage.app.sausage.elections import get_default_election
from demsausage.app.sausage.publishing import (
    LocalFolderSink,
    publish_election,
    publish_map_screenshot,
)
from demsausage.app.views import election_views
from demsausage.app.views.election_views import ElectionsViewSet
from demsausage.rq.jobs import task_generate_election_map_screenshot

pytestmark = pytest.mark.django_db(transaction=True)

# synthetic_small: 1 is the open NSW election (primary), 2 a past federal
# election, 3 a hidden VIC election.
NSW, FEDERAL, HIDDEN = 1, 2, 3
NOW = datetime(2027, 1, 16, 9, 30, 12, tzinfo=timezone.utc)
CURRENT = "api/0.1/current_map_image.png"


@pytest.fixture
def synthetic_small():
    call_command("loaddata", "synthetic_small", verbosity=0)


@pytest.fixture
def sink(tmp_path):
    return LocalFolderSink(str(tmp_path))


@pytest.fixture
def screenshot():
    with patch("demsausage.app.sausage.publishing.get_map_screenshot") as mock:
        yield mock


@pytest.fixture
def discord():
    with patch(
        "demsausage.app.sausage.publishing.send_discord_webhook_message"
    ) as mock:
        yield mock


def image_key(election_id):
    return f"api/0.1/map_image/{election_id}.png"


def publish(election_id, sink):
    Elections.objects.filter(id=election_id).update(data_version=5)
    return publish_election(election_id, sink=sink, now=NOW)


def test_a_new_election_has_no_image_until_its_screenshot(
    synthetic_small, sink, screenshot
):
    federal = Elections.objects.get(id=FEDERAL)
    election = Elections.objects.create(
        name="Synthetic By-election 2027",
        short_name="synthetic_by_2027",
        geom=federal.geom,
        election_day=federal.election_day,
        jurisdiction=federal.jurisdiction,
    )

    publish(election.id, sink)
    assert sink.get(image_key(election.id)) is None

    screenshot.return_value = b"png"
    publish_map_screenshot(election.id, sink=sink)
    assert sink.get(image_key(election.id)) == b"png"


def test_a_new_primary_without_an_image_keeps_the_last_current_image(
    synthetic_small, sink
):
    sink.put(CURRENT, b"last primary", "image/png", "")

    publish(NSW, sink)

    assert sink.get(CURRENT) == b"last primary"


def test_pruning_failure_still_queues_the_screenshot(synthetic_small, sink):
    with (
        patch(
            "demsausage.app.sausage.publishing.task_generate_election_map_screenshot"
        ) as task,
        patch(
            "demsausage.app.sausage.publishing._prune_superseded_versions",
            side_effect=OSError("prune failed"),
        ),
        pytest.raises(OSError),
    ):
        publish(NSW, sink)

    task.delay.assert_called_once_with(election_id=NSW)


def test_publish_keeps_a_rendered_image(synthetic_small, sink):
    sink.put(image_key(FEDERAL), b"rendered", "image/png", "")

    publish(FEDERAL, sink)

    assert sink.get(image_key(FEDERAL)) == b"rendered"


def test_publish_queues_the_screenshot_for_public_elections_only(synthetic_small, sink):
    with patch(
        "demsausage.app.sausage.publishing.task_generate_election_map_screenshot"
    ) as task:
        publish(NSW, sink)
        publish(HIDDEN, sink)

    task.delay.assert_called_once_with(election_id=NSW)


def test_current_copy_follows_the_primary_election(synthetic_small, sink):
    sink.put(image_key(NSW), b"nsw", "image/png", "")
    sink.put(image_key(FEDERAL), b"federal", "image/png", "")

    publish(NSW, sink)
    assert sink.get(CURRENT) == b"nsw"

    # set_primary saves the new primary, whose post_save queues its publish.
    request = APIRequestFactory().post(f"/api/0.1/elections/{FEDERAL}/set_primary/")
    force_authenticate(request, user=User.objects.create(username="admin"))
    ElectionsViewSet.as_view({"post": "set_primary"})(request, pk=FEDERAL)
    publish(FEDERAL, sink)

    assert sink.get(CURRENT) == b"federal"


def test_screenshot_writes_the_image_and_current_copy(
    synthetic_small, sink, screenshot
):
    screenshot.return_value = b"png"
    Elections.objects.filter(id=NSW).update(map_image_failures=2)

    publish_map_screenshot(NSW, sink=sink)

    assert sink.get(image_key(NSW)) == b"png"
    assert sink.get(CURRENT) == b"png"
    election = Elections.objects.get(id=NSW)
    assert election.map_image_key == image_key(NSW)
    assert election.map_image_failures == 0


def test_screenshot_of_another_election_leaves_the_current_copy(
    synthetic_small, sink, screenshot
):
    screenshot.return_value = b"png"
    sink.put(CURRENT, b"nsw", "image/png", "")

    publish_map_screenshot(FEDERAL, sink=sink)

    assert sink.get(image_key(FEDERAL)) == b"png"
    assert sink.get(CURRENT) == b"nsw"


def test_screenshot_does_not_overwrite_a_new_primarys_current_copy(
    synthetic_small, sink, screenshot
):
    sink.put(CURRENT, b"federal", "image/png", "")

    def primary_changes_during_render(election):
        Elections.objects.filter(id=NSW).update(is_primary=False)
        Elections.objects.filter(id=FEDERAL).update(is_primary=True)
        return b"nsw"

    screenshot.side_effect = primary_changes_during_render
    publish_map_screenshot(NSW, sink=sink)

    assert sink.get(CURRENT) == b"federal"


def test_three_failed_renders_post_one_discord_message(
    synthetic_small, sink, screenshot, discord
):
    sink.put(image_key(NSW), b"last good", "image/png", "")
    screenshot.side_effect = RuntimeError("render failed")

    for _ in range(4):
        with pytest.raises(RuntimeError):
            publish_map_screenshot(NSW, sink=sink)

    discord.assert_called_once()
    assert sink.get(image_key(NSW)) == b"last good"
    assert Elections.objects.get(id=NSW).map_image_failures == 4

    screenshot.side_effect = None
    screenshot.return_value = b"png"
    publish_map_screenshot(NSW, sink=sink)
    assert Elections.objects.get(id=NSW).map_image_failures == 0


def test_screenshot_skips_hidden_elections(synthetic_small, sink, screenshot):
    publish_map_screenshot(HIDDEN, sink=sink)

    screenshot.assert_not_called()
    assert sink.get(image_key(HIDDEN)) is None


def test_screenshot_does_not_restore_an_election_hidden_during_render(
    synthetic_small, sink, screenshot
):
    """A13: the hide's deletes can run on the other worker mid-render."""

    def hidden_during_render(election):
        Elections.objects.filter(id=NSW).update(is_hidden=True)
        sink.delete(image_key(NSW))
        sink.delete(CURRENT)
        return b"png"

    screenshot.side_effect = hidden_during_render
    publish_map_screenshot(NSW, sink=sink)

    assert sink.get(image_key(NSW)) is None
    assert sink.get(CURRENT) is None


def test_failed_write_still_removes_an_election_hidden_during_render(
    synthetic_small, sink, screenshot
):
    """A13: the election image is written, then the current copy's write fails."""

    def hidden_during_render(election):
        Elections.objects.filter(id=NSW).update(is_hidden=True)
        sink.delete(image_key(NSW))
        return b"png"

    screenshot.side_effect = hidden_during_render
    put = sink.put

    def fail_current(key, *args):
        if key == CURRENT:
            raise OSError("synthetic upload failure")
        put(key, *args)

    with (
        patch.object(sink, "put", side_effect=fail_current),
        pytest.raises(OSError),
    ):
        publish_map_screenshot(NSW, sink=sink)

    assert sink.get(image_key(NSW)) is None


def test_hidden_screenshot_leaves_a_new_primarys_current_copy(
    synthetic_small, sink, screenshot
):
    """A13: hidden and replaced as primary just after writing the current copy."""
    screenshot.return_value = b"nsw"
    put = sink.put

    def put_then_switch(key, *args):
        put(key, *args)
        if key == CURRENT:
            Elections.objects.filter(id=NSW).update(is_hidden=True, is_primary=False)
            Elections.objects.filter(id=FEDERAL).update(is_primary=True)
            put(CURRENT, b"federal", "image/png", "")

    with patch.object(sink, "put", side_effect=put_then_switch):
        publish_map_screenshot(NSW, sink=sink)

    assert sink.get(image_key(NSW)) is None
    assert sink.get(CURRENT) == b"federal"


def test_screenshot_job_writes_through_the_sink_when_on(settings):
    settings.PUBLISH_TO_SINK = True
    with (
        patch("demsausage.rq.jobs.log_task_debug_info"),
        patch(
            "demsausage.app.sausage.publishing.publish_map_screenshot"
        ) as publish_screenshot,
    ):
        task_generate_election_map_screenshot(NSW)

    publish_screenshot.assert_called_once_with(NSW)


def test_no_primary_election_does_not_raise(synthetic_small):
    Elections.objects.update(is_primary=False)

    assert get_default_election() is None


@pytest.mark.parametrize(
    ("view_class", "method"),
    [
        (election_views.ElectionMapStaticImageCurrentDefaultElectionViewSet, "get"),
        (election_views.ElectionMapStaticImageViewSet, "list"),
    ],
)
def test_map_views_serve_the_default_image_with_no_primary_election(
    synthetic_small, view_class, method
):
    Elections.objects.update(is_primary=False)
    with (
        patch.object(election_views, "task_generate_election_map_screenshot") as task,
        patch.object(
            election_views, "_default_map_image_response", return_value="image"
        ),
    ):
        assert getattr(view_class(), method)(None) == "image"

    task.delay.assert_not_called()


@pytest.mark.parametrize(
    ("view_class", "method", "args"),
    [
        (election_views.ElectionMapStaticImageCurrentDefaultElectionViewSet, "get", ()),
        (election_views.ElectionMapStaticImageViewSet, "list", ()),
        (election_views.ElectionMapStaticImageViewSet, "retrieve", (NSW,)),
    ],
)
def test_map_views_queue_no_render_when_publishing_to_the_sink(
    synthetic_small, settings, view_class, method, args
):
    """A24: the publisher renders the images, so a miss mustn't queue one."""
    settings.PUBLISH_TO_SINK = True
    with (
        patch.object(election_views, "task_generate_election_map_screenshot") as task,
        patch.object(
            election_views, "_default_map_image_response", return_value="image"
        ),
    ):
        assert getattr(view_class(), method)(None, *args) == "image"

    task.delay.assert_not_called()


def test_access_cookie_is_added_to_the_browser(settings):
    settings.CF_ACCESS_CLIENT_ID = "client-id"
    settings.CF_ACCESS_CLIENT_SECRET = "client-secret"
    driver = MagicMock()
    response = webdriver.requests.Response()
    response.status_code = 200
    response.cookies.set("CF_Authorization", "token")

    with patch.object(webdriver.requests, "get", return_value=response) as get:
        webdriver._add_cloudflare_access_cookie(driver, "https://site.example")

    assert get.call_args.kwargs["headers"] == {
        "CF-Access-Client-Id": "client-id",
        "CF-Access-Client-Secret": "client-secret",
    }
    # The headers must never follow a redirect to another host.
    assert get.call_args.kwargs["allow_redirects"] is False
    driver.get.assert_called_once_with("https://site.example/cdn-cgi/trace")
    assert driver.add_cookie.call_args.args[0]["value"] == "token"


def test_access_response_without_the_cookie_fails_clearly(settings):
    settings.CF_ACCESS_CLIENT_ID = "client-id"
    settings.CF_ACCESS_CLIENT_SECRET = "client-secret"
    driver = MagicMock()
    redirect = webdriver.requests.Response()
    redirect.status_code = 302
    redirect.headers["Location"] = "https://login.example/"

    with patch.object(webdriver.requests, "get", return_value=redirect):
        with pytest.raises(RuntimeError, match="no CF_Authorization cookie.*HTTP 302"):
            webdriver._add_cloudflare_access_cookie(driver, "https://site.example")

    driver.add_cookie.assert_not_called()


def test_browser_failure_does_not_keep_the_access_cookie(settings):
    settings.CF_ACCESS_CLIENT_ID = "client-id"
    settings.CF_ACCESS_CLIENT_SECRET = "client-secret"
    response = webdriver.requests.Response()
    response.status_code = 200
    response.cookies.set("CF_Authorization", "synthetic-cookie")
    driver = MagicMock()
    driver.add_cookie.side_effect = webdriver.WebDriverException("synthetic-cookie")

    with patch.object(webdriver.requests, "get", return_value=response):
        with pytest.raises(RuntimeError) as raised:
            webdriver._add_cloudflare_access_cookie(driver, "https://site.example")

    # Sentry records the frames' locals and skips a suppressed context.
    assert raised.value.__suppress_context__
    frame = raised.value.__traceback__.tb_next.tb_frame
    assert "synthetic-cookie" not in repr(frame.f_locals)


def test_access_failure_does_not_reveal_the_secret(settings):
    settings.CF_ACCESS_CLIENT_ID = "client-id"
    settings.CF_ACCESS_CLIENT_SECRET = "client-secret"

    with patch.object(
        webdriver.requests,
        "get",
        side_effect=webdriver.requests.ConnectionError("client-secret"),
    ):
        with pytest.raises(RuntimeError) as raised:
            webdriver._add_cloudflare_access_cookie(MagicMock(), "https://site.example")

    assert "client-secret" not in str(raised.value)
    assert raised.value.__suppress_context__


@pytest.fixture
def browser(monkeypatch):
    """A fake Firefox, so the test covers what we do with the page it shows."""
    monkeypatch.setattr(webdriver, "MAP_LOAD_TIMEOUT", 0.01)
    monkeypatch.setenv("PUBLIC_SITE_URL", "https://site.example")
    with (
        patch.object(webdriver.webdriver, "Firefox") as firefox,
        patch.object(webdriver, "Service"),
        patch.object(webdriver, "Path"),
        patch.object(webdriver, "sleep"),
    ):
        firefox.return_value.get_full_page_screenshot_as_png.return_value = b"png"
        yield firefox.return_value


def test_screenshot_is_taken_once_the_map_has_loaded(browser):
    election = Elections(name="NSW Election 2027")

    assert webdriver.get_map_screenshot(election) == b"png"
    assert browser.find_element.call_args.args == ("css selector", "div.map-loaded")


def test_a_map_that_does_not_load_keeps_the_last_good_image(
    synthetic_small, sink, browser
):
    """The site shows an error message then, which must never become the image."""
    sink.put(image_key(NSW), b"last good", "image/png", "")
    browser.find_element.side_effect = NoSuchElementException()

    with pytest.raises(TimeoutException, match="didn't load"):
        publish_map_screenshot(NSW, sink=sink)

    browser.get_full_page_screenshot_as_png.assert_not_called()
    browser.quit.assert_called_once()
    assert sink.get(image_key(NSW)) == b"last good"
    assert Elections.objects.get(id=NSW).map_image_failures == 1
