# Local test environment (no Docker here). Run once, from the repo root.
set -e
apt-get update -q >/dev/null && apt-get install -y -q postgresql-16-postgis-3 gdal-bin libgdal-dev memcached >/dev/null
PG=/usr/lib/postgresql/16/bin; D=/var/lib/postgresql/dstest
mkdir -p $D && chown postgres:postgres $D
[ -f $D/PG_VERSION ] || su postgres -c "$PG/initdb -D $D -A trust" >/dev/null
su postgres -c "$PG/pg_ctl -D $D -l /var/lib/postgresql/pg.log -o '-p 5432 -k /tmp' start" >/dev/null || true
sleep 2
psql -h localhost -U postgres -c "create extension if not exists postgis;" >/dev/null
psql -h localhost -U postgres -tc "select 1 from pg_database where datname='demsausage'" | grep -q 1 || psql -h localhost -U postgres -c "create database demsausage" >/dev/null
redis-server --daemonize yes --port 6379 >/dev/null
memcached -d -u memcache -p 11211 -l 127.0.0.1
(cd django && UV_PROJECT_ENVIRONMENT=/opt/dsvenv uv sync --frozen --python 3.10 >/dev/null)
cat > /tmp/test.env <<'ENV'
export SECRET_KEY=test-not-secret ENVIRONMENT=DEVELOPMENT SITE_BASE_URL=http://localhost:3001 PUBLIC_SITE_URL=http://localhost:3000 PUBLIC_API_BASE_URL=http://localhost:8000/api
export ALLOWED_HOSTS_AND_WHITELIST=http://localhost:3000,http://localhost:3001 SESSION_COOKIE_DOMAIN=localhost CSRF_COOKIE_DOMAIN=localhost
export RAVEN_URL= RAVEN_SITE_NAME=test GOOGLE_GEOCODING_API_KEY=x GOOGLE_API_KEY=x
export SOCIAL_AUTH_GOOGLE_OAUTH2_KEY=x SOCIAL_AUTH_GOOGLE_OAUTH2_SECRET=x SOCIAL_AUTH_AZUREAD_OAUTH2_KEY=x SOCIAL_AUTH_AZUREAD_OAUTH2_SECRET=x SOCIAL_AUTH_TWITTER_KEY=x SOCIAL_AUTH_TWITTER_SECRET=x SOCIAL_AUTH_FACEBOOK_KEY=x SOCIAL_AUTH_FACEBOOK_SECRET=x
export MAILGUN_API_BASE_URL=http://localhost:9 MAILGUN_API_KEY=x MAILGUN_FROM_ADDRESS=test@example.com MAILGUN_REPLY_TO_ADDRESS=test@example.com
export MEMCACHED_LOCATION=127.0.0.1:11211 RQ_REDIS_URL=redis://localhost:6379/0 RQ_API_KEY=x GH_TOKEN=x DISCORD_WEBHOOK_URL_PENDING_STALLS_BOT=http://localhost:9
export DB_SCHEMA=demsausage DB_NAME=demsausage DB_USERNAME=postgres DB_PASSWORD=postgres DB_HOST=localhost DB_PORT=5432
ENV
echo "Ready. Run tests with: cd django && source /tmp/test.env && /opt/dsvenv/bin/python -m pytest tests/ -q --tb=short -p no:warnings"
