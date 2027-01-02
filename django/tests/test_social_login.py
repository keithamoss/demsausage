"""Admin login with Google, through the real login URLs. Only Google's replies are faked."""

from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

import pytest
from django.contrib.auth.models import User
from django.test import Client
from social_django.models import UserSocialAuth

from demsausage.app.models import AllowedUsers

ADMIN_EMAIL = "admin@example.com"
GOOGLE = "social_core.backends.google.GoogleOAuth2"


def login(email=ADMIN_EMAIL, **claims) -> User | None:
    """Sign in with Google as `email`; return who ends up signed in, if anyone."""
    account = {
        "sub": "1234567890",
        "email": email,
        "email_verified": True,
        "name": "Test Admin",
        "picture": "https://example.com/avatar.png",
        **claims,
    }
    client = Client()
    to_google = client.get("/api/login/google-oauth2/", secure=True)
    state = parse_qs(urlparse(to_google["Location"]).query)["state"][0]

    with (
        patch(f"{GOOGLE}.request_access_token", return_value={"access_token": "x"}),
        patch(f"{GOOGLE}.user_data", return_value=account),
    ):
        response = client.get(
            "/api/complete/google-oauth2/",
            {"state": state, "code": "x"},
            secure=True,
        )

    # Signed in or not, they go back to the site rather than an error page.
    assert response.status_code == 302
    return User.objects.filter(pk=client.session.get("_auth_user_id")).first()


@pytest.fixture
def allowed(db):
    AllowedUsers.objects.create(email=ADMIN_EMAIL)


@pytest.fixture
def admin(allowed):
    """An admin who has signed in before."""
    user = User.objects.create_user(username="admin", email=ADMIN_EMAIL)
    UserSocialAuth.objects.create(user=user, provider="google-oauth2", uid=ADMIN_EMAIL)
    return user


def test_existing_admin_signs_in(admin):
    assert login() == admin


def test_first_login_with_an_allowed_email_creates_the_admin(allowed):
    user = login()

    assert user.email == ADMIN_EMAIL
    assert UserSocialAuth.objects.get(user=user).uid == ADMIN_EMAIL


def test_email_not_on_the_allowlist_is_refused(allowed):
    assert login(email="other@example.com") is None
    assert not User.objects.exists()


@pytest.mark.parametrize("verified", [False, None])
def test_unverified_email_is_refused_for_an_existing_admin(admin, verified):
    assert login(email_verified=verified) is None


def test_unverified_email_is_refused_for_a_first_login(allowed):
    assert login(email_verified=False) is None
    assert not User.objects.exists()


def test_microsoft_login_is_gone(db):
    for step in ("login", "complete"):
        response = Client().get(f"/api/{step}/azuread-oauth2/", secure=True)
        assert response.status_code == 404
