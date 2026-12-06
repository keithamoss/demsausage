from django.contrib.auth.models import User
from django.contrib.gis.db.models.functions import Distance
from django.core.cache import cache
from django.db.models import Case, Count, F, Q, TextField, Value, When
from django.db.models.functions import TruncDay
from jsonschema import validate
from jsonschema.exceptions import ValidationError as JSONSchemaValidationError
from rest_framework import serializers
from rest_framework_gis.fields import GeometryField
from rest_framework_gis.serializers import GeoFeatureModelSerializer

from demsausage.app.enums import (
    MetaPollingPlaceStatus,
    MetaPollingPlaceTaskCategory,
    MetaPollingPlaceTaskOutcome,
    MetaPollingPlaceTaskStatus,
    PollingPlaceNomsChangeReason,
    PollingPlaceStatus,
    StallStatus,
    StallSubmitterType,
)
from demsausage.app.models import (
    Elections,
    MailgunEvents,
    MetaPollingPlaces,
    MetaPollingPlacesLinks,
    MetaPollingPlacesRemarks,
    MetaPollingPlacesTasks,
    PollingPlaceFacilityType,
    PollingPlaceLoaderEvents,
    PollingPlaceNoms,
    PollingPlaces,
    Profile,
    Stalls,
)
from demsausage.app.sausage.election_benchmark import (
    get_election_benchmark,
    is_election_active,
)
from demsausage.app.sausage.elections import (
    get_election_stats_cache_key,
    getGamifiedElectionStats,
)
from demsausage.app.sausage.polling_places import find_by_distance
from demsausage.app.schemas import noms_schema, stall_location_info_schema
from demsausage.util import daterange, get_or_none, get_url_safe_election_name


class HistoricalRecordField(serializers.ListField):
    child = serializers.DictField()

    def to_representation(self, data):
        return super().to_representation(data.values())


class ProfileSerializer(serializers.HyperlinkedModelSerializer):
    class Meta:
        model = Profile
        fields = ("is_approved", "settings")


class UserSerializer(serializers.HyperlinkedModelSerializer):
    is_approved = serializers.BooleanField(source="profile.is_approved")
    settings = serializers.JSONField(source="profile.settings")

    name = serializers.SerializerMethodField()
    initials = serializers.SerializerMethodField()

    def get_name(self, obj):
        return "{} {}".format(obj.first_name, obj.last_name)

    def get_initials(self, obj):
        return "{}{}".format(obj.first_name[:1], obj.last_name[:1])

    class Meta:
        model = User
        fields = (
            "id",
            # 'url',
            "username",
            "first_name",
            "last_name",
            "name",
            "initials",
            "email",
            "is_staff",
            "date_joined",
            "groups",
            "is_approved",
            "settings",
        )


class ElectionURLSafeNameCharField(serializers.CharField):
    """Serializer for CharField -- creates a URL safe version of the election name"""

    # "New South Wales Election 2023" to "new_south_wales_election_2023"

    def to_representation(self, value):
        return get_url_safe_election_name(value)


class ElectionsSerializer(serializers.ModelSerializer):
    name_url_safe = ElectionURLSafeNameCharField(source="name", allow_null=False)

    class Meta:
        model = Elections
        fields = (
            "id",
            "name",
            "name_url_safe",
            "short_name",
            "geom",
            "is_test",
            "is_hidden",
            "is_primary",
            "is_federal",
            "is_state",
            "election_day",
            "polling_places_loaded",
            "jurisdiction",
        )

    # Prevents us from editing existing elections (e.g. When we were setting the new bounding boxes)
    # def validate_election_day(self, value):
    #     if value.date() <= datetime.now(pytz.utc).date():
    #         raise serializers.ValidationError("Election day must be a day in the future")
    #     return value


class ElectionsCreationSerializer(ElectionsSerializer):
    class Meta:
        model = Elections
        fields = (
            "name",
            "short_name",
            "geom",
            "is_test",
            "is_hidden",
            "is_federal",
            "is_state",
            "election_day",
            "jurisdiction",
        )


