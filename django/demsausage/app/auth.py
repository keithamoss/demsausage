from social_core.exceptions import (
    AuthAlreadyAssociated,
    AuthForbidden,
    AuthMissingParameter,
)

from demsausage.app.models import AllowedUsers

USER_FIELDS = ["username", "email"]

AZUREAD_BACKEND = "azuread-oauth2"
GOOGLE_BACKEND = "google-oauth2"


def allowed_email(email):
    allowed_emails = list(AllowedUsers.objects.all().values_list("email", flat=True))
    if len(allowed_emails) >= 1:
        return email in allowed_emails
    return False


def verified_email(backend, response: dict) -> str | None:
    """
    Return the email from a login response, but only if the provider says
    the address has been verified.

    - Google: the `email_verified` claim must be true.
    - Microsoft: the `xms_edov` optional claim (email domain owner verified)
      must be true. It has to be added to the app registration's token
      configuration (see the runbook).

    Args:
        backend: the social auth backend handling this login.
        response: the provider's user data (claims) for this login.

    Returns:
        The email address, or None if it's missing or not verified.

    Example:
        verified_email(google, {"email": "a@example.com", "email_verified": True})
        -> "a@example.com"
    """
    email = response.get("email") or None

    if backend.name == GOOGLE_BACKEND and response.get("email_verified") is True:
        return email
    if backend.name == AZUREAD_BACKEND and response.get("xms_edov") is True:
        return email
    return None


def azuread_uid(backend, response: dict) -> str:
    """
    Return the stable id of a Microsoft account: "<tid>:<oid>".

    `oid` is the account's object id and `tid` is its tenant (organisation)
    id. Neither changes when the account's email changes, and together they
    identify one account across all tenants.

    Raises:
        AuthMissingParameter: if either claim is missing.

    Example:
        azuread_uid(backend, {"tid": "t-1", "oid": "o-1"}) -> "t-1:o-1"
    """
    for claim in ("tid", "oid"):
        if not response.get(claim):
            raise AuthMissingParameter(backend, claim)
    return f"{response['tid']}:{response['oid']}"


# https://medium.com/trabe/user-account-validation-with-social-auth-django-658ff00404b5
# https://stackoverflow.com/questions/39472975/django-python-social-auth-only-allow-certain-users-to-sign-in


def create_user(strategy, details, backend, response, user=None, *args, **kwargs):
    """
    Create a user for a first-time login, if their verified email is on the
    allowlist (`AllowedUsers`). Replaces social_core's `create_user` step.

    Returns:
        {"is_new": False} for a returning user, {"is_new": True, "user": ...}
        for a new allowed user, or None (no user) otherwise.
    """
    if user:
        return {"is_new": False}

    fields = dict(
        (name, kwargs.get(name, details.get(name)))
        for name in strategy.setting("USER_FIELDS", USER_FIELDS)
    )

    if not fields:
        return

    # A19: only an email the provider has verified counts for the allowlist.
    if not allowed_email(verified_email(backend, response)):
        return

    return {"is_new": True, "user": strategy.create_user(**fields)}


def social_uid(backend, details, response, *args, **kwargs):
    """
    Return the id that links this login to a `UserSocialAuth` row. Replaces
    social_core's `social_uid` step.

    - Microsoft: the stable "<tid>:<oid>" pair (see `azuread_uid`). Its
      default, `upn`, isn't always sent, and the email can change
      (https://github.com/python-social-auth/social-core/issues/684).
    - Google: the backend's default, which is the email, so the login is
      refused unless Google says the email is verified.

    Raises:
        AuthForbidden: for a Google login with an unverified email.
    """
    if backend.name == AZUREAD_BACKEND:
        return {"uid": azuread_uid(backend, response)}

    if backend.name == GOOGLE_BACKEND and verified_email(backend, response) is None:
        raise AuthForbidden(backend)

    return {"uid": backend.get_user_id(details, response)}


def migrate_azuread_uid(
    backend, uid, response, social=None, user=None, *args, **kwargs
):
    """
    Move a Microsoft login from its old id (the email) to the stable
    "<tid>:<oid>" id, on that admin's first login after A19.

    Runs after `social_user`. If no row matched the new id, look for a row
    whose uid is this login's verified email (how Microsoft logins were
    stored before) and update its uid. Unverified emails never match.

    Returns:
        The migrated row and its user, or None to carry on unchanged.

    Raises:
        AuthAlreadyAssociated: if someone is already signed in as a different
            user (the same check `social_user` makes).
    """
    if backend.name != AZUREAD_BACKEND or social is not None:
        return

    email = verified_email(backend, response)
    if email is None:
        return

    social = backend.strategy.storage.user.get_social_auth(backend.name, email)
    if social is None:
        return
    if user and social.user != user:
        raise AuthAlreadyAssociated(backend)

    # Claim the row only if it still has the old id, so two logins at the same
    # moment can't both move it. If another login moved it first, use the row
    # by this login's id: it's ours if the other login was this same account,
    # and None (carry on as a new login) if it was a different one.
    moved = type(social).objects.filter(pk=social.pk, uid=email).update(uid=uid)
    if moved:
        social.uid = uid
    else:
        social = backend.strategy.storage.user.get_social_auth(backend.name, uid)
        if social is None:
            return
    return {
        "social": social,
        "user": social.user,
        "is_new": False,
        "new_association": False,
    }


def get_avatar(
    strategy, backend, uid, response, details, user, social, *args, **kwargs
):
    """Source: https://stackoverflow.com/a/33161353/7368493"""

    # The users isn't on our list of authorised users
    if user is None:
        return

    url = None
    if backend.name == "facebook":
        url = "https://graph.facebook.com/%s/picture?type=large" % response["id"]
    if backend.name == "twitter":
        url = response.get("profile_image_url", "").replace("_normal", "")
    if backend.name == "google-oauth2":
        url = response["picture"]

    if url is not None:
        user.profile.profile_image_url = url
        user.profile.save()
