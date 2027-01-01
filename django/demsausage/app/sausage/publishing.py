import json
import os
import tempfile
import time
from datetime import datetime
from typing import Protocol

import boto3
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.db import connection, transaction
from django.db.models import Case, F, Q, When
from django.utils import timezone
from redis.exceptions import RedisError

from demsausage.app.models import Elections
from demsausage.app.sausage import publish_keys
from demsausage.app.sausage.elections import PERTH, get_polling_date
from demsausage.rq.jobs import task_regenerate_cached_election_data
from demsausage.util import get_url_safe_election_name, make_logger

logger = make_logger(__name__)

# One Cache-Control per file class (doc 15 §4.1, rounds 144, 158). Never
# no-cache, must-revalidate, s-maxage or no-transform: they stop stale serving
# or Cloudflare's decompression of brotli files.
CACHE_IMMUTABLE = "public, max-age=31536000, immutable"
CACHE_SHORT = "public, max-age=5, stale-while-revalidate=30, stale-if-error=86400"

JSON_CONTENT_TYPE = "application/json"


class Sink(Protocol):
    """
    Where published files go: a local folder (dev, tests) or S3 (doc 15 §5.2).

    Keys are bucket-relative, with no leading slash (`publish_keys`).
    """

    def put(
        self,
        key: str,
        body: bytes,
        content_type: str,
        cache_control: str,
        content_encoding: str | None = None,
    ) -> None:
        """Write `body` at `key`, replacing any existing file in one step."""

    def get(self, key: str) -> bytes | None:
        """Return the file at `key`, or None if there isn't one."""

    def delete(self, key: str) -> None:
        """Delete the file at `key`; a missing file is not an error."""

    def delete_folder(self, folder: str) -> None:
        """Delete every file under `folder`, a key prefix ending in "/"."""

    def list(self, prefix: str) -> list[str]:
        """Return every key starting with `prefix`, sorted."""


class LocalFolderSink:
    """
    A sink that writes files under a folder, for dev and tests.

    Headers aren't stored: the dev nginx sets them by path, as production's
    objects carry them (nginx/nginx/docker.https.dev.conf).

    Example:
        sink = LocalFolderSink("/publish")
        sink.put("data/elections.json", b"[]", "application/json", CACHE_SHORT)
    """

    def __init__(self, root: str) -> None:
        self.root = root

    def _path(self, key: str) -> str:
        return os.path.join(self.root, key)

    def put(
        self,
        key: str,
        body: bytes,
        content_type: str,
        cache_control: str,
        content_encoding: str | None = None,
    ) -> None:
        path = self._path(key)
        os.makedirs(os.path.dirname(path), exist_ok=True)

        # Write a temporary file and rename it over the old one, so a reader
        # sees the old file or the new one, as with an S3 PUT.
        fd, tmp_path = tempfile.mkstemp(dir=os.path.dirname(path))
        with os.fdopen(fd, "wb") as f:
            f.write(body)
        os.chmod(tmp_path, 0o644)
        os.replace(tmp_path, path)

    def get(self, key: str) -> bytes | None:
        try:
            with open(self._path(key), "rb") as f:
                return f.read()
        except FileNotFoundError:
            return None

    def delete(self, key: str) -> None:
        try:
            os.remove(self._path(key))
        except FileNotFoundError:
            pass

    def delete_folder(self, folder: str) -> None:
        for key in self.list(folder):
            self.delete(key)

    def list(self, prefix: str) -> list[str]:
        keys = []
        for dirpath, _, filenames in os.walk(self.root):
            for filename in filenames:
                key = os.path.relpath(os.path.join(dirpath, filename), self.root)
                if key.startswith(prefix):
                    keys.append(key)
        return sorted(keys)


