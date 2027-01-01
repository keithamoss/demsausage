from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from django.contrib.auth.models import User
from django.core.cache import cache
from django.db.models import Count
from django.utils import timezone

from demsausage.app.enums import PollingPlaceJurisdiction
from demsausage.app.models import Elections, PollingPlaceNoms, PollingPlaces
from demsausage.rq.jobs import task_regenerate_cached_election_data
from demsausage.util import make_logger

logger = make_logger(__name__)


def clear_elections_cache():
    cache.delete(get_elections_cache_key())


def get_polling_place_geojson_cache_key(electionId):
    return "election_{}_polling_places_geojson".format(electionId)


def get_polling_place_json_cache_key(electionId):
    return "election_{}_polling_places_json".format(electionId)


def get_election_map_png_cache_key(electionId):
    return f"election_/api/0.1/map_image/{electionId}/_map_export_png"


def get_default_election_map_png_cache_key():
    return "current_election_map_export_png"


def get_elections_cache_key():
    return "elections_list"


def get_election_stats_cache_key(electionId):
    return f"election_{electionId}_stats"


def get_default_election() -> Elections | None:
    """Return the primary election, or None if no election is primary (A24)."""
    return Elections.objects.filter(is_primary=True).first()


def get_active_elections():
    return Elections.objects.filter(
        is_hidden=False, election_day__gte=timezone.now() - timedelta(days=1)
    )


# Admin saves election_day as midnight Perth, so the polling date is read in Perth.
# Perth is also the latest time zone, used when we don't know a federal stall's state.
PERTH = ZoneInfo("Australia/Perth")

STATE_TIME_ZONES = {
    "NSW": ZoneInfo("Australia/Sydney"),
    "VIC": ZoneInfo("Australia/Melbourne"),
    "QLD": ZoneInfo("Australia/Brisbane"),
    "WA": PERTH,
    "SA": ZoneInfo("Australia/Adelaide"),
    "TAS": ZoneInfo("Australia/Hobart"),
    "ACT": ZoneInfo("Australia/Sydney"),
    "NT": ZoneInfo("Australia/Darwin"),
}


def get_polling_date(election: Elections) -> date:
    """
    Return the election's polling day as a plain date.

    `election_day` is a datetime saved as midnight Perth, so its UTC date is the day before.
    Example: 2027-03-26T16:00Z gives date(2027, 3, 27).
    """
    return election.election_day.astimezone(PERTH).date()


def get_stall_state(
    polling_place: PollingPlaces | None, location_info: dict | None
) -> str | None:
    """
    Return the state a stall is in: its booth's state, else the state in an unofficial stall's location.

    Returns None when neither is known. The location's state is free text and may not be a
    real state; is_election_open() treats anything it doesn't recognise as unknown.
    """
    if polling_place is not None:
        return polling_place.state
    if location_info is not None:
        return location_info.get("state")
    return None


def is_election_open(
    election: Elections, state: str | None = None, now: datetime | None = None
) -> bool:
    """
    Return whether an election still accepts submissions and edits (doc 15 §5.3, round 129).

    An election is open until the end of polling day in its state's time zone. Federal
    elections use `state` (the booth's state, or an unofficial stall's location state); with
    no recognised state they use Perth, the latest time zone, so nothing closes early.
    The cases in shared/test-vectors/election_open.json pin this rule for Django and the site.

    election: the election to check.
    state: a state code such as "NSW"; only used for federal elections.
    now: the time to check at (aware datetime); defaults to the current time.

    Example: a NSW election on 2027-03-27 is open at 23:59 AEDT that day and closed at 00:01.
    """
    if now is None:
        now = timezone.now()

    if str(election.jurisdiction) == PollingPlaceJurisdiction.AUS:
        time_zone = STATE_TIME_ZONES.get(state, PERTH)
    else:
        time_zone = STATE_TIME_ZONES[str(election.jurisdiction).upper()]

    return now.astimezone(time_zone).date() <= get_polling_date(election)


def get_local_date(state: str | None, now: datetime | None = None) -> date:
    """
    Return today's date in a state's time zone.

    state: a state code such as "NSW". Overseas, an unrecognised state or None use
        Django's TIME_ZONE (Perth), as the rule did before.
    now: the time to check at (aware datetime); defaults to the current time.

    Example: at 2027-03-26T14:30Z it's 2027-03-27 in "NSW" and 2027-03-26 in "WA".
    """
    if now is None:
        now = timezone.now()

    time_zone = STATE_TIME_ZONES.get(state, timezone.get_default_timezone())
    return now.astimezone(time_zone).date()


def is_it_election_day(
    election: Elections, state: str | None, now: datetime | None = None
) -> bool:
    """
    Return whether it's polling day where the booth is, for run-out and red-cross tip-offs.

    Uses the booth's own state (an unofficial stall's location state), not the
    election's, so a federal election's polling day runs per booth (maintainer, 2026-12-05).

    election: the election being submitted against.
    state: the booth's state, from get_stall_state(); see get_local_date() for the fallback.
    now: the time to check at (aware datetime); defaults to the current time.

    Example: for a NSW booth on a 2027-03-27 polling day, true from 00:00 to 23:59 Sydney time.
    """
    return get_local_date(state, now) == get_polling_date(election)


def cache_rehydration_on_init_tasks():
    # Rehydrate the cache for all active elections (starting with the primary election)
    # A11: deliberately not queue_election_publish(). This runs from ready() before
    # `migrate`, so bumping data_version here would fail on an unmigrated schema,
    # and nothing has changed to publish. A25 removes this function.
    for election in get_active_elections().order_by("-is_primary").values("id"):
        task_regenerate_cached_election_data.delay(election_id=election["id"])


def getGamifiedElectionStats(electionId):
    """
    Retrieve stats on who's made changes to polling booths for a given election.
    """
    user_stats = []

    nomsChangesByUser = (
        PollingPlaceNoms.history.filter(
            id__in=PollingPlaces.objects.filter(election_id=electionId, status="Active")
            .exclude(noms_id__isnull=True)
            .values("noms_id")
        )
        .values("history_user_id")
        .annotate(total=Count("id", distinct=True))
        .order_by("total")
    )

    for history in nomsChangesByUser:
        user = User.objects.get(id=history["history_user_id"])

        user_stats.append(
            {
                "id": user.id,
                # Handle people with two first names
                "name": user.first_name.split(" ")[0],
                "initials": f"{user.first_name[:1]}{user.last_name[:1]}",
                "image_url": user.profile.profile_image_url,
                "total": history["total"],
            }
        )

    return user_stats
