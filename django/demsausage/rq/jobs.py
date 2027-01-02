from django_rq import job
from rq import Retry, get_current_job

from demsausage.rq.rq_utils import log_task_debug_info
from demsausage.util import make_logger

logger = make_logger(__name__)


@job(
    "cache_hydration",
    timeout=90,
    meta={
        "_custom_job_name": "task_regenerate_cached_election_data_{election_id}",
        "_ensure_task_is_unique_in_scheduled_jobs": True,
    },
    # A14: a failed publish is retried whole, 3 times with backoff (round 128).
    retry=Retry(max=3, interval=[10, 30, 60]),
)
def task_regenerate_cached_election_data(election_id, force=False):
    """
    Publish an election's data with `publish_election()` (A14); `force`
    publishes even when the election is up to date.
    """
    log_task_debug_info(get_current_job())

    from demsausage.app.sausage.publishing import publish_election

    publish_election(election_id, force=force)


@job(
    "cache_hydration",
    timeout=90,
    meta={
        # Its own name, so the queue's deduplication doesn't fold it into a
        # normal publish already waiting for the election, which would then
        # skip as up to date and leave missing files missing.
        "_custom_job_name": "task_force_publish_election_{election_id}",
        "_ensure_task_is_unique_in_scheduled_jobs": True,
    },
    retry=Retry(max=3, interval=[10, 30, 60]),
)
def task_force_publish_election(election_id):
    """
    Publish an election even if it's up to date (`republish_all --force`, A14).

    Runs the same body as task_regenerate_cached_election_data(force=True).
    """
    task_regenerate_cached_election_data(election_id, force=True)


# A13: slow jobs run on their own queue and worker, so a publish never waits
# behind a screenshot (round 135).
@job(
    "slow",
    # Starting Firefox, up to 30 seconds for the map, and 8 for the tiles.
    timeout=90,
    meta={
        "_custom_job_name": "task_generate_election_map_screenshot_{election_id}",
        "_ensure_task_is_unique_in_scheduled_jobs": True,
    },
    # Retried like a failed publish, so a new election isn't left without an
    # image until its next publish.
    retry=Retry(max=3, interval=[10, 30, 60]),
)
def task_generate_election_map_screenshot(election_id):
    """
    Render an election's map image and write it through the sink
    (`publish_map_screenshot()`, A24). `publish_election()` queues this after
    each publish.
    """
    log_task_debug_info(get_current_job())

    from demsausage.app.sausage.publishing import publish_map_screenshot

    publish_map_screenshot(election_id)