class S3Sink:
    """
    A sink that writes objects to an S3 bucket, with boto3's default
    credential chain (doc 16 row 5). `prefix` is empty in both environments
    (round 158).
    """

    def __init__(self, bucket: str, prefix: str = "") -> None:
        self.bucket = bucket
        self.prefix = prefix
        self.client = boto3.client("s3")

    def put(
        self,
        key: str,
        body: bytes,
        content_type: str,
        cache_control: str,
        content_encoding: str | None = None,
    ) -> None:
        extra = {"ContentEncoding": content_encoding} if content_encoding else {}
        self.client.put_object(
            Bucket=self.bucket,
            Key=self.prefix + key,
            Body=body,
            ContentType=content_type,
            CacheControl=cache_control,
            **extra,
        )

    def get(self, key: str) -> bytes | None:
        try:
            response = self.client.get_object(Bucket=self.bucket, Key=self.prefix + key)
        except self.client.exceptions.NoSuchKey:
            return None
        return response["Body"].read()

    def delete(self, key: str) -> None:
        self.client.delete_object(Bucket=self.bucket, Key=self.prefix + key)

    def delete_folder(self, folder: str) -> None:
        # 1,000 files a request, S3's limit: one at a time, a busy day's old
        # versions could outlast the publish job's 90 seconds.
        keys = self.list(folder)
        for start in range(0, len(keys), 1000):
            batch = [{"Key": self.prefix + k} for k in keys[start : start + 1000]]
            response = self.client.delete_objects(
                Bucket=self.bucket, Delete={"Objects": batch, "Quiet": True}
            )
            # Files S3 couldn't delete are in the response, not an exception.
            if response.get("Errors"):
                raise OSError(f"S3 couldn't delete {response['Errors'][0]}")

    def list(self, prefix: str) -> list[str]:
        keys = []
        paginator = self.client.get_paginator("list_objects_v2")
        for page in paginator.paginate(Bucket=self.bucket, Prefix=self.prefix + prefix):
            keys.extend(
                item["Key"][len(self.prefix) :] for item in page.get("Contents", [])
            )
        return sorted(keys)


def get_sink() -> Sink:
    """Return the sink named by the `PUBLISH_SINK` setting ("local" or "s3")."""
    if settings.PUBLISH_SINK == "s3":
        return S3Sink(settings.PUBLISH_S3_BUCKET, settings.PUBLISH_S3_PREFIX)
    if settings.PUBLISH_SINK == "local":
        return LocalFolderSink(settings.PUBLISH_LOCAL_FOLDER)
    # A typo mustn't publish to a local folder and mark the election published.
    raise ImproperlyConfigured(f"Unknown PUBLISH_SINK {settings.PUBLISH_SINK!r}")


def queue_election_publish(election_id: int) -> None:
    """
    Queue a publish of an election once the current transaction commits (A11).

    After commit, the callback bumps the election's `data_version`, stamps
    `data_changed_at` and enqueues `task_regenerate_cached_election_data`, so the
    job always reads committed data. If the transaction rolls back, nothing
    happens. Outside a transaction the callback runs straight away.

    `data_changed_at` is when the oldest unpublished change was made: it's only
    stamped when nothing is waiting already, so a stuck publisher shows a lag
    that keeps growing however many changes arrive.

    If Redis is down the change is already saved, so the error goes to Sentry
    rather than failing the request. The election stays behind until its next
    change, or `republish_all`.

    The bump happens after commit rather than inside the caller's transaction:
    an update inside would row-lock the election until the caller commits, and
    `approve` (which sends email) and the loader (one long transaction) would
    then block every other approval for that election. The cost is at most one
    extra publish.

    Calling it several times in one transaction queues several callbacks; the
    job queue's deduplication (same job name) keeps that to one waiting job.

    Args:
        election_id: the `Elections` row to publish.

    Example:
        with transaction.atomic():
            stall.save()
            queue_election_publish(stall.election_id)
    """

    def bump_and_enqueue() -> None:
        nothing_waiting = Q(data_version__lte=F("published_version")) | Q(
            data_changed_at=None
        )
        Elections.objects.filter(id=election_id).update(
            data_version=F("data_version") + 1,
            data_changed_at=Case(
                When(nothing_waiting, then=timezone.now()),
                default=F("data_changed_at"),
            ),
        )
        try:
            task_regenerate_cached_election_data.delay(election_id=election_id)
        except RedisError:
            logger.exception("Couldn't queue a publish of election %s", election_id)

    transaction.on_commit(bump_and_enqueue)


