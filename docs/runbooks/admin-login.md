# Admin login (Google and Microsoft)

Admins sign in to the admin site with Google or Microsoft. A first login creates an account only if the email is on the allowlist (the `AllowedUsers` table, managed in Django admin) **and the provider says the email is verified**. Code: `django/demsausage/app/auth.py`; pipeline: `SOCIAL_AUTH_PIPELINE` in `settings.py`.

## How a login is matched to an account

| Provider | Stored id (`UserSocialAuth.uid`) | Email counts as verified when |
|---|---|---|
| Google (`google-oauth2`) | the email | `email_verified` is true; otherwise the login is refused |
| Microsoft (`azuread-oauth2`) | `<tid>:<oid>`: the tenant id and the account's object id, which don't change | the `xms_edov` claim is true |

Before A19, Microsoft logins were stored with the email as the id. Each one moves to `<tid>:<oid>` automatically on that admin's next login (`migrate_azuread_uid`), as long as the login's email is verified. Nothing to run.

## One-off: let Microsoft logins send `xms_edov`

Without this claim, existing Microsoft admins can't be moved to the new id and new Microsoft admins can't be added. Google is unaffected.

1. In the Azure portal, open **App registrations**, then the Democracy Sausage app (its client id is `SOCIAL_AUTH_AZUREAD_OAUTH2_KEY`).
2. **Token configuration**, then **Add optional claim**: token type **ID**, tick **`xms_edov`** and **`email`**, and save.
3. Ask each Microsoft admin to sign out and sign in again. Check it worked (read-only, shows no emails):

   ```sql
   SELECT count(*) FILTER (WHERE uid LIKE '%@%')  AS still_on_old_id,
          count(*) FILTER (WHERE uid NOT LIKE '%@%') AS moved
   FROM social_auth_usersocialauth
   WHERE provider = 'azuread-oauth2';
   ```

## If a Microsoft admin can't sign in

- **They come back signed out** (the same as for an email not on the allowlist). Their login wasn't matched and their email wasn't accepted: check step 2 above is done, and that their email is on the allowlist. If their allowlisted email is also a Google account, they can sign in with Google instead; that gives them a separate account with the same access, not their Microsoft one.
- **Their row is still on the old id** after signing in: the `xms_edov` claim wasn't true for their account (for example, their organisation hasn't verified its email domain). Either they sign in with Google (a separate account, as above), or a maintainer sets their row's `uid` to `<tid>:<oid>` by hand, taking both values from their organisation's Azure portal (**Microsoft Entra ID**, **Users**, the user's **Object ID**, and the tenant's **Tenant ID**).

## Not done: limiting Microsoft logins to one organisation

The app signs in through Microsoft's multi-tenant endpoint, so any organisation's accounts can try (the allowlist still applies). If only one organisation's accounts are ever used, `AzureADTenantOAuth2` with `SOCIAL_AUTH_AZUREAD_TENANT_OAUTH2_TENANT_ID` would pin it. That changes the provider name (`azuread-tenant-oauth2`), so the admin site's login link and every stored row would need to move too; it's left for a separate change if it's wanted.
