from copy import deepcopy
from datetime import datetime

import pytz
from django.db import transaction
from django.db.models import Count
from rest_framework import generics, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from simple_history.utils import update_change_reason

from demsausage.app.enums import (
    PollingPlaceNomsChangeReason,
    PollingPlaceStatus,
    StallStatus,
    StallSubmitterType,
)
from demsausage.app.exceptions import BadRequest
from demsausage.app.models import PollingPlaces, Stalls
from demsausage.app.permissions import StallEditingPermissions
from demsausage.app.sausage.elections import (
    get_active_elections,
    get_stall_state,
    getGamifiedElectionStats,
    is_election_open,
    is_it_election_day,
)
from demsausage.app.sausage.mailgun import (
    send_stall_approved_email,
    send_stall_edited_email,
    send_stall_submitted_email,
)
from demsausage.app.sausage.ulids import is_ulid
from demsausage.app.serializers import (
    PendingStallsSerializer,
    PollingPlaceNomsAdminSerializer,
    StallsManagementSerializer,
    StallsOwnerSubmissionSerializer,
    StallsOwnerUserEditSerializer,
    StallsSerializer,
    StallsTipOffSubmissionSerializer,
    StallsTipOffUserEditSerializer,
)
from demsausage.app.views.stall_unofficial_views import (
    get_pending_unofficial_stalls_queryset,
)


