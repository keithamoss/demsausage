"""
A13: map screenshots and the loader run on the `slow` queue, and the existing
deduplication (`CustomQueue.enqueue_call`) holds a burst of screenshot requests
to at most one running and one queued job per election (round 135).

These use the test Redis, like the workers do. xdist runs tests in parallel on
the same Redis, so each test uses its own election ids and looks only at, and
cleans up, its own jobs.
"""

import django_rq
import pytest

from demsausage.rq.jobs import task_generate_election_map_screenshot
from demsausage.rq.jobs_loader import task_refresh_polling_place_data


@pytest.fixture
def slow_queue():
    """
    The `slow` queue, and a set of election ids. Jobs for the elections a test
    adds to the set are deleted afterwards.
    """
    queue = django_rq.get_queue("slow")
    elections = set()

    yield queue, elections

    for job_id in queue.job_ids + queue.started_job_registry.get_job_ids():
        job = queue.fetch_job(job_id)
        if job is not None and job.kwargs.get("election_id") in elections:
            queue.remove(job_id)
            queue.started_job_registry.remove(job_id)
            job.delete()


def job_names(job_ids, queue):
    """The custom names of the given jobs, e.g. `task_refresh_..._1`."""
    return [queue.fetch_job(job_id).meta["_custom_job_name"] for job_id in job_ids]


def test_loader_job_goes_on_the_slow_queue(slow_queue):
    queue, elections = slow_queue
    elections.add(901)

    task_refresh_polling_place_data.delay(
        election_id=901, file=None, dry_run=True, config=None
    )

    assert "task_refresh_polling_place_data_901" in job_names(queue.job_ids, queue)


def test_screenshot_burst_leaves_one_running_and_one_queued(slow_queue):
    queue, elections = slow_queue
    elections.add(902)
    name = "task_generate_election_map_screenshot_902"

    # One screenshot starts running: take it off the queue as a worker would.
    running = task_generate_election_map_screenshot.delay(election_id=902)
    queue.remove(running)
    queue.started_job_registry.add(running, ttl=60)

    for _ in range(5):
        task_generate_election_map_screenshot.delay(election_id=902)

    running_ids = queue.started_job_registry.get_job_ids()
    assert job_names(running_ids, queue).count(name) == 1
    assert job_names(queue.job_ids, queue).count(name) == 1


def test_screenshot_burst_queues_one_per_election(slow_queue):
    queue, elections = slow_queue
    elections.update({903, 904})

    for _ in range(3):
        task_generate_election_map_screenshot.delay(election_id=903)
        task_generate_election_map_screenshot.delay(election_id=904)

    names = job_names(queue.job_ids, queue)
    assert names.count("task_generate_election_map_screenshot_903") == 1
    assert names.count("task_generate_election_map_screenshot_904") == 1
