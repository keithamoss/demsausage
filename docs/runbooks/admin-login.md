# Admin login (Google)

Admins sign in to the admin site with Google. Google is the only login: Microsoft was removed in January 2027 because nobody used it, and the new admin site never had a button for it.

- **First login:** creates an account only if the email is on the allowlist (the `AllowedUsers` table, edited directly in the database as there is no screen for it). Otherwise they come back signed out.
- **Later logins:** matched by email, the login's stored id (`UserSocialAuth.uid`).
- **Every login:** refused unless Google says the email is verified, which it is for any normal Google account. They come back signed out.

Code: `django/demsausage/app/auth.py`. The steps are in `SOCIAL_AUTH_PIPELINE` in `settings.py`.

**An admin without a Gmail address** can create a Google account with the email they already have; the allowlist entry must match it exactly.
