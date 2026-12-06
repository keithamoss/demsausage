from django.contrib.auth.models import User
from django.contrib.gis.db import models
from django.contrib.postgres.indexes import GinIndex
from django.db.models import JSONField
from model_utils import FieldTracker
from simple_history.models import HistoricalRecords

from demsausage.app.enums import (
    MetaPollingPlaceContactCategory,
    MetaPollingPlaceContactType,
    MetaPollingPlaceJurisdiction,
    MetaPollingPlaceLinkType,
    MetaPollingPlaceStatus,
    MetaPollingPlaceTaskCategory,
    MetaPollingPlaceTaskOutcome,
    MetaPollingPlaceTaskStatus,
    MetaPollingPlaceTaskType,
    PollingPlaceChanceOfSausage,
    PollingPlaceJurisdiction,
    PollingPlaceState,
    PollingPlaceStatus,
    PollingPlaceWheelchairAccess,
    ProfileSettings,
    StallStatus,
    StallSubmitterType,
    StallTipOffSource,
    TaskStatus,
)
from demsausage.app.managers import PollingPlacesManager
from demsausage.app.sausage.ulids import new_ulid
from demsausage.app.schemas import noms_schema, stall_location_info_schema
from demsausage.app.validators import JSONSchemaValidator
from demsausage.util import make_logger

logger = make_logger(__name__)

# Create your models here.


class CompilationError(Exception):
    pass


def default_profile_settings():
    return {}


class Profile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    profile_image_url = models.URLField(blank=False)
    is_approved = models.BooleanField(default=False)
    settings = JSONField(default=default_profile_settings, blank=True)

    tracker = FieldTracker()

    def __str__(self):
        return self.user.username

    def merge_settings(self, settings):
        for item, val in settings.items():
            if ProfileSettings.has_value(item) is True:
                if item not in self.settings and type(val) is dict:
                    self.settings[item] = {}

                # If a specific column position object is null then we want to remove it completely
                if item == "column_positions":
                    columnId = next(iter(val.keys()))
                    columnSettings = next(iter(val.values()))
                    if columnSettings is None:
                        if columnId in self.settings[item]:
                            del self.settings[item][columnId]
                        continue

                if type(self.settings[item]) is dict:
                    self.settings[item] = {**self.settings[item], **val}
                else:
                    self.settings[item] = val


class AllowedUsers(models.Model):
    "Our whitelist of allowed users"

    email = models.EmailField(unique=True, blank=False)


# A12: written only by queue_election_publish() and the publisher, with .update().
ELECTION_PUBLISH_STATE_FIELDS = (
    "data_version",
    "data_changed_at",
    "published_version",
    "published_at",
    "last_publish_error",
    "map_image_key",
    "map_image_failures",
)


class Elections(models.Model):
    "Our information about each election we've covered."

    old_id = models.IntegerField(null=True)
    geom = models.PolygonField(null=False)
    name = models.TextField(unique=True)
    short_name = models.TextField(unique=True)
    is_test = models.BooleanField(default=False)
    is_hidden = models.BooleanField(default=False)
    is_primary = models.BooleanField(default=False)
    is_federal = models.BooleanField(default=False)
    is_state = models.BooleanField(default=False)
    polling_places_loaded = models.BooleanField(default=False)
    election_day = models.DateTimeField()
    jurisdiction = models.TextField(
        choices=[(tag, tag.value) for tag in PollingPlaceJurisdiction]
    )
    analytics_stats_saved = models.BooleanField(default=False, blank=True, null=True)

    # Publish state (A12, doc 15 §5.2). queue_election_publish() bumps data_version
    # after each committed change; the publisher records what it last wrote.
    data_version = models.IntegerField(default=0)
    data_changed_at = models.DateTimeField(null=True, blank=True)
    published_version = models.IntegerField(default=0)
    published_at = models.DateTimeField(null=True, blank=True)
    last_publish_error = models.TextField(blank=True)
    map_image_key = models.TextField(blank=True)
    map_image_failures = models.IntegerField(default=0)

    def save(self, *args, **kwargs):
        """
        Save the election without writing its publish-state columns.

        A saved instance can hold stale publish state: the loader keeps one for
        the whole load, while approvals bump `data_version` after they commit.
        Writing it back would move the version backwards, so the next publish
        could reuse a version that was already published and be skipped. New
        rows, and saves that name `update_fields`, are saved as usual.
        """
        if not self._state.adding and kwargs.get("update_fields") is None:
            kwargs["update_fields"] = [
                field.name
                for field in self._meta.concrete_fields
                if not field.primary_key
                and field.name not in ELECTION_PUBLISH_STATE_FIELDS
            ]
        super().save(*args, **kwargs)


