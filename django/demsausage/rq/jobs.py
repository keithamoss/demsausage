import json

from django.conf import settings
from django.core.cache import cache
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
    # The memcached body keeps today's behaviour (no retry).
    retry=Retry(max=3, interval=[10, 30, 60]) if settings.PUBLISH_TO_SINK else None,
)
def task_regenerate_cached_election_data(election_id, force=False):
    """
    Publish an election's data.

    With `PUBLISH_TO_SINK` on, this runs `publish_election()` (A14); `force`
    publishes even when the election is up to date. With it off, it rebuilds
    the memcached copies and the map screenshot, as before, and `force` is
    ignored.
    """
    log_task_debug_info(get_current_job())

    if settings.PUBLISH_TO_SINK:
        from demsausage.app.sausage.publishing import publish_election

        publish_election(election_id, force=force)
        return

    from demsausage.app.enums import PollingPlaceStatus
    from demsausage.app.models import Elections, PollingPlaces
    from demsausage.app.sausage.elections import (
        get_default_election,
        get_default_election_map_png_cache_key,
        get_election_map_png_cache_key,
        get_polling_place_geojson_cache_key,
        get_polling_place_json_cache_key,
    )
    from demsausage.app.serializers import (
        PollingPlacesFlatJSONSerializer,
        PollingPlacesGeoJSONSerializer,
    )
    from demsausage.app.webdriver import get_map_screenshot

    queryset = PollingPlaces.objects.select_related("noms").filter(
        election_id=election_id, status=PollingPlaceStatus.ACTIVE
    )

    polling_places_geojson = PollingPlacesGeoJSONSerializer(queryset, many=True)
    cache.set(
        get_polling_place_geojson_cache_key(election_id),
        json.dumps(polling_places_geojson.data),
    )

    polling_places_json = PollingPlacesFlatJSONSerializer(queryset, many=True)
    cache.set(
        get_polling_place_json_cache_key(election_id),
        json.dumps(polling_places_json.data),
    )

    png_image = get_map_screenshot(Elections.objects.get(id=election_id))
    cache.set(get_election_map_png_cache_key(election_id), png_image)

    defaultElection = get_default_election()
    if defaultElection is not None and defaultElection.id == election_id:
        cache.set(get_default_election_map_png_cache_key(), png_image)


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
    retry=Retry(max=3, interval=[10, 30, 60]) if settings.PUBLISH_TO_SINK else None,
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
    retry=Retry(max=3, interval=[10, 30, 60]) if settings.PUBLISH_TO_SINK else None,
)
def task_generate_election_map_screenshot(election_id):
    """
    Render an election's map image.

    With `PUBLISH_TO_SINK` on, `publish_election()` queues this after each
    publish and it writes through the sink (`publish_map_screenshot()`, A24).
    With it off, it writes memcached, as before.
    """
    log_task_debug_info(get_current_job())

    if settings.PUBLISH_TO_SINK:
        from demsausage.app.sausage.publishing import publish_map_screenshot

        publish_map_screenshot(election_id)
        return

    from demsausage.app.models import Elections
    from demsausage.app.sausage.elections import (
        get_default_election,
        get_default_election_map_png_cache_key,
        get_election_map_png_cache_key,
    )
    from demsausage.app.webdriver import get_map_screenshot

    png_image = get_map_screenshot(Elections.objects.get(id=election_id))
    cache.set(get_election_map_png_cache_key(election_id), png_image)

    defaultElection = get_default_election()
    if defaultElection is not None and defaultElection.id == election_id:
        cache.set(get_default_election_map_png_cache_key(), png_image)