class ElectionsStatsSerializer(ElectionsSerializer):
    stats = serializers.SerializerMethodField()

    class Meta:
        model = Elections
        fields = (
            "id",
            "name",
            "name_url_safe",
            "short_name",
            "geom",
            "is_test",
            "is_hidden",
            "is_primary",
            "is_federal",
            "is_state",
            "election_day",
            "polling_places_loaded",
            "analytics_stats_saved",
            "jurisdiction",
            "stats",
        )

    def get_stats(self, obj):  # noqa: C901
        def _get_by_source():
            return (
                PollingPlaceNoms.objects.filter(
                    polling_place__election_id=obj.id,
                    polling_place__status=PollingPlaceStatus.ACTIVE,
                    deleted=False,
                )
                .annotate(
                    source_label=Case(
                        When(source="", then=Value("Unknown")),
                        default=F("source"),
                        output_field=TextField(),
                    )
                )
                .values("source_label")
                .annotate(count=Count("id"))
                .order_by("-count")
            )

        def _get_subs_by_type_and_day():
            min_date = None
            max_date = None
            data = {}

            for item in (
                Stalls.objects.filter(election_id=obj.id)
                .exclude(submitter_type="")
                .annotate(day=TruncDay("reported_timestamp"))
                .values("submitter_type", "day")
                .annotate(count=Count("id"))
            ):
                if item["day"] not in data:
                    data[item["day"]] = {"day": item["day"]}

                    # Fill with empty fields for each status
                    for tag in StallSubmitterType:
                        data[item["day"]][tag] = None

                data[item["day"]][item["submitter_type"]] = item["count"]

                if min_date is None or item["day"] < min_date:
                    min_date = item["day"]
                if max_date is None or item["day"] > max_date:
                    max_date = item["day"]

            # Fill in any blank days so the series is continuous
            if min_date is not None and max_date is not None:
                for date in daterange(min_date, max_date):
                    if date not in data:
                        data[date] = {"day": date}

                        # Fill with empty fields for each status
                        for tag in StallSubmitterType:
                            data[date][tag] = None

            # Sort in descending order so the chart runs in the right order
            sorted_data = {key: data[key] for key in sorted(data)}
            return sorted_data.values()

        def _get_subs_by_category():
            pollingPlacesWithNomsAndNoStall = (
                PollingPlaces.objects.filter(
                    election_id=obj.id,
                    status=PollingPlaceStatus.ACTIVE,
                )
                .filter(noms__isnull=False, noms__deleted=False, stalls__isnull=True)
                .count()
            )

            # Build the shared subquery once and materialise the annotated history
            # queryset into a list so we can derive both counts in Python without
            # hitting the database twice.
            active_noms_ids = PollingPlaces.objects.filter(
                election_id=obj.id,
                status=PollingPlaceStatus.ACTIVE,
                noms__isnull=False,
                noms__deleted=False,
            ).values_list("noms_id", flat=True)

            noms_history_annotated = list(
                PollingPlaceNoms.history.filter(id__in=active_noms_ids)
                .values("id")
                .annotate(
                    has_added_directly=Count(
                        "id",
                        filter=Q(
                            history_change_reason=PollingPlaceNomsChangeReason.ADDED_DIRECTLY
                        ),
                    ),
                    has_approval=Count(
                        "id",
                        filter=Q(
                            history_change_reason__in=[
                                PollingPlaceNomsChangeReason.APPROVED_AUTOMATIC,
                                PollingPlaceNomsChangeReason.APPROVED_MANUAL,
                                PollingPlaceNomsChangeReason.APPROVED_UNOFFICIAL,
                            ]
                        ),
                    ),
                )
            )

            pollingPlaceNomsAddedDirectlyAndAlsoWithApprovedSubs = sum(
                1
                for item in noms_history_annotated
                if item["has_added_directly"] > 0 and item["has_approval"] > 0
            )

            pollingPlacesNomsWithApprovedSubsAndNotDirectlySourced = sum(
                1
                for item in noms_history_annotated
                if item["has_added_directly"] == 0 and item["has_approval"] > 0
            )

            return {
                "team_sausage": pollingPlacesWithNomsAndNoStall,
                "team_sausage_and_crowdsauced": pollingPlaceNomsAddedDirectlyAndAlsoWithApprovedSubs,
                "solely_crowdsauced": pollingPlacesNomsWithApprovedSubsAndNotDirectlySourced,
            }

        def _get_triage_actions_by_day():  # noqa: C901
            min_date = None
            max_date = None
            data = {}

            for item in (
                Stalls.history.filter(election_id=obj.id)
                .exclude(triaged_on=None)
                .exclude(status=StallStatus.PENDING)
                .annotate(day=TruncDay("triaged_on"))
                .values("status", "day")
                .annotate(count=Count("id"))
            ):
                if item["day"] not in data:
                    data[item["day"]] = {"day": item["day"]}

                    # Fill with empty fields for each status
                    for tag in StallStatus:
                        if tag != StallStatus.PENDING:
                            data[item["day"]][tag] = None

                data[item["day"]][item["status"]] = item["count"]

                if min_date is None or item["day"] < min_date:
                    min_date = item["day"]
                if max_date is None or item["day"] > max_date:
                    max_date = item["day"]

            # Fill in any blank days so the series is continuous
            if min_date is not None and max_date is not None:
                for date in daterange(min_date, max_date):
                    if date not in data:
                        data[date] = {"day": date}

                        # Fill with empty fields for each status
                        for tag in StallStatus:
                            if tag != StallStatus.PENDING:
                                data[date][tag] = None

            # Sort in descending order so the chart runs in the right order
            sorted_data = {key: data[key] for key in sorted(data)}
            return sorted_data.values()

        def _get_top_submitters():
            # Not sure why it was a two-layer list
            return (
                Stalls.objects.filter(election_id=obj.id)
                .values("email")
                .annotate(count=Count("id"))
                .order_by("-count")
                .exclude(count__lte=1),
            )[0]

        is_inactive = not is_election_active(obj)

        if is_inactive:
            # Assumes deployment restarts Memcached, clearing stale stats payloads.
            cached = cache.get(get_election_stats_cache_key(obj.id))
            if cached is not None:
                return cached

        result = {
            "with_data": PollingPlaces.objects.filter(
                election=obj.id, status=PollingPlaceStatus.ACTIVE
            )
            .filter(noms__deleted=False)
            .count(),
            "total": PollingPlaces.objects.filter(
                election=obj.id, status=PollingPlaceStatus.ACTIVE
            ).count(),
            "by_source": [
                {"source": row["source_label"], "count": row["count"]}
                for row in _get_by_source()
            ],
            "subs_by_type_and_day": list(_get_subs_by_type_and_day()),
            "subs_by_category": _get_subs_by_category(),
            "triage_actions_by_day": list(_get_triage_actions_by_day()),
            "top_submitters": list(_get_top_submitters()),
            "noms_changes_by_user": getGamifiedElectionStats(obj.id),
            "benchmark": get_election_benchmark(obj),
        }

        if is_inactive:
            cache.set(
                get_election_stats_cache_key(obj.id), result, timeout=60 * 60
            )  # 1 hour

        return result


