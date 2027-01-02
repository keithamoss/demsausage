from django_rq import job
from rq import get_current_job

from demsausage.app.exceptions import BadRequest
from demsausage.app.models import Elections
from demsausage.app.sausage.loader import LoadPollingPlaces
from demsausage.rq.rq_utils import log_task_debug_info
from demsausage.util import make_logger

logger = make_logger(__name__)


# A13: on the slow queue, so a long load doesn't hold up publishing (round 135).
# No retry: a load that failed needs a person to look at why before it runs again.
@job(
    "slow",
    timeout=900,
    meta={
        "_custom_job_name": "task_refresh_polling_place_data_{election_id}",
        "_ensure_task_is_unique": True,
    },
)
def task_refresh_polling_place_data(
    election_id, file, dry_run, config, user_email=None
):
    log_task_debug_info(get_current_job())

    election = Elections.objects.get(id=election_id)
    loader = LoadPollingPlaces(election, file, dry_run, config, user_email=user_email)

    try:
        loader.run()
    except BadRequest:
        # BadRequest comes from rolling back when we're doing dry run
        logger.info("Got a BadRequest, probably because we're doing a dry run")
        pass
    except Exception as e:
        raise e

    payload = loader.collect_structured_logs()
    job = get_current_job()
    job.meta["_polling_place_loading_results"] = {"payload": payload}
    job.save_meta()

    return {"message": "Done", "payload": payload}