class StallsViewSet(viewsets.ModelViewSet):
    """
    API endpoint that allows stalls to be viewed and edited.
    """

    queryset = Stalls.objects
    serializer_class = StallsSerializer
    permission_classes = (StallEditingPermissions,)
    schema = None

    def get_object(self):
        """Find the stall by its ULID or, for links sent before A8, its numeric id."""
        if is_ulid(self.kwargs.get("pk")):
            self.lookup_field = "ulid"
            self.lookup_url_kwarg = "pk"
        return super().get_object()

    def get_serializer_class(self):
        if self.action == "retrieve" or self.action == "update_and_resubmit":
            stall = self.get_object()

            if stall.submitter_type in [
                StallSubmitterType.TIPOFF,
                StallSubmitterType.TIPOFF_RUN_OUT,
                StallSubmitterType.TIPOFF_RED_CROSS_OF_SHAME,
            ]:
                return StallsTipOffUserEditSerializer
            elif stall.submitter_type == StallSubmitterType.OWNER:
                return StallsOwnerUserEditSerializer
            else:
                raise BadRequest(f"Unhandled submitter_type '{stall.submitter_type}'")
        return super(StallsViewSet, self).get_serializer_class()

    @transaction.atomic
    def create(self, request, format=None):
        if "election" in request.data:
            if "submitter_type" in request.data:
                if request.data["submitter_type"] in [
                    StallSubmitterType.TIPOFF,
                    StallSubmitterType.TIPOFF_RUN_OUT,
                    StallSubmitterType.TIPOFF_RED_CROSS_OF_SHAME,
                ]:
                    serializer = StallsTipOffSubmissionSerializer(data=request.data)
                elif request.data["submitter_type"] == StallSubmitterType.OWNER:
                    serializer = StallsOwnerSubmissionSerializer(data=request.data)
                else:
                    raise BadRequest(
                        f"Unhandled submitter_type '{request.data['submitter_type']}'"
                    )
            else:
                raise BadRequest("No submitter_type supplied")

            if request.data["submitter_type"] == StallSubmitterType.TIPOFF_RUN_OUT:
                request.data["noms"].update({"run_out": True})

            if serializer is not None:
                if serializer.is_valid() is True:
                    # Checked after validation so the booth and location are known (A26).
                    data = serializer.validated_data
                    state = get_stall_state(
                        data.get("polling_place"), data.get("location_info")
                    )
                    if data["election"].is_hidden or not is_election_open(
                        data["election"], state
                    ):
                        raise BadRequest("This election is no longer active")

                    if request.data["submitter_type"] in [
                        StallSubmitterType.TIPOFF_RUN_OUT,
                        StallSubmitterType.TIPOFF_RED_CROSS_OF_SHAME,
                    ] and not is_it_election_day(data["election"], state):
                        raise BadRequest(
                            "These tip-offs can only be submitted on election day"
                        )

                    # A4: every new submission waits for a moderator.
                    serializer.save(status=StallStatus.PENDING)

                    send_stall_submitted_email(
                        Stalls.objects.get(id=serializer.instance.id)
                    )
                    return Response({}, status=status.HTTP_201_CREATED)
                else:
                    raise BadRequest(serializer.errors)
            else:
                raise BadRequest(
                    "Could not locate a valid serializer for the submitter_type "
                    f"'{request.data['submitter_type']}'"
                )
        raise BadRequest("No election supplied")

    def retrieve(self, request, *args, **kwargs):
        stall = self.get_object()

        if not is_election_open(
            stall.election, get_stall_state(stall.polling_place, stall.location_info)
        ):
            return Response(
                {
                    "error": "The {election_name} election has finished.".format(
                        election_name=stall.election.name
                    )
                },
                status=status.HTTP_418_IM_A_TEAPOT,
            )

        return super(StallsViewSet, self).retrieve(request, *args, **kwargs)

    @action(detail=True, methods=["patch"])
    @transaction.atomic
    def update_and_resubmit(self, request, pk=None, format=None):
        stall = self.get_object()

        if not is_election_open(
            stall.election, get_stall_state(stall.polling_place, stall.location_info)
        ):
            return Response(
                {
                    "error": "The {election_name} election has finished.".format(
                        election_name=stall.election.name
                    )
                },
                status=status.HTTP_418_IM_A_TEAPOT,
            )

        if stall.submitter_type in [
            StallSubmitterType.TIPOFF_RUN_OUT,
            StallSubmitterType.TIPOFF_RED_CROSS_OF_SHAME,
        ]:
            raise BadRequest(
                "Tip offs for a stall that've run out of food, or polling places without stalls, can't be edited."
            )

        data = deepcopy(request.data)
        del data["token"]
        del data["signature"]

        data["owner_edit_timestamp"] = datetime.now(pytz.utc)

        serializer = self.get_serializer_class()(stall, data, partial=True)
        if serializer.is_valid() is True:
            # A5: a resubmitted stall always goes back to Pending for review.
            # Approved and Declined stalls moved to Pending before; Pending ones
            # stay Pending. `status` is read-only, so the client can't set it.
            serializer.save(status=StallStatus.PENDING)

            send_stall_edited_email(Stalls.objects.get(id=stall.id))
            return Response({})
        else:
            raise BadRequest(serializer.errors)

    @action(detail=True, methods=["post"], permission_classes=(IsAuthenticated,))
    @transaction.atomic
    def approve(self, request, pk=None, format=None):
        def _get_change_reason(approvalType):
            if request.data.get("approvalType", None) == "merged automatically":
                return PollingPlaceNomsChangeReason.APPROVED_AUTOMATIC

            if request.data.get("approvalType", None) == "merged by hand":
                return PollingPlaceNomsChangeReason.APPROVED_MANUAL

            return PollingPlaceNomsChangeReason.UNKNOWN

        # Lock the row, as decline does, so two simultaneous approvals can't both
        # succeed and send two emails (A11)
        stall = Stalls.objects.select_for_update().get(pk=self.get_object().pk)

        if stall.status != StallStatus.PENDING:
            return Response(
                {
                    "error": f"Oops! This submission was already {stall.status.lower()} by {stall.triaged_by.first_name.split(' ')[0]}."
                },
                status=status.HTTP_418_IM_A_TEAPOT,
            )

        # Update the PollingPlaceNoms with the data included from the noms form
        serializer = PollingPlaceNomsAdminSerializer(
            stall.polling_place.noms,
            data=request.data.get("pollingPlaceNoms", None),
            partial=True,
        )

        if serializer.is_valid() is True:
            noms = serializer.save()

            update_change_reason(
                noms, _get_change_reason(request.data.get("approvalType", None))
            )

            # If we've created the noms, we need to link it up to the polling place
            if stall.polling_place.noms is None:
                stall.polling_place.noms_id = noms.id
                stall.polling_place.save()
        else:
            raise BadRequest(serializer.errors)

        # Approve the Stall itself
        serializer = StallsManagementSerializer(
            stall,
            data={
                "status": StallStatus.APPROVED,
                "triaged_on": datetime.now(pytz.utc),
                "triaged_by": request.user.id,
            },
            partial=True,
        )

        if serializer.is_valid() is True:
            serializer.save()

            send_stall_approved_email(Stalls.objects.get(id=stall.id))
            return Response({})
        else:
            raise BadRequest(serializer.errors)

    @action(detail=True, methods=["post"], permission_classes=(IsAuthenticated,))
    @transaction.atomic
    def decline(self, request, pk=None, format=None):
        # Lock the row so concurrent triage requests are serialised
        stall = Stalls.objects.select_for_update().get(pk=self.get_object().pk)
        if stall.status != StallStatus.PENDING:
            return Response(
                {
                    "error": f"Oops! This submission was already {stall.status.lower()} by {stall.triaged_by.first_name.split(' ')[0]}."
                },
                status=status.HTTP_418_IM_A_TEAPOT,
            )

        serializer = StallsManagementSerializer(
            stall,
            data={
                "status": StallStatus.DECLINED,
                "triaged_on": datetime.now(pytz.utc),
                "triaged_by": request.user.id,
            },
            partial=True,
        )
        if serializer.is_valid() is True:
            serializer.save()

            return Response({})
        else:
            raise BadRequest(serializer.errors)


