-- Who signs in to admin with Microsoft (Azure AD)? Read-only. Round 108.
-- Run against production. The output lists admin emails: keep it to yourself,
-- and send back only the counts and dates (not the emails).

-- 1. Logins by provider: how many accounts, and the latest sign-in.
SELECT sa.provider,
       count(*)                 AS accounts,
       max(u.last_login)        AS latest_login,
       count(*) FILTER (WHERE u.last_login > now() - interval '2 years') AS used_last_2_years
FROM demsausage.social_auth_usersocialauth sa
JOIN demsausage.auth_user u ON u.id = sa.user_id
GROUP BY sa.provider
ORDER BY sa.provider;

-- 2. Each Microsoft account (for your eyes only): who, and when they last signed in.
SELECT u.email, sa.uid, u.last_login, u.is_active
FROM demsausage.social_auth_usersocialauth sa
JOIN demsausage.auth_user u ON u.id = sa.user_id
WHERE sa.provider = 'azuread-oauth2'
ORDER BY u.last_login DESC NULLS LAST;

-- 3. Users with BOTH a Google and a Microsoft login (removing Microsoft leaves them able to sign in).
SELECT count(DISTINCT user_id) AS users_with_both
FROM demsausage.social_auth_usersocialauth
WHERE user_id IN (SELECT user_id FROM demsausage.social_auth_usersocialauth WHERE provider = 'google-oauth2')
  AND provider = 'azuread-oauth2';
