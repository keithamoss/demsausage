from django.db import transaction
from django.db.models import Case, F, Q, When
from django.utils import timezone
from redis.exceptions import RedisError

from demsausage.app.models import Elections
from demsausage.rq.jobs import task_regenerate_cached_election_data
from demsausage.util import make_logger

logger = make_logger(__name__)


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
