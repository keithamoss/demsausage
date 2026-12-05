# Staging refresh

Copy production's database to staging, bring it up to date, and republish every election to staging's bucket (round 158). Do it a few days before the switchover rehearsal (doc 20 §5.3), and whenever staging needs current data.

Staging then holds real personal data, behind Cloudflare Access (doc 20 §11). Never copy anything from it into an issue, a PR or a chat.

**Time:** record it in the rehearsal notes ([switchover.md](switchover.md#rehearsal-notes)).

## 1. Copy the database

On your laptop, from the repo, with `db-pg/scripts/secrets/` holding `sausage-prod-db.env` and `sausage-staging-db.env` (`db-pg/scripts/README.md`):

```
docker compose up db
docker exec -i -t demsausage-db-1 /bin/bash
cd /var/lib/postgresql/scripts
time ./replace-staging-with-prod.sh
```

It dumps production into `dumps/` (create the folder first if it isn't there), renames staging's schema to `<schema>_bak` (dropping the previous backup), and restores the dump in one transaction.

**If the restore fails,** staging's old schema is still there as `<schema>_bak`, and staging has no live schema. Rename it back (`ALTER SCHEMA "<schema>_bak" RENAME TO "<schema>";`) before retrying: the script starts by dropping `<schema>_bak`, so a re-run would delete that copy.

The dump is production's data: delete it from `dumps/` (git-ignored) when the refresh is done.

## 2. Migrate

On the Pi, from `/apps/digitalocean-stack`, with `$DJANGO` set to the Django service's name in the stack's compose file:

```
docker compose run --rm --no-deps --entrypoint django-admin $DJANGO migrate
```

Production's copy has none of the publish columns, so this adds them back: every election gets `data_version = 1` and no published version (A12). (`--entrypoint django-admin` skips the image's entrypoint, which would start cron in the one-off container.)

## 3. Republish every election

```
docker compose exec $DJANGO django-admin republish_all --force
```

This queues one publish per election, current elections first, hidden ones included so their files are deleted ([publishing.md](publishing.md#republish)). Then watch the queue drain:

```
docker compose exec $DJANGO django-admin publish_status
```

Done when every public election shows its data version as published and no error. Each publish also queues a map screenshot, so expect a long render queue after it.

**For the rehearsal's timed run,** use the backfill instead of this step ([switchover.md](switchover.md#the-rehearsal-on-staging)): it publishes in one process and reports each election's time.