def _folder_parts(election_id: int, version: int, published_at: datetime) -> dict:
    """Return the placeholders of a version folder's key templates."""
    return {
        "election_id": election_id,
        "version": version,
        "timestamp": published_at.astimezone(timezone.utc).strftime(
            publish_keys.VERSION_FOLDER_TIMESTAMP_FORMAT
        ),
    }


def version_folder(election_id: int, version: int, published_at: datetime) -> str:
    """
    Return an election version's folder key, `data/{id}/v{n}-{yyyymmddHHMMSS}/`.

    The time part is the UTC publish time (round 158): a staging refresh copies
    production's version numbers, so `v{n}` alone could name different content
    under a one-year cache.

    Example:
        >>> version_folder(58, 143, datetime(2027, 1, 16, 9, 30, 12, tzinfo=timezone.utc))
        'data/58/v143-20270116093012/'
    """
    return publish_keys.VERSION_FOLDER.format(
        **_folder_parts(election_id, version, published_at)
    )


def _to_json_bytes(data) -> bytes:
    # Deterministic output (doc 15 §4.1): sorted keys, no whitespace.
    return json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _elections_json_entry(
    election: Elections, version: int, published_at: datetime
) -> dict:
    """
    Return an election's entry in `elections.json`: its public details and
    where its current version lives.

    `polling_day` is the plain polling date (A26); with `jurisdiction` it gives
    the site the time zone for the "open" rule. There's no submissions-open
    flag (round 129).
    """
    parts = _folder_parts(election.id, version, published_at)
    return {
        "id": election.id,
        "name": election.name,
        "name_url_safe": get_url_safe_election_name(election.name),
        "short_name": election.short_name,
        "geom": json.loads(election.geom.geojson),
        "is_primary": election.is_primary,
        "is_federal": election.is_federal,
        "is_state": election.is_state,
        "polling_day": get_polling_date(election).isoformat(),
        "polling_places_loaded": election.polling_places_loaded,
        "jurisdiction": election.jurisdiction,
        "published_version": version,
        "published_at": published_at.astimezone(timezone.utc).strftime(
            "%Y-%m-%dT%H:%M:%SZ"
        ),
        # The folder's name, for example v143-20270116093012 (round 158).
        "version_folder": "v{version}-{timestamp}".format(**parts),
        # Same-origin paths (round 51). A15 writes the points and card files.
        "files": {
            "points": "/" + publish_keys.POINTS.format(**parts),
            "cards": "/" + publish_keys.CARDS_FOLDER.format(**parts),
        },
        # The compat route, which serves the election's map image (A24, doc 15 §4.5).
        "map_image_url": f"/api/0.1/map_image/{election.id}/",
    }


def _upcoming_entry(election: Elections) -> dict:
    """Return a hidden election's public details for the upcoming file."""
    return {
        "id": election.id,
        "name": election.name,
        "polling_day": get_polling_date(election).isoformat(),
        "jurisdiction": election.jurisdiction,
    }