class PendingStallsViewSet(generics.ListAPIView):
    """
    API endpoint that allows pending stalls to be viewed and edited.
    """

    queryset = Stalls.objects.filter(status=StallStatus.PENDING).order_by("-id")
    serializer_class = PendingStallsSerializer
    permission_classes = (IsAuthenticated,)

    def list(self, request, *args, **kwargs):
        def _get_latest_changes(electionId):
            """Build the recent approvals and declines shown in the admin.

            We look at the latest 24 saved snapshots with a polling-place ID.
            A submission can appear more than once if it was reviewed again.
            When the submission has a current active polling place, its name and
            ID are returned. Otherwise, the historical name is returned if
            available, without a link.

            Args:
                electionId: ID of the election whose changes are being shown.

            Returns:
                A list of changes with a polling-place name and, when available,
                the ID of the current active polling place.
            """
            data = []

            history = list(
                Stalls.history.filter(election_id=electionId)
                .filter(status__in=[StallStatus.APPROVED, StallStatus.DECLINED])
                # Declined unofficial submissions never get a polling place
                .filter(polling_place__isnull=False)
                .select_related("triaged_by")
                .order_by("-triaged_on")[:24]
            )
            polling_places = PollingPlaces.objects.in_bulk(
                [stall.polling_place_id for stall in history]
            )
            current_polling_places = {
                stall.id: stall.polling_place
                for stall in Stalls.objects.filter(
                    election_id=electionId,
                    id__in=[stall.id for stall in history],
                    polling_place__election_id=electionId,
                    polling_place__status=PollingPlaceStatus.ACTIVE,
                ).select_related("polling_place")
            }

            for stall in history:
                historical_place = polling_places.get(stall.polling_place_id)
                current_place = current_polling_places.get(stall.id)
                display_place = current_place or historical_place

                data.append(
                    {
                        "history_id": stall.history_id,
                        "datetime": stall.triaged_on,
                        "triaged_by": stall.triaged_by.first_name.split(" ")[0],
                        "status": stall.status,
                        "stall_id": stall.id,
                        "polling_place_name": display_place.name
                        if display_place
                        else None,
                        "polling_place_id": current_place.id if current_place else None,
                    }
                )

            return data

        stalls = self.serializer_class(self.get_queryset(), many=True).data

        data = {}

        # Initialise with containers for each of the active elections
        for e in get_active_elections():
            data[e.id] = {}

        # This reshapes the stall-centric view of the world to be polling-place based so
        # we can show pending stalls on the same polling places grouped together in the UI
        for stall in stalls:
            if stall["election_id"] not in data:
                data[stall["election_id"]] = {}

            # Support elections WITH polling places loaded
            # NOTE: In future this will need to support follow-up submissions on unofficial polling places that have already been approved
            if stall["polling_place"] is not None:
                if stall["polling_place"]["id"] not in data[stall["election_id"]]:
                    data[stall["election_id"]][stall["polling_place"]["id"]] = stall[
                        "polling_place"
                    ] | {"pending_stalls": []}

                stallSansPollingPlace = stall.copy()
                del stallSansPollingPlace["polling_place"]
                data[stall["election_id"]][stall["polling_place"]["id"]][
                    "pending_stalls"
                ].append(stallSansPollingPlace)

            # Support elections WITHOUT polling places loaded
            # else:
            #     pollingPlaceStalls = Stalls.objects.filter(
            #         election_id=stall["election_id"]
            #     ).filter(location_info=stall["location_info"])

            #     if stall["location_info"]["address"] not in response:
            #         response[stall["location_info"]["address"]] = stall[
            #             "location_info"
            #         ] | {
            #             "id_unofficial": sha256(
            #                 stall["location_info"]["address"].encode("utf-8")
            #             ).hexdigest(),
            #             "election_id": stall["election_id"],
            #             "premises": "",
            #             "stall": None,
            #             "pending_stalls": [],
            #             "previous_subs": {
            #                 "approved": pollingPlaceStalls.filter(
            #                     Q(status=StallStatus.APPROVED)
            #                     | Q(previous_status=StallStatus.APPROVED)
            #                 ).count(),
            #                 "approved_owner_subs": pollingPlaceStalls.filter(
            #                     Q(status=StallStatus.APPROVED)
            #                     | Q(previous_status=StallStatus.APPROVED)
            #                 )
            #                 .filter(Q(submitter_type=StallSubmitterType.OWNER))
            #                 .count(),
            #                 "denied": pollingPlaceStalls.filter(
            #                     Q(status=StallStatus.DECLINED)
            #                     | Q(previous_status=StallStatus.DECLINED)
            #                 ).count(),
            #             },
            #         }

            #     stallSansPollingPlace = stall.copy()
            #     del stallSansPollingPlace["location_info"]
            #     response[stall["location_info"]["address"]]["pending_stalls"].append(
            #         stallSansPollingPlace
            #     )

        response = []
        unofficialCounts = dict(
            get_pending_unofficial_stalls_queryset()
            .values("election_id")
            .annotate(count=Count("id"))
            .values_list("election_id", "count")
        )
        for electionId in data:
            response.append(
                {
                    "election_id": electionId,
                    "latest_changes": _get_latest_changes(electionId),
                    "stats": getGamifiedElectionStats(electionId),
                    "booths": data[electionId].values(),
                    "unofficial_pending_count": unofficialCounts.get(electionId, 0),
                }
            )

        return Response(response)