class PollingPlaceFacilityType(models.Model):
    "Our list of known types of polling place (e.g. Community Hall, Public School, ..."

    name = models.TextField()


class MetaPollingPlaces(models.Model):
    "The meta polling places that we quality control and maintain as our own 'authoritative' list that all PollingPlaces link back to."

    # Meta fields
    status = models.TextField(
        choices=[(tag, tag.value) for tag in MetaPollingPlaceStatus],
        default=MetaPollingPlaceStatus.DRAFT,
    )
    created_on = models.DateTimeField(auto_now_add=True)
    modified_on = models.DateTimeField(auto_now=True, null=True)

    # Core fields
    name = models.TextField(blank=False)
    premises = models.TextField(blank=True)

    # Address fields
    address_1 = models.TextField(
        blank=True
    )  # @TODO Switch address_1 to blank=False once we've done the address matching and validation work
    address_2 = models.TextField(blank=True)
    address_3 = models.TextField(blank=True)
    locality = models.TextField(blank=True)
    postcode = models.TextField(blank=True, max_length=4)
    jurisdiction = models.TextField(
        choices=[(tag, tag.value) for tag in MetaPollingPlaceJurisdiction],
        blank=True,
        null=True,
    )
    overseas = models.BooleanField(null=False)

    # Geospatial fields
    geom_location = models.PointField(geography=True)
    geom_boundary = models.PolygonField(geography=True, blank=True, null=True)

    # Facility-related fields
    facility_type = models.ForeignKey(
        PollingPlaceFacilityType, on_delete=models.PROTECT, blank=True, null=True
    )
    wheelchair_access = models.TextField(
        choices=[(tag, tag.value) for tag in PollingPlaceWheelchairAccess], blank=False
    )
    wheelchair_access_description = models.TextField(blank=True)

    # Value-added fields
    chance_of_sausage = JSONField(default=dict, blank=True)

    history = HistoricalRecords()
    tracker = FieldTracker()


class MetaPollingPlacesTasks(models.Model):
    "The tasks log for MetaPollingPlaces."

    meta_polling_place = models.ForeignKey(MetaPollingPlaces, on_delete=models.PROTECT)

    # Meta fields
    status = models.TextField(
        choices=[(tag, tag.value) for tag in MetaPollingPlaceTaskStatus],
        default=MetaPollingPlaceTaskStatus.IN_PROGRESS,
        blank=False,
    )
    created_on = models.DateTimeField(auto_now_add=True)

    # Core fields
    job_name = models.TextField(blank=False)
    category = models.TextField(
        choices=[(tag, tag.value) for tag in MetaPollingPlaceTaskCategory],
        blank=False,
    )
    type = models.TextField(
        choices=[(tag, tag.value) for tag in MetaPollingPlaceTaskType],
        blank=False,
    )

    # Outcome fields
    outcome = models.TextField(
        choices=[(tag, tag.value) for tag in MetaPollingPlaceTaskOutcome],
        blank=True,
    )
    actioned_on = models.DateTimeField(blank=True, null=True)
    actioned_by = models.ForeignKey(
        User, on_delete=models.PROTECT, blank=True, null=True
    )

    history = HistoricalRecords()
    tracker = FieldTracker()


class MetaPollingPlacesRemarks(models.Model):
    "The remarks log for MetaPollingPlaces."

    meta_polling_place = models.ForeignKey(MetaPollingPlaces, on_delete=models.PROTECT)

    # Meta fields
    created_on = models.DateTimeField(auto_now_add=True)
    modified_on = models.DateTimeField(auto_now=True, null=True)

    # Core fields
    text = models.TextField(blank=False)
    user = models.ForeignKey(User, on_delete=models.PROTECT, blank=True, null=True)
    meta_polling_place_task = models.ForeignKey(
        MetaPollingPlacesTasks, on_delete=models.PROTECT, null=True, blank=True
    )

    history = HistoricalRecords()
    tracker = FieldTracker()


