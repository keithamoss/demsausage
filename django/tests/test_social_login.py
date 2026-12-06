"""Admin login through Google and Microsoft (A19), run through the real pipeline."""

import pytest
from django.contrib.auth.models import User
from django.test import RequestFactory
from social_core.exceptions import (
    AuthAlreadyAssociated,
    AuthForbidden,
    AuthMissingParameter,
)
from social_django.models import UserSocialAuth
from social_django.utils import load_backend, load_strategy

from demsausage.app.models import AllowedUsers

ADMIN_EMAIL = "admin@example.com"
TENANT = "11111111-1111-1111-1111-111111111111"
OTHER_TENANT = "22222222-2222-2222-2222-222222222222"
ACCOUNT = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
OTHER_ACCOUNT = "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb"


def login(backend_name: str, response: dict, user: User | None = None) -> User | None:
    """Run a login response through the configured pipeline; return the user."""
    request = RequestFactory().get("/")
    request.session = {}
    strategy = load_strategy(request)
    backend = load_backend(strategy, backend_name, redirect_uri=None)
    return backend.authenticate(
        request,
        backend=backend,
        strategy=strategy,
        response=dict(response),
        user=user,
    )


def microsoft(tid=TENANT, oid=ACCOUNT, email=ADMIN_EMAIL, verified=True) -> dict:
    claims = {"tid": tid, "oid": oid, "email": email, "name": "Test Admin"}
    if verified:
        claims["xms_edov"] = True
    return claims


def google(email=ADMIN_EMAIL, verified=True) -> dict:
    return {
        "sub": "1234567890",
        "email": email,
        "email_verified": verified,
        "name": "Test Admin",
        "picture": "https://example.com/avatar.png",
    }


@pytest.fixture
def allowed(db):
    AllowedUsers.objects.create(email=ADMIN_EMAIL)


@pytest.fixture
def admin(allowed):
    return User.objects.create_user(username="admin", email=ADMIN_EMAIL)


@pytest.fixture
def legacy_microsoft_admin(admin):
    """An admin whose Microsoft login was stored with the email as its id."""
    UserSocialAuth.objects.create(
        user=admin, provider="azuread-oauth2", uid=ADMIN_EMAIL
    )
    return admin


def test_existing_microsoft_admin_signs_in_and_is_moved_to_the_stable_id(
    legacy_microsoft_admin,
):
    assert login("azuread-oauth2", microsoft()) == legacy_microsoft_admin

    social = UserSocialAuth.objects.get(provider="azuread-oauth2")
    assert social.uid == f"{TENANT}:{ACCOUNT}"
    assert social.user == legacy_microsoft_admin

    # The next login matches on the stable id.
    assert login("azuread-oauth2", microsoft()) == legacy_microsoft_admin


def test_microsoft_admin_still_signs_in_after_changing_email(legacy_microsoft_admin):
    login("azuread-oauth2", microsoft())

    user = login("azuread-oauth2", microsoft(email="renamed@example.com"))

    assert user == legacy_microsoft_admin


@pytest.mark.parametrize(
    ("tid", "oid"), [(OTHER_TENANT, ACCOUNT), (TENANT, OTHER_ACCOUNT)]
)
def test_different_account_id_with_same_email_gets_a_new_account_not_the_admin(
    legacy_microsoft_admin, tid, oid
):
    login("azuread-oauth2", microsoft())

    user = login("azuread-oauth2", microsoft(tid=tid, oid=oid))

    assert user != legacy_microsoft_admin
    assert UserSocialAuth.objects.get(uid=f"{TENANT}:{ACCOUNT}").user == (
        legacy_microsoft_admin
    )


def test_signed_in_user_cannot_take_over_another_users_old_microsoft_login(
    legacy_microsoft_admin,
):
    other = User.objects.create_user(username="other", email="other@example.com")

    with pytest.raises(AuthAlreadyAssociated):
        login("azuread-oauth2", microsoft(oid=OTHER_ACCOUNT), user=other)

    assert UserSocialAuth.objects.get(provider="azuread-oauth2").uid == ADMIN_EMAIL


def test_unverified_microsoft_email_neither_moves_nor_matches_the_old_login(
    legacy_microsoft_admin,
):
    user = login("azuread-oauth2", microsoft(oid=OTHER_ACCOUNT, verified=False))

    assert user is None
    assert UserSocialAuth.objects.get(provider="azuread-oauth2").uid == ADMIN_EMAIL


def test_new_microsoft_login_needs_a_verified_allowed_email(allowed):
    assert login("azuread-oauth2", microsoft(verified=False)) is None
    assert login("azuread-oauth2", microsoft(email="other@example.com")) is None

    user = login("azuread-oauth2", microsoft())

    assert user.email == ADMIN_EMAIL
    assert UserSocialAuth.objects.get(user=user).uid == f"{TENANT}:{ACCOUNT}"


def test_microsoft_login_without_account_ids_is_refused(allowed):
    with pytest.raises(AuthMissingParameter):
        login("azuread-oauth2", microsoft(oid=None))


def test_existing_google_admin_still_signs_in(admin):
    UserSocialAuth.objects.create(user=admin, provider="google-oauth2", uid=ADMIN_EMAIL)

    assert login("google-oauth2", google()) == admin


def test_new_google_login_with_allowed_email_creates_the_admin(allowed):
    user = login("google-oauth2", google())

    assert user.email == ADMIN_EMAIL
    assert UserSocialAuth.objects.get(user=user).uid == ADMIN_EMAIL


def test_google_login_with_unverified_email_is_refused(admin):
    UserSocialAuth.objects.create(user=admin, provider="google-oauth2", uid=ADMIN_EMAIL)

    with pytest.raises(AuthForbidden):
        login("google-oauth2", google(verified=False))