def publish_election(  # noqa: C901 (one ordered run: query, build, upload, flip, prune)
    election_id: int,
    force: bool = False,
    sink: Sink | None = None,
    now: datetime | None = None,
) -> dict | None:
    """
    Publish an election's files and rewrite `elections.json` (A14, doc 15 §5.2).

    For a public election this names a new version folder and lists it in
    `elections.json` (A15 adds the points and card files to that folder). For a
    hidden or test election it deletes the election's files and drops it from
    `elections.json` (round 161). Either way the upcoming file is rewritten.

    Only the publish worker calls this: `elections.json` is rebuilt from
    Postgres each time, so a second writer with an older read could roll it
    back. There's one worker on the publish queue.

    Version rule: `data_version` is read first, then every query runs in one
    REPEATABLE READ transaction, and that number names the folder and becomes
    `published_version`. A change committed while this runs has a higher
    version, so the waiting job publishes it. Must not be called inside a
    transaction (the isolation level has to be set first).

    Args:
        election_id: the election to publish.
        force: publish even when `published_version >= data_version`.
        sink: where to write; defaults to the `PUBLISH_SINK` setting.
        now: the publish time, for tests; defaults to now.

    Returns:
        The run's log record, or None if the election was already up to date.
    """
    timings = {}
    started = stage_started = time.monotonic()

    def end_stage(name: str) -> None:
        nonlocal stage_started
        timings[name] = round(time.monotonic() - stage_started, 3)
        stage_started = time.monotonic()

    version_read_at = timezone.now()
    versions = Elections.objects.values("data_version", "published_version").get(
        id=election_id
    )
    version = versions["data_version"]
    if not force and versions["published_version"] >= version:
        logger.info(
            json.dumps(
                {
                    "event": "publish_skipped",
                    "election_id": election_id,
                    "version": version,
                }
            )
        )
        return None

    files_written = 0
    bytes_written = 0

    def put(key: str, body: bytes, cache_control: str) -> None:
        nonlocal files_written, bytes_written
        sink.put(key, body, JSON_CONTENT_TYPE, cache_control)
        files_written += 1
        bytes_written += len(body)

    try:
        # Inside the try, so a sink that can't start (e.g. no S3 credentials)
        # is recorded in last_publish_error too.
        sink = sink or get_sink()

        # Query: one consistent snapshot of everything the files are built from.
        with transaction.atomic():
            with connection.cursor() as cursor:
                cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
            election = Elections.objects.get(id=election_id)
            listed = list(
                Elections.objects.filter(is_hidden=False, is_test=False)
                .exclude(id=election_id)
                .exclude(published_at=None)
                .order_by("id")
            )
            hidden = list(
                Elections.objects.filter(is_hidden=True, is_test=False).order_by("id")
            )
        end_stage("query")

        # Build. Version folders count whole seconds, so published_at does too.
        published_at = (now or timezone.now()).replace(microsecond=0)
        is_public = not (election.is_hidden or election.is_test)

        entries = [
            _elections_json_entry(e, e.published_version, e.published_at)
            for e in listed
        ]
        if is_public:
            entries.append(_elections_json_entry(election, version, published_at))
        entries.sort(key=lambda entry: entry["id"])

        today = published_at.astimezone(PERTH).date()
        upcoming = [_upcoming_entry(e) for e in hidden if get_polling_date(e) >= today]
        end_stage("build")

        # Upload: the version folder's files go here (A15). Nothing yet.
        end_stage("upload")

        # Flip: elections.json last, in one PUT, so a partial version is never
        # listed (round 128).
        put(publish_keys.UPCOMING, _to_json_bytes(upcoming), CACHE_SHORT)
        put(publish_keys.ELECTIONS, _to_json_bytes(entries), CACHE_SHORT)
        end_stage("flip")

        # Prune: a hidden or test election's files go (round 161). Superseded
        # versions of a public election are A15.
        if not is_public:
            folder = publish_keys.ELECTION_FOLDER.format(election_id=election_id)
            sink.delete_folder(folder)
            for template in publish_keys.ELECTION_COMPAT_KEYS:
                sink.delete(template.format(election_id=election_id))
            # The current copy is this election's image while it's primary.
            if election.is_primary:
                sink.delete(publish_keys.CURRENT_MAP_IMAGE)
        end_stage("prune")

        # .update(), not .save(): a save would fire the Elections post_save
        # signal and queue another publish.
        Elections.objects.filter(id=election_id).update(
            published_version=version,
            published_at=published_at if is_public else None,
            # Changes made during this run are still waiting: the oldest of
            # them can't be older than this run's read of the version.
            data_changed_at=Case(
                When(data_version__gt=version, then=version_read_at),
                default=F("data_changed_at"),
            ),
            last_publish_error="",
        )
    except Exception as err:
        error = f"{type(err).__name__}: {err}"
        Elections.objects.filter(id=election_id).update(last_publish_error=error)
        # Failed runs get their log line too, with the stages that finished.
        logger.error(
            json.dumps(
                {
                    "event": "publish_failed",
                    "election_id": election_id,
                    "version": version,
                    "error": error,
                    "timings": timings,
                    "total": round(time.monotonic() - started, 3),
                }
            )
        )
        raise

    record = {
        "event": "publish",
        "election_id": election_id,
        "version": version,
        "public": is_public,
        "booths": 0,  # A15 publishes the booths.
        "files_written": files_written,
        "bytes": bytes_written,
        "timings": timings,
        "total": round(time.monotonic() - started, 3),
    }
    logger.info(json.dumps(record))
    return record