class NomsBooleanJSONField(serializers.JSONField):
    """Serializer for JSONField -- required to create the `other` boolean flag for the GeoJSON response"""

    def to_representation(self, value):
        if len(value) == 0:
            return value

        # Filter out "no data" reports (i.e. For the purposes of the map we don't care that a polling place doesn't have sausage, only that it does)
        new_value = {}
        for key, val in value.items():
            if key == "free_text":
                if val is not None:
                    new_value[key] = True
            elif val is True:
                new_value[key] = val
        return new_value


class JSONSchemaField(serializers.JSONField):
    # Custom field that validates incoming data against JSONSchema,
    # Then, if successful, will store it as a string.
    # https://stackoverflow.com/a/37769847

    def __init__(self, schema, *args, **kwargs):
        super(JSONSchemaField, self).__init__(*args, **kwargs)
        self.schema = schema

    def to_internal_value(self, data):
        try:
            validate(data, self.schema)
        except JSONSchemaValidationError as e:
            raise serializers.ValidationError(e.message)

        return super(JSONSchemaField, self).to_internal_value(data)


class PollingPlaceFacilityTypeSerializer(serializers.ModelSerializer):
    class Meta:
        model = PollingPlaceFacilityType

        fields = ("id", "name")


class PollingPlaceNomsSerializer(serializers.ModelSerializer):
    """
    The public view of a polling place's stall (noms) record.

    Leaves out `source`, which can hold emails and URLs (A9, rounds 54-55).
    Admin routes and admin writes use `PollingPlaceNomsAdminSerializer`.
    """

    noms = JSONSchemaField(noms_schema, default=dict)
    name = serializers.CharField(default="", allow_blank=True)
    description = serializers.CharField(default="", allow_blank=True)
    opening_hours = serializers.CharField(default="", allow_blank=True)
    favourited = serializers.BooleanField(required=False, default=False)
    website = serializers.CharField(default="", allow_blank=True)
    extra_info = serializers.CharField(default="", allow_blank=True)
    first_report = serializers.DateTimeField(allow_null=True, read_only=True)
    latest_report = serializers.DateTimeField(allow_null=True, read_only=True)

    # Important! Ensure records flagged as deleted aren't surfaced anywhere
    # This seems like the best way to do it? It seems fiddly / impossible to do it
    # at query-level in get_active_polling_place_queryset()
    def to_representation(self, obj):
        return super().to_representation(obj) if obj.deleted is False else None

    class Meta:
        model = PollingPlaceNoms

        fields = (
            "noms",
            "name",
            "description",
            "opening_hours",
            "favourited",
            "website",
            "extra_info",
            "first_report",
            "latest_report",
            "polling_place",
            "deleted",
        )

    def _check_noms_validity(self, validated_data):
        if (
            "noms" in validated_data and len(validated_data["noms"]) == 0
        ) or "noms" not in validated_data:
            raise serializers.ValidationError(
                "Polling place noms validation error: Noms cannot be empty"
            )

        if "noms" in validated_data:
            if "nothing" in validated_data["noms"] and len(validated_data["noms"]) > 1:
                raise serializers.ValidationError(
                    "Polling place noms validation error: 'Red Cross of Shame' cannot be mixed with other types of noms"
                )

            if "run_out" in validated_data["noms"] and len(validated_data["noms"]) < 2:
                raise serializers.ValidationError(
                    "Polling place noms validation error: 'Run Out' requires at least one other type of noms"
                )

    def update(self, instance, validated_data):
        self._check_noms_validity(validated_data)
        return super(PollingPlaceNomsSerializer, self).update(instance, validated_data)

    def create(self, validated_data):
        self._check_noms_validity(validated_data)
        return super(PollingPlaceNomsSerializer, self).create(validated_data)


class PollingPlaceNomsAdminSerializer(PollingPlaceNomsSerializer):
    """
    The admin view of a stall (noms) record: the public fields plus `source`.

    Use it for every admin read and every write that may carry `source`
    (approvals, the admin polling place save), or `source` is silently dropped.
    """

    source = serializers.CharField(default="", allow_blank=True)

    class Meta(PollingPlaceNomsSerializer.Meta):
        fields = PollingPlaceNomsSerializer.Meta.fields + ("source",)


# Ref: https://stackoverflow.com/a/47717079/7368493
class PollingPlaceNomsWithHistorySerializer(PollingPlaceNomsSerializer):
    history = HistoricalRecordField(read_only=True)

    class Meta:
        model = PollingPlaceNoms

        fields = PollingPlaceNomsSerializer.Meta.fields + ("history",)


