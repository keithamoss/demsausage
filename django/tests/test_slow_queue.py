"""
A13: map screenshots and the loader run on the `slow` queue, and the existing
deduplication (`CustomQueue.enqueue_call`) holds a burst of screenshot requests
to at most one running and one queued job per election (round 135).

The burst tests use the real Redis, which the dev stack's `slow` worker also
listens on, so they rename the screenshot job's queue to one no worker reads.
The dedup is by job name across every queue, and xdist runs tests in parallel,
so each test uses its own election ids.
"""

import uuid
from contextlib import contextmanager
from unittest.mock import patch

import pytest
import rq.decorators
from rq import SimpleWorker

from demsausage.rq.jobs import task_generate_election_map_screenshot
from demsausage.rq.jobs_loader import task_refresh_polling_place_data


def queue_of(task):
    """The queue a task's `.delay()` enqueues on (RQ keeps it in the decorator)."""
    decorator = next(
        cell.cell_contents
        for cell in task.delay.__closure__
        if isinstance(cell.cell_contents, rq.decorators.job)
    )
    return decorator.queue


@contextmanager
def renamed_queue(task):
    """The task's queue, renamed for the test and deleted afterwards."""
    queue = queue_of(task)
    name = f"test-a13-{uuid.uuid4().hex}"

    with (
        patch.object(queue, "name", name),
        patch.object(queue, "_key", f"{queue.redis_queue_namespace_prefix}{name}"),
    ):
        yield queue

        for job_id in queue.started_job_registry.get_job_ids():
            queue.started_job_registry.remove(job_id, delete_job=True)
        queue.delete(delete_jobs=True)


@pytest.fixture
def screenshot_queue():
    with renamed_queue(task_generate_election_map_screenshot) as queue:
        yield queue


def job_names(job_ids, queue):
    """The custom names of the given jobs, e.g. `task_..._screenshot_1`."""
    return [queue.fetch_job(job_id).meta["_custom_job_name"] for job_id in job_ids]


def test_slow_jobs_are_on_the_slow_queue():
    assert queue_of(task_generate_election_map_screenshot).name == "slow"
    assert queue_of(task_refresh_polling_place_data).name == "slow"


def test_screenshot_burst_leaves_one_running_and_one_queued(screenshot_queue):
    queue = screenshot_queue

    # One screenshot starts running: take it off the queue as a worker would.
    running = task_generate_election_map_screenshot.delay(election_id=902)
    queue.remove(running)
    queue.started_job_registry.add(running, ttl=60)

    for _ in range(5):
        task_generate_election_map_screenshot.delay(election_id=902)

    assert queue.started_job_registry.get_job_ids() == [running.id]
    assert job_names(queue.job_ids, queue) == [
        "task_generate_election_map_screenshot_902"
    ]


def test_screenshot_burst_queues_one_per_election(screenshot_queue):
    queue = screenshot_queue

    for _ in range(3):
        task_generate_election_map_screenshot.delay(election_id=903)
        task_generate_election_map_screenshot.delay(election_id=904)

    assert job_names(queue.job_ids, queue) == [
        "task_generate_election_map_screenshot_903",
        "task_generate_election_map_screenshot_904",
    ]


def test_failed_load_is_not_run_again():
    with (
        renamed_queue(task_refresh_polling_place_data) as queue,
        patch(
            "demsausage.rq.jobs_loader.Elections.objects.get",
            side_effect=ValueError("synthetic failure"),
        ) as load,
    ):
        job = task_refresh_polling_place_data.delay(
            election_id=905, file={}, dry_run=False, config={}
        )
        SimpleWorker([queue], connection=queue.connection).work(burst=True)

        assert load.call_count == 1
        assert job.get_status(refresh=True) == "failed"
