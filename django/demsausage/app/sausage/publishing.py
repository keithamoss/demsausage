from django.db import transaction
from django.db.models import F
from django.utils import timezone

from demsausage.app.models import Elections
from demsausage.rq.jobs import task_regenerate_cached_election_data


def queue_election_publish(election_id: int) -> None:
    """
    Queue a publish of an election once the current transaction commits (A11).

    After commit, the callback bumps the election's `data_version`, stamps
    `data_changed_at` and enqueues `task_regenerate_cached_election_data`, so the
    job always reads committed data. If the transaction rolls back, nothing
    happens. Outside a transaction the callback runs straight away.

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
        Elections.objects.filter(id=election_id).update(
            data_version=F("data_version") + 1, data_changed_at=timezone.now()
        )
        task_regenerate_cached_election_data.delay(election_id=election_id)

    transaction.on_commit(bump_and_enqueue)