class PollingPlacesSerializer(serializers.ModelSerializer):
    chance_of_sausage = serializers.IntegerField(allow_null=True, read_only=True)
    facility_type = serializers.CharField(source="facility_type.name", allow_null=True)
    stall = PollingPlaceNomsSerializer(source="noms", required=False)

    class Meta:
        model = PollingPlaces
        geo_field = "geom"

        fields = (
            "id",
            "name",
            "geom",
            "facility_type",
            "booth_info",
            "wheelchair_access",
            "wheelchair_access_description",
            "entrance_desc",
            "opening_hours",
            "premises",
            "address",
            "divisions",
            "state",
            "chance_of_sausage",
            "stall",
            "facility_type",
            "ec_id",
            "extras",
        )

    def _update_facility_type(self, validated_data):
        try:
            if (
                "facility_type" in validated_data
                and validated_data["facility_type"]["name"] is not None
            ):
                return PollingPlaceFacilityType.objects.get(
                    name=validated_data.pop("facility_type")["name"]
                )
        except Exception as e:
            raise serializers.ValidationError(
                "Polling place facility type validation error: {}".format(e)
            )

    def _update_or_create_stall(self, instance, validated_data):
        try:
            if "noms" in validated_data:
                data = {
                    **dict(validated_data.pop("noms")),
                    **{"polling_place": instance.id},
                }

                # A polling place with an existing noms record that's changing
                if instance.noms is not None:
                    stall_serializer = PollingPlaceNomsAdminSerializer(
                        PollingPlaceNoms.objects.get(id=instance.noms.id), data=data
                    )
                else:
                    # A polling place that's adding a new noms record
                    stall_serializer = PollingPlaceNomsAdminSerializer(data=data)

                if stall_serializer.is_valid(raise_exception=True):
                    stall_serializer.save()
                    return stall_serializer.instance
                else:
                    raise serializers.ValidationError(stall_serializer.errors)
        except Exception as e:
            raise serializers.ValidationError(
                "Polling place noms validation error: {}".format(e)
            )

    def update(self, instance, validated_data):
        if "facility_type" in validated_data:
            validated_data["facility_type"] = self._update_facility_type(validated_data)

        if "noms" in validated_data:
            validated_data["noms"] = self._update_or_create_stall(
                instance, validated_data
            )

        return super(PollingPlacesSerializer, self).update(instance, validated_data)

    def create(self, validated_data):
        if "facility_type" in validated_data:
            validated_data["facility_type"] = self._update_facility_type(validated_data)

        if "noms" in validated_data:
            validated_data["noms"] = self._update_or_create_stall(None, validated_data)

        return super(PollingPlacesSerializer, self).create(validated_data)


class PollingPlacesAdminSerializer(PollingPlacesSerializer):
    """A polling place for admin routes: its stall includes `source` (A9)."""

    stall = PollingPlaceNomsAdminSerializer(source="noms", required=False)


class PollingPlacesSerializerForLookup(PollingPlacesSerializer):
    has_approved_subs = serializers.SerializerMethodField()

    class Meta(PollingPlacesSerializer.Meta):
        fields = PollingPlacesSerializer.Meta.fields + ("has_approved_subs",)

    def get_has_approved_subs(self, obj):
        return (
            Stalls.history.filter(id__in=Stalls.objects.filter(polling_place_id=obj.id))
            .filter(status=StallStatus.APPROVED)
            .count()
            >= 1
        )


class PollingPlacesSerializerForMetaPollingPlaces(PollingPlacesSerializer):
    election_name = serializers.CharField(source="election.name", read_only=True)
    stall = serializers.SerializerMethodField()
    distance_from_meta_polling_place_metres = serializers.SerializerMethodField()

    class Meta(PollingPlacesSerializer.Meta):
        fields = [field for field in PollingPlacesSerializer.Meta.fields] + [
            "election_name",
            "stall",
            "distance_from_meta_polling_place_metres",
            "chance_of_sausage_stats",
        ]

    def get_stall(self, obj):
        return None if obj.noms is None else {"id": obj.noms_id, "noms": obj.noms.noms}

    def get_distance_from_meta_polling_place_metres(self, obj):
        return (
            PollingPlaces.objects.filter(id=obj.id)
            .annotate(distance=Distance("geom", obj.meta_polling_place.geom_location))
            .values("distance")
            .first()["distance"]
            .m
        )


class PollingPlacesCSVDownloadSerializer(PollingPlacesAdminSerializer):
    class Meta(PollingPlacesSerializer.Meta):
        fields = PollingPlacesSerializer.Meta.fields + ("chance_of_sausage_stats",)


class PollingPlacesManagementSerializer(PollingPlacesAdminSerializer):
    class Meta:
        model = PollingPlaces
        geo_field = "geom"

        fields = (
            "id",
            "name",
            "geom",
            "facility_type",
            "booth_info",
            "wheelchair_access",
            "wheelchair_access_description",
            "entrance_desc",
            "opening_hours",
            "premises",
            "address",
            "divisions",
            "state",
            "stall",
            "facility_type",
            "status",
            "election",
            "ec_id",
            "extras",
        )


class PollingPlacesInfoSerializer(PollingPlacesSerializer):
    class Meta:
        model = PollingPlaces
        fields = ("id", "name", "premises", "address", "state")