class MetaPollingPlacesContacts(models.Model):
    "The contacts register for MetaPollingPlaces."

    meta_polling_place = models.ForeignKey(MetaPollingPlaces, on_delete=models.PROTECT)

    # Meta fields
    created_on = models.DateTimeField(auto_now_add=True)
    modified_on = models.DateTimeField(auto_now=True, null=True)

    # Core fields
    type = models.TextField(
        choices=[(tag, tag.value) for tag in MetaPollingPlaceContactType],
        blank=False,
    )
    contact_email = models.EmailField(blank=False)
    category = models.TextField(
        choices=[(tag, tag.value) for tag in MetaPollingPlaceContactCategory],
        blank=False,
    )

    history = HistoricalRecords()
    tracker = FieldTracker()


class MetaPollingPlacesLinks(models.Model):
    "The links register for MetaPollingPlaces."

    meta_polling_place = models.ForeignKey(MetaPollingPlaces, on_delete=models.PROTECT)

    # Meta fields
    created_on = models.DateTimeField(auto_now_add=True)
    modified_on = models.DateTimeField(auto_now=True, null=True)

    # Core fields
    type = models.TextField(
        choices=[(tag, tag.value) for tag in MetaPollingPlaceLinkType],
        blank=False,
    )
    url = models.URLField(blank=False)

    history = HistoricalRecords()
    tracker = FieldTracker()


class PollingPlaceNoms(models.Model):
    "Our crowdsauced information about the food, drink, et cetera that's available at a given polling place."

    noms = JSONField(
        default=None,
        blank=True,
        validators=[JSONSchemaValidator(limit_value=noms_schema)],
    )
    name = models.TextField(blank=True)
    description = models.TextField(blank=True)
    opening_hours = models.TextField(blank=True)
    favourited = models.BooleanField(default=False)
    website = models.TextField(blank=True)
    extra_info = models.TextField(blank=True)
    first_report = models.DateTimeField(auto_now_add=True, null=True)
    latest_report = models.DateTimeField(auto_now=True, null=True)
    source = models.TextField(blank=True)
    deleted = models.BooleanField(default=False)

    history = HistoricalRecords()
    tracker = FieldTracker()

    class Meta:
        indexes = [GinIndex(fields=["noms"])]


# The fields the published files read (the points and card files, A15, and the
# export copy, A16); a change to any of them republishes the election.
PUBLISHED_NOMS_FIELDS = (
    "noms",
    "name",
    "description",
    "opening_hours",
    "website",
    # A16's export copy also publishes these. latest_report is left out: it
    # changes on every save, so it's republished along with whatever changed.
    "favourited",
    "extra_info",
)
PUBLISHED_BOOTH_FIELDS = (
    "status",
    "noms",
    "name",
    "premises",
    "state",
    "geom",
    "address",
    "divisions",
    "entrance_desc",
    "booth_info",
    "wheelchair_access",
    "wheelchair_access_description",
    "chance_of_sausage",
    "ec_id",
    # A16's export copy also publishes these, and stats read vote counts from extras.
    "extras",
    "opening_hours",
    "facility_type",
)


class PollingPlaces(models.Model):
    "Our information about each polling place sauced from the relevant Electoral Commission."

    old_id = models.IntegerField(null=True)
    meta_polling_place = models.ForeignKey(
        MetaPollingPlaces, on_delete=models.PROTECT, null=True
    )
    election = models.ForeignKey(Elections, on_delete=models.PROTECT)
    noms = models.OneToOneField(
        PollingPlaceNoms,
        on_delete=models.PROTECT,
        null=True,
        related_name="polling_place",
    )
    geom = models.PointField(geography=True)
    name = models.TextField()
    facility_type = models.ForeignKey(
        PollingPlaceFacilityType, on_delete=models.PROTECT, null=True
    )
    premises = models.TextField(blank=True)
    address = models.TextField()
    divisions = JSONField(default=list, blank=True)
    state = models.TextField(choices=[(tag, tag.value) for tag in PollingPlaceState])
    wheelchair_access = models.TextField(
        choices=[(tag, tag.value) for tag in PollingPlaceWheelchairAccess]
    )
    wheelchair_access_description = models.TextField(blank=True)
    entrance_desc = models.TextField(blank=True)
    opening_hours = models.TextField(blank=True)
    booth_info = models.TextField(blank=True)
    status = models.TextField(
        choices=[(tag, tag.value) for tag in PollingPlaceStatus],
        default=PollingPlaceStatus.DRAFT,
    )
    chance_of_sausage = models.IntegerField(
        choices=[(tag, tag.value) for tag in PollingPlaceChanceOfSausage], null=True
    )
    chance_of_sausage_stats = JSONField(default=dict, blank=True)
    extras = JSONField(default=dict, blank=True)
    ec_id = models.IntegerField(null=True)
    internal_notes = models.TextField(blank=True)

    # A15: tracks what the points and card files publish (signals.py).
    tracker = FieldTracker(fields=PUBLISHED_BOOTH_FIELDS)
    objects = PollingPlacesManager()

    class Meta:
        indexes = [models.Index(fields=["election"])]


