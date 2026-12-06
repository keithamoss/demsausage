# Staging

Runs on a Raspberry Pi (latest model) with an SSD, reached from the internet through Cloudflare Tunnel. Images are built for `linux/arm64` by `staging_cicd.yml`. (It previously ran on a $4/month 512 MB droplet; the setup steps below are from that era.)

**Email:** outside production, Django only emails addresses listed in `EMAIL_ALLOWLIST` in `sausage-web`'s env file (comma-separated) and skips the rest, so staging never emails real people. Leave it empty to send no email from staging.

# Setting up the server

```
# Docker
apt update
apt install apt-transport-https ca-certificates curl software-properties-common
curl -fsSL https://download.docker.com/linux/ubuntu/gpg | sudo gpg --dearmor -o /usr/share/keyrings/docker-archive-keyring.gpg
echo "deb [arch=$(dpkg --print-architecture) signed-by=/usr/share/keyrings/docker-archive-keyring.gpg] https://download.docker.com/linux/ubuntu $(lsb_release -cs) stable" | sudo tee /etc/apt/sources.list.d/docker.list > /dev/null
apt update
apt-cache policy docker-ce
apt install docker-ce docker-ce-cli containerd.io docker-compose-plugin
# Docker
# General
apt upgrade
# General
> reboot
mkdir /apps && cd /apps
git clone https://github.com/keithamoss/digitalocean-stack
cd digitalocean-stack && mkdir secrets && cd secrets
> add secrets
cd ../
mkdir keys && cd keys
> add keys
cd ../
mkdir logs
echo "cd /apps/digitalocean-stack" >> ~/.bashrc
```

## Secrets

```
sausage-web.env
sausage-db.env
rq-dashboard.env
redis.env
cloudflare.env
```

### Database TLS (`DB_SSLMODE`)

`sausage-db.env` can set `DB_SSLMODE`, which Django passes to Postgres as libpq's `sslmode` (round 84). Unset, it's `prefer`: TLS if the server offers it, plain otherwise, so nothing changes until it's set.

To require TLS:

1. On the Postgres server, check TLS is on: `psql -c 'SHOW ssl;'` should say `on`.
2. Add `DB_SSLMODE=require` to `sausage-db.env`.
3. Recreate the Django and RQ containers with `docker compose up -d` (from the stack's folder). A plain `docker restart` keeps the old environment, so the change wouldn't apply.
4. Check the setting reached Django and it connects over TLS: `docker exec <django container> python manage.py shell -c "from django.conf import settings; from django.db import connection; connection.ensure_connection(); print(settings.DATABASES['default']['OPTIONS']['sslmode'], connection.connection.info.ssl_in_use)"` should print `require True`.

If Django can't connect after step 3, remove the line and recreate the containers again to go back to `prefer`.

**The `backend.` host (A23):** staging's `sausage-web.env` sets `PUBLIC_API_BASE_URL=https://staging-backend.democracysausage.org/api`, its `ALLOWED_HOSTS_AND_WHITELIST` lists `https://staging-backend.democracysausage.org`, and its `PUBLIC_SITE_ORIGINS` lists the site's origin `https://staging.democracysausage.org` and the local dev origin `https://public.test.democracysausage.org` (so a local build can post to `staging-backend.`, B8). Production's, from the switchover window: `PUBLIC_API_BASE_URL=https://backend.democracysausage.org/api`, `https://backend.democracysausage.org` in `ALLOWED_HOSTS_AND_WHITELIST`, and `PUBLIC_SITE_ORIGINS=https://democracysausage.org,https://preview.democracysausage.org` (until `preview.` goes). `ALLOWED_HOSTS_AND_WHITELIST` feeds `ALLOWED_HOSTS`, the CORS origins and the CSRF origins; `PUBLIC_SITE_ORIGINS` get CORS only on the public write paths, without credentials, and are never CSRF-trusted. Installing the server block: [`docs/runbooks/backend-host.md`](docs/runbooks/backend-host.md).

## Redis

Redis runs the official `redis:6.2` image (A18), replacing `bitnami/redis:6.2-debian-10`, which can no longer be pulled. Its compose service needs:

- `command: ['sh', '-c', 'exec docker-entrypoint.sh redis-server --appendonly yes --requirepass "$$REDIS_PASSWORD"']`, because the official image doesn't read `REDIS_PASSWORD` from `redis.env` itself. Keep `docker-entrypoint.sh` in it: the entrypoint owns `/data` and drops root only when its first argument is `redis-server`, so without it Redis runs as root;
- the data volume mounted at `/data` instead of `/bitnami/redis/data`.

With that command the image's entrypoint sets the owner of `/data` itself, so the old `chown 1001:1001 redis` step isn't needed. Existing `appendonly.aof` and `dump.rdb` files in the `redis` folder load as before.

# Cloudflare

## New A records

```
staging.democracysausage.org
staging-admin.democracysausage.org
staging-public-redesign.democracysausage.org
staging-rq.democracysausage.org
```

## SSL Certs

```
mkdir keys && cd keys
nano wildcard.democracysausage.org.pem
nano wildcard.democracysausage.org.key
```

**Note:** We can't use `staging.[foboar].democracysausage.org` because the Cloudflare Free plan doesn't cover more than one level of wildcards for Edge Certificates. It'd be at least USD$10/month to upgrade to a plan that allows it.

**Note:** We created a new Origin Server certificate that claims to cover more than the original one when we thought we should use `staging.[foboar].democracysausage.org`, so in practice it really just covers the same domains as the cert in prod and exists to differentiate it from that prod cert.