class PendingStallsPollingPlacesInfoWithNomsSerializer(PollingPlacesInfoSerializer):
    election_name_url_safe = ElectionURLSafeNameCharField(
        source="election.name", allow_null=False
    )
    previous_subs = serializers.SerializerMethodField()
    # Admin-only: the approval form sends `source` back, so it must see it (A9).
    stall = PollingPlaceNomsAdminSerializer(source="noms", read_only=True)

    class Meta:
        model = PollingPlaces
        fields = (
            "id",
            "election_id",
            "election_name_url_safe",
            "name",
            "premises",
            "address",
            "state",
            "stall",
            "previous_subs",
            "chance_of_sausage",
            "internal_notes",
        )

    def to_representation(self, obj):
        representation = super().to_representation(obj)

        stall_representation = representation.pop("stall")
        representation["stall"] = stall_representation

        return representation

    def get_previous_subs(self, obj):
        pollingPlaceStalls = Stalls.objects.filter(election_id=obj.election_id).filter(
            polling_place_id=obj.id
        )

        pollingPlaceStallsHistory = Stalls.history.filter(
            election_id=obj.election_id
        ).filter(polling_place_id=obj.id)

        return {
            "approved": pollingPlaceStalls.filter(
                Q(status=StallStatus.APPROVED) | Q(previous_status=StallStatus.APPROVED)
            ).count(),
            "approved_all_time": pollingPlaceStallsHistory.filter(
                status=StallStatus.APPROVED
            ).count(),
            "approved_owner_subs": pollingPlaceStalls.filter(
                Q(status=StallStatus.APPROVED) | Q(previous_status=StallStatus.APPROVED)
            )
            .filter(submitter_type=StallSubmitterType.OWNER)
            .count(),
            "approved_owner_subs_all_time": pollingPlaceStallsHistory.filter(
                status=StallStatus.APPROVED
            )
            .filter(submitter_type=StallSubmitterType.OWNER)
            .count(),
            "denied": pollingPlaceStalls.filter(
                Q(status=StallStatus.DECLINED) | Q(previous_status=StallStatus.DECLINED)
            ).count(),
            "denied_all_time": pollingPlaceStallsHistory.filter(
                status=StallStatus.DECLINED
            ).count(),
        }


# This ties to 'Project Cache'!
# We used it to generate the test data file that had full details for an election in the GeoJSON file.
# class PollingPlacesGeoJSONSerializer(GeoFeatureModelSerializer):
#     # noms = NomsBooleanJSONField(source="noms.noms", allow_null=True)
#     chance_of_sausage = serializers.IntegerField(allow_null=True, read_only=True)
#     # facility_type = serializers.CharField(source="facility_type.name", allow_null=True)
#     stall = PollingPlaceNomsSerializer(source="noms", required=False)

#     class Meta:
#         chance_of_sausage = serializers.IntegerField(allow_null=True, read_only=True)
#         # facility_type = serializers.CharField(
#         #     source="facility_type.name", allow_null=True
#         # )
#         stall = PollingPlaceNomsSerializer(source="noms", required=False)

#     class Meta:
#         model = PollingPlaces
#         geo_field = "geom"

#         fields = (
#             "id",
#             "name",
#             "geom",
#             # "facility_type",
#             "booth_info",
#             "wheelchair_access",
#             "wheelchair_access_description",
#             "entrance_desc",
#             "opening_hours",
#             "premises",
#             "address",
#             "divisions",
#             "state",
#             "chance_of_sausage",
#             "stall",
#             # "facility_type",
#             "ec_id",
#             "extras",
#         )


class PollingPlacesGeoJSONSerializer(GeoFeatureModelSerializer):
    noms = NomsBooleanJSONField(source="noms.noms", allow_null=True)

    class Meta:
        model = PollingPlaces
        geo_field = "geom"

        fields = ("id", "noms", "name", "premises", "state", "ec_id")

    def get_properties(self, instance, fields):
        props = {"noms": None}

        for field in fields:
            if field.source == "noms.noms":
                if instance.noms is not None and instance.noms.deleted is not True:
                    props = {
                        **props,
                        "noms": field.to_representation(instance.noms.noms),
                    }
            else:
                value = getattr(instance, field.source)
                props = {
                    **props,
                    **{
                        field.source: (
                            field.to_representation(value)
                            if value is not None
                            else None
                        )
                    },
                }

        return props


class PollingPlacesFlatJSONSerializer(PollingPlacesSerializer):
    def to_representation(self, obj):
        representation = super().to_representation(obj)

        geom_representation = representation.pop("geom")
        if geom_representation is not None and geom_representation["type"] == "Point":
            representation["lon"] = geom_representation["coordinates"][0]
            representation["lat"] = geom_representation["coordinates"][1]

        stall_representation = representation.pop("stall")
        if stall_representation is not None:
            if "noms" in stall_representation and (
                "deleted" not in stall_representation["noms"]
                or stall_representation["noms"]["deleted"] is not True
            ):
                noms_representation = stall_representation.pop("noms")
                for noms_name, prop in noms_schema["properties"].items():
                    if noms_name == "free_text":
                        representation[f"stall_noms_{noms_name}"] = (
                            noms_representation[noms_name]
                            if "free_text" in noms_representation
                            else ""
                        )
                    else:
                        representation[f"stall_noms_{noms_name}"] = (
                            1
                            if noms_name in noms_representation
                            and noms_representation[noms_name] is True
                            else 0
                        )

            for key in stall_representation:
                representation[f"stall_{key}"] = stall_representation[key]

        extras_representation = representation.pop("extras")
        if extras_representation is not None:
            for key in extras_representation:
                representation[f"extras_{key.lower()}"] = extras_representation[key]

        representation["divisions"] = (
            ", ".join(representation["divisions"])
            if representation["divisions"] is not None
            else ""
        )

        return representation