class IPAddressHistoricalModel(models.Model):
    """
    Abstract model for history models tracking the IP address.
    """

    # Doesn't work with CloudFlare in production (we get two comma separated IP addresses - CloudFlare's and the users)
    # This is just for record keeping, so we'll just store it as a text field for now.
    # ip_address = models.GenericIPAddressField(_('IP address'), null=True)
    ip_address = models.TextField(null=True)

    class Meta:
        abstract = True


class Stalls(models.Model):
    "Stalls submitted to us by users."

    old_id = models.IntegerField(null=True)
    # The public stall id used in links (A8); `id` stays internal.
    ulid = models.CharField(
        max_length=26, unique=True, default=new_ulid, editable=False
    )
    election = models.ForeignKey(Elections, on_delete=models.PROTECT)
    name = models.TextField(blank=False)
    description = models.TextField()
    opening_hours = models.TextField(blank=True)
    website = models.TextField(blank=True)
    noms = JSONField(
        default=None, validators=[JSONSchemaValidator(limit_value=noms_schema)]
    )
    location_info = JSONField(
        default=None,
        null=True,
        validators=[JSONSchemaValidator(limit_value=stall_location_info_schema)],
    )
    email = models.EmailField()
    polling_place = models.ForeignKey(
        PollingPlaces, on_delete=models.PROTECT, null=True
    )
    reported_timestamp = models.DateTimeField(auto_now_add=True)
    owner_edit_timestamp = models.DateTimeField(null=True)
    triaged_on = models.DateTimeField(null=True)
    triaged_by = models.ForeignKey(User, on_delete=models.PROTECT, null=True)
    status = models.TextField(
        choices=[(tag, tag.value) for tag in StallStatus], default=StallStatus.PENDING
    )
    previous_status = models.TextField(
        choices=[(tag, tag.value) for tag in StallStatus], default=None, null=True
    )
    mail_confirmed = models.BooleanField(default=True)
    submitter_type = models.TextField(
        choices=[(tag, tag.value) for tag in StallSubmitterType], blank=True
    )
    tipoff_source = models.TextField(
        choices=[(tag, tag.value) for tag in StallTipOffSource], blank=True
    )
    tipoff_source_other = models.TextField(blank=True)

    history = HistoricalRecords(
        bases=[
            IPAddressHistoricalModel,
        ]
    )
    tracker = FieldTracker()


class MailgunEvents(models.Model):
    "Information sent back about emails delivered, opened, et cetera."

    timestamp = models.DateTimeField()
    event_type = models.TextField()
    payload = JSONField(default=None, blank=True)


class PollingPlaceLoaderEvents(models.Model):
    "Logs from the polling place loader."

    timestamp = models.DateTimeField()
    payload = JSONField(default=None, blank=True)


class ElectoralBoundaries(models.Model):
    "Federal and state electoral boundaries"

    loader_id = models.TextField()
    geom = models.MultiPolygonField(null=False)
    election_ids = JSONField(default=list, blank=True)
    division_name = models.TextField()
    state = models.TextField(choices=[(tag, tag.value) for tag in PollingPlaceState])
    extras = JSONField(default=dict, blank=True)
    loaded = models.DateField(auto_now_add=True)

    class Meta:
        unique_together = ("division_name", "loader_id")


class TaskResults(models.Model):
    "The result store for our task queue"

    job_id = models.TextField()
    job_name = models.TextField()
    job_func_name = models.TextField()
    queue = models.TextField()
    worker = models.TextField()
    status = models.TextField(choices=[(tag, tag.value) for tag in TaskStatus])
    result = JSONField(default=None, blank=True, null=True)
    meta = JSONField(default=None, blank=True, null=True)
    job_args = JSONField(default=None, blank=True, null=True)
    job_kwargs = JSONField(default=None, blank=True, null=True)
    date_enqueued = models.DateTimeField()
    date_done = models.DateTimeField()