class DistanceFieldKilometres(serializers.CharField):
    """
    Make the result of the distance calculation friendlier for humans to read.
    """

    def to_representation(self, value):
        return round(float(value.km), 2)


class DistanceFieldMetres(serializers.CharField):
    """
    Make the result of the distance calculation friendlier for humans to read.
    """

    def to_representation(self, value):
        return round(float(value.m), 2)


class PollingPlaceSearchResultsSerializer(PollingPlacesSerializer):
    distance_km = DistanceFieldKilometres(source="distance")
    stall = PollingPlaceNomsSerializer(source="noms", required=False)

    class Meta:
        model = PollingPlaces
        geo_field = "geom"

        fields = (
            "id",
            "name",
            "geom",
            "facility_type",
            "booth_info",
            "wheelchair_access",
            "wheelchair_access_description",
            "entrance_desc",
            "opening_hours",
            "premises",
            "address",
            "divisions",
            "state",
            "chance_of_sausage",
            "stall",
            "facility_type",
            "distance_km",
        )


class StallsSerializer(serializers.ModelSerializer):
    name = serializers.CharField(required=True, allow_blank=False)
    description = serializers.CharField(required=True, allow_blank=False)
    opening_hours = serializers.CharField(required=False, allow_blank=True)
    website = serializers.CharField(required=False, allow_blank=True)
    noms = JSONSchemaField(noms_schema, required=True)
    location_info = JSONSchemaField(stall_location_info_schema, required=False)
    email = serializers.EmailField(required=True, allow_blank=False)
    election = serializers.PrimaryKeyRelatedField(queryset=Elections.objects)

    class Meta:
        model = Stalls
        fields = (
            "id",
            "name",
            "description",
            "opening_hours",
            "website",
            "noms",
            "location_info",
            "email",
            "election",
            "polling_place",
            "status",
            "previous_status",
            "triaged_on",
            "triaged_by",
            "reported_timestamp",
            "owner_edit_timestamp",
            "submitter_type",
            "tipoff_source",
            "tipoff_source_other",
        )

    def create(self, validated_data):
        return Stalls.objects.create(**validated_data)

    def validate_noms(self, value):
        if len(value.keys()) == 0:
            raise serializers.ValidationError(
                "One or more food/drink options must be selected"
            )
        return value

    def validate(self, data):
        if "election" in self.initial_data and isinstance(
            self.initial_data["election"], int
        ):
            election = get_or_none(Elections, id=self.initial_data["election"])
            if election is not None:
                if election.polling_places_loaded is True:
                    if (
                        "location_info" in self.initial_data
                        and self.initial_data["location_info"] is not None
                    ):
                        raise serializers.ValidationError(
                            "Stall location information not required when polling places are loaded"
                        )

                    if "polling_place" not in self.initial_data:
                        raise serializers.ValidationError(
                            "Polling place information is required when polling places are loaded"
                        )

                else:
                    if "location_info" not in self.initial_data:
                        raise serializers.ValidationError(
                            "Stall location information is required when polling places are loaded"
                        )

        # A stall's polling place must be in its own election: the election
        # decides the deadline, and the stall is shown with the booth.
        polling_place = data.get("polling_place")
        election = data.get("election")
        if (
            polling_place is not None
            and election is not None
            and polling_place.election_id != election.id
        ):
            raise serializers.ValidationError(
                "The polling place isn't part of this election"
            )

        return data


class StallsUserEditSerializer(StallsSerializer):
    """Read a stall for its submitter, and take their edits on resubmit.

    `status` and `submitter_type` are read-only: the view sets the status on
    resubmit (A5).
    """

    id = serializers.IntegerField(read_only=True)
    location_info = JSONSchemaField(stall_location_info_schema, read_only=True)
    election = serializers.PrimaryKeyRelatedField(read_only=True)
    polling_place = PollingPlacesInfoSerializer(read_only=True)
    status = serializers.CharField(read_only=True)
    submitter_type = serializers.CharField(read_only=True)

    class Meta:
        model = Stalls
        fields = (
            "id",
            "name",
            "description",
            "opening_hours",
            "website",
            "noms",
            "location_info",
            "email",
            "election",
            "polling_place",
            "status",
            "submitter_type",
            "owner_edit_timestamp",
        )


class StallsOwnerUserEditSerializer(StallsUserEditSerializer):
    pass


class StallsTipOffUserEditSerializer(StallsUserEditSerializer):
    tipoff_source = serializers.CharField(required=False, allow_blank=True)
    tipoff_source_other = serializers.CharField(required=False, allow_blank=True)

    class Meta:
        model = Stalls
        fields = (
            "id",
            "noms",
            "location_info",
            "email",
            "election",
            "polling_place",
            "status",
            "submitter_type",
            "tipoff_source",
            "tipoff_source_other",
            "owner_edit_timestamp",
        )


class StallsManagementSerializer(StallsSerializer):
    class Meta:
        model = Stalls
        fields = (
            "name",
            "description",
            "opening_hours",
            "website",
            "noms",
            "location_info",
            "email",
            "election",
            "polling_place",
            "status",
            "previous_status",
            "triaged_on",
            "triaged_by",
            "submitter_type",
            "tipoff_source",
            "tipoff_source_other",
        )


class StallsOwnerSubmissionSerializer(StallsSerializer):
    """Create a stall from the public form, for stall owners.

    Only the fields the public form sends are accepted; anything else in the
    request (status, triage fields) is ignored. The view saves it as Pending (A4).
    """

    class Meta:
        model = Stalls
        fields = (
            "name",
            "description",
            "opening_hours",
            "website",
            "noms",
            "location_info",
            "email",
            "election",
            "polling_place",
            "submitter_type",
        )


class StallsTipOffSubmissionSerializer(StallsSerializer):
    """Create a tip-off from the public form, for all three tip-off types.

    Only the fields the public tip-off forms send are accepted; anything else in
    the request (status, triage fields) is ignored. The view saves it as Pending
    (A4).
    """

    class Meta:
        model = Stalls
        fields = (
            "noms",
            "location_info",
            "email",
            "election",
            "polling_place",
            "submitter_type",
            "tipoff_source",
            "tipoff_source_other",
        )


class PendingStallsSerializer(StallsSerializer):
    polling_place = PendingStallsPollingPlacesInfoWithNomsSerializer(read_only=True)
    triaged_by = serializers.SerializerMethodField()
    diff = serializers.SerializerMethodField()

    class Meta:
        model = Stalls
        fields = (
            "id",
            "name",
            "description",
            "opening_hours",
            "website",
            "noms",
            "location_info",
            "email",
            "election_id",
            "reported_timestamp",
            "owner_edit_timestamp",
            "status",
            "previous_status",
            "triaged_on",
            "triaged_by",
            "submitter_type",
            "tipoff_source",
            "tipoff_source_other",
            "polling_place",
            "diff",
        )

    def get_triaged_by(self, obj):
        return (
            f"{obj.triaged_by.first_name} {obj.triaged_by.last_name}"
            if obj.triaged_by is not None
            else None
        )

    def get_diff(self, obj):
        # Important: If you update these, be sure to update the PendingStallDiffTextOrNumberField interface, FieldNames type, and <PendingStallsPollingPlaceStallFieldListItem />
        fields_to_include_in_diff = (
            "name",
            "description",
            "opening_hours",
            "website",
            "noms",
            "email",
        )

        if obj.triaged_on is not None:
            filter = obj.history.all().filter(history_date__gt=obj.triaged_on)
            most_recent = filter.first()
            least_recent = filter.last()

            delta = most_recent.diff_against(least_recent)

            return [
                {
                    "field": c.field,
                    "old": c.old,
                    "new": c.new,
                }
                for c in delta.changes
                if c.field in fields_to_include_in_diff
            ]


class MailgunEventsSerializer(serializers.ModelSerializer):
    class Meta:
        model = MailgunEvents
        fields = ("id", "timestamp", "event_type", "payload")


class PollingPlaceLoaderEventsSerializer(serializers.ModelSerializer):
    class Meta:
        model = PollingPlaceLoaderEvents
        fields = ("id", "timestamp", "payload")


class MetaPollingPlacesLinksRetrieveSerializer(serializers.ModelSerializer):
    # Allows us to use the pre-baked DRF ModelViewSet and for the frontend just to send the ID of the Meta Polling Place
    meta_polling_place = serializers.PrimaryKeyRelatedField(
        queryset=None, read_only=True
    )

    class Meta:
        model = MetaPollingPlacesLinks

        fields = read_only_fields = [
            "id",
            "created_on",
            "modified_on",
            "type",
            "url",
            "meta_polling_place",
        ]


class MetaPollingPlacesLinksCreateSerializer(MetaPollingPlacesLinksRetrieveSerializer):
    meta_polling_place = serializers.PrimaryKeyRelatedField(
        queryset=MetaPollingPlaces.objects.all()
    )

    class Meta:
        model = MetaPollingPlacesLinksRetrieveSerializer.Meta.model

        fields = MetaPollingPlacesLinksRetrieveSerializer.Meta.fields

        # @TODO Apply this pattern elsewhere where we rely on ModelViewSet
        read_only_fields = [
            i for i in fields if i not in ["type", "url", "meta_polling_place"]
        ]


class MetaPollingPlacesLinksUpdateSerializer(MetaPollingPlacesLinksRetrieveSerializer):
    class Meta:
        model = MetaPollingPlacesLinksRetrieveSerializer.Meta.model

        fields = MetaPollingPlacesLinksRetrieveSerializer.Meta.fields

        # @TODO Apply this pattern elsewhere where we rely on ModelViewSet
        read_only_fields = [i for i in fields if i not in ["type", "url"]]


class MetaPollingPlacesSerializer(serializers.ModelSerializer):
    polling_places = serializers.SerializerMethodField()
    links = MetaPollingPlacesLinksRetrieveSerializer(
        many=True, read_only=True, source="metapollingplaceslinks_set"
    )
    task_outcomes = serializers.SerializerMethodField()

    class Meta:
        model = MetaPollingPlaces
        geo_field = "geom_location"

        fields = [
            "id",
            "status",
            "created_on",
            "modified_on",
            "name",
            "premises",
            "address_1",
            "address_2",
            "address_3",
            "locality",
            "postcode",
            "jurisdiction",
            "overseas",
            "geom_location",
            "geom_boundary",
            "facility_type",
            "wheelchair_access",
            "wheelchair_access_description",
            "chance_of_sausage",
            "polling_places",
            "links",
            "task_outcomes",
        ]

    def get_polling_places(self, obj):
        polling_places = obj.pollingplaces_set.order_by("-election__election_day")
        return PollingPlacesSerializerForMetaPollingPlaces(
            polling_places, many=True, read_only=True
        ).data

    def get_task_outcomes(self, obj):
        return {
            "passed_review": MetaPollingPlacesTasks.objects.filter(
                meta_polling_place=obj,
                category=MetaPollingPlaceTaskCategory.REVIEW,
                status=MetaPollingPlaceTaskStatus.COMPLETED,
                outcome=MetaPollingPlaceTaskOutcome.COMPLETED,
            ).count()
            > 0
        }


class MetaPollingPlacesSerializerWithDistance(MetaPollingPlacesSerializer):
    distance_from_task_mpp_metres = DistanceFieldMetres(source="distance")

    class Meta:
        model = MetaPollingPlacesSerializer.Meta.model

        fields = MetaPollingPlacesSerializer.Meta.fields + [
            "distance_from_task_mpp_metres"
        ]


class MetaPollingPlacesRemarksSerializer(serializers.ModelSerializer):
    user = serializers.SerializerMethodField()

    class Meta:
        model = MetaPollingPlacesRemarks

        fields = (
            "id",
            "created_on",
            "modified_on",
            "text",
            "meta_polling_place",
            "user",
            "meta_polling_place_task",
        )

    def get_user(self, obj):
        return obj.user.first_name.split(" ")[0] if obj.user is not None else "Unknown"


class MetaPollingPlacesTasksSerializer(serializers.ModelSerializer):
    meta_polling_place = MetaPollingPlacesSerializer(required=True)
    nearby_meta_polling_places = serializers.SerializerMethodField()
    history = serializers.SerializerMethodField()
    remarks = MetaPollingPlacesRemarksSerializer(
        many=True, read_only=True, source="metapollingplacesremarks_set"
    )

    class Meta:
        model = MetaPollingPlacesTasks

        fields = (
            "id",
            "status",
            "created_on",
            "job_name",
            "category",
            "type",
            "outcome",
            "actioned_on",
            "actioned_by",
            "meta_polling_place",
            "nearby_meta_polling_places",
            "history",
            "remarks",
        )

    def get_nearby_meta_polling_places(self, obj):
        meta_polling_places = find_by_distance(
            obj.meta_polling_place.geom_location,
            distance_threshold_km=0.4,
            limit=None,
            qs=MetaPollingPlaces.objects.exclude(id=obj.meta_polling_place.id).exclude(
                status=MetaPollingPlaceStatus.RETIRED
            ),
            geom_field_name="geom_location",
        )

        return MetaPollingPlacesSerializerWithDistance(
            meta_polling_places, many=True, read_only=True
        ).data

    def get_history(self, obj):
        return [
            {
                "history_id": i.history_id,
                "history_type": i.history_type,
                "history_user": (
                    i.history_user.first_name.split(" ")[0]
                    if i.history_user is not None
                    else None
                ),
                "history_date": i.history_date,
                "status": i.status,
                "outcome": i.outcome,
            }
            for i in MetaPollingPlacesTasks.history.filter(id=obj.id).order_by(
                "-history_date"
            )
        ]


# Allows us to use the DRF ModelViewSet boilerplate CRUD endpoints to pass a meta_polling_place id while leaving MetaPollingPlacesTasksSerializer to return the full serialized MPP object.
class MetaPollingPlacesTasksCreateSerializer(MetaPollingPlacesTasksSerializer):
    meta_polling_place = serializers.PrimaryKeyRelatedField(
        queryset=MetaPollingPlaces.objects.all(), required=True
    )


class MetaPollingPlacesRetrieveSerializer(serializers.ModelSerializer):
    class Meta:
        model = MetaPollingPlaces

        fields = read_only_fields = [
            "id",
            "created_on",
            "modified_on",
        ]


class MetaPollingPlacesUpdateSerializer(serializers.ModelSerializer):
    """Serializer for PATCH updates of core MPP fields only.

    Intentionally limited to the writable fields relevant for the REVIEW_DRAFT
    task. Fields like `status` and `overseas` are excluded so they cannot be
    changed via this endpoint.
    """

    facility_type = serializers.PrimaryKeyRelatedField(
        queryset=PollingPlaceFacilityType.objects.all(), allow_null=True, required=False
    )
    geom_location = GeometryField(required=False)

    class Meta:
        model = MetaPollingPlaces
        fields = [
            "name",
            "premises",
            "facility_type",
            "wheelchair_access",
            "wheelchair_access_description",
            "geom_location",
        ]

    def validate_geom_location(self, value):
        """Reject geometry types other than Point."""
        from django.contrib.gis.geos import Point

        if value is not None and not isinstance(value, Point):
            raise serializers.ValidationError("geom_location must be a GeoJSON Point.")
        return value
